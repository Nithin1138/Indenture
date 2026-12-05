# Indenture — Challenge Submission

- **Problem:** Problem 1 — High-Precision Bond Pricing Engine
- **Repository:** https://github.com/Nithin1138/Indenture (`main`)
- **Candidate / Roll Number:** `Isunuri Veera Nithin` / `23BCE20064`

## 1. Problem Definition

Fixed-income valuation fails when contractual conventions—day counts (`ACT/ACT ICMA`, `ACT/ACT ISDA`, `30/360 US`, `30E/360`), unadjusted accrual dates versus adjusted payments, stubs, settlement lags, and compounding bases—are silently defaulted inside opaque pricing calls. Downstream reservation prices and demand elasticity inherit these upstream errors. **Indenture** enforces strict contract interpretation, explicit `Decimal` numerics, SHA-256 receipts, deterministic concurrency, and Convention-to-Demand (C2D) research over Release 1 fixed-rate bullet and zero-coupon bonds.

## 2. Solution Approach with usecase

An analyst or institutional batch submits UTF-8 term sheets, market quotes, and explicit staleness/unit policies (`no hidden defaults`):
1. Strict Pydantic schemas reject binary `float`s, `NaN`/`Infinity`, unknown fields, and implicit defaults, compiling an immutable canonical contract (`convention_fingerprint`).
2. Frozen day-count and calendar registries compile unadjusted accrual schedules and adjusted payment dates.
3. Validated quotes gate through `ACCEPT`/`WARN`/`REJECT`, binding one SHA-256 snapshot to periodic pricing, safeguarded Newton-bisection yield solving, analytical/FD risk metrics, and optional Adaptive Rounding Stability Certificates (ARSC).
4. Orthogonal `OBSERVED_PRICE_QUANTITY` (arc/log-log OLS) and `ORDERBOOK_IMPLIED` (kernel mapping, stepwise cumulative curve, Hamilton clearing) pipelines label `SYNTHETIC_EXPERIMENT` vs. `EMPIRICAL` provenance explicitly.
5. Receipts seal canonical stage hashes for deterministic offline replay (`VERIFIED`, `MISMATCH`, `UNSUPPORTED_VERSION`).

## 3. User Interface Design wherever applicable

Indenture ships both an offline deterministic JSON CLI (`validate`, `price`, `replay`, `verify`, `batch`, `benchmark`, `demand observed`, `demand orderbook`, `research run`, `evaluate` in `~1.79s`) and a locally hosted 8-route institutional Next.js web workbench (`/workspace/{pricing,demand,verify,batch,research,docs}` with light/dark themes and zero client-side financial math) backed strictly by a FastAPI HTTP adapter (`src/indenture/api/`). The web UI is not publicly deployed or hosted by `Dockerfile`, which executes the Python engine only. Failed items emit typed errors and block receipts.

## 4. System Architecture & Technical Approach

Four layered packages enforce acyclic dependencies via AST regression tests:
- **Core Kernel (`domain`, `conventions`, `schedule`, `numerics`, `marketdata`, `cashflows`, `pricing`, `risk`, `demand`):** Explicit `Decimal` contexts from strings/ints (`prec=50`, `ROUND_HALF_EVEN`, trapped exceptions), outward-rounded rational intervals (`DecimalInterval`), exact Fraction tick rounding (`round_to_tick`), and adaptive precision escalation (`50..256`) distinguishing `STABLE` quotes from midpoint `ROUNDING_UNRESOLVED`.
- **Boundary Validation (`schema`, `compiler`):** Caps input bytes (`5 MiB`), exponents (`[-64, 64]`), and rejects duplicate keys.
- **Evidence & Batch (`receipts`, `replay`, `batch`):** Pure-Python canonical JSON (`_SAFE_ASCII_JSON_RE` fast-path) and `spawn` `ProcessPoolExecutor` initializing per-worker `Decimal` contexts.
- **Research & Benchmarks (`research`, `benchmark`):** Seeded C2D propagation (`110` runs), 600-digit oracle audits, and `ABL-01`–`ABL-05` ablations.

## 5. Invariants, Concurrency & Edge Conditions

All twelve invariants (`INV-01`–`INV-12`) carry regression tests (`180` backend tests, `89.70%` coverage) alongside first-principles `Fraction`/500-digit differential checks, `14/14` defect killers, `26` frontend Vitest tests, Playwright live E2E tests covering `12` workflows (`0` npm/Python audit advisories), and adversarial inputs (symlinks/`O_NOFOLLOW`, malformed UTF-8, extreme tenors/yields, `+10^-60` ties, and batch-isolated float failures). Spawned workers use primitive pickle-safe IPC and independent `Decimal` initialization (`INV-11` verified under poisoned parent `prec=4` contexts).

## 6. Empirical Benchmarks & Performance Metrics

Measured locally on Darwin-27.2.0 (`arm64`, 10 logical CPUs, Python `3.12.13`, `uv.lock`):
- **Single-Bond Warm Latency (`5Y USD 30/360`):** `0.448 ms` kernel-only (`2,233.2 val/s`), `1.224 ms` with SHA-256 receipt (`817.1 val/s`), `1.917 ms` with receipt + ARSC (`521.6 val/s`).
- **Spawn Batch Scaling (`1..10,000` mixed bonds, `4` workers):** Pool startup measures `132.91 ms`; empirical break-even occurs at `N >= 250` (`390.98 ms` seq vs. `270.45 ms` pool, `1.45x`), reaching `16,381.03 ms` seq (`610.5 val/s`) vs. `6,123.89 ms` pool (`1,632.9 val/s`, `2.67x`) at `N=10,000` with `INV-11` parity.
- **C2D Impact:** Convention swaps reached `76.00 bps` dirty price error, `0.060270` NIAD, and `0.8336` clearing delta; short-stub ablation (`ABL-02`) mispriced initial coupons by `1.8025` per `100`.

## 7. Trade-Off Analysis & Scalability Limits

Scope excludes FRNs, callables/putables, ex-coupon trading, live feeds, and cryptographic signatures (`SHA-256` proves integrity against trusted digests only). `cProfile` revealed `_encode_json_string` consumed `37.72%` self time; our exact-parity `_SAFE_ASCII_JSON_RE` fast-path cut it to `4.89%`, nearly doubling sequential throughput. Remaining 10x hotspots sit in schedule compilation and schema checks, suited to `convention_fingerprint`-keyed read-only caching; `MAX_BATCH_ITEMS=100,000` bounds memory. Digest-pinned `Dockerfile` (`python:3.12-slim-bookworm@sha256:44cf1793...`, `uv:0.11.13@sha256:841c8e6f...`) passes `make docker-test` (`~2.43s–2.53s` container evaluation, `python 3.12.16`, non-root).

## 8. AI Assistance Audit Log (Mandatory)

Claude/Antigravity coding and audit subagents drafted modules and reviews under strict human orchestration. Three concrete issues were caught and fixed through verification: (1) early Phase 1 `ACT_ACT_ICMA` stub discounting used `n_i + w_i`; independent review corrected it to anchored quasi-coupon sum `m * alpha_ICMA`; (2) passing `MappingProxyType` mappings to `spawn` workers broke pickling; replaced with primitive `_SerializedWorkItem` IPC; (3) Phase 12 benchmark fixtures omitted `SHORT_INITIAL` `BACKWARD` direction and failed validation cleanly once strengthened `succeeded_count == batch_size` assertions ran. All reported metrics come directly from executed runs.
