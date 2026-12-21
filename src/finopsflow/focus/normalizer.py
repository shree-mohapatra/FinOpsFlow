"""Apache Arrow FOCUS 1.0 Standardization Engine for AWS CUR and Azure Billing."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as pv_csv
import pyarrow.parquet as pq

from finopsflow.config import FOCUS_DIR, RAW_DIR, ensure_directories
from finopsflow.focus.schema import FOCUS_1_0_SCHEMA

AWS_SERVICE_CATEGORY_MAP = {
    "AmazonEC2": "Compute",
    "AmazonEKS": "Compute",
    "AWSLambda": "Compute",
    "AmazonRDS": "Databases",
    "AmazonDynamoDB": "Databases",
    "AmazonS3": "Storage",
    "AmazonEBS": "Storage",
    "AmazonMSK": "Analytics",
    "AmazonAthena": "Analytics",
    "AWSDataTransfer": "Networking",
    "AmazonVPC": "Networking",
    "AmazonSageMaker": "AI and Machine Learning",
    "AmazonBedrock": "AI and Machine Learning",
}

AWS_RESOURCE_TYPE_MAP = {
    "AmazonEC2": "Virtual Machine",
    "AmazonEKS": "Kubernetes Cluster",
    "AmazonRDS": "Relational Database",
    "AmazonS3": "Object Storage",
    "AmazonMSK": "Streaming Broker",
    "AWSDataTransfer": "Network Egress",
    "AmazonSageMaker": "ML Inference Endpoint",
}

AZURE_SERVICE_CATEGORY_MAP = {
    "Virtual Machines": "Compute",
    "Azure Kubernetes Service": "Compute",
    "Azure SQL Database": "Databases",
    "Azure Cosmos DB": "Databases",
    "Storage": "Storage",
    "Event Hubs": "Analytics",
    "Azure Synapse Analytics": "Analytics",
    "Bandwidth": "Networking",
    "Virtual Network": "Networking",
    "Azure Machine Learning": "AI and Machine Learning",
}

AZURE_RESOURCE_TYPE_MAP = {
    "Virtual Machines": "Virtual Machine",
    "Azure Kubernetes Service": "Kubernetes Cluster",
    "Azure SQL Database": "Relational Database",
    "Storage": "Object Storage",
    "Event Hubs": "Streaming Broker",
    "Bandwidth": "Network Egress",
    "Azure Machine Learning": "ML Compute",
}

AZURE_UNIT_MAP = {
    "1 Hour": "Hours",
    "1 GB/Month": "GB-Mo",
    "1 GB": "GB",
    "Hours": "Hours",
    "GB-Mo": "GB-Mo",
    "GB": "GB",
}

AWS_REGION_NAMES = {
    "us-east-1": "US East (N. Virginia)",
    "us-west-2": "US West (Oregon)",
    "eu-west-1": "Europe (Ireland)",
}

AZURE_REGION_NAMES = {
    "eastus": "East US",
    "westus2": "West US 2",
    "westeurope": "West Europe",
}

def _read_tabular(path: Path) -> pa.Table:
    if path.suffix.lower() == ".parquet":
        return pq.read_table(path)
    if path.suffix.lower() == ".csv":
        return pv_csv.read_csv(path)
    raise ValueError(f"Unsupported billing file extension: {path.suffix}")

def _to_utc_timestamp_series(series: pd.Series) -> pd.Series:
    dt = pd.to_datetime(series, utc=True)
    return dt.dt.as_unit("us")

def normalize_aws_cur(aws_path: Path) -> pa.Table:
    """Normalize raw AWS CUR (Parquet/CSV) into the canonical FOCUS 1.0 Arrow table."""
    raw_table = _read_tabular(aws_path)
    df = raw_table.to_pandas()

    li_type = df["lineItem/LineItemType"].astype(str)
    charge_category = np.where(
        li_type == "Tax",
        "Tax",
        np.where(li_type == "Credit", "Credit", np.where(li_type == "Fee", "Purchase", "Usage")),
    )
    pricing_category = np.where(
        li_type.isin(["SavingsPlanCoveredUsage", "DiscountedUsage"]),
        "Committed",
        np.where(df["pricing/term"].astype(str) == "Spot", "Dynamic", "Standard"),
    )

    prod_code = df["lineItem/ProductCode"].astype(str)
    service_category = prod_code.map(AWS_SERVICE_CATEGORY_MAP).fillna("Other")
    resource_type = prod_code.map(AWS_RESOURCE_TYPE_MAP).fillna(df["product/instanceType"].astype(str))

    effective_cost = np.where(
        li_type == "SavingsPlanCoveredUsage",
        df["savingsPlan/SavingsPlanEffectiveCost"].astype(float),
        df["lineItem/UnblendedCost"].astype(float),
    )
    billed_cost = np.where(
        li_type == "SavingsPlanCoveredUsage",
        0.0,
        df["lineItem/UnblendedCost"].astype(float),
    )
    list_cost = df["pricing/publicOnDemandCost"].astype(float)
    usage_amt = df["lineItem/UsageAmount"].astype(float)
    unit = df["pricing/unit"].astype(str)

    commitment_cat = np.where(
        li_type == "SavingsPlanCoveredUsage",
        "Spend",
        np.where(li_type == "DiscountedUsage", "Usage", None),
    )
    commitment_id = np.where(
        li_type == "SavingsPlanCoveredUsage",
        df["savingsPlan/SavingsPlanARN"],
        np.where(li_type == "DiscountedUsage", df["reservation/ReservationARN"], None),
    )
    commitment_name = np.where(
        li_type == "SavingsPlanCoveredUsage",
        "AWS Compute Savings Plan 3Yr",
        np.where(li_type == "DiscountedUsage", "AWS Reserved Instance", None),
    )
    commitment_status = np.where(
        li_type.isin(["SavingsPlanCoveredUsage", "DiscountedUsage"]),
        "Used",
        None,
    )
    commitment_type = np.where(
        li_type == "SavingsPlanCoveredUsage",
        "Savings Plan",
        np.where(li_type == "DiscountedUsage", "Reserved Instance", None),
    )

    sub_acct_id = df["lineItem/UsageAccountId"].astype(str)
    sub_acct_map = {
        "111122223333": "aws-premium-prod",
        "444455556666": "aws-standard-prod",
        "777788889999": "aws-shared-core",
    }

    # Vectorized JSON tag construction via zip
    tags_json = [
        json.dumps(
            {
                "business_unit": bu,
                "team": team,
                "tier": tier,
                "environment": env,
                "service": svc,
            }
        )
        for bu, team, tier, env, svc in zip(
            df["resourceTags/user:BusinessUnit"],
            df["resourceTags/user:Team"],
            df["resourceTags/user:Tier"],
            df["resourceTags/user:Environment"],
            df["resourceTags/user:Service"],
        )
    ]

    regions = df["product/region"].astype(str)
    resource_ids = df["lineItem/ResourceId"].astype(str)
    resource_names = resource_ids.str.split("/").str[-1]

    out_df = pd.DataFrame(
        {
            "AvailabilityZone": df["lineItem/AvailabilityZone"].astype(str),
            "BilledCost": np.round(billed_cost, 6),
            "BillingAccountId": df["bill/PayerAccountId"].astype(str),
            "BillingAccountName": "AWS Enterprise Payer",
            "BillingCurrency": df["lineItem/CurrencyCode"].astype(str),
            "BillingPeriodEnd": _to_utc_timestamp_series(df["bill/BillingPeriodEndDate"]),
            "BillingPeriodStart": _to_utc_timestamp_series(df["bill/BillingPeriodStartDate"]),
            "ChargeCategory": charge_category,
            "ChargeClass": pd.Series([None] * len(df), dtype="object"),
            "ChargeDescription": prod_code + " " + df["lineItem/Operation"].astype(str) + " (" + df["lineItem/UsageType"].astype(str) + ")",
            "ChargeFrequency": np.where(charge_category == "Usage", "Usage-Based", "One-Time"),
            "ChargePeriodEnd": _to_utc_timestamp_series(df["lineItem/UsageEndDate"]),
            "ChargePeriodStart": _to_utc_timestamp_series(df["lineItem/UsageStartDate"]),
            "CommitmentDiscountCategory": commitment_cat,
            "CommitmentDiscountId": commitment_id,
            "CommitmentDiscountName": commitment_name,
            "CommitmentDiscountStatus": commitment_status,
            "CommitmentDiscountType": commitment_type,
            "ConsumedQuantity": usage_amt,
            "ConsumedUnit": unit,
            "ContractedCost": np.round(effective_cost, 6),
            "ContractedUnitPrice": np.round(np.divide(effective_cost, usage_amt, out=np.zeros_like(effective_cost), where=usage_amt != 0), 6),
            "EffectiveCost": np.round(effective_cost, 6),
            "InvoiceIssuerName": "Amazon Web Services, Inc.",
            "ListCost": np.round(list_cost, 6),
            "ListUnitPrice": df["pricing/publicOnDemandRate"].astype(float),
            "PricingCategory": pricing_category,
            "PricingQuantity": usage_amt,
            "PricingUnit": unit,
            "ProviderName": "AWS",
            "PublisherName": "Amazon Web Services",
            "RegionId": regions,
            "RegionName": regions.map(AWS_REGION_NAMES).fillna(regions),
            "ResourceId": resource_ids,
            "ResourceName": resource_names,
            "ResourceType": resource_type,
            "ServiceCategory": service_category,
            "ServiceName": df["product/ProductName"].astype(str),
            "SkuId": df["lineItem/UsageType"].astype(str),
            "SkuPriceId": df["identity/LineItemId"].astype(str),
            "SubAccountId": sub_acct_id,
            "SubAccountName": sub_acct_id.map(sub_acct_map).fillna(sub_acct_id),
            "Tags": tags_json,
        }
    )

    return pa.Table.from_pandas(out_df, schema=FOCUS_1_0_SCHEMA, preserve_index=False)

def normalize_azure_billing(azure_path: Path) -> pa.Table:
    """Normalize raw Azure Cost Management export (Parquet/CSV) into canonical FOCUS 1.0 Arrow table."""
    raw_table = _read_tabular(azure_path)
    df = raw_table.to_pandas()

    meter_cat = df["MeterCategory"].astype(str)
    service_category = meter_cat.map(AZURE_SERVICE_CATEGORY_MAP).fillna("Other")
    resource_type = meter_cat.map(AZURE_RESOURCE_TYPE_MAP).fillna(df["ResourceType"].astype(str))

    pricing_model = df["PricingModel"].astype(str)
    pricing_category = np.where(
        pricing_model == "Reservation",
        "Committed",
        np.where(pricing_model == "Spot", "Dynamic", "Standard"),
    )

    charge_type = df["ChargeType"].astype(str)
    charge_category = np.where(
        charge_type.isin(["Usage", "Purchase", "Tax", "Credit", "Adjustment"]),
        charge_type,
        "Usage",
    )

    qty = df["Quantity"].astype(float)
    effective_cost = df["CostInBillingCurrency"].astype(float)
    payg_price = df["PayGPrice"].astype(float)
    list_cost = qty * payg_price
    unit = df["UnitOfMeasure"].astype(str).map(AZURE_UNIT_MAP).fillna(df["UnitOfMeasure"].astype(str))

    charge_start = _to_utc_timestamp_series(df["Date"])
    charge_end = charge_start + pd.Timedelta(days=1)
    billing_start = _to_utc_timestamp_series(df["BillingPeriodStartDate"])
    billing_end = _to_utc_timestamp_series(df["BillingPeriodEndDate"]) + pd.Timedelta(days=1)

    is_ri = pricing_model == "Reservation"
    regions = df["ResourceLocation"].astype(str)

    out_df = pd.DataFrame(
        {
            "AvailabilityZone": pd.Series([None] * len(df), dtype="object"),
            "BilledCost": np.round(effective_cost, 6),
            "BillingAccountId": df["BillingAccountId"].astype(str),
            "BillingAccountName": df["BillingAccountName"].astype(str),
            "BillingCurrency": df["BillingCurrency"].astype(str),
            "BillingPeriodEnd": billing_end,
            "BillingPeriodStart": billing_start,
            "ChargeCategory": charge_category,
            "ChargeClass": pd.Series([None] * len(df), dtype="object"),
            "ChargeDescription": meter_cat + " - " + df["MeterName"].astype(str),
            "ChargeFrequency": np.where(df["Frequency"].astype(str) == "UsageBased", "Usage-Based", "One-Time"),
            "ChargePeriodEnd": charge_end,
            "ChargePeriodStart": charge_start,
            "CommitmentDiscountCategory": np.where(is_ri, "Usage", None),
            "CommitmentDiscountId": np.where(is_ri, df["ReservationId"], None),
            "CommitmentDiscountName": np.where(is_ri, df["ReservationName"], None),
            "CommitmentDiscountStatus": np.where(is_ri, "Used", None),
            "CommitmentDiscountType": np.where(is_ri, "Reserved Instance", None),
            "ConsumedQuantity": qty,
            "ConsumedUnit": unit,
            "ContractedCost": np.round(effective_cost, 6),
            "ContractedUnitPrice": df["EffectivePrice"].astype(float),
            "EffectiveCost": np.round(effective_cost, 6),
            "InvoiceIssuerName": "Microsoft Corporation",
            "ListCost": np.round(list_cost, 6),
            "ListUnitPrice": payg_price,
            "PricingCategory": pricing_category,
            "PricingQuantity": qty,
            "PricingUnit": unit,
            "ProviderName": "Azure",
            "PublisherName": df["PublisherName"].astype(str),
            "RegionId": regions,
            "RegionName": regions.map(AZURE_REGION_NAMES).fillna(regions),
            "ResourceId": df["ResourceId"].astype(str),
            "ResourceName": df["ResourceName"].astype(str),
            "ResourceType": resource_type,
            "ServiceCategory": service_category,
            "ServiceName": meter_cat,
            "SkuId": df["MeterId"].astype(str),
            "SkuPriceId": df["MeterId"].astype(str) + "-" + pricing_model,
            "SubAccountId": df["SubscriptionId"].astype(str),
            "SubAccountName": df["SubscriptionName"].astype(str),
            "Tags": df["Tags"].astype(str),
        }
    )

    return pa.Table.from_pandas(out_df, schema=FOCUS_1_0_SCHEMA, preserve_index=False)

def normalize_all_billing(
    aws_path: Path | None = None,
    azure_path: Path | None = None,
    output_path: Path | None = None,
) -> Path:
    """Normalize AWS CUR + Azure Billing into one unified FOCUS 1.0 Parquet dataset."""
    ensure_directories()
    aws_src = aws_path or (RAW_DIR / "aws_cur_raw.parquet")
    azure_src = azure_path or (RAW_DIR / "azure_billing_raw.parquet")
    out_file = output_path or (FOCUS_DIR / "focus_billing_unified.parquet")

    aws_focus = normalize_aws_cur(aws_src)
    azure_focus = normalize_azure_billing(azure_src)
    unified = pa.concat_tables([aws_focus, azure_focus])

    pq.write_table(unified, out_file, compression="zstd", row_group_size=100_000)
    return out_file
