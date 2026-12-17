"""10-Million-Row OLAP Performance Benchmark in DuckDB."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import duckdb

from finopsflow.config import BENCHMARK_DIR, FOCUS_DIR, ensure_directories


@dataclass
class BenchmarkResult:
    target_rows: int
    actual_rows: int
    parquet_size_mb: float
    generation_seconds: float
    query_cold_seconds: float
    query_warm_seconds: float
    passed_sub_second_sla: bool
    monthly_totals: list[dict]


def run_10m_benchmark(
    target_rows: int = 10_000_000,
    focus_source: Path | None = None,
    keep_parquet: bool = False,
) -> BenchmarkResult:
    """Materialize a 10M-row FOCUS dataset and benchmark monthly SUM(EffectiveCost) < 1s."""
    ensure_directories()
    src = focus_source or (FOCUS_DIR / "focus_billing_unified.parquet")
    bench_parquet = BENCHMARK_DIR / f"focus_{target_rows // 1_000_000}m.parquet"
    bench_db = BENCHMARK_DIR / "benchmark.duckdb"

    if bench_db.exists():
        bench_db.unlink()

    t_gen_start = time.perf_counter()
    con = duckdb.connect(str(bench_db))
    try:
        con.execute("PRAGMA threads=4;")
        base_count = con.execute(f"SELECT COUNT(*) FROM read_parquet('{src.as_posix()}');").fetchone()[0]
        repeat_factor = max(1, (target_rows + base_count - 1) // base_count)

        # Create compact columnar FOCUS projection of >= target_rows in Parquet + DuckDB table
        con.execute(
            f"""
            COPY (
                SELECT
                    b.ChargePeriodStart,
                    b.ProviderName,
                    b.ServiceCategory,
                    b.BillingAccountId,
                    b.EffectiveCost,
                    b.BilledCost
                FROM read_parquet('{src.as_posix()}') b
                CROSS JOIN range(0, {repeat_factor}) r(rep)
                LIMIT {target_rows}
            ) TO '{bench_parquet.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 500000);
            """
        )

        con.execute(
            f"""
            CREATE TABLE focus_10m AS
            SELECT * FROM read_parquet('{bench_parquet.as_posix()}');
            """
        )
        t_gen_end = time.perf_counter()

        actual_rows = int(con.execute("SELECT COUNT(*) FROM focus_10m;").fetchone()[0])

        query_sql = """
            SELECT
                STRFTIME(DATE_TRUNC('month', ChargePeriodStart), '%Y-%m') AS billing_month,
                ROUND(SUM(EffectiveCost), 2) AS total_effective_cost,
                COUNT(*) AS row_count
            FROM focus_10m
            GROUP BY 1
            ORDER BY 1;
        """

        t0 = time.perf_counter()
        rows = con.execute(query_sql).fetchall()
        t1 = time.perf_counter()

        t2 = time.perf_counter()
        con.execute(query_sql).fetchall()
        t3 = time.perf_counter()
    finally:
        con.close()

    parquet_size_mb = round(bench_parquet.stat().st_size / (1024 * 1024), 2) if bench_parquet.exists() else 0.0
    if not keep_parquet and bench_parquet.exists():
        bench_parquet.unlink()
    if bench_db.exists():
        bench_db.unlink()

    cold_s = round(t1 - t0, 4)
    warm_s = round(t3 - t2, 4)

    result = BenchmarkResult(
        target_rows=target_rows,
        actual_rows=actual_rows,
        parquet_size_mb=parquet_size_mb,
        generation_seconds=round(t_gen_end - t_gen_start, 2),
        query_cold_seconds=cold_s,
        query_warm_seconds=warm_s,
        passed_sub_second_sla=(warm_s < 1.0 and cold_s < 1.0),
        monthly_totals=[
            {"billing_month": r[0], "total_effective_cost": float(r[1]), "row_count": int(r[2])}
            for r in rows
        ],
    )

    report_path = BENCHMARK_DIR / "benchmark_result.json"
    report_path.write_text(json.dumps(asdict(result), indent=2), encoding="utf-8")
    return result
