# Indenture

**Yubi Engineering Campus Challenge — Problem 1: High-Precision Bond Pricing Engine**

**Convention-aware, deterministic bond pricing, verification, and demand-elasticity research engine.**

[![CI](https://github.com/Nithin1138/Indenture/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Nithin1138/Indenture/actions/workflows/ci.yml)
[![Security](https://github.com/Nithin1138/Indenture/actions/workflows/security.yml/badge.svg?branch=main)](https://github.com/Nithin1138/Indenture/actions/workflows/security.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

> **Project Status:** **Release Candidate (`v0.1.0`) — Engine, FastAPI HTTP Adapter, Next.js Web Workbench & Evaluation Verified** (canonical contract compiler, convention/calendar registries + inline `holidays`, six verified day-count implementations, explicit `discount_date_basis`, schedule compiler, Decimal policy, outward-rounded intervals, market-data trust gate & immutable snapshots, cash-flow generator, periodic yield pricer, safeguarded solver, risk analytics, forward ARSC certificates & 600-digit oracle audits, separated observed/order-book demand & auction analytics, canonical SHA-256 receipts, version-aware deterministic replay, lossless UTF-8 JSON number parsing at CLI/HTTP boundaries, full CLI including `--lean` & streamed `--ndjson-out` batch up to `100,000` bonds, thin FastAPI HTTP adapter & OpenAPI `/api/v1/*`, 8-route Next.js 15 institutional web application under `web/`, all 12 named system invariants `INV-01`–`INV-12`, verified [EXPERIMENT_RESULTS.md](reports/EXPERIMENT_RESULTS.md) & [BENCHMARK_RESULTS.md](reports/BENCHMARK_RESULTS.md), and 8-section [SUBMISSION.md](SUBMISSION.md)).

## Quick Start (One-Command Docker & Local Evaluation)

```bash
# Containerized offline evaluation (Python engine only, non-root, <=180s)
docker build -t indenture . && docker run --rm indenture

# Local locked evaluation from uv.lock
uv sync --locked --all-groups --no-editable
uv run --locked --no-editable indenture evaluate
```

---

## Problem Statement

Fixed-income valuation pipelines frequently fail not because basic present-value arithmetic is complex, but because contractual term-sheet conventions—such as day-count variants (`ACT/ACT ICMA` vs. `ACT/ACT ISDA`, `30/360 US` vs. `30E/360`), unadjusted accrual dates versus business-day-adjusted payment dates, coupon stubs, settlement lags, and compounding bases—are silently defaulted, inconsistently interpreted, or hidden inside opaque pricing calls. Furthermore, downstream investor reservation prices and demand elasticity estimates inherit any upstream valuation errors.

**Indenture** addresses this by separating contractual interpretation, market-data validation, schedule compilation, decimal pricing, numerical rounding stability analysis, and demand-elasticity measurement into a deterministic, auditable pipeline:

> *Do not trust a bond price merely because a pricing function returned it: inspect the contractual interpretation, replay the computation, and verify the result independently.*

---

## Product Capabilities

### Implemented (Current)

- **Packaged Python 3.12+ distribution** (`indenture`) using `pyproject.toml` and a pinned `uv.lock` lockfile.
- **Pure domain models, typed errors & provenance** (`indenture.domain`, `indenture.provenance`): Immutable `CanonicalBondContract`, strict ASCII `Decimal` validation rejecting binary floats and non-finite/oversized values, and structured `IndentureError` codes.
- **Term-sheet, market-snapshot & demand schemas** (`indenture.schema`, `indenture.json_boundary`): Strict Pydantic boundary validation forbidding unknown fields, NaN/Infinity, and in-memory Python `float`s (`FLOAT_INPUT_FORBIDDEN`), while losslessly parsing UTF-8 JSON decimal tokens at CLI/HTTP boundaries, emitting explicit warnings if optional `schema_version`/`provenance` envelope keys are omitted, and allowing explicit inline `schedule.holidays`.
- **Canonical contract compiler & CLI** (`indenture.compiler`, `indenture status`, `indenture validate`, `indenture price`, `indenture replay`, `indenture verify`, `indenture --version`): Deterministic `convention_fingerprint` hashing, item-isolated batch compilation, explicit policy gating, and offline receipt valuation/verification without network access.
- **Convention registries, calendars & six day counts** (`indenture.conventions`): Frozen `DayCountRegistry` and `CalendarRegistry`, `WEEKEND_ONLY` and labelled sample `EXAMPLE_INR_CALENDAR` calendars, business-day adjustments, `T+k` settlement lags, and conformance-tested `30_360_US_NASD`, `30E_360_EURO`, `ACT_360`, `ACT_365F`, `ACT_ACT_ISDA`, and `ACT_ACT_ICMA` implementations under isolated exact/Decimal arithmetic.
- **Bond schedule compiler** (`indenture.schedule`): Forward/backward compilation, `EOM` and `DAY_DD` clamping, short/long initial and final stubs, nominal reference grids, `min(u_N, p_N)` maturity checks, and symmetric intermediate payment-boundary guards.
- **Decimal numerical policy, outward-rounded intervals, cash-flow generator & periodic yield pricer** (`indenture.numerics`, `indenture.cashflows`, `indenture.pricing`): Explicit isolated `DecimalPolicy` (`prec=50`, `ROUND_HALF_EVEN`, signal traps & arithmetic flag capture), exact rational quote-tick rounding (`round_to_tick`), outward-rounded `DecimalInterval` operations (`+`, `-`, `*`, `/` excluding zero, `ln`, `exp`), per-100 and contractual cash-flow ledgers, accrued interest, nominal periodic discounting (`1 + y/m_y > 0`, `ACT_ACT_ICMA` discounting to unadjusted `u_i`) with full per-flow PV traces, and safeguarded Newton-bisection price-to-yield solver supporting clean/dirty targets and valid negative yields.
- **Market-data trust gate & immutable snapshots** (`indenture.marketdata`, `indenture.pricing.value_bond_from_snapshot`): Explicit per-data-type policies (`YIELD`, `CLEAN_PRICE`, `DIRTY_PRICE`, `DISCOUNT_FACTOR`), `ACCEPT` / `WARN` / `REJECT` decisions with reason codes, instrument/currency/unit/staleness/future-timestamp/conflict/outlier checks without silent imputation or clipping, immutable SHA-256 `ValidatedMarketSnapshot` binding, and single-snapshot valuation isolation.
- **Adaptive Rounding Stability Certificate (ARSC)** (`indenture.pricing.certify_forward_price_stability`, `compare_arsc_against_references`): Outward-rounded rational re-enclosure across adaptive precision ladders (`50 -> 80 -> 120 -> 180 -> 256`) on the forward nominal periodic yield-to-price path (`STABLE` vs. explicit `ROUNDING_UNRESOLVED` at midpoint boundaries), plus fixed-precision vs. `>= 512`-digit oracle enclosure comparisons.
- **Bond risk analytics** (`indenture.risk`): Analytical Macaulay duration, modified duration, convexity, explicitly signed central finite-difference and 1 bp downward bump DV01/PV01, and repricing finite-difference convergence checks.
- **Separated demand elasticity & auction clearing** (`indenture.demand`): Orthogonal `estimation_mode` (`OBSERVED_PRICE_QUANTITY` vs. `ORDERBOOK_IMPLIED`) and `data_provenance` (`EMPIRICAL` vs. `SYNTHETIC_EXPERIMENT`), two-point midpoint arc elasticity, gated multi-point log-log OLS with comparability & endogeneity caveats, kernel-mapped reservation demand curves without spurious point derivatives at step jumps, yield-to-price chain-rule transformation, explicit `UNIFORM_PRICE` / `MULTIPLE_PRICE` auction clearing with Hamilton lot allocation, and seeded zero-float synthetic generators.
- **Canonical receipts & deterministic replay** (`indenture.receipts`, `indenture.replay`): Recursive pure-Python canonical JSON serialization, `canonical_output_decimal_str` for high-precision ARSC values, SHA-256 `calculation_hash` over normalized calculation payload + schema/engine/algorithm versions (isolated from `non_deterministic_metadata`), per-stage SHA-256 `stage_hashes` (`contract_hash`, `market_snapshot_hash`, `schedule_hash`, `cashflow_hash`, `valuation_hash`, `arsc_hash`, `verification_hash`), `INV-12` `BLOCKED_ROUNDING_UNRESOLVED` enforcement, and version-aware full-pipeline replay checking `trusted_digest` against tampering (`VERIFIED`, `MISMATCH`, `UNSUPPORTED_VERSION`).
- **Reproducible research & ablation suite (`indenture.research`, `indenture research run`):** Independent `Fraction`/`Context(prec=120)` oracle, frozen `development` (`20261205`) and `held_out` (`20261206`) scenario corpora, 11 single-factor and factorial C2D perturbations quantifying NIAD and clearing-price shifts (`H1`, `H2`), ARSC vs. fixed-precision `28/50/100/256` against `600`-digit oracle benchmarks (`H3`), synthetic isoelastic/yield-exponential/whale-stress demand recovery (`H4`), and `ABL-01`–`ABL-05` safeguard ablations (`H5`) published in [`reports/EXPERIMENT_RESULTS.md`](reports/EXPERIMENT_RESULTS.md).
- **Deterministic batch engine & scaling benchmarks (`indenture.batch`, `indenture.benchmark`, `indenture batch`, `indenture benchmark`):** Item-isolated sequential and `spawn` `ProcessPoolExecutor` batch pricing (`INV-11` exact parity, failed items emit no success receipts), per-worker `Decimal` context initialization, `MAX_BATCH_ITEMS=100,000` bounds, calibrated `DEFAULT_PARALLEL_THRESHOLD=250`, and reproducible cold/warm P50/P95/P99 latency, receipt/ARSC overhead, `1..10,000` scaling curves, and `cProfile` hotspot reports published in [`reports/BENCHMARK_RESULTS.md`](reports/BENCHMARK_RESULTS.md).
- **Offline 13-check evaluation showcase & sample fixtures (`indenture evaluate`, `make run`, `fixtures/`):** Executes all 13 `PRD §12.3` verification checks across 20 diverse bond term sheets (`211` cash-flow traces), clean/dirty reconciliation, price-to-yield round-trips, conformance & ARSC tie-break/midpoint guards, `VERIFIED`/`MISMATCH` receipt replay, both synthetic demand modes, `INV-11` seq/pool parity, and quick benchmarking in `~1.7s` internal showcase runtime (`~2.0s` warm `.venv` wall clock on `Darwin-27.2.0 arm64`, Python `3.12.13`) without network access.
- **Full CLI, FastAPI HTTP Adapter & Next.js Web Workbench:** Includes `indenture demand observed`, `indenture demand orderbook`, `indenture validate`, `price`, `replay`, `verify`, `batch` (including chunked bounded-memory NDJSON streaming `--lean --ndjson-out --chunk-size`), `benchmark`, `research run`, and `evaluate`, plus a thin FastAPI HTTP/OpenAPI adapter (`src/indenture/api/`, `/api/v1/*`, `/docs`) and an 8-route Next.js 15 / React 19 / TypeScript institutional web workbench (`web/`: `/`, `/workspace`, `/workspace/pricing`, `/workspace/demand`, `/workspace/verify`, `/workspace/batch`, `/workspace/research`, `/workspace/docs`) with zero browser-side financial math.
- **Production-grade CI, E2E, security, and release automation** via GitHub Actions (SHA-pinned third-party actions, least-privilege tokens, Ruff lint/format, `mypy --strict`, Python pytest suites across `3.12`/`3.13`/`3.14` with coverage, frontend TypeScript/ESLint/Vitest/Next build, Playwright Chromium live E2E workflow gate, `pip-audit`, `pnpm audit`, Dependabot, and version-tag distribution packaging).
- **Containerized build definition** (`Dockerfile`) and unified local/CI command runner (`Makefile`).

*(No deferred Release 1 features remain unimplemented; see [`docs/product/SCOPE_AND_LIMITATIONS.md`](docs/product/SCOPE_AND_LIMITATIONS.md) for explicit domain exclusions such as FRNs, callable bonds, and Release 1.1 enhancements.)*

---

## Architecture Overview

Indenture follows a **modular monolith** design with a pure, side-effect-free financial domain kernel decoupled from I/O adapters and experimental runners:

```text
Term Sheet / Market Snapshot JSON
        │
        ▼
┌───────────────────────────────┐
│  Schema & Validation Adapter  │  (Pydantic boundary models; rejects floats/NaN)
└───────────────┬───────────────┘
                ▼
┌───────────────────────────────┐
│ Canonical Contract & Snapshot │  (Immutable domain models + provenance)
└───────────────┬───────────────┘
                ▼
┌───────────────────────────────┐
│  Conventions, Schedule & CF   │  (Day counts, calendars, stubs, cash-flow ledger)
└───────────────┬───────────────┘
                ▼
┌───────────────────────────────┐
│   Decimal Valuation & ARSC    │  (Periodic yield pricing, solver, risk, intervals)
└───────┬───────────────┬───────┘
        │               │
        ▼               ▼
┌──────────────┐ ┌──────────────────────────┐
│   Receipts   │ │    Demand Analytics      │
│  & Replay    │ │ (Observed vs. Orderbook) │
└──────────────┘ └──────────────────────────┘
```

See [`docs/architecture/README.md`](docs/architecture/README.md) for module boundaries and dependency direction rules.

---

## Technology Stack

| Layer | Choice | Status |
|---|---|---|
| Language | Python `>=3.12,<3.15` (baseline `3.12`) | Active |
| Packaging & Lockfile | `uv` (`uv.lock`) + `hatchling` | Active |
| Boundary Validation & API | `pydantic` (`>=2.10,<3.0`), `fastapi`, `uvicorn` | Locked (Strict JSON & HTTP Adapter) |
| Web Frontend | Next.js 15, React 19, TypeScript, Tailwind CSS, Vitest, Playwright | Active (`web/`) |
| Numerical Core | Python stdlib `decimal.Decimal` & `fractions.Fraction` | Active (Conventions, Cash Flows, Pricer, Solver, Risk, ARSC, Demand, Receipts, Replay) |
| Linting & Formatting | `ruff` | Active |
| Static Type Checking | `mypy --strict` | Active |
| Testing & Verification | `pytest`, `pytest-cov`, `hypothesis` | Active |
| Security Auditing | `pip-audit`, Ruff `S` rules, Dependabot | Active |
| Containerization | Docker (`python:3.12-slim-bookworm`) | Active |

---

## Installation

### Prerequisites

- Python `3.12`, `3.13`, or `3.14` (`.python-version` pins `3.12`)
- [`uv`](https://docs.astral.sh/uv/) package manager

### Setup from Committed Lockfile

```bash
git clone https://github.com/Nithin1138/Indenture.git
cd Indenture
uv sync --locked --all-groups --no-editable
```

---

## Local Execution

Run the offline 13-check (`20`-bond, `PRD §12.3`) end-to-end evaluation showcase without external network access (`~1.7s` internal elapsed / `~2.0s–2.7s` warm process wall clock on `Darwin-27.2.0 arm64`, Python `3.12.13`; total duration varies with cold `uv` sync, container emulation, or separate full `make bench` [`~35s`] and `make test` [`~43s`] runs, while staying within the `180s` evaluation budget):

```bash
make run
# Equivalent direct command:
uv run --locked --no-editable indenture evaluate
```

Sample synthetic fixtures under [`fixtures/`](fixtures/README.md) can also exercise every CLI workflow directly:

```bash
uv run --locked --no-editable indenture price \
  --termsheet fixtures/bonds/regular_usd_5y.json \
  --market fixtures/market/regular_usd_yield.json \
  --as-of 2026-03-10T10:30:00+00:00 \
  --policy fixtures/policy/explicit_market_policy.json \
  --include-arsc --include-risk
uv run --locked --no-editable indenture demand observed --input fixtures/demand/observed_sample.json
uv run --locked --no-editable indenture demand orderbook \
  --termsheet fixtures/bonds/regular_usd_5y.json \
  --input fixtures/demand/orderbook_sample.json
```

Inspect CLI help and installed version metadata via:

```bash
uv run --locked --no-editable indenture --help
uv run --locked --no-editable indenture --version
```

### Local Web Workbench (FastAPI + Next.js)

*(Note: The Next.js workbench runs locally alongside the Python FastAPI adapter and is not publicly deployed or hosted inside `Dockerfile`.)*

Start the read/compute Python HTTP adapter and Next.js web application with one command (press `Ctrl+C` to stop both cleanly; override `API_PORT` / `WEB_PORT` if `8000` / `3000` are in use):

```bash
make web
# Or with custom ports: make web API_PORT=18080 WEB_PORT=13080
```

Or run them separately in two terminals:

```bash
# Terminal 1 — FastAPI backend (port 8000)
uv run --locked --no-editable uvicorn indenture.api.app:app --host 127.0.0.1 --port 8000

# Terminal 2 — Web UI (port 3000, proxying /api/v1/* and /docs to 127.0.0.1:8000)
pnpm --dir web install --frozen-lockfile
pnpm --dir web build && pnpm --dir web start
```

Open `http://127.0.0.1:3000` for the Indenture workbench or `http://127.0.0.1:8000/docs` for OpenAPI / Swagger introspection.

### Docker Verification

*(Runs the Python engine `indenture evaluate` only; does not build or serve the Next.js frontend.)*

```bash
make docker-test
```

---

## Testing and Quality Checks

All CI quality gates map directly to `Makefile` targets using the locked environment:

```bash
make lint              # Ruff lint checks
make format-check      # Ruff formatting verification
make typecheck         # Static type checking (mypy --strict)
make test-unit         # Unit tests
make test-golden       # Golden numerical vector checks
make test-conformance  # Convention & calendar axiom checks
make test-integration  # CLI subprocess integration tests
make test-property     # Hypothesis property-based tests
make test-metamorphic  # Metamorphic round-trip & FD repricing tests
make test-numerical    # ARSC interval enclosure & tick stability tests
make test-demand         # Observed arc/OLS, order-book, auction & synthetic recovery tests
make test-replay         # Canonical receipt hashing & deterministic replay tests
make test-invariant      # All 12 named system invariants (INV-01 through INV-12)
make test-differential   # First-principles exact rational & 500-digit reference checks
make test-adversarial    # Oversized, malformed, type-confused & extreme boundary checks
make test-fault-injection # Controlled defect injection & mutant detection matrix
make test-regression     # Governance and layering regression tests
make test-research       # C2D, ARSC, demand recovery, ablation & CLI research tests
make test-concurrency    # Sequential vs process-pool INV-11 parity & error isolation tests
make test-benchmark      # Latency percentiles, scaling parity & cProfile harness tests
make test-api            # FastAPI OpenAPI & HTTP adapter endpoint tests
make bench               # Standard scaling benchmark (1..10,000; pass --include-100k for lean 100k)
make test                # Full deterministic suite + coverage XML/JUnit XML
make audit             # Dependency vulnerability scan (pip-audit)
make build             # Build wheel/sdist and run twine metadata checks
make check             # Run lint, format-check, typecheck, test, and build

# Frontend quality, Playwright E2E & security checks (web/):
pnpm --dir web exec playwright install chromium
pnpm --dir web typecheck && pnpm --dir web lint && pnpm --dir web test && pnpm --dir web build
pnpm --dir web test:e2e
pnpm --dir web audit --audit-level=moderate
```

Core tests run offline and exclude optional external-service tests (`-m "not external"`).

---

## Documentation & Research Links

- **Product & Research Specification:** [`docs/product/PRD.md`](docs/product/PRD.md)
- **Requirements Traceability Matrix:** [`docs/product/REQUIREMENTS_TRACEABILITY.md`](docs/product/REQUIREMENTS_TRACEABILITY.md)
- **Scope Freeze, Assumptions & Risk Register:** [`docs/product/SCOPE_AND_LIMITATIONS.md`](docs/product/SCOPE_AND_LIMITATIONS.md)
- **System Architecture:** [`docs/architecture/README.md`](docs/architecture/README.md) & [`docs/architecture/decisions/`](docs/architecture/decisions/README.md)
- **Financial Model & Math Spec:** [`MATHEMATICAL_SPECIFICATION.md`](docs/financial-model/MATHEMATICAL_SPECIFICATION.md), [`CONVENTION_MATRIX.md`](docs/financial-model/CONVENTION_MATRIX.md), [`TEST_VECTOR_PLAN.md`](docs/financial-model/TEST_VECTOR_PLAN.md)
- **Verification & Fault-Injection Report:** [`VERIFICATION_AND_FAULT_INJECTION.md`](docs/verification/VERIFICATION_AND_FAULT_INJECTION.md), [`INDEPENDENT_FINANCIAL_VALIDATION.md`](docs/verification/INDEPENDENT_FINANCIAL_VALIDATION.md), [`ACT_ACT_ICMA_VERIFICATION.md`](docs/verification/ACT_ACT_ICMA_VERIFICATION.md), [`STREAMING_MEMORY_VALIDATION.md`](docs/verification/STREAMING_MEMORY_VALIDATION.md), [`AI_DEVELOPMENT_TRANSPARENCY.md`](docs/verification/AI_DEVELOPMENT_TRANSPARENCY.md)
- **Research Charter & Methodology:** [`docs/research/RESEARCH.md`](docs/research/RESEARCH.md), [`H4_RESEARCH_REASSESSMENT.md`](docs/research/H4_RESEARCH_REASSESSMENT.md), [`DEMAND_ELASTICITY_STATISTICAL_VALIDATION.md`](docs/research/DEMAND_ELASTICITY_STATISTICAL_VALIDATION.md) & [`docs/research/README.md`](docs/research/README.md)
- **Engineering Defence & Benchmarks:** [`TECHNICAL_DEFENCE_PACKAGE.md`](docs/engineering/TECHNICAL_DEFENCE_PACKAGE.md), [`JAVA_ENGINEERING_DEFENCE.md`](docs/engineering/JAVA_ENGINEERING_DEFENCE.md), [`MULTI_WORKER_API_BENCHMARK.md`](docs/benchmarks/MULTI_WORKER_API_BENCHMARK.md)
- **Authoritative Technical Sources:** [`docs/research/SOURCES.md`](docs/research/SOURCES.md)
- **API & CLI Contract:** [`docs/api/README.md`](docs/api/README.md)
- **User Guide:** [`docs/user-guide/README.md`](docs/user-guide/README.md)
- **Datasets Governance:** [`datasets/README.md`](datasets/README.md)
- **Experiments Overview:** [`experiments/README.md`](experiments/README.md)
- **Reports Index:** [`reports/README.md`](reports/README.md)

---

## Known Limitations

- **Current implementation scope:** Current modules implement all Release 1 specifications including strict schemas, contract compiler, conventions/calendars/day counts, schedules ($O(1)$ pre-generation span guard), Decimal intervals/ARSC, trust gate, cash-flow/pricer/solver/risk, separated observed/order-book demand & CLI (`log_price_span` dispersion/zero-crossing CI gates, Student-$t$, HC3 jackknife SEs, SplitMix64 `B=1000` bootstrap CIs, Cook's-$D$), receipts/replay, reproducible C2D/ablation research (`H4` partially supported cleanly on wide synthetic books, flagging narrow noisy & whale stress), sequential/`spawn` batch orchestration, chunked NDJSON streaming (`56.61–59.16 MiB` flat kernel RSS across `2,000..100,000` records via `DiskBackedItemIdIndex` SQLite cache vs. `199.42 MiB` for `10k` JSON), `QuantLib 1.44` + `120`/`500`/`600`-digit differential tiers, multi-worker Uvicorn API scaling (`2,051 req/s` at `w=8, c=64`, `--include-api-matrix`), committed fixtures, `13`-check (`20`-bond) `make run` (`2.33s`), clean digest-pinned Docker execution (fresh GitHub clone `docker build --no-cache && docker run --rm`: **`8.49s` combined `<= 180s`** (`2.4s` build + `3.14s` run on `ce36aa6`/`d4f8933`, `--no-dev` `uid=999`; excludes `QuantLib` & UI)), one-command `make verify-release`, local FastAPI/Next.js workbench (`web/`, not publicly deployed), and [SUBMISSION.md](SUBMISSION.md). Validation passes across `210` offline `pytest` (`86.50%` branch coverage), `30/30` Vitest, `4/4` Playwright E2E (`4.9s`), direct CI `#47613686390` & Security `#47613686370` on `d4f8933`, and `0` vulnerabilities on `pip-audit` & `pnpm --dir web audit`.
- **Instrument scope (when implemented):** Release 1 targets fixed-rate bullet bonds and zero-coupon bonds under explicit conventions. Floating-rate notes, callable/putable bonds, inflation-linked bonds, and live market-data feeds are explicitly out of scope.
- **Analytical boundaries:** Synthetic order-book demand models are approximations and must never be conflated with empirical market demand. The SHA-256 receipt digest checks payload integrity relative to a trusted reference digest and does not constitute cryptographic non-repudiation.

---

## AI Usage & Engineering Accountability Statement

AI coding assistants are used during repository engineering, documentation structuring, and test design under strict human orchestration and deterministic verification gates. No generated specification, configuration, or code artifact is accepted without independent inspection and direct local execution of linters, static type checkers, tests, and package builds. Unverified performance claims, synthetic benchmarks, or unexecuted check results are strictly prohibited, and private agent coordination prompts and internal session logs are excluded from the public repository.

---

## License

Released under the [MIT License](LICENSE).
