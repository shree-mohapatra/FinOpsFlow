SELECT
    usage_date,
    billing_month,
    provider_name,
    billing_account_id,
    sub_account_id,
    sub_account_name,
    service_category,
    service_name,
    business_unit,
    team,
    tier,
    pricing_category,
    charge_category,
    ROUND(SUM(effective_cost), 4) AS effective_cost,
    ROUND(SUM(billed_cost), 4) AS billed_cost,
    ROUND(SUM(list_cost), 4) AS list_cost,
    ROUND(SUM(commitment_savings), 4) AS commitment_savings,
    ROUND(SUM(consumed_quantity), 4) AS consumed_quantity,
    COUNT(*) AS line_item_count
FROM {{ ref('stg_focus_billing') }}
GROUP BY 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13
