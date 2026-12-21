"""FinOps Foundation FOCUS 1.0 schema definitions and validation rules."""

import pyarrow as pa

FOCUS_CHARGE_CATEGORIES = frozenset({"Usage", "Purchase", "Tax", "Credit", "Adjustment"})
FOCUS_CHARGE_FREQUENCIES = frozenset({"One-Time", "Recurring", "Usage-Based"})
FOCUS_PRICING_CATEGORIES = frozenset({"Standard", "Dynamic", "Committed", "Other"})
FOCUS_SERVICE_CATEGORIES = frozenset(
    {
        "Compute",
        "Storage",
        "Networking",
        "Databases",
        "Analytics",
        "AI and Machine Learning",
        "Management and Governance",
        "Security",
        "Other",
    }
)

FOCUS_REQUIRED_NON_NULL = (
    "BilledCost",
    "BillingAccountId",
    "BillingCurrency",
    "BillingPeriodEnd",
    "BillingPeriodStart",
    "ChargeCategory",
    "ChargeDescription",
    "ChargePeriodEnd",
    "ChargePeriodStart",
    "EffectiveCost",
    "InvoiceIssuerName",
    "ProviderName",
    "PublisherName",
    "ServiceCategory",
    "ServiceName",
)

FOCUS_1_0_SCHEMA = pa.schema(
    [
        pa.field("AvailabilityZone", pa.string(), nullable=True),
        pa.field("BilledCost", pa.float64(), nullable=False),
        pa.field("BillingAccountId", pa.string(), nullable=False),
        pa.field("BillingAccountName", pa.string(), nullable=True),
        pa.field("BillingCurrency", pa.string(), nullable=False),
        pa.field("BillingPeriodEnd", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("BillingPeriodStart", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("ChargeCategory", pa.string(), nullable=False),
        pa.field("ChargeClass", pa.string(), nullable=True),
        pa.field("ChargeDescription", pa.string(), nullable=False),
        pa.field("ChargeFrequency", pa.string(), nullable=True),
        pa.field("ChargePeriodEnd", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("ChargePeriodStart", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("CommitmentDiscountCategory", pa.string(), nullable=True),
        pa.field("CommitmentDiscountId", pa.string(), nullable=True),
        pa.field("CommitmentDiscountName", pa.string(), nullable=True),
        pa.field("CommitmentDiscountStatus", pa.string(), nullable=True),
        pa.field("CommitmentDiscountType", pa.string(), nullable=True),
        pa.field("ConsumedQuantity", pa.float64(), nullable=True),
        pa.field("ConsumedUnit", pa.string(), nullable=True),
        pa.field("ContractedCost", pa.float64(), nullable=True),
        pa.field("ContractedUnitPrice", pa.float64(), nullable=True),
        pa.field("EffectiveCost", pa.float64(), nullable=False),
        pa.field("InvoiceIssuerName", pa.string(), nullable=False),
        pa.field("ListCost", pa.float64(), nullable=True),
        pa.field("ListUnitPrice", pa.float64(), nullable=True),
        pa.field("PricingCategory", pa.string(), nullable=True),
        pa.field("PricingQuantity", pa.float64(), nullable=True),
        pa.field("PricingUnit", pa.string(), nullable=True),
        pa.field("ProviderName", pa.string(), nullable=False),
        pa.field("PublisherName", pa.string(), nullable=False),
        pa.field("RegionId", pa.string(), nullable=True),
        pa.field("RegionName", pa.string(), nullable=True),
        pa.field("ResourceId", pa.string(), nullable=True),
        pa.field("ResourceName", pa.string(), nullable=True),
        pa.field("ResourceType", pa.string(), nullable=True),
        pa.field("ServiceCategory", pa.string(), nullable=False),
        pa.field("ServiceName", pa.string(), nullable=False),
        pa.field("SkuId", pa.string(), nullable=True),
        pa.field("SkuPriceId", pa.string(), nullable=True),
        pa.field("SubAccountId", pa.string(), nullable=True),
        pa.field("SubAccountName", pa.string(), nullable=True),
        pa.field("Tags", pa.string(), nullable=True),
    ]
)
