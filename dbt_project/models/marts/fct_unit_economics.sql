WITH daily_tier_spend AS (
    SELECT
        usage_date,
        SUM(CASE WHEN tier = 'premium' THEN effective_cost ELSE 0.0 END) AS premium_direct_cost,
        SUM(CASE WHEN tier = 'standard' THEN effective_cost ELSE 0.0 END) AS standard_direct_cost,
        SUM(CASE WHEN tier NOT IN ('premium', 'standard') THEN effective_cost ELSE 0.0 END) AS shared_pool_cost,
        SUM(effective_cost) AS total_effective_cost,
        SUM(commitment_savings) AS total_commitment_savings,
        SUM(CASE WHEN provider_name = 'AWS' THEN effective_cost ELSE 0.0 END) AS aws_effective_cost,
        SUM(CASE WHEN provider_name = 'Azure' THEN effective_cost ELSE 0.0 END) AS azure_effective_cost
    FROM {{ ref('fct_daily_cloud_spend') }}
    GROUP BY 1
),
joined AS (
    SELECT
        t.usage_date,
        t.premium_dau,
        t.standard_dau,
        t.total_dau,
        t.premium_api_calls,
        t.standard_api_calls,
        t.total_api_calls,
        t.deployment_version,
        t.deployment_notes,
        s.aws_effective_cost,
        s.azure_effective_cost,
        s.premium_direct_cost,
        s.standard_direct_cost,
        s.shared_pool_cost,
        s.total_effective_cost,
        s.total_commitment_savings,
        -- Weighted operational driver for shared database/network/lakehouse allocation:
        -- 60% API throughput share + 40% active user share
        (
            0.60 * (CAST(t.premium_api_calls AS DOUBLE) / NULLIF(t.total_api_calls, 0))
            + 0.40 * (CAST(t.premium_dau AS DOUBLE) / NULLIF(t.total_dau, 0))
        ) AS premium_shared_weight
    FROM {{ ref('stg_app_telemetry') }} t
    INNER JOIN daily_tier_spend s ON t.usage_date = s.usage_date
),
allocated AS (
    SELECT
        usage_date,
        premium_dau,
        standard_dau,
        total_dau,
        premium_api_calls,
        standard_api_calls,
        total_api_calls,
        deployment_version,
        deployment_notes,
        ROUND(aws_effective_cost, 2) AS aws_effective_cost,
        ROUND(azure_effective_cost, 2) AS azure_effective_cost,
        ROUND(premium_direct_cost, 2) AS premium_direct_cost,
        ROUND(standard_direct_cost, 2) AS standard_direct_cost,
        ROUND(shared_pool_cost, 2) AS shared_pool_cost,
        ROUND(shared_pool_cost * premium_shared_weight, 2) AS premium_allocated_shared_cost,
        ROUND(shared_pool_cost * (1.0 - premium_shared_weight), 2) AS standard_allocated_shared_cost,
        ROUND(premium_direct_cost + (shared_pool_cost * premium_shared_weight), 2) AS premium_total_cost,
        ROUND(standard_direct_cost + (shared_pool_cost * (1.0 - premium_shared_weight)), 2) AS standard_total_cost,
        ROUND(total_effective_cost, 2) AS total_effective_cost,
        ROUND(total_commitment_savings, 2) AS total_commitment_savings,
        ROUND((premium_direct_cost + (shared_pool_cost * premium_shared_weight)) / NULLIF(premium_dau, 0), 4) AS cost_per_premium_user,
        ROUND((standard_direct_cost + (shared_pool_cost * (1.0 - premium_shared_weight))) / NULLIF(standard_dau, 0), 4) AS cost_per_standard_user,
        ROUND(total_effective_cost / NULLIF(total_api_calls / 1000.0, 0), 4) AS cost_per_1k_api_calls
    FROM joined
),
baseline AS (
    SELECT
        AVG(cost_per_premium_user) AS pre_deploy_premium_unit_cost,
        AVG(cost_per_standard_user) AS pre_deploy_standard_unit_cost
    FROM allocated
    WHERE usage_date < DATE '2026-12-08'
      AND usage_date >= DATE '2026-12-01'
)
SELECT
    a.*,
    ROUND(b.pre_deploy_premium_unit_cost, 4) AS baseline_cost_per_premium_user,
    ROUND(((a.cost_per_premium_user - b.pre_deploy_premium_unit_cost) / NULLIF(b.pre_deploy_premium_unit_cost, 0)) * 100.0, 2) AS premium_unit_cost_delta_pct,
    ROUND(b.pre_deploy_standard_unit_cost, 4) AS baseline_cost_per_standard_user
FROM allocated a
CROSS JOIN baseline b
ORDER BY a.usage_date
