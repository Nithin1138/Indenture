export type ErrorCategory = "INPUT_ERROR" | "VALIDATION_ERROR" | "CALCULATION_ERROR";

export interface ErrorDetail {
  code: string;
  field_path: string;
  message: string;
  remediation: string;
  value_preview?: string | null;
}

export interface ApiErrorEnvelope {
  status: "ERROR";
  error_category: ErrorCategory;
  errors: ErrorDetail[];
}

export interface HealthResponse {
  status: "OK";
  product: string;
  package: string;
  version: string;
  project_status: string;
  api_schema_version: string;
  python_version: string;
}

export interface CapabilitiesResponse {
  engine_version: string;
  receipt_schema_version: string;
  instrument_types: string[];
  day_count_conventions: string[];
  calendars: string[];
  business_day_conventions: string[];
  stub_rules: string[];
  generation_directions: string[];
  yield_compounding_methods: string[];
  quote_bases: string[];
  rounding_modes: string[];
  market_data_types: string[];
  market_quote_units: string[];
  demand_estimation_modes: string[];
  data_provenance_values: string[];
  arsc_precision_ladder: number[];
  default_parallel_threshold: number;
  max_http_request_bytes: number;
  max_http_batch_items: number;
  unsupported_scope_notice: string[];
}

export interface FixtureSummary {
  fixture_id: string;
  category: string;
  title: string;
  description: string;
  provenance_note: string;
}

export interface FixtureListResponse {
  fixtures: FixtureSummary[];
}

export interface FixtureDetailResponse extends FixtureSummary {
  payload: Record<string, unknown>;
}

export interface ValidateTermSheetResponse {
  status: "VALID" | "INVALID";
  instrument_id: string | null;
  convention_fingerprint: string | null;
  canonical_contract: Record<string, unknown> | null;
  provenance: Record<string, unknown> | null;
  warnings?: string[];
  errors: ErrorDetail[];
}

export interface SessionHistoryEntry {
  instrumentId: string;
  timestampIso: string;
  quoteType: string;
  dirtyPricePer100: string;
  cleanPricePer100: string;
  calculationHash: string;
}

export interface PriceValuationRequestPayload {
  termsheet: Record<string, unknown>;
  market: Record<string, unknown>;
  as_of: string;
  policy: Record<string, unknown>;
  target_data_type?: string | null;
  include_arsc: boolean;
  include_risk: boolean;
}

export interface TrustDecisionDto {
  observation_index: number;
  snapshot_id: string;
  data_type: string;
  value: string;
  unit: string;
  outcome: string;
  reason_codes: string[];
  explanation: string;
  observation_hash: string;
}

export interface CashFlowTraceDto {
  event_index: number;
  period_index: number;
  flow_type: string;
  accrual_start: string;
  accrual_end: string;
  payment_date: string;
  discount_target_date: string;
  accrual_fraction: string;
  coupon_per_100: string;
  principal_per_100: string;
  total_per_100: string;
  coupon_amount: string;
  principal_amount: string;
  total_amount: string;
  discount_time_years: string;
  discount_factor: string;
  pv_per_100: string;
  pv_amount: string;
}

export interface RiskMetricsDto {
  macaulay_duration_years: string;
  modified_duration_years: string;
  convexity: string;
  bump_size: string;
  bump_method: string;
  dv01_price_basis: string;
  dv01_sign_convention: string;
  dv01_per_100: string;
  dv01_down_per_100: string;
  dv01_contractual: string;
  fd_modified_duration_years: string;
  fd_convexity: string;
  arithmetic_flags: string[];
}

export interface ArscIntervalDto {
  lower: string;
  upper: string;
}

export interface ArscCertificateDto {
  certificate_version: string;
  interval_method_version: string;
  path_scope: string;
  scope_disclaimer: string;
  status: "STABLE" | "ROUNDING_UNRESOLVED";
  resolved_precision: number | null;
  quote_tick: string;
  quote_rounding_mode: string;
  precision_ladder: number[];
  dirty_interval: ArscIntervalDto | null;
  clean_interval: ArscIntervalDto | null;
  accrued_interval: ArscIntervalDto | null;
  certified_dirty_price_per_100: string | null;
  certified_clean_price_per_100: string | null;
  certified_accrued_interest_per_100: string | null;
  unresolved_reason: string | null;
}

