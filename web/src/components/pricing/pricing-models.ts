import type { SelectOption } from "@/components/ui/select";

export interface ContractFormState {
  schema_version: string;
  instrument_id: string;
  instrument_type: string;
  currency: string;
  face_value_per_unit: string;
  coupon_rate: string;
  coupon_frequency_per_year: string;
  issue_date: string;
  accrual_start_date: string;
  first_coupon_date: string;
  last_coupon_date: string;
  maturity_date: string;
  accrual_day_count: string;
  settlement_mode: "DIRECT" | "LAG" | "";
  settlement_date: string;
  trade_date: string;
  settlement_lag_business_days: string;
  settlement_calendar_id: string;
  yield_method: string;
  compounding_frequency_per_year: string;
  yield_time_basis: string;
  discount_date_basis: string;
  // Advanced Schedule, Stub, Quote & Provenance
  generation_direction: string;
  roll_convention: string;
  end_of_month: boolean;
  stub_rule: string;
  business_day_convention: string;
  calendar_id: string;
  calendar_version: string;
  holidays: string;
  quote_basis: string;
  quote_tick: string;
  quote_rounding_mode: string;
  term_sheet_source: string;
  source_reference: string;
}

export interface MarketFormState {
  snapshot_schema_version: string;
  snapshot_id: string;
  data_type: string;
  value: string;
  unit: string;
  observed_at: string;
  received_at: string;
  as_of: string;
  source: string;
  is_synthetic: boolean;
  policy_id: string;
  policy_version: string;
  warn_max_age_seconds: string;
  reject_max_age_seconds: string;
  warn_min_value: string;
  warn_max_value: string;
  reject_min_value: string;
  reject_max_value: string;
  max_abs_deviation_from_peer_median: string;
  allow_warn_outcomes: boolean;
}

export const EMPTY_CONTRACT_FORM: ContractFormState = {
  schema_version: "1.0",
  instrument_id: "",
  instrument_type: "",
  currency: "",
  face_value_per_unit: "",
  coupon_rate: "",
  coupon_frequency_per_year: "",
  issue_date: "",
  accrual_start_date: "",
  first_coupon_date: "",
  last_coupon_date: "",
  maturity_date: "",
  accrual_day_count: "",
  settlement_mode: "",
  settlement_date: "",
  trade_date: "",
  settlement_lag_business_days: "",
  settlement_calendar_id: "",
  yield_method: "",
  compounding_frequency_per_year: "",
  yield_time_basis: "",
  discount_date_basis: "",
  generation_direction: "",
  roll_convention: "",
  end_of_month: false,
  stub_rule: "",
  business_day_convention: "",
  calendar_id: "",
  calendar_version: "2026.1",
  holidays: "",
  quote_basis: "",
  quote_tick: "",
  quote_rounding_mode: "",
  term_sheet_source: "manual_workbench_entry",
  source_reference: "ui://workspace/pricing",
};

export const EMPTY_MARKET_FORM: MarketFormState = {
  snapshot_schema_version: "1.0",
  snapshot_id: "",
  data_type: "",
  value: "",
  unit: "",
  observed_at: "",
  received_at: "",
  as_of: "",
  source: "",
  is_synthetic: true,
  policy_id: "",
  policy_version: "1.0",
  warn_max_age_seconds: "",
  reject_max_age_seconds: "",
  warn_min_value: "",
  warn_max_value: "",
  reject_min_value: "",
  reject_max_value: "",
  max_abs_deviation_from_peer_median: "",
  allow_warn_outcomes: true,
};

export const INSTRUMENT_TYPE_OPTIONS: SelectOption[] = [
  { value: "FIXED_RATE_BULLET", label: "FIXED_RATE_BULLET (Fixed-Rate Bullet Bond)" },
  { value: "ZERO_COUPON", label: "ZERO_COUPON (Zero-Coupon Bond)" },
];

