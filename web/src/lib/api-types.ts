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
