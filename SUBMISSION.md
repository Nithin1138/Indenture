# Indenture — Challenge Submission

- **Problem:** Problem 1 — High-Precision Bond Pricing Engine
- **Repository:** https://github.com/Nithin1138/Indenture (`main`; target commit SHA recorded on push before `2026-12-06T17:00+05:30`)
- **Candidate / Institute / Roll Number:** `Isunuri Veera Nithin` / `VIT` / `23BCE20064`

## 1. Problem Definition

Fixed-income valuation fails when conventions—day counts (`ACT/ACT ICMA`, `ACT/ACT ISDA`, `30/360 US`, `30E/360`), unadjusted accrual dates versus business-day-adjusted payments, stubs, settlement lags, and compounding bases—are silently defaulted inside pricing calls. Downstream reservation prices and elasticity inherit those errors. **Indenture** enforces strict contract interpretation, Python `Decimal` numerics, SHA-256 receipts, deterministic concurrency, and Convention-to-Demand (`C2D`, measuring how convention changes shift prices and auction demand) research over Release 1 bullet and zero-coupon bonds.

## 2. Solution Approach with usecase

An analyst submits UTF-8 term sheets, market quotes, and explicit staleness/unit policies:
1. Strict schemas tokenize raw JSON decimal numbers losslessly into `Decimal`, reject Python binary `float`s (`FLOAT_INPUT_FORBIDDEN`), `NaN`/`Infinity`, unknown fields, and silent convention defaults (emitting warnings if optional envelope keys `schema_version`/`provenance` are omitted), compiling an immutable canonical contract (`convention_fingerprint`).
2. Frozen day-count and calendar registries—plus optional inline `schedule.holidays`—compile accrual/payment dates, with explicit `discount_date_basis` (`ADJUSTED_PAYMENT_DATE` vs. `UNADJUSTED_ACCRUAL_DATE`).
3. Validated quotes gate through `ACCEPT`/`WARN`/`REJECT`, binding one SHA-256 snapshot to periodic pricing, safeguarded Newton-bisection yield solving, analytical/FD risk metrics, and optional Adaptive Rounding Stability Certificates (`ARSC`, outward-rounded interval escalation across `50..256` digits).
4. Orthogonal `OBSERVED_PRICE_QUANTITY` (arc/OLS) and `ORDERBOOK_IMPLIED` (pricing-kernel curve plus largest-remainder **Hamilton lot allocation**) pipelines label `SYNTHETIC_EXPERIMENT` vs. `EMPIRICAL` provenance explicitly.
5. Receipts seal canonical stage hashes for deterministic offline replay (`VERIFIED`, `MISMATCH`, `UNSUPPORTED_VERSION`).

## 3. User Interface Design wherever applicable

Indenture provides an offline deterministic CLI (`validate`, `price`, `replay`, `verify`, `batch` with `--lean` and streamed `--ndjson-out`, `benchmark`, `demand observed`, `demand orderbook`, `research run`, `evaluate`) and a local 8-route Next.js workbench (`/workspace/{pricing,demand,verify,batch,research,docs}`) backed by FastAPI (`src/indenture/api/`, zero client financial math). The web UI runs locally only and is excluded from `Dockerfile`. Failed items return typed errors without receipts.

## 4. System Architecture & Technical Approach

Four layered packages enforce acyclic dependencies via AST tests:
- **Core Kernel (`domain`, `conventions`, `schedule`, `numerics`, `marketdata`, `cashflows`, `pricing`, `risk`, `demand`):** Isolated `Decimal` contexts (`prec=50`, `ROUND_HALF_EVEN`, trapped signals), outward intervals (`DecimalInterval`), `Fraction` tick rounding, and ARSC (`STABLE` vs. `ROUNDING_UNRESOLVED`).
- **Adapters (`json_boundary`, `schema`, `compiler`, `api`, `cli`):** Lossless JSON tokenization, `5 MiB` file / `512 MiB` NDJSON stream bounds, and bounded exponents (`[-64, 64]`).
- **Evidence & Batch (`receipts`, `replay`, `batch`):** Pure-Python canonical JSON and `spawn` `ProcessPoolExecutor` initializing per-worker `Decimal` contexts (`INV-11` sequential/pool parity).
- **Research & Benchmarks (`research`, `benchmark`):** Seeded `C2D` (`110` runs), `600`-digit oracle audits, and `ABL-01`–`ABL-05` ablations.

