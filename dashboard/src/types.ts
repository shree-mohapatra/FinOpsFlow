export interface UnitEconomicsPoint {
  usage_date: string;
  premium_dau: number;
  standard_dau: number;
  total_dau: number;
  total_api_calls: number;
  deployment_version: string | null;
  deployment_notes: string | null;
  aws_effective_cost: number;
  azure_effective_cost: number;
  premium_total_cost: number;
  standard_total_cost: number;
  total_effective_cost: number;
  cost_per_premium_user: number;
  cost_per_standard_user: number;
  cost_per_1k_api_calls: number;
  baseline_cost_per_premium_user: number;
  premium_unit_cost_delta_pct: number;
  baseline_cost_per_standard_user: number;
}

export interface SankeyLink {
  stage: number;
  source: string;
  target: string;
  value: number;
}

export interface WaterfallStep {
  step_order: number;
  label: string;
  type: "total" | "delta";
  amount: number;
}

export interface BreakdownRow {
  provider: string;
  service_category: string;
  business_unit: string;
  effective_cost: number;
  commitment_savings: number;
  line_items: number;
}

export interface SpendAnomaly {
  anomaly_id: string;
  usage_date: string;
  provider_name: string;
  service_category: string;
  service_name: string;
  resource_id: string;
  business_unit: string;
  tier: string;
  daily_effective_cost: number;
  baseline_median_cost: number;
  pct_above_baseline: number;
  isolation_score: number;
  severity: "CRITICAL" | "HIGH" | "MEDIUM";
  root_cause_hint: string;
  webhook_status: string;
}

export interface BenchmarkReport {
  target_rows: number;
  actual_rows: number;
  parquet_size_mb: number;
  generation_seconds: number;
  query_cold_seconds: number;
  query_warm_seconds: number;
  passed_sub_second_sla: boolean;
  monthly_totals: Array<{
    billing_month: string;
    total_effective_cost: number;
    row_count: number;
  }>;
}

export interface FocusAuditReport {
  total_rows: number;
  schema_exact_match: boolean;
  missing_columns: string[];
  null_violations: Record<string, number>;
  invalid_charge_categories: string[];
  invalid_service_categories: string[];
  ec2_vm_parity_passed: boolean;
  aws_ec2_sample: Record<string, unknown>;
  azure_vm_sample: Record<string, unknown>;
  provider_counts: Record<string, number>;
  total_effective_cost: number;
}

export interface DashboardPayload {
  filters: {
    provider: string;
    business_unit: string;
    available_providers: string[];
    available_business_units: string[];
  };
  kpis: {
    total_effective_cost: number;
    total_billed_cost: number;
    total_list_cost: number;
    total_commitment_savings: number;
    total_line_items: number;
    effective_discount_pct: number;
    last_tuesday_date: string;
    last_tuesday_cost_per_premium_user: number;
    baseline_cost_per_premium_user: number;
    last_tuesday_premium_delta_pct: number;
    latest_cost_per_standard_user: number;
    latest_cost_per_1k_api_calls: number;
    active_anomalies: number;
  };
  unit_economics: UnitEconomicsPoint[];
  sankey_links: SankeyLink[];
  waterfall: WaterfallStep[];
  breakdown: BreakdownRow[];
  anomalies: SpendAnomaly[];
  benchmark: BenchmarkReport | null;
  focus_audit: FocusAuditReport | null;
}
