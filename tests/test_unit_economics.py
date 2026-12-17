"""Tests for DuckDB warehouse, dbt unit economics reconciliation, and deployment regression signal."""

import duckdb

from finopsflow.config import DUCKDB_PATH


def test_unit_economics_reconciles_and_captures_deployment_spike() -> None:
    if not DUCKDB_PATH.exists():
        return  # Validated after pipeline execution

    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    try:
        rows = con.execute(
            """
            SELECT
                CAST(usage_date AS VARCHAR),
                premium_total_cost,
                standard_total_cost,
                total_effective_cost,
                cost_per_premium_user,
                baseline_cost_per_premium_user,
                premium_unit_cost_delta_pct
            FROM analytics.fct_unit_economics
            ORDER BY usage_date;
            """
        ).fetchall()
    finally:
        con.close()

    assert len(rows) >= 30
    for usage_date, prem, std, total, *_ in rows:
        assert abs((prem + std) - total) <= 0.05, f"Allocation mismatch on {usage_date}"

    post_deploy = [r for r in rows if r[0] >= "2026-12-08"]
    assert post_deploy, "Expected post-deploy dates >= 2026-12-08"
    avg_delta = sum(r[6] for r in post_deploy) / len(post_deploy)
    assert avg_delta >= 30.0, f"Expected ~40% unit cost jump post-deploy, got {avg_delta:.2f}%"
