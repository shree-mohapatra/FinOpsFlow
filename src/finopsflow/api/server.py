"""FastAPI analytical server & JSON snapshot exporter backed by DuckDB marts."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from finopsflow.config import (
    ALERTS_DIR,
    BENCHMARK_DIR,
    DASHBOARD_SNAPSHOT_PATH,
    DUCKDB_PATH,
    EXPORTS_DIR,
    ensure_directories,
)
from finopsflow.focus.validator import audit_report_to_dict, run_focus_audit

app = FastAPI(title="FinOpsFlow Analytics API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

def _connect_ro(db_path: Path | None = None) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(db_path or DUCKDB_PATH), read_only=True)

def build_dashboard_payload(
    provider: str = "ALL",
    business_unit: str = "ALL",
    db_path: Path | None = None,
) -> dict:
    """Query DuckDB marts and assemble the complete executive FinOps dashboard payload."""
    con = _connect_ro(db_path)
    try:
        where_clauses = ["1=1"]
        params: list = []
        if provider != "ALL":
            where_clauses.append("provider_name = ?")
            params.append(provider)
        if business_unit != "ALL":
            where_clauses.append("business_unit = ?")
            params.append(business_unit)
        where_sql = " AND ".join(where_clauses)

        # 1. Overview KPIs
        kpi_row = con.execute(
            f"""
            SELECT
                ROUND(COALESCE(SUM(effective_cost), 0), 2) AS total_effective_cost,
                ROUND(COALESCE(SUM(billed_cost), 0), 2) AS total_billed_cost,
                ROUND(COALESCE(SUM(list_cost), 0), 2) AS total_list_cost,
                ROUND(COALESCE(SUM(commitment_savings), 0), 2) AS total_commitment_savings,
                COALESCE(SUM(line_item_count), 0) AS total_line_items
            FROM analytics.fct_daily_cloud_spend
            WHERE {where_sql};
            """,
            params,
        ).fetchone()

        # Latest day & post-deploy vs pre-deploy unit economics
        unit_series_rows = con.execute(
            """
            SELECT
                CAST(usage_date AS VARCHAR) AS usage_date,
                premium_dau,
                standard_dau,
                total_dau,
                total_api_calls,
                deployment_version,
                deployment_notes,
                aws_effective_cost,
                azure_effective_cost,
                premium_total_cost,
                standard_total_cost,
                total_effective_cost,
                cost_per_premium_user,
                cost_per_standard_user,
                cost_per_1k_api_calls,
                baseline_cost_per_premium_user,
                premium_unit_cost_delta_pct,
                baseline_cost_per_standard_user
            FROM analytics.fct_unit_economics
            ORDER BY usage_date;
            """
        ).fetchall()
        unit_cols = [
            "usage_date",
            "premium_dau",
            "standard_dau",
            "total_dau",
            "total_api_calls",
            "deployment_version",
            "deployment_notes",
            "aws_effective_cost",
            "azure_effective_cost",
            "premium_total_cost",
            "standard_total_cost",
            "total_effective_cost",
            "cost_per_premium_user",
            "cost_per_standard_user",
            "cost_per_1k_api_calls",
            "baseline_cost_per_premium_user",
            "premium_unit_cost_delta_pct",
            "baseline_cost_per_standard_user",
        ]
        unit_economics = [dict(zip(unit_cols, r)) for r in unit_series_rows]

        # Compute post-deploy vs baseline KPI summary
        tuesday_row = next((r for r in unit_economics if r["usage_date"] == "2026-12-08"), unit_economics[-1])
        latest_row = unit_economics[-1] if unit_economics else {}

        # 2. Sankey links (filtered by provider / BU if selected)
        if provider == "ALL" and business_unit == "ALL":
            sankey_rows = con.execute(
                "SELECT stage_order, source_node, target_node, flow_value FROM analytics.mart_sankey_allocation ORDER BY stage_order, flow_value DESC;"
            ).fetchall()
        else:
            sankey_rows = con.execute(
                f"""
                WITH filtered AS (
                    SELECT * FROM analytics.fct_daily_cloud_spend WHERE {where_sql}
                ),
                driver AS (
                    SELECT AVG(0.60 * (CAST(premium_api_calls AS DOUBLE) / NULLIF(total_api_calls, 0))
                               + 0.40 * (CAST(premium_dau AS DOUBLE) / NULLIF(total_dau, 0))) AS pw
                    FROM analytics.stg_app_telemetry
                )
                SELECT 1 AS stage_order, provider_name AS source_node, service_category AS target_node, ROUND(SUM(effective_cost), 2) AS flow_value
                FROM filtered GROUP BY 2, 3
                UNION ALL
                SELECT 2, service_category, business_unit, ROUND(SUM(effective_cost), 2)
                FROM filtered GROUP BY 2, 3
                UNION ALL
                SELECT 3, f.business_unit, 'Premium Users',
                    ROUND(SUM(CASE WHEN f.tier = 'premium' THEN f.effective_cost WHEN f.tier = 'standard' THEN 0 ELSE f.effective_cost * d.pw END), 2)
                FROM filtered f CROSS JOIN driver d WHERE f.tier != 'standard' GROUP BY 2, 3
                UNION ALL
                SELECT 3, f.business_unit, 'Standard Users',
                    ROUND(SUM(CASE WHEN f.tier = 'standard' THEN f.effective_cost ELSE f.effective_cost * (1 - d.pw) END), 2)
                FROM filtered f CROSS JOIN driver d WHERE f.tier != 'premium' GROUP BY 2, 3
                ORDER BY 1, 4 DESC;
                """,
                params,
            ).fetchall()
            sankey_rows = [r for r in sankey_rows if r[3] and r[3] > 0]

        sankey_links = [
            {"stage": int(r[0]), "source": r[1], "target": r[2], "value": float(r[3])}
            for r in sankey_rows
        ]

        # 3. Waterfall drivers
        wf_rows = con.execute(
            "SELECT step_order, driver_label, step_type, amount_usd FROM analytics.mart_waterfall_drivers ORDER BY step_order;"
        ).fetchall()
        waterfall = [
            {"step_order": int(r[0]), "label": r[1], "type": r[2], "amount": float(r[3])}
            for r in wf_rows
        ]

        # 4. Provider & Service Category breakdown
        breakdown_rows = con.execute(
            f"""
            SELECT
                provider_name,
                service_category,
                business_unit,
                ROUND(SUM(effective_cost), 2) AS effective_cost,
                ROUND(SUM(commitment_savings), 2) AS commitment_savings,
                SUM(line_item_count) AS line_items
            FROM analytics.fct_daily_cloud_spend
            WHERE {where_sql}
            GROUP BY 1, 2, 3
            ORDER BY 4 DESC;
            """,
            params,
        ).fetchall()
        breakdown = [
            {
                "provider": r[0],
                "service_category": r[1],
                "business_unit": r[2],
                "effective_cost": float(r[3]),
                "commitment_savings": float(r[4]),
                "line_items": int(r[5]),
            }
            for r in breakdown_rows
        ]

        # 5. Anomalies
        anom_rows = con.execute(
            """
            SELECT
                anomaly_id, CAST(usage_date AS VARCHAR), provider_name, service_category,
                service_name, resource_id, business_unit, tier,
                daily_effective_cost, baseline_median_cost, pct_above_baseline,
                isolation_score, severity, root_cause_hint, webhook_status
            FROM analytics.mart_anomalies
            ORDER BY pct_above_baseline DESC;
            """
        ).fetchall()
        anom_cols = [
            "anomaly_id", "usage_date", "provider_name", "service_category",
            "service_name", "resource_id", "business_unit", "tier",
            "daily_effective_cost", "baseline_median_cost", "pct_above_baseline",
            "isolation_score", "severity", "root_cause_hint", "webhook_status",
        ]
        anomalies = [dict(zip(anom_cols, r)) for r in anom_rows]

        # 6. Available filter dimensions
        providers = [
            r[0]
            for r in con.execute("SELECT DISTINCT provider_name FROM analytics.fct_daily_cloud_spend ORDER BY 1;").fetchall()
        ]
        business_units = [
            r[0]
            for r in con.execute("SELECT DISTINCT business_unit FROM analytics.fct_daily_cloud_spend ORDER BY 1;").fetchall()
        ]
    finally:
        con.close()

    # Load benchmark & FOCUS audit artifacts if present
    bench_file = BENCHMARK_DIR / "benchmark_result.json"
    benchmark = json.loads(bench_file.read_text(encoding="utf-8")) if bench_file.exists() else None

    audit_file = EXPORTS_DIR / "focus_audit.json"
    if audit_file.exists():
        focus_audit = json.loads(audit_file.read_text(encoding="utf-8"))
    else:
        try:
            focus_audit = audit_report_to_dict(run_focus_audit())
        except Exception:
            focus_audit = None

    return {
        "filters": {
            "provider": provider,
            "business_unit": business_unit,
            "available_providers": providers,
            "available_business_units": business_units,
        },
        "kpis": {
            "total_effective_cost": float(kpi_row[0]),
            "total_billed_cost": float(kpi_row[1]),
            "total_list_cost": float(kpi_row[2]),
            "total_commitment_savings": float(kpi_row[3]),
            "total_line_items": int(kpi_row[4]),
            "effective_discount_pct": round(
                (float(kpi_row[3]) / float(kpi_row[2]) * 100.0) if kpi_row[2] else 0.0, 2
            ),
            "last_tuesday_date": tuesday_row.get("usage_date"),
            "last_tuesday_cost_per_premium_user": tuesday_row.get("cost_per_premium_user"),
            "baseline_cost_per_premium_user": tuesday_row.get("baseline_cost_per_premium_user"),
            "last_tuesday_premium_delta_pct": tuesday_row.get("premium_unit_cost_delta_pct"),
            "latest_cost_per_standard_user": latest_row.get("cost_per_standard_user"),
            "latest_cost_per_1k_api_calls": latest_row.get("cost_per_1k_api_calls"),
            "active_anomalies": len(anomalies),
        },
        "unit_economics": unit_economics,
        "sankey_links": sankey_links,
        "waterfall": waterfall,
        "breakdown": breakdown,
        "anomalies": anomalies,
        "benchmark": benchmark,
        "focus_audit": focus_audit,
    }

def export_dashboard_snapshot(db_path: Path | None = None) -> Path:
    """Write static JSON snapshot for standalone Vite builds and fast initial hydration."""
    ensure_directories()
    payload = build_dashboard_payload(db_path=db_path)
    DASHBOARD_SNAPSHOT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return DASHBOARD_SNAPSHOT_PATH

@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "engine": "duckdb+focus-1.0"}

@app.get("/api/dashboard")
def get_dashboard(
    provider: str = Query(default="ALL"),
    business_unit: str = Query(default="ALL"),
) -> dict:
    return build_dashboard_payload(provider=provider, business_unit=business_unit)