export interface PriceValuationResponse {
  status: "SUCCEEDED";
  instrument_id: string;
  convention_fingerprint: string;
  canonical_contract: Record<string, unknown>;
  contract_interpretation: {
    instrument_type: string;
    currency: string;
    accrual_day_count: string;
    coupon_frequency_per_year: number | null;
    generation_direction: string;
    roll_convention: string;
    end_of_month: boolean;
    stub_rule: string;
    business_day_convention: string;
    calendar_id: string;
    calendar_version: string;
    settlement_date: string;
    settlement_calendar_id: string | null;
    compounding_method: string;
    compounding_frequency_per_year: number;
    yield_time_basis: string;
    discount_date_basis?: string | null;
  };
  trust_gate: {
    snapshot_id: string;
    snapshot_hash: string;
    trust_status: string;
    bound_data_type: string;
    bound_quote_value: string;
    bound_observation_hash: string;
    decisions: TrustDecisionDto[];
  };
  valuation: {
    settlement_date: string;
    currency: string;
    face_value_per_unit: string;
    yield_annual: string;
    dirty_price_per_100: string;
    clean_price_per_100: string;
    accrued_interest_per_100: string;
    rounded_dirty_price_per_100: string;
    rounded_clean_price_per_100: string;
    rounded_accrued_interest_per_100: string;
    dirty_consideration: string;
    clean_consideration: string;
    accrued_interest_amount: string;
    quote_tick: string;
    quote_rounding_mode: string;
    decimal_policy_precision: number;
    price_explanation: {
      accrued_period_index: number | null;
      accrual_start_date: string;
      accrual_end_date: string;
      settlement_date: string;
      accrual_fraction: string;
      accrual_fraction_numerator: number;
      accrual_fraction_denominator: number;
      dirty_minus_accrued_equals_clean: boolean;
    };
    cash_flow_traces: CashFlowTraceDto[];
    solve_result: {
      status: string;
      yield_annual: string;
      target_price: string;
      target_price_basis: string;
      target_dirty_price_per_100: string;
      iterations: number;
      final_bracket: [string, string];
      final_price_residual: string;
      yield_step_delta: string;
      solver_path: string[];
    } | null;
    arithmetic_flags: string[];
  };
  risk_metrics: RiskMetricsDto | null;
  arsc_certificate: ArscCertificateDto | null;
  receipt: Record<string, unknown> & {
    receipt_schema_version: string;
    engine_version: string;
    calculation_hash: string;
    algorithm_versions: Record<string, string>;
    calculation_payload: Record<string, unknown>;
  };
  receipt_canonical_json: string;
  warnings?: string[];
}

export interface ObservedPointDto {
  observation_id: string;
  observed_at: string;
  price: string;
  quantity: string;
  observation_type: string;
}

export interface ObservedDemandResponse {
  status: "VALID";
  method: "two_point_midpoint_arc" | "gated_log_log_ols";
  instrument_id: string;
  estimation_mode: "OBSERVED_PRICE_QUANTITY";
  data_provenance: "EMPIRICAL" | "SYNTHETIC_EXPERIMENT";
  provenance_label: string;
  price_basis: string;
  quantity_unit: string;
  aggregation_mode?: string;
  sample_size: number;
  distinct_price_count: number;
  excluded_non_positive_count?: number;
  observations: ObservedPointDto[];
  signed_elasticity: string;
  abs_elasticity: string;
  price_midpoint?: string;
  quantity_midpoint?: string;
  pct_change_quantity?: string;
  pct_change_price?: string;
  intercept_ln_scale?: string;
  r_squared?: string;
  residual_sum_of_squares?: string;
  total_sum_of_squares?: string;
  residual_standard_error?: string;
  elasticity_standard_error?: string;
  ci_95_lower_normal?: string;
  ci_95_upper_normal?: string;
  student_t_critical_95?: string;
  ci_95_lower_student_t?: string;
  ci_95_upper_student_t?: string;
  elasticity_se_hc3?: string | null;
  ci_95_lower_hc3_student_t?: string | null;
  ci_95_upper_hc3_student_t?: string | null;
  ci_95_lower_bootstrap?: string | null;
  ci_95_upper_bootstrap?: string | null;
  bootstrap_valid_draws?: number;
  max_leverage?: string;
  max_cooks_distance?: string;
  influential_observation_ids?: string[];
  log_price_span?: string;
  degrees_of_freedom?: number;
  uncertainty_method?: string;
  residuals?: string[];
  warnings: string[];
  caveats: string[];
}