export const DAY_COUNT_OPTIONS: SelectOption[] = [
  { value: "30_360_US_NASD", label: "30_360_US_NASD (30/360 US Bond Basis)" },
  { value: "30E_360_EURO", label: "30E_360_EURO (30E/360 Eurobond)" },
  { value: "ACT_360", label: "ACT_360 (Actual/360)" },
  { value: "ACT_365F", label: "ACT_365F (Actual/365 Fixed)" },
  { value: "ACT_ACT_ISDA", label: "ACT_ACT_ISDA (Actual/Actual ISDA)" },
  { value: "ACT_ACT_ICMA", label: "ACT_ACT_ICMA (Actual/Actual ICMA)" },
];

export const FREQUENCY_OPTIONS: SelectOption[] = [
  { value: "1", label: "1 (Annual)" },
  { value: "2", label: "2 (Semi-Annual)" },
  { value: "4", label: "4 (Quarterly)" },
  { value: "12", label: "12 (Monthly)" },
];

export const GENERATION_DIRECTION_OPTIONS: SelectOption[] = [
  { value: "BACKWARD", label: "BACKWARD (From Maturity)" },
  { value: "FORWARD", label: "FORWARD (From Issue/Accrual Start)" },
];

export const STUB_RULE_OPTIONS: SelectOption[] = [
  { value: "NONE", label: "NONE (Regular Periods)" },
  { value: "SHORT_INITIAL", label: "SHORT_INITIAL" },
  { value: "LONG_INITIAL", label: "LONG_INITIAL" },
  { value: "SHORT_FINAL", label: "SHORT_FINAL" },
  { value: "LONG_FINAL", label: "LONG_FINAL" },
];

export const BDC_OPTIONS: SelectOption[] = [
  { value: "UNADJUSTED", label: "UNADJUSTED" },
  { value: "FOLLOWING", label: "FOLLOWING" },
  { value: "MODIFIED_FOLLOWING", label: "MODIFIED_FOLLOWING" },
  { value: "PRECEDING", label: "PRECEDING" },
];

export const CALENDAR_OPTIONS: SelectOption[] = [
  { value: "WEEKEND_ONLY", label: "WEEKEND_ONLY (Sat/Sun)" },
  { value: "EXAMPLE_INR_CALENDAR", label: "EXAMPLE_INR_CALENDAR (Illustrative)" },
];

export const YIELD_METHOD_OPTIONS: SelectOption[] = [
  { value: "NOMINAL_PERIODIC", label: "NOMINAL_PERIODIC (Nominal Periodic)" },
];

export const DISCOUNT_DATE_BASIS_OPTIONS: SelectOption[] = [
  { value: "ADJUSTED_PAYMENT_DATE", label: "ADJUSTED_PAYMENT_DATE (Adjusted Payment Date)" },
  { value: "UNADJUSTED_ACCRUAL_DATE", label: "UNADJUSTED_ACCRUAL_DATE (Unadjusted Accrual Date)" },
];

export const QUOTE_BASIS_OPTIONS: SelectOption[] = [
  { value: "PER_100_FACE", label: "PER_100_FACE (Price per 100 Face)" },
];

export const ROUNDING_MODE_OPTIONS: SelectOption[] = [
  { value: "ROUND_HALF_EVEN", label: "ROUND_HALF_EVEN (Banker's Rounding)" },
  { value: "ROUND_HALF_UP", label: "ROUND_HALF_UP" },
  { value: "ROUND_FLOOR", label: "ROUND_FLOOR" },
  { value: "ROUND_CEILING", label: "ROUND_CEILING" },
  { value: "ROUND_DOWN", label: "ROUND_DOWN" },
  { value: "ROUND_UP", label: "ROUND_UP" },
];

export const MARKET_DATA_TYPE_OPTIONS: SelectOption[] = [
  { value: "YIELD", label: "YIELD (Nominal Annual Yield -> Price)" },
  { value: "CLEAN_PRICE", label: "CLEAN_PRICE (Per 100 or Currency -> Solve Yield)" },
  { value: "DIRTY_PRICE", label: "DIRTY_PRICE (Per 100 or Currency -> Solve Yield)" },
  { value: "DISCOUNT_FACTOR", label: "DISCOUNT_FACTOR (Zero-Coupon Only -> Solve Yield)" },
];