## 5. Invariants, Concurrency & Edge Conditions

All twelve invariants (`INV-01`–`INV-12`) carry regression tests (**`186` backend tests**, **`89.40%` coverage**) alongside `Fraction`/500-digit differential checks, published Excel `PRICE=94.63436162` & ISDA `30U/360` golden vectors, `14/14` defect killers, `26` frontend Vitest tests, Playwright live E2E (`4` specs covering `12` workflows), `0` npm/Python audit advisories, and adversarial symlink/`O_NOFOLLOW`, malformed UTF-8, extreme yield, and `+10^-60` tie tests.

## 6. Empirical Benchmarks & Performance Metrics

Measured locally on `Darwin-27.2.0` (`arm64`, 10 logical CPUs, Python `3.12.13`, `uv.lock`):
- **Single-Bond Warm (`5Y USD 30/360`):** `0.457 ms` kernel-only (`2,188.9 val/s`), `1.254 ms` with receipt (`797.3 val/s`), `2.317 ms` with receipt + ARSC (`431.6 val/s`).
- **Batch Scaling (`4` workers, `INV-11` verified):** Startup `154.08 ms`, break-even `N >= 250` (`451.09 ms` seq vs. `303.94 ms` pool, `1.48x`); `N=10,000` full receipts (`16,824.22 ms` / `594.4 val/s` seq vs. `6,829.77 ms` / `1,464.2 val/s` pool, `2.46x`); `N=100,000` lean streamed (`55,258.32 ms` / `1,809.7 val/s` seq vs. `18,758.21 ms` / `5,331.0 val/s` pool, `2.95x`).
- **C2D Impact:** Convention swaps reached `76.00 bps` dirty price shift, `0.060270` `NIAD` (Normalized Integrated Absolute Demand difference), and `0.8336` clearing delta; short-stub ablation (`ABL-02`) mispriced initial coupons by `1.8025` per `100`.

## 7. Trade-Off Analysis & Scalability Limits

Scope excludes FRNs, callables/putables, ex-coupon trading, live feeds, and cryptographic signatures. In `reports/BENCHMARK_RESULTS.md`, top `cProfile` hotspots are `canonical_json_encode` (`15.26%`), `decimals.py:<genexpr>` (`6.82%`), `Decimal.exp` (`6.49%`), and `isinstance` (`6.21%`). Full `~51 KB` per-item receipts prioritize auditability; `--lean --ndjson-out` omits embedded receipts to stream up to `MAX_BATCH_ITEMS=100,000`. Digest-pinned non-root `Dockerfile` passes `make docker-test` (`<=180s`).

## 8. AI Assistance Audit Log (Mandatory)

Coding/audit subagents assisted under human verification. Four real defects were diagnosed and resolved: (1) early `ACT_ACT_ICMA` discounting used `n_i + w_i`; math review fixed it to anchored `m * alpha_ICMA`; (2) `MappingProxyType` broke `spawn` pickling, replaced with `_SerializedWorkItem`; (3) benchmark fixtures omitted `SHORT_INITIAL` `BACKWARD` direction until tests failed; (4) external testing exposed that rejecting raw JSON decimal numbers (`0.055`) and omitted optional `schema_version`/`provenance` bounced valid inputs, resolved via lossless JSON tokenization while keeping Python `float` rejection (`FLOAT_INPUT_FORBIDDEN`). Metrics reflect executed runs.