export interface MappedInvestorOrderDto {
  order_id: string;
  instrument_id: string;
  quantity: string;
  quantity_unit: string;
  source_type: string;
  valid_from: string;
  valid_until: string;
  is_non_competitive: boolean;
  limit_type: string | null;
  limit_value: string | null;
  reservation_price_per_100: string | null;
  price_basis: string;
  is_active: boolean;
}

export interface OrderBookStepDto {
  price_threshold_per_100: string;
  cumulative_quantity: string;
  marginal_quantity_at_threshold: string;
}

export interface AuctionOrderAllocationDto {
  order_id: string;
  is_non_competitive: boolean;
  submitted_quantity: string;
  allocated_quantity: string;
  unfilled_quantity: string;
  reservation_price_per_100: string | null;
  pay_price_per_100: string | null;
  fill_status: string;
}

export interface OrderBookAuctionDto {
  auction_method: string;
  tie_breaking: string;
  non_competitive_allocation: string;
  lot_size: string;
  supply_quantity: string;
  non_competitive_allocated: string;
  competitive_supply_available: string;
  competitive_allocated: string;
  total_allocated: string;
  clearing_price_per_100: string | null;
  weighted_avg_competitive_price_per_100: string | null;
  is_undersubscribed: boolean;
  allocations: AuctionOrderAllocationDto[];
  warnings: string[];
}

export interface OrderBookDemandResponse {
  status: "VALID";
  instrument_id: string;
  estimation_mode: "ORDERBOOK_IMPLIED";
  data_provenance: "EMPIRICAL" | "SYNTHETIC_EXPERIMENT";
  provenance_label: string;
  price_basis: string;
  quantity_unit: string;
  is_step_function: boolean;
  point_derivative_exists: boolean;
  non_competitive_total_quantity: string;
  mapped_orders: MappedInvestorOrderDto[];
  steps_count: number;
  steps: OrderBookStepDto[];
  auction: OrderBookAuctionDto | null;
}

export interface StageComparisonDto {
  stage: string;
  expected_hash: string | null;
  replayed_hash: string | null;
  matches: boolean;
  detail: string;
}

export interface ReceiptVerificationResponse {
  verification_mode: "DIGEST_INTEGRITY_ONLY" | "FULL_DETERMINISTIC_REPLAY";
  outcome: "VERIFIED" | "MISMATCH" | "UNSUPPORTED_VERSION";
  receipt_schema_version: string | null;
  engine_version: string | null;
  version_compatible: boolean;
  verification_status?: string | null;
  self_hash_matches: boolean;
  metadata_hash_matches?: boolean;
  trusted_digest: string | null;
  trusted_digest_matches: boolean | null;
  stored_calculation_hash: string | null;
  recomputed_payload_hash: string | null;
  replayed_calculation_hash?: string | null;
  stage_comparisons: StageComparisonDto[];
  mismatches: string[];
  integrity_notice: string;
  reason: string;
  replayed_receipt?: Record<string, unknown> | null;
}

export interface BatchItemResultDto {
  input_index: number;
  item_id: string;
  status: "SUCCEEDED" | "FAILED";
  instrument_id: string | null;
  dirty_price_per_100: string | null;
  clean_price_per_100: string | null;
  accrued_interest_per_100: string | null;
  receipt_calculation_hash: string | null;
  receipt: Record<string, unknown> | null;
  errors: ErrorDetail[];
}

export interface BatchExecutionResponse {
  batch_id: string;
  execution_mode_requested: string;
  execution_mode_used: string;
  workers: number;
  parallel_threshold: number;
  total_items: number;
  succeeded_count: number;
  failed_count: number;
  http_sync_max_items: number;
  items: BatchItemResultDto[];
}

export interface HypothesisVerdictDto {
  hypothesis_id: string;
  statement: string;
  status: string;
  falsified: boolean;
  evidence_summary: string;
  caveat_or_null_finding: string;
}

export interface C2DScenarioRecordDto {
  scenario_id: string;
  split: string;
  structure_regime: string;
  perturbation_id: string;
  factor_count: number;
  status: string;
  dirty_price_abs_error: string;
  dirty_price_error_bps: string;
  demand_curve_niad: string;
  clearing_price_delta: string | null;
  step_absorbed_null_demand_shift: boolean;
  error_note: string | null;
}

