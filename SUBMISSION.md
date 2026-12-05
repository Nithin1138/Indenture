# Indenture — Challenge Submission

- **Problem:** Problem 1 — High-Precision Bond Pricing Engine
- **Repository:** https://github.com/Nithin1138/Indenture (`main`)
- **Frozen Code SHA:** `8d6a6d12d1d156c8f579d0fdd3160fb789d6277f` *(metadata/benchmarks committed sequentially above)*
- **Candidate / Institution / Roll Number:** `Isunuri Veera Nithin` / `VIT-AP University` / `23BCE20064`

## 1. Problem Definition

Fixed-income valuation fails when conventions—day counts (`ACT/ACT ICMA`, `ACT/ACT ISDA`, `30/360 US`, `30E/360`), unadjusted accrual dates versus adjusted payments, stubs, settlement lags, and compounding bases—are silently defaulted inside pricing calls. Downstream reservation prices and elasticity inherit those errors. **Indenture** enforces strict contract interpretation, `Decimal` numerics, SHA-256 receipts, deterministic concurrency, and Convention-to-Demand (`C2D`, measuring how convention changes shift prices and demand) research over Release 1 bullet and zero-coupon bonds.

## 2. Solution Approach with usecase

An analyst submits UTF-8 term sheets, market quotes, and explicit staleness/unit policies:
1. Strict schemas tokenize JSON numeric literals losslessly into `Decimal`, reject Python binary `float`s (`FLOAT_INPUT_FORBIDDEN`), `NaN`/`Infinity`, unknown fields, and silent convention defaults (warning when optional `schema_version`/`provenance` keys are omitted), compiling a canonical contract (`convention_fingerprint`).
2. Frozen day-count and calendar registries—plus inline `schedule.holidays`—compile accrual/payment dates, with explicit `discount_date_basis` (`ADJUSTED_PAYMENT_DATE` vs. `UNADJUSTED_ACCRUAL_DATE`).
3. Validated quotes gate through `ACCEPT`/`WARN`/`REJECT`, binding one SHA-256 snapshot to periodic pricing, Newton-bisection solving, risk metrics, and optional Adaptive Rounding Stability Certificates (`ARSC`, outward interval escalation across `50..256` digits).
4. Orthogonal `OBSERVED_PRICE_QUANTITY` (arc/OLS) and `ORDERBOOK_IMPLIED` (pricing-kernel curve plus largest-remainder **Hamilton lot allocation**) pipelines separate `SYNTHETIC_EXPERIMENT` and `EMPIRICAL` provenance.
5. Receipts seal canonical stage hashes for deterministic offline replay (`VERIFIED`, `MISMATCH`, `UNSUPPORTED_VERSION`).

## 3. User Interface Design wherever applicable

Indenture ships an offline CLI (`validate`, `price`, `replay`, `verify`, `batch` with `--lean --ndjson-out --chunk-size`, `benchmark`, `demand observed`, `demand orderbook`, `research run`, `evaluate`) and a local 8-route Next.js workbench (`/workspace/{pricing,demand,verify,batch,research,docs}`) backed by FastAPI (`src/indenture/api/`, zero browser math, request-version cancellation against mid-flight UI edits). The web UI runs locally only and is excluded from `Dockerfile`. Failed items return typed errors without receipts.

## 4. System Architecture & Technical Approach

Four layered packages enforce acyclic dependencies via AST tests:
- **Core Kernel (`domain`, `conventions`, `schedule`, `numerics`, `marketdata`, `cashflows`, `pricing`, `risk`, `demand`):** `Decimal` contexts (`prec=50`, `ROUND_HALF_EVEN`, trapped signals), outward intervals (`DecimalInterval`), `Fraction` tick rounding, and ARSC (`STABLE` vs. `ROUNDING_UNRESOLVED`).
- **Adapters (`json_boundary`, `schema`, `compiler`, `api`, `cli`):** Lossless JSON tokenization, `5 MiB` JSON / `512 MiB` chunked NDJSON stream bounds (`O(chunk_size)` RAM via `iter_batch_chunk_valuations`), and bounded exponents (`[-64, 64]`).
- **Evidence & Batch (`receipts`, `replay`, `batch`):** Pure-Python canonical JSON and `spawn` `ProcessPoolExecutor` initializing per-worker `Decimal` contexts (`INV-11` seq/pool parity).
- **Research & Benchmarks (`research`, `benchmark`):** Seeded `C2D` (`110` runs), `600`-digit oracle audits, and `ABL-01`–`ABL-05` ablations.

