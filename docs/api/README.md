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

Executes the self-contained `13`-check offline evaluation showcase (`make run`, `PRD §12.3`) exercising `20` bond term sheets and `211` traced cash flows in ~`1.7s`.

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
- `indenture.api` — Layer-4 FastAPI HTTP adapter (`create_app`, `app`) delegating strictly to Layer 1–3 interfaces with zero duplicated math or CLI subprocess invocations.

All planned Release 1 CLI subcommands (`status`, `validate`, `price`, `replay`, `verify`, `research run`, `batch`, `benchmark`, `demand observed`, `demand orderbook`, `evaluate`) are implemented.

## Implemented HTTP & OpenAPI Adapter (`src/indenture/api/`)

Run locally with Uvicorn after syncing dependencies (`make sync`):

```bash
uv run --locked --no-editable uvicorn indenture.api.app:app --host 127.0.0.1 --port 8000
```

- Interactive OpenAPI / Swagger documentation: `GET /docs`, `GET /redoc`, and machine schema `GET /openapi.json`.
- **Precision & Safety Guarantees:** All financial numbers cross JSON strictly as base-10 ASCII decimal strings (binary floats rejected at boundary); raw ASGI middleware rejects payloads `> 5 MiB` (`413`), duplicate JSON keys (`400`), `NaN`/`Infinity` (`400`), and non-object roots (`400`); CORS defaults to explicit localhost origins (`http://localhost:3000`, `http://127.0.0.1:3000`, configurable via `INDENTURE_CORS_ORIGINS` without wildcards).

### REST Endpoints (`/api/v1/...`)

| Method & Path | Engine Backing | Request / Response Contract Summary |
|---|---|---|
| `GET /api/v1/health` | `indenture.__version__`, `PROJECT_STATUS` | Returns `{ status: "OK", product, package, version, project_status, api_schema_version, python_version }`. |
| `GET /api/v1/capabilities` | Domain enums & calendar registry | Exposes Release 1 instrument types, 6 day counts, calendars, BDC/stub/roll rules, ARSC ladder, HTTP limits (`5 MiB`, `1000` sync batch items), and `unsupported_scope_notice`. |
| `GET /api/v1/fixtures` & `GET /api/v1/fixtures/{fixture_id}` | Allow-listed `fixtures/` catalog | Read-only sample manifests (`404` on unknown IDs; never accepts browser filesystem paths). |
| `POST /api/v1/termsheets/validate` | `compile_term_sheet` | Accepts `{ termsheet }` -> returns HTTP `200` with `{ status: "VALID" \| "INVALID", instrument_id, convention_fingerprint, canonical_contract, provenance, warnings, errors }`. |
| `POST /api/v1/valuations/price` | Full single-bond pipeline | Accepts `{ termsheet, market, as_of, policy, target_data_type?, include_arsc, include_risk }` -> returns HTTP `200` valuation, `trust_gate` (`ACCEPT`/`WARN`), `cash_flow_traces`, optional `risk_metrics`, optional forward `arsc_certificate`, `warnings` (including ARSC precision-escalation discrepancy alerts), and canonical `receipt` (`422` on validation/domain/trust rejection). |
| `POST /api/v1/valuations/batch` | `parse_batch_manifest_mapping`, `run_batch_valuations` | Accepts `{ manifest_version, batch_id, items, execution_mode, workers, parallel_threshold }` capped at `<= 1000` items (`413` above limit with CLI guidance) and concurrency-limited via `BoundedSemaphore(2)`; isolates failing items cleanly while preserving input order (`INV-11`). |
| `POST /api/v1/demand/observed` | `estimate_two_point_arc_elasticity`, `estimate_log_log_elasticity` | Mode A endpoint; returns `method`, `data_provenance`, decimal elasticity, diagnostics/95% CIs, warnings, and non-causality caveats. |
| `POST /api/v1/demand/orderbook` | `build_orderbook_demand_curve`, `clear_order_book_auction` | Mode B endpoint accepting `{ termsheet, orderbook, as_of? }`; returns nonlinear kernel reservation prices, stepwise `steps[]`, and optional clearing `auction`. |
| `POST /api/v1/receipts/verify` | Canonical digest & version check | Accepts `{ receipt, trusted_digest? }` -> enforces exact envelope and 14-key `calculation_payload` schema, verifies `integrity_notice`, versions, metadata hash, stage hashes, and `calculation_hash` without full pipeline replay (`VERIFIED`/`MISMATCH`/`UNSUPPORTED_VERSION`) + `integrity_notice`. |
| `POST /api/v1/receipts/replay` | `verify_and_replay_receipt` | Accepts `{ receipt, trusted_digest? }` -> performs deterministic full-pipeline replay, `stage_comparisons[]`, mismatch diagnostics, and `replayed_receipt`. |
| `POST /api/v1/research/run` & `GET /api/v1/research/benchmarks` | `run_all_research_experiments`, `run_benchmark_suite` | Serves seeded C2D/ARSC/demand/ablation results (`~1.5s`) and recorded standard (`experiments/output/raw_benchmark_results.json`) or live quick benchmark telemetry. |

### Error Envelope Format

All `400`, `404`, `413`, and `422` failures return:

```json
{
  "status": "ERROR",
  "error_category": "INPUT_ERROR | VALIDATION_ERROR | CALCULATION_ERROR",
  "errors": [
    {
      "code": "...",
      "field_path": "...",
      "message": "...",
      "remediation": "...",
      "value_preview": null
    }
  ]
}
```
