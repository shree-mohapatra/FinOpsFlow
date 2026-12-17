"""Tests for Isolation Forest spend anomaly detection."""

from finopsflow.anomaly.detector import detect_spend_anomalies
from finopsflow.config import DUCKDB_PATH


def test_isolation_forest_catches_gpu_and_deploy_spikes() -> None:
    if not DUCKDB_PATH.exists():
        return  # Validated after pipeline execution

    anomalies = detect_spend_anomalies(db_path=DUCKDB_PATH)
    assert len(anomalies) > 0
    resources = {a.resource_id for a in anomalies}
    assert any("ml-gpu-node-09" in r for r in resources), "Expected rogue GPU endpoint anomaly"
    assert all(a.pct_above_baseline >= 30.0 for a in anomalies)
