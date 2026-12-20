"""Synthetic enterprise AWS CUR, Azure Cost Management, and Application Telemetry generator."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from finopsflow.config import (
    DEFAULT_DAYS,
    DEFAULT_ROWS_PER_PROVIDER,
    DEPLOY_REGRESSION_DAY_OFFSET,
    DEPLOY_VERSION,
    RAW_DIR,
    TELEMETRY_DIR,
    ensure_directories,
)

# Window ends on 2026-12-14 (with day 38 = Tuesday 2026-12-08, "Last Tuesday" relative to 2026-12-15)
WINDOW_END_DATE = datetime(2026, 12, 14, tzinfo=timezone.utc)

def _date_grid(days: int) -> list[datetime]:
    start = WINDOW_END_DATE - timedelta(days=days - 1)
    return [start + timedelta(days=i) for i in range(days)]

def generate_app_telemetry(days: int = DEFAULT_DAYS, seed: int = 42) -> Path:
    """Generate daily active users (premium vs standard), API volume, and deploy events."""
    ensure_directories()
    rng = np.random.default_rng(seed)
    dates = _date_grid(days)

    records: list[dict] = []
    for idx, dt in enumerate(dates):
        weekday_factor = 1.08 if dt.weekday() < 5 else 0.88
        growth = 1.0 + 0.0025 * idx

        premium_dau = int(round(12_400 * growth * weekday_factor * rng.normal(1.0, 0.018)))
        standard_dau = int(round(68_000 * growth * weekday_factor * rng.normal(1.0, 0.022)))
        premium_api = int(round(premium_dau * 420 * rng.normal(1.0, 0.02)))
        standard_api = int(round(standard_dau * 95 * rng.normal(1.0, 0.025)))

        deploy_ver = None
        deploy_notes = None
        if idx == 12:
            deploy_ver = "v2.13.0"
            deploy_notes = "Query cache tuning (-4% DB IOPS)"
        elif idx == DEPLOY_REGRESSION_DAY_OFFSET:
            deploy_ver = DEPLOY_VERSION
            deploy_notes = "Release v2.14.0: N+1 hydration loop on premium analytics endpoint"

        records.append(
            {
                "usage_date": dt.strftime("%Y-%m-%d"),
                "premium_dau": premium_dau,
                "standard_dau": standard_dau,
                "total_dau": premium_dau + standard_dau,
                "premium_api_calls": premium_api,
                "standard_api_calls": standard_api,
                "total_api_calls": premium_api + standard_api,
                "deployment_version": deploy_ver,
                "deployment_notes": deploy_notes,
            }
        )

    table = pa.Table.from_pylist(records)
    out_path = TELEMETRY_DIR / "app_telemetry_daily.parquet"
    pq.write_table(table, out_path, compression="zstd")
    return out_path

def generate_aws_cur(
    num_rows: int = DEFAULT_ROWS_PER_PROVIDER,
    days: int = DEFAULT_DAYS,
    seed: int = 101,
) -> Path:
    """Generate realistic obfuscated AWS Cost & Usage Report (CUR) Parquet data."""
    ensure_directories()
    rng = np.random.default_rng(seed)
    dates = _date_grid(days)

    # Service catalog: (ProductCode, ProductName, UsageType, Operation, ConsumedUnit, ResourceType, base_rate, bu, team, tier, service)
    catalog = [
        ("AmazonEC2", "Amazon Elastic Compute Cloud", "USE1-BoxUsage:m6i.2xlarge", "RunInstances", "Hours", "EC2 Instance", 0.384, "Core SaaS Platform", "api-runtime", "premium", "premium-api"),
        ("AmazonEC2", "Amazon Elastic Compute Cloud", "USE1-BoxUsage:c6i.xlarge", "RunInstances", "Hours", "EC2 Instance", 0.170, "Core SaaS Platform", "web-tier", "standard", "standard-web"),
        ("AmazonEKS", "Amazon Elastic Kubernetes Service", "USE1-AmazonEKS-Hours:perCluster", "CreateCluster", "Hours", "EKS Cluster", 0.100, "Core SaaS Platform", "platform-k8s", "shared", "k8s-control-plane"),
        ("AmazonRDS", "Amazon Relational Database Service", "USE1-InstanceUsage:db.r6g.2xlarge", "CreateDBInstance", "Hours", "RDS DB Instance", 0.960, "Shared Infrastructure", "core-data-eng", "shared", "postgres-primary"),
        ("AmazonS3", "Amazon Simple Storage Service", "USE1-TimedStorage-ByteHrs", "PutObject", "GB-Mo", "S3 Bucket", 0.023, "Data & Analytics", "lakehouse", "shared", "telemetry-lake"),
        ("AmazonMSK", "Amazon Managed Streaming for Apache Kafka", "USE1-Kafka.m5.2xlarge", "RunBroker", "Hours", "MSK Broker", 0.840, "Data & Analytics", "streaming", "shared", "event-bus"),
        ("AWSDataTransfer", "AWS Data Transfer", "USE1-DataTransfer-Out-Bytes", "DataTransfer", "GB", "Network Egress", 0.090, "Shared Infrastructure", "edge-net", "shared", "cdn-egress"),
        ("AmazonSageMaker", "Amazon SageMaker", "USE1-Host:ml.g5.2xlarge", "InvokeEndpoint", "Hours", "ML Endpoint", 1.515, "AI Copilot", "copilot-ml", "premium", "copilot-inference"),
    ]
    weights = np.array([0.24, 0.20, 0.06, 0.14, 0.12, 0.08, 0.08, 0.08])

    cat_idx = rng.choice(len(catalog), size=num_rows, p=weights)
    day_idx = rng.integers(0, days, size=num_rows)
    hour_idx = rng.integers(0, 24, size=num_rows)

    day_starts = np.array([int(d.timestamp() * 1_000_000) for d in dates], dtype="int64")
    usage_start_us = day_starts[day_idx] + hour_idx * 3_600_000_000
    usage_end_us = usage_start_us + 3_600_000_000

    billing_start_dt = dates[0].replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    billing_end_dt = (WINDOW_END_DATE + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

    # LineItemTypes & commitment discount modeling
    li_types = rng.choice(
        ["Usage", "SavingsPlanCoveredUsage", "DiscountedUsage", "Tax"],
        size=num_rows,
        p=[0.56, 0.28, 0.11, 0.05],
    )

    base_rates = np.array([catalog[i][6] for i in cat_idx], dtype="float64")
    tiers = np.array([catalog[i][9] for i in cat_idx])
    prods = np.array([catalog[i][0] for i in cat_idx])

    # Base quantity per hourly line item
    quantities = rng.uniform(0.6, 2.2, size=num_rows)

    # Bake in the Deployment v2.14.0 regression on day >= DEPLOY_REGRESSION_DAY_OFFSET:
    # Premium EC2 + shared RDS compute surges -> ~+40% cost per premium user
    post_deploy = day_idx >= DEPLOY_REGRESSION_DAY_OFFSET
    premium_ec2_mask = post_deploy & (tiers == "premium") & (prods == "AmazonEC2")
    quantities = np.where(premium_ec2_mask, quantities * 2.45, quantities)

    shared_rds_mask = post_deploy & (prods == "AmazonRDS")
    quantities = np.where(shared_rds_mask, quantities * 1.55, quantities)

    resource_pool = np.array(
        [
            "arn:aws:sagemaker:us-east-1:111122223333:endpoint/ml-gpu-node-09"
            if (catalog[i][0] == "AmazonSageMaker" and (idx % 12) == 8)
            else f"res-{catalog[i][0].lower()}-{(idx % 12) + 1:02d}"
            for idx, i in enumerate(cat_idx)
        ]
    )

    # Bake in an unexpected single-resource GPU spike on day 41 (AI Copilot ml-gpu-node-09)
    gpu_spike_mask = (day_idx == min(days - 3, 41)) & (
        resource_pool == "arn:aws:sagemaker:us-east-1:111122223333:endpoint/ml-gpu-node-09"
    )
    quantities = np.where(gpu_spike_mask, quantities * 6.5, quantities)

    public_rates = base_rates * rng.uniform(0.97, 1.03, size=num_rows)
    public_costs = quantities * public_rates

    # Commitment discounts reduce effective cost by 22-30% compared to list price
    effective_mult = np.where(
        li_types == "SavingsPlanCoveredUsage",
        0.72,
        np.where(li_types == "DiscountedUsage", 0.78, np.where(li_types == "Tax", 0.08, 0.94)),
    )
    unblended_cost = np.where(li_types == "Tax", public_costs * 0.08, public_costs * 0.94)
    effective_cost = np.where(li_types == "Tax", unblended_cost, public_costs * effective_mult)
    billed_cost = np.where(li_types == "SavingsPlanCoveredUsage", 0.0, unblended_cost)

    account_ids = np.where(
        tiers == "premium",
        "111122223333",
        np.where(tiers == "standard", "444455556666", "777788889999"),
    )
    regions = rng.choice(["us-east-1", "us-west-2", "eu-west-1"], size=num_rows, p=[0.65, 0.25, 0.10])
    azs = np.char.add(regions, rng.choice(["a", "b", "c"], size=num_rows))

    resource_ids = resource_pool

    sp_arns = np.where(
        li_types == "SavingsPlanCoveredUsage",
        "arn:aws:savingsplans::999900001111:savingsplan/sp-compute-3yr-prod",
        None,
    )
    ri_arns = np.where(
        li_types == "DiscountedUsage",
        "arn:aws:ec2:us-east-1:999900001111:reserved-instances/ri-rds-prod",
        None,
    )

    table = pa.table(
        {
            "identity/LineItemId": pa.array([f"aws-li-{i:09d}" for i in range(num_rows)]),
            "bill/BillingEntity": pa.array(["AWS"] * num_rows),
            "bill/PayerAccountId": pa.array(["999900001111"] * num_rows),
            "bill/BillingPeriodStartDate": pa.array([int(billing_start_dt.timestamp() * 1_000_000)] * num_rows, type=pa.timestamp("us", tz="UTC")),
            "bill/BillingPeriodEndDate": pa.array([int(billing_end_dt.timestamp() * 1_000_000)] * num_rows, type=pa.timestamp("us", tz="UTC")),
            "lineItem/UsageAccountId": pa.array(account_ids),
            "lineItem/LineItemType": pa.array(li_types),
            "lineItem/UsageStartDate": pa.array(usage_start_us, type=pa.timestamp("us", tz="UTC")),
            "lineItem/UsageEndDate": pa.array(usage_end_us, type=pa.timestamp("us", tz="UTC")),
            "lineItem/ProductCode": pa.array(prods),
            "lineItem/UsageType": pa.array([catalog[i][2] for i in cat_idx]),
            "lineItem/Operation": pa.array([catalog[i][3] for i in cat_idx]),
            "lineItem/AvailabilityZone": pa.array(azs),
            "lineItem/ResourceId": pa.array(resource_ids),
            "lineItem/UsageAmount": pa.array(np.round(quantities, 4)),
            "lineItem/UnblendedRate": pa.array(np.round(public_rates, 6)),
            "lineItem/UnblendedCost": pa.array(np.round(unblended_cost, 6)),
            "lineItem/BlendedCost": pa.array(np.round(unblended_cost * 0.98, 6)),
            "lineItem/CurrencyCode": pa.array(["USD"] * num_rows),
            "pricing/unit": pa.array([catalog[i][4] for i in cat_idx]),
            "pricing/publicOnDemandCost": pa.array(np.round(public_costs, 6)),
            "pricing/publicOnDemandRate": pa.array(np.round(public_rates, 6)),
            "pricing/term": pa.array(np.where(li_types == "Usage", "OnDemand", "Reserved")),
            "product/ProductName": pa.array([catalog[i][1] for i in cat_idx]),
            "product/region": pa.array(regions),
            "product/instanceType": pa.array([catalog[i][5] for i in cat_idx]),
            "reservation/ReservationARN": pa.array(ri_arns, type=pa.string()),
            "savingsPlan/SavingsPlanARN": pa.array(sp_arns, type=pa.string()),
            "savingsPlan/SavingsPlanEffectiveCost": pa.array(np.round(effective_cost, 6)),
            "resourceTags/user:BusinessUnit": pa.array([catalog[i][7] for i in cat_idx]),
            "resourceTags/user:Team": pa.array([catalog[i][8] for i in cat_idx]),
            "resourceTags/user:Tier": pa.array(tiers),
            "resourceTags/user:Environment": pa.array(["production"] * num_rows),
            "resourceTags/user:Service": pa.array([catalog[i][10] for i in cat_idx]),
        }
    )

    out_path = RAW_DIR / "aws_cur_raw.parquet"
    pq.write_table(table, out_path, compression="zstd")
    return out_path

def generate_azure_billing(
    num_rows: int = DEFAULT_ROWS_PER_PROVIDER,
    days: int = DEFAULT_DAYS,
    seed: int = 202,
) -> Path:
    """Generate realistic obfuscated Azure Cost Management export Parquet data."""
    ensure_directories()
    rng = np.random.default_rng(seed)
    dates = _date_grid(days)

    # (MeterCategory, ConsumedService, MeterName, UnitOfMeasure, ResourceType, base_rate, bu, team, tier, service)
    catalog = [
        ("Virtual Machines", "Microsoft.Compute", "Standard_D8s_v5", "1 Hour", "Virtual Machine", 0.384, "Core SaaS Platform", "api-runtime", "premium", "premium-worker"),
        ("Virtual Machines", "Microsoft.Compute", "Standard_D4s_v5", "1 Hour", "Virtual Machine", 0.192, "Core SaaS Platform", "web-tier", "standard", "standard-api"),
        ("Azure Kubernetes Service", "Microsoft.ContainerService", "Standard Tier Cluster", "1 Hour", "AKS Cluster", 0.100, "Core SaaS Platform", "platform-k8s", "shared", "aks-control"),
        ("Azure SQL Database", "Microsoft.Sql", "Business Critical Gen5 8 vCore", "1 Hour", "SQL Database", 1.120, "Shared Infrastructure", "core-data-eng", "shared", "billing-sql"),
        ("Storage", "Microsoft.Storage", "Hot LRS Data Stored", "1 GB/Month", "Storage Account", 0.021, "Data & Analytics", "lakehouse", "shared", "blob-archive"),
        ("Event Hubs", "Microsoft.EventHub", "Dedicated Capacity Unit", "1 Hour", "Event Hubs", 0.780, "Data & Analytics", "streaming", "shared", "telemetry-ingest"),
        ("Bandwidth", "Microsoft.Network", "Data Transfer Out", "1 GB", "Network Egress", 0.087, "Shared Infrastructure", "edge-net", "shared", "azure-egress"),
        ("Azure Machine Learning", "Microsoft.MachineLearningServices", "NC24ads_A100_v4", "1 Hour", "ML Compute", 1.650, "AI Copilot", "copilot-ml", "premium", "copilot-finetune"),
    ]
    weights = np.array([0.23, 0.20, 0.06, 0.15, 0.11, 0.09, 0.08, 0.08])

    cat_idx = rng.choice(len(catalog), size=num_rows, p=weights)
    day_idx = rng.integers(0, days, size=num_rows)

    day_strs = np.array([d.strftime("%Y-%m-%d") for d in dates])
    billing_start_str = dates[0].replace(day=1).strftime("%Y-%m-%d")
    billing_end_str = WINDOW_END_DATE.strftime("%Y-%m-%d")

    pricing_models = rng.choice(["OnDemand", "Reservation", "Spot"], size=num_rows, p=[0.62, 0.30, 0.08])
    charge_types = rng.choice(["Usage", "Tax"], size=num_rows, p=[0.95, 0.05])

    base_rates = np.array([catalog[i][5] for i in cat_idx], dtype="float64")
    tiers = np.array([catalog[i][8] for i in cat_idx])
    meters = np.array([catalog[i][0] for i in cat_idx])

    quantities = rng.uniform(0.5, 2.0, size=num_rows)

    # Mirror Deployment v2.14.0 regression on Azure premium VMs + SQL DB
    post_deploy = day_idx >= DEPLOY_REGRESSION_DAY_OFFSET
    prem_vm_mask = post_deploy & (tiers == "premium") & (meters == "Virtual Machines")
    quantities = np.where(prem_vm_mask, quantities * 2.38, quantities)

    sql_mask = post_deploy & (meters == "Azure SQL Database")
    quantities = np.where(sql_mask, quantities * 1.50, quantities)

    payg_prices = base_rates * rng.uniform(0.97, 1.03, size=num_rows)
    effective_mult = np.where(
        pricing_models == "Reservation",
        0.70,
        np.where(pricing_models == "Spot", 0.45, 0.95),
    )
    unit_prices = np.where(charge_types == "Tax", payg_prices * 0.08, payg_prices * effective_mult)
    cost_in_currency = quantities * unit_prices

    sub_ids = np.where(
        tiers == "premium",
        "sub-prem-001",
        np.where(tiers == "standard", "sub-std-002", "sub-shared-003"),
    )
    sub_names = np.where(
        tiers == "premium",
        "FinOpsFlow-Premium-Prod",
        np.where(tiers == "standard", "FinOpsFlow-Standard-Prod", "FinOpsFlow-Shared-Core"),
    )
    locations = rng.choice(["eastus", "westus2", "westeurope"], size=num_rows, p=[0.62, 0.26, 0.12])

    tags_pool = [
        json.dumps(
            {
                "business_unit": row[6],
                "team": row[7],
                "tier": row[8],
                "environment": "production",
                "service": row[9],
            }
        )
        for row in catalog
    ]

    res_ids = [
        f"/subscriptions/{sub_ids[r]}/resourceGroups/rg-{catalog[i][7]}/providers/{catalog[i][1]}/{catalog[i][9]}-{(r % 10) + 1:02d}"
        for r, i in enumerate(cat_idx)
    ]
    res_names = [f"{catalog[i][9]}-{(r % 10) + 1:02d}" for r, i in enumerate(cat_idx)]

    table = pa.table(
        {
            "BillingAccountId": pa.array(["az-ea-9001"] * num_rows),
            "BillingAccountName": pa.array(["FinOpsFlow Enterprise Agreement"] * num_rows),
            "BillingCurrency": pa.array(["USD"] * num_rows),
            "BillingPeriodStartDate": pa.array([billing_start_str] * num_rows),
            "BillingPeriodEndDate": pa.array([billing_end_str] * num_rows),
            "SubscriptionId": pa.array(sub_ids),
            "SubscriptionName": pa.array(sub_names),
            "Date": pa.array(day_strs[day_idx]),
            "MeterCategory": pa.array(meters),
            "MeterName": pa.array([catalog[i][2] for i in cat_idx]),
            "MeterId": pa.array([f"az-meter-{i:04d}" for i in cat_idx]),
            "MeterRegion": pa.array(locations),
            "ResourceId": pa.array(res_ids),
            "ResourceName": pa.array(res_names),
            "ResourceType": pa.array([catalog[i][4] for i in cat_idx]),
            "ResourceLocation": pa.array(locations),
            "ConsumedService": pa.array([catalog[i][1] for i in cat_idx]),
            "Quantity": pa.array(np.round(quantities, 4)),
            "UnitOfMeasure": pa.array([catalog[i][3] for i in cat_idx]),
            "UnitPrice": pa.array(np.round(unit_prices, 6)),
            "PayGPrice": pa.array(np.round(payg_prices, 6)),
            "CostInBillingCurrency": pa.array(np.round(cost_in_currency, 6)),
            "EffectivePrice": pa.array(np.round(unit_prices, 6)),
            "PricingModel": pa.array(pricing_models),
            "ChargeType": pa.array(charge_types),
            "Frequency": pa.array(["UsageBased"] * num_rows),
            "PublisherName": pa.array(["Microsoft"] * num_rows),
            "ReservationId": pa.array(np.where(pricing_models == "Reservation", "az-ri-compute-01", None), type=pa.string()),
            "ReservationName": pa.array(np.where(pricing_models == "Reservation", "Azure_RI_3Yr_Prod", None), type=pa.string()),
            "Tags": pa.array([tags_pool[i] for i in cat_idx]),
        }
    )

    out_path = RAW_DIR / "azure_billing_raw.parquet"
    pq.write_table(table, out_path, compression="zstd")
    return out_path

def generate_all_datasets(
    rows_per_provider: int = DEFAULT_ROWS_PER_PROVIDER,
    days: int = DEFAULT_DAYS,
) -> dict[str, Path]:
    """Generate AWS CUR, Azure billing, and app telemetry datasets."""
    return {
        "aws_cur": generate_aws_cur(num_rows=rows_per_provider, days=days),
        "azure_billing": generate_azure_billing(num_rows=rows_per_provider, days=days),
        "app_telemetry": generate_app_telemetry(days=days),
    }
