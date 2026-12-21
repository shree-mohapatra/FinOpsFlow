"""FOCUS 1.0 schema compliance & cross-cloud EC2/Azure VM parity audit."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from finopsflow.config import FOCUS_DIR
from finopsflow.focus.schema import (
    FOCUS_1_0_SCHEMA,
    FOCUS_CHARGE_CATEGORIES,
    FOCUS_REQUIRED_NON_NULL,
    FOCUS_SERVICE_CATEGORIES,
)

@dataclass
class FocusAuditReport:
    total_rows: int
    schema_exact_match: bool
    missing_columns: list[str]
    null_violations: dict[str, int]
    invalid_charge_categories: list[str]
    invalid_service_categories: list[str]
    ec2_vm_parity_passed: bool
    aws_ec2_sample: dict
    azure_vm_sample: dict
    provider_counts: dict[str, int]
    total_effective_cost: float

def run_focus_audit(focus_path: Path | None = None) -> FocusAuditReport:
    """Validate unified FOCUS Parquet against FOCUS 1.0 rules and prove AWS EC2 == Azure VM schema parity."""
    target = focus_path or (FOCUS_DIR / "focus_billing_unified.parquet")
    table = pq.read_table(target)

    expected_names = FOCUS_1_0_SCHEMA.names
    actual_names = table.schema.names
    missing_cols = [c for c in expected_names if c not in actual_names]
    schema_exact_match = (actual_names == expected_names) and table.schema.equals(FOCUS_1_0_SCHEMA, check_metadata=False)

    null_violations: dict[str, int] = {}
    for col in FOCUS_REQUIRED_NON_NULL:
        if col in actual_names:
            null_cnt = table.column(col).null_count
            if null_cnt > 0:
                null_violations[col] = int(null_cnt)

    charge_vals = set(pc.unique(table.column("ChargeCategory")).to_pylist())
    invalid_charges = sorted(v for v in charge_vals if v not in FOCUS_CHARGE_CATEGORIES)

    svc_vals = set(pc.unique(table.column("ServiceCategory")).to_pylist())
    invalid_svcs = sorted(v for v in svc_vals if v not in FOCUS_SERVICE_CATEGORIES)

    # Mid-Project Review Check: Prove AWS EC2 and Azure VM map to identical FOCUS 1.0 schema & semantics
    aws_ec2_filter = pc.and_(
        pc.equal(table.column("ProviderName"), "AWS"),
        pc.equal(table.column("ResourceType"), "Virtual Machine"),
    )
    azure_vm_filter = pc.and_(
        pc.equal(table.column("ProviderName"), "Azure"),
        pc.equal(table.column("ResourceType"), "Virtual Machine"),
    )
    aws_ec2_rows = table.filter(aws_ec2_filter).slice(0, 1).to_pylist()
    azure_vm_rows = table.filter(azure_vm_filter).slice(0, 1).to_pylist()

    aws_sample = _serialize_sample(aws_ec2_rows[0]) if aws_ec2_rows else {}
    azure_sample = _serialize_sample(azure_vm_rows[0]) if azure_vm_rows else {}

    parity_fields = ("ServiceCategory", "ResourceType", "ChargeCategory", "ConsumedUnit", "BillingCurrency")
    ec2_vm_parity_passed = bool(
        aws_sample
        and azure_sample
        and set(aws_sample.keys()) == set(azure_sample.keys()) == set(expected_names)
        and all(aws_sample[f] == azure_sample[f] for f in parity_fields)
    )

    provider_counts = {}
    for prov in pc.unique(table.column("ProviderName")).to_pylist():
        cnt = pc.sum(pc.equal(table.column("ProviderName"), prov)).as_py()
        provider_counts[str(prov)] = int(cnt)

    total_effective = float(pc.sum(table.column("EffectiveCost")).as_py() or 0.0)

    return FocusAuditReport(
        total_rows=table.num_rows,
        schema_exact_match=schema_exact_match,
        missing_columns=missing_cols,
        null_violations=null_violations,
        invalid_charge_categories=invalid_charges,
        invalid_service_categories=invalid_svcs,
        ec2_vm_parity_passed=ec2_vm_parity_passed,
        aws_ec2_sample=aws_sample,
        azure_vm_sample=azure_sample,
        provider_counts=provider_counts,
        total_effective_cost=round(total_effective, 2),
    )

def _serialize_sample(row: dict) -> dict:
    out = {}
    for k, v in row.items():
        if hasattr(v, "isoformat"):
            out[k] = v.isoformat()
        elif k == "Tags" and isinstance(v, str):
            try:
                out[k] = json.loads(v)
            except json.JSONDecodeError:
                out[k] = v
        else:
            out[k] = v
    return out

def audit_report_to_dict(report: FocusAuditReport) -> dict:
    return asdict(report)