export function defaultUnitForDataType(dataType: string): string {
  if (dataType === "YIELD") return "DECIMAL_ANNUAL_YIELD";
  if (dataType === "CLEAN_PRICE" || dataType === "DIRTY_PRICE") return "PER_100_FACE";
  if (dataType === "DISCOUNT_FACTOR") return "UNITLESS_FACTOR";
  return "";
}

export const MARKET_UNIT_OPTIONS: SelectOption[] = [
  { value: "DECIMAL_ANNUAL_YIELD", label: "DECIMAL_ANNUAL_YIELD (e.g. 0.0525)" },
  { value: "PER_100_FACE", label: "PER_100_FACE (e.g. 101.2500)" },
  { value: "CURRENCY_AMOUNT", label: "CURRENCY_AMOUNT (Contractual Units)" },
  { value: "UNITLESS_FACTOR", label: "UNITLESS_FACTOR (Discount Factor)" },
];

function nullIfBlank(val: string): string | null {
  const trimmed = val.trim();
  return trimmed.length > 0 ? trimmed : null;
}

function intOrRaw(val: string): number | string | null {
  const trimmed = val.trim();
  if (!trimmed) return null;
  if (!/^-?\d+$/.test(trimmed)) return trimmed;
  return Number.parseInt(trimmed, 10);
}

function parseHolidaysList(val: string): string[] | undefined {
  const items = val
    .split(/[,\n]+/)
    .map((item) => item.trim())
    .filter((item) => item.length > 0);
  return items.length > 0 ? items : undefined;
}

export function buildTermSheetPayload(state: ContractFormState): Record<string, unknown> {
  const isZero = state.instrument_type === "ZERO_COUPON";
  const holidays = parseHolidaysList(state.holidays);
  const discountDateBasis = nullIfBlank(state.discount_date_basis);
  const schedule: Record<string, unknown> = {
    generation_direction: state.generation_direction,
    roll_convention: state.roll_convention.trim(),
    end_of_month: state.end_of_month,
    stub_rule: isZero ? "NONE" : state.stub_rule,
    business_day_convention: state.business_day_convention,
    calendar_id: state.calendar_id,
    calendar_version: state.calendar_version.trim(),
  };
  if (holidays !== undefined) {
    schedule.holidays = holidays;
  }
  const yieldConvention: Record<string, unknown> = {
    method: state.yield_method.trim(),
    compounding_frequency_per_year: intOrRaw(state.compounding_frequency_per_year),
    time_basis: state.yield_time_basis,
  };
  if (discountDateBasis !== null) {
    yieldConvention.discount_date_basis = discountDateBasis;
  }
  return {
    schema_version: state.schema_version.trim(),
    instrument_id: state.instrument_id.trim(),
    instrument_type: state.instrument_type,
    currency: state.currency.trim().toUpperCase(),
    face_value_per_unit: state.face_value_per_unit.trim(),
    coupon_rate: isZero ? "0" : state.coupon_rate.trim(),
    coupon_frequency_per_year: isZero ? null : intOrRaw(state.coupon_frequency_per_year),
    issue_date: state.issue_date.trim(),
    accrual_start_date: state.accrual_start_date.trim(),
    first_coupon_date: isZero ? null : nullIfBlank(state.first_coupon_date),
    last_coupon_date: isZero ? null : nullIfBlank(state.last_coupon_date),
    maturity_date: state.maturity_date.trim(),
    schedule,
    accrual_day_count: state.accrual_day_count,
    settlement:
      state.settlement_mode === "LAG"
        ? {
            trade_date: nullIfBlank(state.trade_date),
            settlement_date: null,
            settlement_lag_business_days: intOrRaw(state.settlement_lag_business_days),
            settlement_calendar_id: nullIfBlank(state.settlement_calendar_id),
          }
        : state.settlement_mode === "DIRECT"
          ? {
              trade_date: null,
              settlement_date: nullIfBlank(state.settlement_date),
              settlement_lag_business_days: null,
              settlement_calendar_id: null,
            }
          : {
              trade_date: null,
              settlement_date: null,
              settlement_lag_business_days: null,
              settlement_calendar_id: null,
            },
    yield_convention: yieldConvention,
    quote: {
      basis: state.quote_basis.trim(),
      tick: state.quote_tick.trim(),
      rounding_mode: state.quote_rounding_mode,
    },
    provenance: {
      term_sheet_source: state.term_sheet_source.trim(),
      source_reference: state.source_reference.trim(),
    },
  };
}

