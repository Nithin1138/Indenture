# Scope Freeze, Assumptions, and Risk Register

**Status:** Release 1 Implemented (`v0.1.0`; Phase 0–13 Engine & Web Phases 0–9 Verified)  
**Date:** 2026-12-05  
**Product:** Indenture

---

## 1. Release 1 Frozen Scope

### In Scope (Release 1 Core)

1. **Instrument Types & Cum-Coupon Boundary:** Fixed-rate bullet bonds and zero-coupon bonds, quoted per 100 face value with explicit notional amount and currency. Release 1 is strictly **cum-coupon only** (ex-coupon rules are excluded).
2. **Coupon Frequencies & Schedules:** Annual (`1`), semiannual (`2`), quarterly (`4`), and monthly (`12`); forward/backward date generation; explicit EOM/roll conventions; short/long initial and final stubs; strict separation of unadjusted accrual dates and adjusted payment dates.
3. **Business-Day Rules & Calendars:** `FOLLOWING`, `MODIFIED_FOLLOWING`, and `PRECEDING` over named, versioned holiday calendars (explicitly labelling weekend-only calendars as such).
4. **Six Explicit Day-Count Conventions & Boundary Rules:**
   - `30_360_US_NASD` (exact February/EOM rule to be locked in Phase 1 `MATHEMATICAL_SPECIFICATION.md` before Phase 3 implementation)
   - `30E_360_EURO`
   - `ACT_360`
   - `ACT_365F`
   - `ACT_ACT_ISDA`
   - `ACT_ACT_ICMA` (requires explicit coupon frequency and nominal reference-period context; irregular stub notional-period rule to be locked in Phase 1; disallowed on zero-coupon bonds without an explicit notional reference frequency)
5. **Pricing, Yield Solver & Risk:** Nominal periodic-compounding yield model (`1 + y/m > 0`), accrued interest, clean/dirty price reconciliation, safeguarded Newton + bisection price-to-yield solver, Macaulay/modified duration, convexity, and explicitly signed DV01/PV01. For `yield_convention.time_basis`, direct `τ_i` discounting supports period-independent day counts (`30_360_US_NASD`, `30E_360_EURO`, `ACT_360`, `ACT_365F`, `ACT_ACT_ISDA`); any `ACT_ACT_ICMA` yield discounting requires explicit quasi-coupon period counting (`k + w`) locked in Phase 1 or explicit rejection.
6. **Market-Data Trust Gate:** Typed market snapshots with `ACCEPT`, `WARN`, and `REJECT` outcomes, explicit staleness/duplicate/conflict policies, and zero silent imputation.
7. **Demand Analytics:** Strictly separated `estimation_mode` (`OBSERVED_PRICE_QUANTITY` with two-point midpoint arc, gated multi-point log-log diagnostics, and yield-space chain-rule transformation; `ORDERBOOK_IMPLIED` with reservation yield to reservation price via the production kernel, stepwise cumulative demand curve, interval arc elasticity, and explicit `MULTIPLE_PRICE`/`UNIFORM_PRICE` auction simulation) and `data_provenance` (`EMPIRICAL` vs. `SYNTHETIC_EXPERIMENT`).
8. **Numerical Stability (ARSC):** Outward-rounded interval arithmetic applied strictly to the **forward periodic-compounding yield-to-price path** (excluding iterative inverse yield solving in Release 1), adaptive precision escalation up to a configured cap, and explicit `ROUNDING_UNRESOLVED` status when tick stability is not certified.
9. **Receipts & Replay:** Canonical JSON serialization, SHA-256 payload digest (integrity relative to a trusted reference digest, not cryptographic non-repudiation), stage hashes, and version-aware replay.
10. **Research, Verification, CLI & Packaging:** C2D perturbation and ablation framework, controlled manual fault-injection verification (`Phase 10`), deterministic sequential/process-pool batch execution, offline-capable `make run` (`<= 180s`), Docker build, and pinned `uv.lock`.

### Explicitly Out of Scope (Deferred / Non-Goals)

