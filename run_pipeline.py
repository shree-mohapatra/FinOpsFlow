"""End-to-end FinOpsFlow Pipeline Runner (Weeks 1-4: Ingestion -> FOCUS -> DuckDB -> dbt -> Anomaly -> Snapshot)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

# Allow running directly via `python run_pipeline.py` without editable install
SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from finopsflow.anomaly.detector import detect_spend_anomalies
from finopsflow.api.server import export_dashboard_snapshot
from finopsflow.config import (
    DBT_PROJECT_DIR,
    DEFAULT_DAYS,
    DEFAULT_ROWS_PER_PROVIDER,
    EXPORTS_DIR,
    ensure_directories,
)
from finopsflow.focus.normalizer import normalize_all_billing
from finopsflow.focus.validator import audit_report_to_dict, run_focus_audit
from finopsflow.ingestion.generate_billing import generate_all_datasets
from finopsflow.olap.benchmark import run_10m_benchmark
from finopsflow.olap.warehouse import initialize_warehouse

def run_dbt(dbt_executable: str) -> None:
    """Execute dbt run and dbt test against DuckDB."""
    for cmd in ("run", "test"):
        result = subprocess.run(
            [dbt_executable, cmd, "--profiles-dir", "."],
            cwd=str(DBT_PROJECT_DIR),
            check=False,
            capture_output=True,
            text=True,
        )
        print(result.stdout)
        if result.returncode != 0:
            print(result.stderr)
            raise RuntimeError(f"dbt {cmd} failed with exit code {result.returncode}")

def main() -> None:
    parser = argparse.ArgumentParser(description="Run FinOpsFlow end-to-end pipeline.")
    parser.add_argument("--rows-per-provider", type=int, default=DEFAULT_ROWS_PER_PROVIDER)
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS)
    parser.add_argument("--benchmark-rows", type=int, default=10_000_000)
    parser.add_argument("--skip-benchmark", action="store_true")
    parser.add_argument("--webhook-url", type=str, default=None)
    args = parser.parse_args()

    ensure_directories()
    dbt_bin = str(Path(sys.executable).parent / ("dbt.exe" if sys.platform == "win32" else "dbt"))

    print("=== [Week 1] Generating Raw AWS CUR, Azure Billing & App Telemetry ===")
    paths = generate_all_datasets(rows_per_provider=args.rows_per_provider, days=args.days)
    for k, p in paths.items():
        print(f"  -> {k}: {p}")

    print("\n=== [Week 2] Normalizing to FinOps FOCUS 1.0 (Apache Arrow) ===")
    focus_path = normalize_all_billing()
    audit = run_focus_audit(focus_path)
    audit_dict = audit_report_to_dict(audit)
    (EXPORTS_DIR / "focus_audit.json").write_text(json.dumps(audit_dict, indent=2), encoding="utf-8")
    print(f"  -> Unified FOCUS rows: {audit.total_rows:,} | Schema Match: {audit.schema_exact_match} | EC2==Azure VM Parity: {audit.ec2_vm_parity_passed}")
    if not audit.schema_exact_match or not audit.ec2_vm_parity_passed or audit.null_violations:
        raise RuntimeError(f"FOCUS audit failed: {audit_dict}")

    print("\n=== [Week 1/2] Loading DuckDB Columnar OLAP Warehouse ===")
    wh_stats = initialize_warehouse()
    print(f"  -> DuckDB loaded: {wh_stats}")

    print("\n=== [Week 2/3] Running dbt Unit Economics & Allocation Models ===")
    run_dbt(dbt_bin)

    if not args.skip_benchmark:
        print(f"\n=== [Mid-Project Review] Running {args.benchmark_rows:,}-Row OLAP Sub-Second Benchmark ===")
        bench = run_10m_benchmark(target_rows=args.benchmark_rows)
        print(
            f"  -> Rows: {bench.actual_rows:,} | Cold Query: {bench.query_cold_seconds}s | "
            f"Warm Query: {bench.query_warm_seconds}s | Sub-1s SLA: {bench.passed_sub_second_sla}"
        )

    print("\n=== [Week 4] Running Isolation Forest Anomaly Detection ===")
    anomalies = detect_spend_anomalies(webhook_url=args.webhook_url)
    print(f"  -> Detected {len(anomalies)} spend anomalies (saved to data/alerts/anomalies_latest.json & analytics.mart_anomalies)")
    for a in anomalies[:5]:
        print(f"     [{a.severity}] {a.usage_date} | {a.provider_name}/{a.service_name} ({a.resource_id}) +{a.pct_above_baseline}% -> ${a.daily_effective_cost}")

    print("\n=== [Week 4] Exporting Executive Dashboard Snapshot ===")
    snap = export_dashboard_snapshot()
    print(f"  -> Snapshot written to {snap}")
    print("\nFinOpsFlow pipeline completed successfully!")

if __name__ == "__main__":
    main()
