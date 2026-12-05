# Indenture — Challenge Submission

- **Problem:** Problem 1 — High-Precision Bond Pricing Engine
- **Repository:** https://github.com/Nithin1138/Indenture (`main`)
- **Candidate / Roll Number:** `[Candidate Full Name]` / `[College Roll Number]`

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

Indenture provides an offline deterministic JSON CLI (no fabricated GUI): `validate`, `price`, `replay`, `verify`, `batch`, `benchmark`, `demand observed`, `demand orderbook`, `research run`, and `evaluate` (`make run`), exercised by committed `fixtures/`. Failed items emit typed errors and block receipt creation. `evaluate` executes 20 mixed instruments, receipt/tamper replay, conformance checks, both demand modes, and quick benchmarking in `~1.7s` (`<= 180s` SLA).

## 4. System Architecture & Technical Approach

Four layered packages enforce acyclic dependencies via AST regression tests:
- **Core Kernel (`domain`, `conventions`, `schedule`, `numerics`, `marketdata`, `cashflows`, `pricing`, `risk`, `demand`):** Explicit `Decimal` contexts from strings/ints (`prec=50`, `ROUND_HALF_EVEN`, trapped exceptions), outward-rounded rational intervals (`DecimalInterval`), exact Fraction tick rounding (`round_to_tick`), and adaptive precision escalation (`50..256`) distinguishing `STABLE` quotes from midpoint `ROUNDING_UNRESOLVED`.
- **Boundary Validation (`schema`, `compiler`):** Caps input bytes (`5 MiB`), exponents (`[-64, 64]`), and rejects duplicate keys.
- **Evidence & Batch (`receipts`, `replay`, `batch`):** Pure-Python canonical JSON (`_SAFE_ASCII_JSON_RE` fast-path) and `spawn` `ProcessPoolExecutor` initializing per-worker `Decimal` contexts.
- **Research & Benchmarks (`research`, `benchmark`):** Seeded C2D propagation (`110` runs), 600-digit oracle audits, and `ABL-01`–`ABL-05` ablations.

## 5. Invariants, Concurrency & Edge Conditions

All twelve invariants (`INV-01`–`INV-12`) carry regression tests alongside first-principles `Fraction`/500-digit differential checks, `14/14` injected defect killers, and adversarial inputs (symlinks/`O_NOFOLLOW`, malformed UTF-8, extreme tenors/yields, `+10^-60` rounding ties, and batch-isolated float failures). Spawned workers use primitive pickle-safe payloads and independent `Decimal` initialization (`INV-11` verified under poisoned parent `prec=4`, `Inexact`-trapping contexts).

## 6. Empirical Benchmarks & Performance Metrics

Measured locally on Darwin-27.2.0 (`arm64`, 10 logical CPUs, Python `3.12.13`, `uv.lock`):
- **Single-Bond Warm Latency (`5Y USD 30/360`):** `0.448 ms` kernel-only (`2,233.2 val/s`), `1.224 ms` with SHA-256 receipt (`817.1 val/s`), `1.917 ms` with receipt + ARSC (`521.6 val/s`).
- **Spawn Batch Scaling (`1..10,000` mixed bonds, `4` workers):** Pool startup measures `132.91 ms`; empirical break-even occurs at `N >= 250` (`390.98 ms` seq vs. `270.45 ms` pool, `1.45x`), reaching `16,381.03 ms` seq (`610.5 val/s`) vs. `6,123.89 ms` pool (`1,632.9 val/s`, `2.67x`) at `N=10,000` with `INV-11` parity.
- **C2D Impact:** Convention swaps reached `76.00 bps` dirty price error, `0.060270` NIAD, and `0.8336` clearing delta; short-stub ablation (`ABL-02`) mispriced initial coupons by `1.8025` per `100`.

## 7. Trade-Off Analysis & Scalability Limits

Scope excludes FRNs, callables/putables, ex-coupon trading, live feeds, and cryptographic signatures (`SHA-256` proves integrity against trusted digests only). `cProfile` revealed `_encode_json_string` consumed `37.72%` self time; our exact-parity `_SAFE_ASCII_JSON_RE` fast-path cut it to `4.89%`, nearly doubling sequential throughput. Remaining 10x hotspots sit in schedule compilation and schema checks, suited to `convention_fingerprint`-keyed read-only caching; `MAX_BATCH_ITEMS=100,000` bounds memory. Local host lacked a running Docker daemon/registry TLS, leaving container timing for Docker-enabled environments.

## 8. AI Assistance Audit Log (Mandatory)

Claude/Antigravity coding and audit subagents drafted modules and reviews under strict human orchestration. Three concrete issues were caught and fixed through verification: (1) early Phase 1 `ACT_ACT_ICMA` stub discounting used `n_i + w_i`; independent review corrected it to anchored quasi-coupon sum `m * alpha_ICMA`; (2) passing `MappingProxyType` mappings to `spawn` workers broke pickling; replaced with primitive `_SerializedWorkItem` IPC; (3) Phase 12 benchmark fixtures omitted `SHORT_INITIAL` `BACKWARD` direction and failed validation cleanly once strengthened `succeeded_count == batch_size` assertions ran. All reported metrics come directly from executed runs.