- **Release 1.1 Candidates:** Discount-curve pricing with log-linear interpolation (deliberately retained out of scope in Release 1 so yield-based pricing semantics remain unmixed and independently verified), fixed-rate amortizing bonds, ex-coupon rules after validated specification, additional day-count conventions (`30E_360_ISDA`, `ACT_365L`, `ACT_ACT_AFB`), and automated mutation-testing tooling (e.g., `mutmut`). The local FastAPI + Next.js/TypeScript web workbench is implemented and verified (`Web Phases 0–9`) strictly as a thin UI/HTTP adapter over the preserved Release 1 engine.
- **Future / Non-Goals:** Floating-rate notes, callable/putable bonds or embedded options, inflation-linked bonds, multi-currency FX curves, live market-data terminals/broker APIs, multi-tenant auth, and microservices/Kafka/Kubernetes infrastructure.

### Runtime & Dependency Freeze

- **Python compatibility:** `>=3.12,<3.15` in `pyproject.toml`, with Python `3.12` pinned as the deterministic baseline in `.python-version` and `Dockerfile`.
- **Container pinning:** `Dockerfile` pins both `python:3.12-slim-bookworm` (`@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64`) and `ghcr.io/astral-sh/uv:0.11.13` (`@sha256:841c8e6fe30a8b07b4478d12d0c608cba6de66102d29d65d1cc423af86051563`) and passes clean-container `make docker-test` as non-root `uid=999(indenture)`.
- **Packaging:** `uv` + `hatchling` + committed `uv.lock`.
- **Runtime dependency minimalism:** Financial math uses Python's standard library `decimal` module; runtime package dependencies in `pyproject.toml` are strictly limited to `pydantic>=2.10,<3.0`, `fastapi>=0.115,<1.0`, and `uvicorn>=0.34,<1.0`. Dev/test dependencies (`pytest`, `pytest-cov`, `hypothesis`, `httpx`, `QuantLib>=1.44,<2.0` [BSD-3-Clause], `ruff`, `mypy`, `pip-audit`, `twine`) remain strictly isolated in `[dependency-groups].dev` (`--no-dev` excludes `QuantLib` from the runtime Docker image and `src/indenture/` forbids importing it via AST regression checks).

---

## 2. Explicit Assumptions Register

