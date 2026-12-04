# API and CLI Reference

## Implemented CLI

### `indenture --version`

Prints the installed package version (`indenture 0.1.0`).

### `indenture status`

Emits deterministic JSON describing package identity, runtime Python version, and implementation status (`trust-gate-and-arsc`).

### `indenture validate --termsheet <path>`

Validates an untrusted UTF-8 JSON term sheet (enforcing strict file size, unique keys, no binary floats or non-finite decimals, and zero hidden defaults) and compiles it into an immutable canonical bond contract with a SHA-256 `convention_fingerprint`.

- Exit code `0`: prints `"status": "VALID"`, `instrument_id`, `convention_fingerprint`, and `canonical_contract`.
- Exit code `1`: prints `"status": "INVALID"` and structured typed `errors` without exposing Python stack traces.

## Implemented Python Modules

- `indenture.domain` — Pure immutable domain contracts (`CanonicalBondContract`), enums, decimal bounds/canonicalization (`parse_strict_decimal`, `canonical_decimal_str`), and typed `IndentureError` / `ErrorCode`.
- `indenture.provenance` — Immutable `ContractProvenance` and `FieldProvenance`.
- `indenture.schema` — Strict Pydantic boundary schemas (`TermSheetInput`, `MarketSnapshotInput`, `ObservedDemandInput`, `OrderBookDemandInput`, `AuctionConfigInput`).
- `indenture.compiler` — `compile_term_sheet`, `compile_term_sheet_batch`, and `compute_convention_fingerprint`.
- `indenture.conventions` — Frozen `DayCountRegistry`, `DEFAULT_DAY_COUNT_REGISTRY` (six day-count specs + `DayCountContext` / `DayCountResult`), frozen `CalendarRegistry`, `DEFAULT_CALENDAR_REGISTRY`, `BusinessCalendar`, `adjust_date`, `advance_business_days`, and `resolve_settlement_date`.
- `indenture.schedule` — `CouponPeriod`, `BondSchedule`, and `compile_schedule`.
- `indenture.numerics` — `DecimalPolicy`, `DEFAULT_DECIMAL_POLICY`, `build_decimal_context`, `extract_arithmetic_flags`, `reject_float_value`, exact `round_to_tick`, and outward-rounded `DecimalInterval` arithmetic (`interval_from_decimal`, `interval_from_fraction`, `interval_add`, `interval_sub`, `interval_mul`, `interval_div`, `interval_ln`, `interval_exp`, `certify_interval_tick_stability`).
- `indenture.marketdata` — `MarketObservation`, `MarketQualityPolicy`, `DataTypeRulePolicy`, `TrustGateReport`, `ValidatedMarketSnapshot`, `evaluate_market_trust_gate`, and `build_validated_snapshot`.
- `indenture.cashflows` — `CashFlowType`, `CashFlowEvent`, `CashFlowLedger`, and `generate_cash_flows`.
- `indenture.pricing` — `AccruedInterestResult`, `CashFlowPVTrace`, `ValuationResult`, `YieldSolveResult`, `ArscCertificate`, `SnapshotBoundValuationResult`, `calculate_accrued_interest`, `price_bond_from_yield`, `solve_yield_from_price`, `certify_forward_price_stability`, and `value_bond_from_snapshot`.
- `indenture.risk` — `RiskMetricsResult` and `calculate_risk_metrics` (Macaulay/modified duration, convexity, central-bump DV01, and FD repricing checks).

## Planned CLI Surface

The following subcommands are specified in [`docs/product/PRD.md`](../product/PRD.md) and are **not yet implemented**:

- `indenture price` — Single-bond valuation and canonical receipt generation.
- `indenture batch` — Deterministic sequential/parallel batch valuation.
- `indenture replay` — Version-aware receipt recomputation and stage-hash comparison.
- `indenture verify` — Integrity and verification suite check on a receipt.
- `indenture demand observed` / `indenture demand orderbook` — Separated demand-elasticity pipelines.
- `indenture research run` — Reproducible C2D, ARSC, and ablation experiment suites.
- `indenture benchmark` — Throughput and tail-latency measurement harness.
