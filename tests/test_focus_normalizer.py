"""Unit & normalization audit tests for the FOCUS 1.0 engine."""

from pathlib import Path

from finopsflow.focus.normalizer import normalize_all_billing
from finopsflow.focus.validator import run_focus_audit
from finopsflow.ingestion.generate_billing import generate_azure_billing, generate_aws_cur


def test_focus_normalization_and_ec2_azure_vm_parity(tmp_path: Path, monkeypatch) -> None:
    import finopsflow.ingestion.generate_billing as gen_mod

    monkeypatch.setattr(gen_mod, "RAW_DIR", tmp_path)
    aws_path = generate_aws_cur(num_rows=1000, days=14, seed=7)
    azure_path = generate_azure_billing(num_rows=1000, days=14, seed=8)

    focus_out = tmp_path / "focus_unified.parquet"
    normalize_all_billing(aws_path=aws_path, azure_path=azure_path, output_path=focus_out)

    report = run_focus_audit(focus_out)

    assert report.total_rows == 2000
    assert report.schema_exact_match is True
    assert report.missing_columns == []
    assert report.null_violations == {}
    assert report.invalid_charge_categories == []
    assert report.invalid_service_categories == []
    assert report.ec2_vm_parity_passed is True
    assert report.aws_ec2_sample["ServiceCategory"] == "Compute"
    assert report.azure_vm_sample["ServiceCategory"] == "Compute"
    assert report.aws_ec2_sample["ResourceType"] == "Virtual Machine"
    assert report.azure_vm_sample["ResourceType"] == "Virtual Machine"
    assert report.aws_ec2_sample["ConsumedUnit"] == "Hours"
    assert report.azure_vm_sample["ConsumedUnit"] == "Hours"