With no external coordinator clarification channel active for this run, Indenture freezes the 10 open items from [`docs/product/PRD.md`](PRD.md#L2105-L2120) under explicit, documented design assumptions (`ASM-01`–`ASM-09`) and locks the hard submission cutoff (`ASM-10`) to **Sunday, 6 December 2026, 5:00 PM IST**:

| ID | PRD §20 Ref | Topic | Frozen Project Decision / Assumption | Confidence | Status |
|---|---|---|---|---|---|
| `ASM-01` | Q1 | Meaning of "price elasticity of demand" | Implement **both** separated modes (`OBSERVED_PRICE_QUANTITY` and `ORDERBOOK_IMPLIED`), never conflating mode with `data_provenance`. | High | Frozen |
| `ASM-02` | Q2 | Evaluation input data | Support unseen external JSON manifests and bundle >=20 deterministic offline fixtures tagged `SYNTHETIC_EXPERIMENT` in `make run`. | High | Frozen |
| `ASM-03` | Q3 | Input schema format | Use Indenture's typed JSON term-sheet, market-snapshot, and order-book schemas with string/integer decimals. | High | Frozen |
| `ASM-04` | Q4 | Instrument scope | Fixed-rate bullet and zero-coupon bonds (cum-coupon only) satisfy Release 1 core scope. | High | Frozen |
| `ASM-05` | Q5 | Market & convention scope | Support all 6 explicit day counts (`30_360_US_NASD`, `30E_360_EURO`, `ACT_360`, `ACT_365F`, `ACT_ACT_ISDA`, `ACT_ACT_ICMA`) plus an explicitly labelled Indian G-Sec example profile. | High | Frozen |
| `ASM-06` | Q6 | Yield convention | Nominal periodic compounding (`1 + y/m > 0`) with explicit compounding frequency and period-independent (or explicitly quasi-period-counted) time basis. | High | Frozen |
| `ASM-07` | Q7 | Throughput benchmark target | Report reproducible 1k/10k/100k batch P50/P95/P99 and throughput on a declared hardware/container environment without invented targets. | High | Frozen |
| `ASM-08` | Q8 | Runtime interface | Deterministic CLI + JSON batch execution (`make run` <= 180s); optional local web UI strictly secondary after Release 1 gates pass. | High | Frozen |
| `ASM-09` | Q9 | Independent reference oracle | Analytic closed-form derivations and independently verified reference vectors (+ optional test-only differential cross-check if compatible). | High | Frozen |
| `ASM-10` | Q10 | Submission cutoff date | **Hard cutoff: Sunday, 6 December 2026 at 17:00 IST (`2026-12-06T17:00:00+05:30`).** No post-cutoff commits to `main`. | Confirmed | Locked |

---

## 3. Initial Risk Register (`R-01`–`R-20`)

| ID | Risk | Severity | Mitigation / Release Gate |
|---|---|---|---|
| `R-01` | Wrong interpretation of day-count variant | Critical | Explicit named variants, independent vectors, boundary tests |
| `R-02` | `ACT_ACT_ICMA` implemented without reference schedule | Critical | Context-required interface; reject missing reference periods |
| `R-03` | Schedule generator confuses unadjusted vs. adjusted dates | Critical | Store both separately (`INV-06`); schedule golden tests |
| `R-04` | Yield formula applied outside its valid convention/domain | Critical | Named yield convention; enforce `1 + y/m > 0` |
| `R-05` | Irregular coupon stubs priced using regular coupon shorthand | Critical | Period-specific accrual fraction per cash flow |
| `R-06` | Missing or stale market data silently imputed | Critical | Trust gate `ACCEPT`/`WARN`/`REJECT` (`INV-07`) |
| `R-07` | ARSC overclaims model/economic correctness | High | Explicit scope text on certificate; forward-path numerical-only boundary |
| `R-08` | Interval transcendental enclosure under-encloses exact result | High | Outward expansion tests + higher-precision reference checks |
| `R-09` | Synthetic order-book orders presented as empirical demand | Critical | Orthogonal `estimation_mode` + `data_provenance` fields (`SYNTHETIC_EXPERIMENT`) |
| `R-10` | Elasticity observations pooled across non-comparable bonds | High | Comparability checks + explicit diagnostic warnings |
| `R-11` | Auction clearing rule hardcoded without contract basis | High | Explicit `MULTIPLE_PRICE`/`UNIFORM_PRICE` config; reject incomplete rules |
| `R-12` | SHA-256 receipt hash claimed as cryptographic authenticity | High | Document trusted-digest integrity limitation in docs & `SECURITY.md` |
| `R-13` | Reference fixtures lack independence from production code | Critical | Analytic derivations + independently verified external vectors |
| `R-14` | Multiprocessing introduces nondeterminism or context leakage | High | Worker `Decimal` context initialization + `INV-11` parity tests |
| `R-15` | Clean container build or `make run` exceeds 180 seconds | High | Minimal runtime deps, `uv.lock`, clean-container timing gate |
| `R-16` | Over-scoping compromises Release 1 core correctness | Critical | Strict Phase 0–13 gates; defer Release 1.1/UI until core green |
| `R-17` | Research hypotheses falsified or yield null effects | Medium | Report negative/null findings honestly; zero forced conclusions |
| `R-18` | AI assistance audit log incomplete or fabricated | Critical | Maintain real audit trail during Phases 1–13; never invent bugs |
| `R-19` | Python implementation choice vs. Java role context | High | Document Python rationale in `ADR-001`; maintain Java readiness separately |
| `R-20` | No access to real granular investor order-book data | High | Use reproducible synthetic books tagged `data_provenance = SYNTHETIC_EXPERIMENT` |
