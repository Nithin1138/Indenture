# API and CLI Reference

## Implemented CLI

### `indenture --version`

Prints the installed package version (`indenture 0.1.0`).

### `indenture status`

Emits deterministic JSON describing package identity, runtime Python version, and implementation status (`release-candidate`).

### `indenture validate --termsheet <path>`

Validates an untrusted UTF-8 JSON term sheet (enforcing strict file size, unique keys, no binary floats or non-finite decimals, and zero hidden defaults) and compiles it into an immutable canonical bond contract with a SHA-256 `convention_fingerprint`.

- Exit code `0`: prints `"status": "VALID"`, `instrument_id`, `convention_fingerprint`, and `canonical_contract`.
- Exit code `1`: prints `"status": "INVALID"` and structured typed `errors` without exposing Python stack traces.

### `indenture price --termsheet <path> --market <path> --as-of <iso8601> (--policy <path> | --warn-age-seconds N --reject-age-seconds M) [--target-data-type ...] [--include-arsc] [--include-risk] [--out <path>]`

Compiles the term sheet, validates market quotes through the explicit trust gate (rejecting missing staleness policies without hidden defaults), prices the bond, optionally attaches ARSC forward stability and duration/convexity/DV01 metrics, and emits a canonical `ValuationEvidenceReceipt` JSON (and optionally writes `--out`).

### `indenture replay --receipt <path> [--trusted-digest <sha256:...>] [--out <path>]`

Checks receipt schema/engine/algorithm version compatibility (`UNSUPPORTED_VERSION`), verifies stored `calculation_hash` and optional `--trusted-digest`, reconstructs domain inputs cleanly from `calculation_payload`, re-executes the full pricing/ARSC/risk/receipt pipeline, compares every per-stage digest (`stage_hashes`) and `INV-12` verification status, and exits `0` only on `VERIFIED` (`1` on `MISMATCH` or `UNSUPPORTED_VERSION`).

### `indenture verify --receipt <path> [--trusted-digest <sha256:...>]`

Runs the same integrity, version compatibility, `INV-12`, and full-pipeline replay check as `replay` without writing an output receipt file.

### `indenture research run [--out-dir <dir>]`

Executes the deterministic research pipeline (`indenture.research.runner.run_all_research_experiments`) across frozen development (`20261205`) and held-out (`20261206`) corpora, emits a concise JSON verdict summary (`H1`–`H5`, `config_hash`, `dataset_hash`), and optionally writes raw canonical JSON (`raw_results.json`) and Markdown (`EXPERIMENT_RESULTS.md`) when `--out-dir` is supplied (default `None`, no files written).

### `indenture batch --manifest <path> [--mode AUTO|SEQUENTIAL|PROCESS_POOL] [--workers N] [--parallel-threshold K] [--out <path>]`

Validates and executes a JSON batch manifest sequentially or across spawned worker processes (`spawn` `ProcessPoolExecutor`, isolated per-worker `Decimal` contexts), preserving input order (`INV-11`) and isolating failing items (`status="FAILED"`, no receipt emitted). Exits `0` when all items succeed, `2` on partial failures (still emits full JSON and `--out` if requested), and `1` on manifest-level or `--out` path errors.

### `indenture benchmark [--profile quick|standard] [--workers N] [--include-100k] [--out-dir <dir>]`

Measures cold-start vs. warm single-bond latency (`P50/P95/P99`), receipt/ARSC overhead, sequential vs. process-pool scaling (`INV-11` parity), pool startup overhead, empirical break-even threshold, and top `cProfile` hotspots, optionally writing `raw_benchmark_results.json` and `BENCHMARK_RESULTS.md` to `--out-dir` (default `None`, no files written).

### `indenture demand observed --input <path> [--out <path>]`

Validates an `ObservedDemandInput` manifest, routes 2-point inputs to midpoint arc elasticity (`estimate_two_point_arc_elasticity`) and multi-point (`>= 3` distinct prices) inputs to gated log-log OLS (`estimate_log_log_elasticity`), preserves `data_provenance` labels, and optionally writes `--out`.

### `indenture demand orderbook --termsheet <path> --input <path> [--as-of <iso8601>] [--out <path>]`

Compiles the bond term sheet, maps `OrderBookDemandInput` orders through the nonlinear pricing kernel (`build_orderbook_demand_curve`), clears optional uniform/multiple-price auctions (`clear_order_book_auction`), emits stepwise demand thresholds without point derivatives, and optionally writes `--out`.

### `indenture evaluate [--out <path>]`

