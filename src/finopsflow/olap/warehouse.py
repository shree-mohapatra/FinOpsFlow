"""DuckDB OLAP warehouse initialization and optimized analytical views."""

from __future__ import annotations

from pathlib import Path

import duckdb

from finopsflow.config import DUCKDB_PATH, FOCUS_DIR, TELEMETRY_DIR, ensure_directories


def initialize_warehouse(
    db_path: Path | None = None,
    focus_parquet: Path | None = None,
    telemetry_parquet: Path | None = None,
) -> dict[str, int | float]:
    """Load FOCUS 1.0 billing and telemetry Parquet files into an optimized DuckDB database."""
    ensure_directories()
    target_db = db_path or DUCKDB_PATH
    focus_src = focus_parquet or (FOCUS_DIR / "focus_billing_unified.parquet")
    telemetry_src = telemetry_parquet or (TELEMETRY_DIR / "app_telemetry_daily.parquet")

    con = duckdb.connect(str(target_db))
    try:
        con.execute("PRAGMA threads=4;")
        con.execute("CREATE SCHEMA IF NOT EXISTS raw;")
        con.execute("CREATE SCHEMA IF NOT EXISTS analytics;")

        # Materialize sorted by ChargePeriodStart, ProviderName, ServiceCategory for zone-map pruning
        con.execute(
            f"""
            CREATE OR REPLACE TABLE raw.focus_billing AS
            SELECT *
            FROM read_parquet('{focus_src.as_posix()}')
            ORDER BY ChargePeriodStart, ProviderName, ServiceCategory;
            """
        )

        con.execute(
            f"""
            CREATE OR REPLACE TABLE raw.app_telemetry AS
            SELECT
                CAST(usage_date AS DATE) AS usage_date,
                CAST(premium_dau AS BIGINT) AS premium_dau,
                CAST(standard_dau AS BIGINT) AS standard_dau,
                CAST(total_dau AS BIGINT) AS total_dau,
                CAST(premium_api_calls AS BIGINT) AS premium_api_calls,
                CAST(standard_api_calls AS BIGINT) AS standard_api_calls,
                CAST(total_api_calls AS BIGINT) AS total_api_calls,
                deployment_version,
                deployment_notes
            FROM read_parquet('{telemetry_src.as_posix()}')
            ORDER BY usage_date;
            """
        )

        billing_cnt, total_cost = con.execute(
            "SELECT COUNT(*), COALESCE(SUM(EffectiveCost), 0.0) FROM raw.focus_billing;"
        ).fetchone()
        telemetry_cnt = con.execute("SELECT COUNT(*) FROM raw.app_telemetry;").fetchone()[0]
    finally:
        con.close()

    return {
        "focus_rows": int(billing_cnt),
        "telemetry_days": int(telemetry_cnt),
        "total_effective_cost": round(float(total_cost), 2),
    }
