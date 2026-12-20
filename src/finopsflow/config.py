"""Central path and pipeline configuration for FinOpsFlow."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
FOCUS_DIR = DATA_DIR / "focus"
TELEMETRY_DIR = DATA_DIR / "telemetry"
BENCHMARK_DIR = DATA_DIR / "benchmark"
ALERTS_DIR = DATA_DIR / "alerts"
EXPORTS_DIR = DATA_DIR / "exports"

DUCKDB_PATH = DATA_DIR / "finopsflow.duckdb"
DBT_PROJECT_DIR = PROJECT_ROOT / "dbt_project"
DASHBOARD_DIR = PROJECT_ROOT / "dashboard"
DASHBOARD_SNAPSHOT_PATH = DASHBOARD_DIR / "src" / "data" / "snapshot.json"

DEFAULT_DAYS = 45
DEFAULT_ROWS_PER_PROVIDER = 120_000  # 240k total billing rows by default; benchmark scales to 10M+
DEPLOY_REGRESSION_DAY_OFFSET = 38  # e.g., "Last Tuesday" inside a 45-day window (days 38..44 post-deploy)
DEPLOY_VERSION = "v2.14.0"

def ensure_directories() -> None:
    """Create all required data directories if they do not exist."""
    for path in (
        DATA_DIR,
        RAW_DIR,
        FOCUS_DIR,
        TELEMETRY_DIR,
        BENCHMARK_DIR,
        ALERTS_DIR,
        EXPORTS_DIR,
        DASHBOARD_SNAPSHOT_PATH.parent,
    ):
        path.mkdir(parents=True, exist_ok=True)