Executes the self-contained 13-point offline evaluation showcase (`make run`, `PRD §12.3`) in ~`1.7s`.

## Implemented Python Modules

- `indenture.domain` — Pure immutable domain contracts (`CanonicalBondContract`), enums (`ReplayOutcome`), decimal bounds/canonicalization (`parse_strict_decimal`, `canonical_decimal_str`, `canonical_output_decimal_str`), `canonical_json_encode`, `sha256_canonical_json`, and typed `IndentureError` / `ErrorCode`.
- `indenture.provenance` — Immutable `ContractProvenance` and `FieldProvenance`.
- `indenture.schema` — Strict Pydantic boundary schemas (`TermSheetInput`, `MarketSnapshotInput`, `ObservedDemandInput`, `OrderBookDemandInput`, `AuctionConfigInput`).
- `indenture.compiler` — `compile_term_sheet`, `compile_term_sheet_batch`, and `compute_convention_fingerprint`.
- `indenture.conventions` — Frozen `DayCountRegistry`, `DEFAULT_DAY_COUNT_REGISTRY`, frozen `CalendarRegistry`, `DEFAULT_CALENDAR_REGISTRY`, `BusinessCalendar`, `adjust_date`, `advance_business_days`, and `resolve_settlement_date`.
- `indenture.schedule` — `CouponPeriod`, `BondSchedule`, and `compile_schedule`.
- `indenture.numerics` — `DecimalPolicy`, `DEFAULT_DECIMAL_POLICY`, `build_decimal_context`, `extract_arithmetic_flags`, `reject_float_value`, exact `round_to_tick`, and outward-rounded `DecimalInterval` arithmetic.
- `indenture.marketdata` — `MarketObservation`, `MarketQualityPolicy`, `DataTypeRulePolicy`, `TrustGateReport`, `ValidatedMarketSnapshot`, `evaluate_market_trust_gate`, and `build_validated_snapshot`.
- `indenture.cashflows` — `CashFlowType`, `CashFlowEvent`, `CashFlowLedger`, and `generate_cash_flows`.
- `indenture.pricing` — `AccruedInterestResult`, `CashFlowPVTrace`, `ValuationResult`, `YieldSolveResult`, `ArscCertificate`, `ArscFixedPrecisionRun`, `ArscReferenceComparison`, `SnapshotBoundValuationResult`, `calculate_accrued_interest`, `price_bond_from_yield`, `solve_yield_from_price`, `certify_forward_price_stability`, `compare_arsc_against_references`, and `value_bond_from_snapshot`.
- `indenture.risk` — `RiskMetricsResult` and `calculate_risk_metrics`.
- `indenture.demand` — Separated `observed`, `orderbook`, and seeded `synthetic` demand/auction modules.
- `indenture.receipts` — `RECEIPT_SCHEMA_VERSION`, `INTEGRITY_LIMITATION_NOTICE`, `ReceiptAlgorithmVersions`, `StageDigests`, `ValuationEvidenceReceipt`, `compute_receipt_calculation_hash`, and `build_valuation_receipt`.
- `indenture.replay` — `StageComparison`, `ReplayVerificationResult`, and `verify_and_replay_receipt`.
- `indenture.research` — `DEVELOPMENT_SEED`, `HELD_OUT_SEED`, `PERTURBATION_CATALOG`, `RESEARCH_GENERATOR_VERSION`, `independent_analytic_dirty_price_per_100`, `run_c2d_study`, `run_arsc_study`, `run_demand_recovery_study`, `run_ablation_study`, `run_all_research_experiments`, `suite_to_canonical_dict`, and `render_markdown_report`.
- `indenture.batch` — `DEFAULT_PARALLEL_THRESHOLD`, `DEFAULT_MAX_WORKERS`, `MAX_BATCH_WORKERS`, `MAX_BATCH_ITEMS`, `BatchExecutionMode`, `BatchItemSpec`, `BatchItemResult`, `BatchExecutionResult`, `parse_batch_manifest_mapping`, and `run_batch_valuations`.
- `indenture.benchmark` — `BENCHMARK_SCHEMA_VERSION`, `BENCHMARK_SEED`, `build_single_workloads`, `build_mixed_batch_items`, `run_benchmark_suite`, `benchmark_to_canonical_dict`, and `render_benchmark_markdown`.
- `indenture.evaluation` — `run_evaluation_showcase` backing `make run` / `indenture evaluate`.

All planned Release 1 CLI subcommands (`status`, `validate`, `price`, `replay`, `verify`, `research run`, `batch`, `benchmark`, `demand observed`, `demand orderbook`, `evaluate`) are implemented.