export function buildMarketAndPolicyPayload(
  contract: ContractFormState,
  market: MarketFormState
): {
  market: Record<string, unknown>;
  policy: Record<string, unknown>;
  as_of: string;
} {
  const dtype = market.data_type.trim();
  const unit = market.unit.trim();
  const warnAge = intOrRaw(market.warn_max_age_seconds);
  const rejectAge = intOrRaw(market.reject_max_age_seconds);

  return {
    as_of: market.as_of.trim(),
    market: {
      snapshot_schema_version: market.snapshot_schema_version.trim(),
      snapshot_id: market.snapshot_id.trim(),
      instrument_id: contract.instrument_id.trim(),
      observed_at: market.observed_at.trim(),
      received_at: market.received_at.trim(),
      data_type: dtype,
      value: market.value.trim(),
      unit,
      currency: contract.currency.trim().toUpperCase(),
      source: market.source.trim(),
      quality_metadata: {
        is_synthetic: market.is_synthetic,
        quality_policy_id: market.policy_id.trim(),
        quality_policy_version: market.policy_version.trim(),
      },
    },
    policy: {
      policy_id: market.policy_id.trim(),
      policy_version: market.policy_version.trim(),
      instrument_profile: "workbench_explicit_policy",
      max_clock_skew_seconds: 5,
      require_policy_metadata_match: true,
      allow_exact_duplicate_dedup: true,
      allow_warn_outcomes: market.allow_warn_outcomes,
      rules_by_type: {
        [dtype]: {
          warn_max_age_seconds: warnAge,
          reject_max_age_seconds: rejectAge,
          allowed_units: unit ? [unit] : [],
          warn_min_value: nullIfBlank(market.warn_min_value),
          warn_max_value: nullIfBlank(market.warn_max_value),
          reject_min_value: nullIfBlank(market.reject_min_value),
          reject_max_value: nullIfBlank(market.reject_max_value),
          max_abs_deviation_from_peer_median: nullIfBlank(market.max_abs_deviation_from_peer_median),
        },
      },
    },
  };
}