export interface ArscStudyRecordDto {
  case_id: string;
  regime: string;
  yield_annual: string;
  arsc_status: string;
  resolved_precision: number | null;
  arsc_clean_width: string | null;
  prec28_rounded_matches_ref: boolean;
  prec50_rounded_matches_ref: boolean;
  prec100_rounded_matches_ref: boolean;
  encloses_600_digit_reference: boolean;
}

export interface DemandRecoveryRecordDto {
  regime_id: string;
  estimation_mode: string;
  stress_level: string;
  data_provenance: string;
  true_elasticity: string;
  estimated_elasticity: string;
  abs_relative_error: string;
}

export interface AblationRecordDto {
  ablation_id: string;
  removed_safeguard: string;
  baseline_metric_label: string;
  baseline_value: string;
  ablated_value: string;
  impact_delta: string;
  failure_description: string;
}

export interface ResearchSuiteResponse {
  engine_version: string;
  generator_version: string;
  python_version: string;
  platform_tag: string;
  config_hash: string;
  dataset_hash: string;
  reproduction_command: string;
  hypotheses: Record<string, HypothesisVerdictDto>;
  c2d_study: {
    dev_seed: number;
    held_out_seed: number;
    summary: {
      total_runs: number;
      evaluated_runs: number;
      rejected_perturbation_runs: number;
      null_step_absorbed_runs: number;
      regular_median_dirty_error: string;
      irregular_median_dirty_error: string;
      max_dirty_price_error_bps: string;
      single_factor_median_niad: string;
      factorial_median_niad: string;
      held_out_median_niad: string;
      max_niad: string;
      max_clearing_price_delta: string;
    };
    records: C2DScenarioRecordDto[];
  };
  arsc_study: {
    reference_precision: number;
    total_cases: number;
    zero_under_enclosures: number;
    prec28_mismatch_count: number;
    prec50_mismatch_count: number;
    boundary_unresolved_detected: boolean;
    interior_early_exit_rate: string;
    median_runtime_ratio_vs_fixed256: string;
    records: ArscStudyRecordDto[];
  };
  demand_study: {
    clean_isoelastic_max_rel_error: string;
    stress_regime_max_rel_error: string;
    monotonic_degradation_observed: boolean;
    records: DemandRecoveryRecordDto[];
  };
  ablation_records: AblationRecordDto[];
}

export interface BenchmarkScalingPointDto {
  batch_size: number;
  workers: number;
  sequential_wall_ms: string;
  sequential_throughput_per_sec: string;
  process_pool_wall_ms: string;
  process_pool_throughput_per_sec: string;
  speedup_ratio: string;
  parity_verified: boolean;
  succeeded_count: number;
  failed_count: number;
}

export interface BenchmarkWorkloadMetricDto {
  workload_id: string;
  label: string;
  cold_start_ms: string;
  warm_p50_ms: string;
  warm_p95_ms: string;
  warm_p99_ms: string;
  warm_throughput_per_sec: string;
  peak_traced_kib: string;
  emit_receipt: boolean;
  include_arsc: boolean;
}

export interface BenchmarkHotspotDto {
  function_key: string;
  call_count: number;
  total_seconds: string;
  cumulative_seconds: string;
  share_of_total_pct: string;
}

export interface BenchmarkResultsResponse {
  source: "RECORDED_STANDARD_ARTIFACT" | "LIVE_QUICK_PROFILE";
  reproduction_command: string;
  profile: string;
  schema_version: string;
  seed: number;
  default_parallel_threshold: number;
  empirical_break_even_batch_size: number | null;
  pool_startup_overhead_ms: string;
  peak_rss_kib: number;
  environment: {
    engine_version: string;
    os_platform: string;
    machine_arch: string;
    cpu_count: number;
    python_version: string;
    git_commit: string;
    uv_lock_sha256: string;
    timestamp_utc: string;
  };
  single_workloads: BenchmarkWorkloadMetricDto[];
  overhead_comparisons: BenchmarkWorkloadMetricDto[];
  scaling_curve: BenchmarkScalingPointDto[];
  cprofile_hotspots: BenchmarkHotspotDto[];
}