## 5. Invariants, Concurrency & Edge Conditions

All twelve invariants (`INV-01`–`INV-12`) carry regression tests (**`186` backend tests**, **`88.98%` coverage**; `13`-check offline evaluation across `20` term sheets) plus `Fraction`/500-digit differential checks, published Excel `PRICE=94.63436162` & ISDA `30U/360` vectors, `14/14` defect killers, **`28` Vitest tests**, CI-enforced Playwright E2E (`4` specs covering `12` workflows), `0` npm/Python advisories, and adversarial symlink/`O_NOFOLLOW`, malformed UTF-8, extreme yield, and `+10^-60` tie tests.

## 6. Empirical Benchmarks & Performance Metrics

Measured cleanly on frozen commit `8d6a6d1` (`Darwin-27.2.0` `arm64`, 10 logical CPUs, Python `3.12.13`, `uv.lock`):
- **Single-Bond Warm (`5Y USD 30/360`):** `0.460 ms` kernel-only (`2,174.9 val/s`), `1.244 ms` with receipt (`804.1 val/s`), `1.939 ms` with receipt + ARSC (`515.8 val/s`).
- **Batch Scaling (`4` workers, `INV-11` verified):** Startup `135.37 ms`, break-even `N >= 250` (`397.15 ms` seq vs. `273.59 ms` pool, `1.45x`); `N=10,000` full receipts (`17,824.66 ms` / `561.0 val/s` seq vs. `6,808.22 ms` / `1,468.8 val/s` pool, `2.62x`). **Apples-to-apples lean `10x`:** `N=10,000` (`5,399.17 ms` / `1,852.1 val/s` seq vs. `2,030.86 ms` / `4,924.0 val/s` pool, `2.66x`) to `N=100,000` (`51,111.18 ms` / `1,956.5 val/s` seq vs. `18,023.05 ms` / `5,548.5 val/s` pool, `2.84x`).
- **C2D Impact:** Convention swaps reached `76.00 bps` dirty shift, `0.060270` `NIAD` (Normalized Integrated Absolute Demand difference), and `0.8336` clearing delta; short-stub ablation (`ABL-02`) mispriced initial coupons by `1.8025` per `100`.

## 7. Trade-Off Analysis & Scalability Limits

Scope excludes FRNs, callables/putables, amortizers, ex-coupon trading, discount-curve valuation, live feeds, and cryptographic signatures. Top `cProfile` hotspots (`BENCHMARK_RESULTS.md`) are `canonical_json_encode` (`15.08%`), `decimals.py:<genexpr>` (`6.85%`), `Decimal.exp` (`6.48%`), and `isinstance` (`6.24%`). Monolithic full-receipt parity sweeps drove `1,488,880 KiB` peak RSS; `--lean --ndjson-out` omits `~51 KB` receipts to stream chunks in `O(chunk_size)` memory (`<= 100,000` items). Non-root `Dockerfile` passes `make docker-test` (`2697.54 ms`, `<=180s`).

## 8. AI Assistance Audit Log (Mandatory)

Subagents assisted under human verification. Four real defects were diagnosed and fixed: (1) early `ACT_ACT_ICMA` discounting used `n_i + w_i`, corrected to `m * alpha_ICMA`; (2) `MappingProxyType` broke `spawn` pickling, fixed with `_SerializedWorkItem`; (3) benchmark fixtures omitted `SHORT_INITIAL` `BACKWARD` direction until tests failed; (4) external testing found raw JSON numbers, omitted optional metadata, and in-flight pricing edits needed lossless JSON tokenization, request-version cancellation, and chunked NDJSON streaming. Metrics reflect executed commands.