export function mapTermsheetJsonToForm(raw: Record<string, unknown>): ContractFormState {
  const sched = (raw.schedule ?? {}) as Record<string, unknown>;
  const settle = (raw.settlement ?? {}) as Record<string, unknown>;
  const yconv = (raw.yield_convention ?? {}) as Record<string, unknown>;
  const quote = (raw.quote ?? {}) as Record<string, unknown>;
  const prov = (raw.provenance ?? {}) as Record<string, unknown>;
  const hasDirect = typeof settle.settlement_date === "string" && settle.settlement_date.length > 0;
  const hasLag =
    settle.settlement_lag_business_days != null ||
    (typeof settle.trade_date === "string" && settle.trade_date.length > 0);
  const holidaysList = Array.isArray(sched.holidays)
    ? sched.holidays.map((item) => String(item)).join(", ")
    : "";

  return {
    schema_version: String(raw.schema_version ?? "1.0"),
    instrument_id: String(raw.instrument_id ?? ""),
    instrument_type: String(raw.instrument_type ?? ""),
    currency: String(raw.currency ?? ""),
    face_value_per_unit: String(raw.face_value_per_unit ?? ""),
    coupon_rate: String(raw.coupon_rate ?? ""),
    coupon_frequency_per_year:
      raw.coupon_frequency_per_year != null ? String(raw.coupon_frequency_per_year) : "",
    issue_date: String(raw.issue_date ?? ""),
    accrual_start_date: String(raw.accrual_start_date ?? ""),
    first_coupon_date: raw.first_coupon_date ? String(raw.first_coupon_date) : "",
    last_coupon_date: raw.last_coupon_date ? String(raw.last_coupon_date) : "",
    maturity_date: String(raw.maturity_date ?? ""),
    accrual_day_count: String(raw.accrual_day_count ?? ""),
    settlement_mode: hasDirect ? "DIRECT" : hasLag ? "LAG" : "",
    settlement_date: settle.settlement_date ? String(settle.settlement_date) : "",
    trade_date: settle.trade_date ? String(settle.trade_date) : "",
    settlement_lag_business_days:
      settle.settlement_lag_business_days != null
        ? String(settle.settlement_lag_business_days)
        : "",
    settlement_calendar_id: settle.settlement_calendar_id
      ? String(settle.settlement_calendar_id)
      : "",
    yield_method: yconv.method ? String(yconv.method) : "",
    compounding_frequency_per_year:
      yconv.compounding_frequency_per_year != null
        ? String(yconv.compounding_frequency_per_year)
        : "",
    yield_time_basis: String(yconv.time_basis ?? ""),
    discount_date_basis: yconv.discount_date_basis ? String(yconv.discount_date_basis) : "",
    generation_direction: String(sched.generation_direction ?? ""),
    roll_convention: String(sched.roll_convention ?? ""),
    end_of_month: Boolean(sched.end_of_month),
    stub_rule: String(sched.stub_rule ?? ""),
    business_day_convention: String(sched.business_day_convention ?? ""),
    calendar_id: String(sched.calendar_id ?? ""),
    calendar_version: String(sched.calendar_version ?? ""),
    holidays: holidaysList,
    quote_basis: quote.basis ? String(quote.basis) : "",
    quote_tick: String(quote.tick ?? ""),
    quote_rounding_mode: String(quote.rounding_mode ?? ""),
    term_sheet_source: String(prov.term_sheet_source ?? "manual_workbench_entry"),
    source_reference: String(prov.source_reference ?? "ui://workspace/pricing"),
  };
}

export function mapMarketPolicyJsonToForm(
  mkt: Record<string, unknown>,
  pol: Record<string, unknown>,
  fallbackAsOf = ""
): MarketFormState {
  const qm = (mkt.quality_metadata ?? {}) as Record<string, unknown>;
  const rulesByType = (pol.rules_by_type ?? {}) as Record<string, Record<string, unknown>>;
  const dtype = mkt.data_type ? String(mkt.data_type) : "";
  const rule = dtype ? (rulesByType[dtype] ?? {}) : {};

  return {
    snapshot_schema_version: String(mkt.snapshot_schema_version ?? "1.0"),
    snapshot_id: String(mkt.snapshot_id ?? ""),
    data_type: dtype,
    value: String(mkt.value ?? ""),
    unit: mkt.unit ? String(mkt.unit) : dtype ? defaultUnitForDataType(dtype) : "",
    observed_at: String(mkt.observed_at ?? ""),
    received_at: String(mkt.received_at ?? ""),
    as_of: String(mkt.as_of ?? pol.as_of ?? fallbackAsOf),
    source: String(mkt.source ?? ""),
    is_synthetic: qm.is_synthetic !== undefined ? Boolean(qm.is_synthetic) : true,
    policy_id: String(pol.policy_id ?? qm.quality_policy_id ?? ""),
    policy_version: String(pol.policy_version ?? qm.quality_policy_version ?? ""),
    warn_max_age_seconds: rule.warn_max_age_seconds != null ? String(rule.warn_max_age_seconds) : "",
    reject_max_age_seconds:
      rule.reject_max_age_seconds != null ? String(rule.reject_max_age_seconds) : "",
    warn_min_value: rule.warn_min_value != null ? String(rule.warn_min_value) : "",
    warn_max_value: rule.warn_max_value != null ? String(rule.warn_max_value) : "",
    reject_min_value: rule.reject_min_value != null ? String(rule.reject_min_value) : "",
    reject_max_value: rule.reject_max_value != null ? String(rule.reject_max_value) : "",
    max_abs_deviation_from_peer_median:
      rule.max_abs_deviation_from_peer_median != null
        ? String(rule.max_abs_deviation_from_peer_median)
        : "",
    allow_warn_outcomes: Boolean(pol.allow_warn_outcomes ?? true),
  };
}
