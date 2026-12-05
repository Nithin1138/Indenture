# Indenture — Challenge Submission

- **Submission Header:** Problem 1 — High-Precision Bond Pricing Engine
- **Candidate Name:** Isunuri Veera Nithin
- **Institution & Roll Identifier:** VIT-AP University | 23BCE20064
- **GitHub Repository Link:** https://github.com/Nithin1138/Indenture
- **Target Commit Hash:** `6aa033817b71f8a0feae9bd86eaac87934f71344`

## 1. Problem Definition

Fixed-income valuation fails quietly when conventions—day counts (`ACT/ACT ICMA`, `ACT/ACT ISDA`, `30/360 US`, `30E/360`), unadjusted accrual versus adjusted payment dates, stubs, settlement lags, and compounding bases—are silently defaulted inside pricing calls or evaluated in binary `float64`. Downstream reservation prices, clearing levels, and elasticity inherit those errors. **Indenture** enforces strict contract interpretation, exact `Decimal` pricing, rounding stability certificates, cryptographic integrity receipts, and Convention-to-Demand (`C2D`) analytics for Release 1 bullet and zero-coupon bonds.

## 2. Solution Approach with usecase

**User Workflow:**
1. Submit UTF-8 term sheets, market quotes, and staleness policies; schemas tokenize JSON numbers losslessly into `Decimal` and compile an immutable canonical contract (`convention_fingerprint`).
2. Frozen day-count/calendar registries (plus inline `schedule.holidays`) build schedules respecting explicit `discount_date_basis`.
3. Quotes gate through `ACCEPT`/`WARN`/`REJECT`, binding one SHA-256 snapshot to periodic pricing, yield solving, risk metrics (`dv01_per_100` normalized to `1 bp`), and Adaptive Rounding Stability Certificates (`ARSC`).
4. Orthogonal `OBSERVED_PRICE_QUANTITY` (arc/OLS) and `ORDERBOOK_IMPLIED` (kernel curve + Hamilton lot allocation) pipelines isolate `EMPIRICAL` vs. `SYNTHETIC_EXPERIMENT` provenance.
5. SHA-256 receipts enable deterministic replay (`VERIFIED`, `MISMATCH`, `UNSUPPORTED_VERSION`).

**Decision Trade-off & Rationale:** Fail loudly instead of guessing—rejecting Python `float`s (`FLOAT_INPUT_FORBIDDEN`), missing conventions, or unresolved midpoint ties (`ROUNDING_UNRESOLVED`) sacrifices permissive ergonomics to prevent corrupt institutional valuations.

## 3. User Interface Design wherever applicable

Indenture ships an offline CLI (`validate`, `price`, `replay`, `verify`, `batch` `--lean --ndjson-out --chunk-size`, `benchmark`, `demand observed`, `demand orderbook`, `research run`, `evaluate`) and a local 8-route Next.js workbench (`/workspace/{pricing,demand,verify,batch,research,docs}`) over FastAPI (`/api/v1/*`, zero browser math, raw JSON `requestRawJson` boundary transport, `AbortController`/request-version invalidation, formula-safe CSV export). Failed calls return structured errors without receipts; headless `Dockerfile` runs only the Python engine (`make docker-test`).

## 4. System Architecture & Technical Approach

Four acyclic AST-verified layers formulate exact rational day counts, discounting `(1 + y/m)^(-m * alpha_ICMA)`, outward `DecimalInterval` `ARSC` escalation (`50..256`), and stepwise clearing using immutable frozen dataclasses and trapped `Decimal(prec=50, ROUND_HALF_EVEN)` contexts instead of IEEE floats. Safeguarded Newton-bisection handles negative yields (`1 + y/m > 0`). Pure-Python canonical JSON (`_SAFE_ASCII_JSON_RE`) seals stage hashes; `spawn` `ProcessPoolExecutor` initializes per-worker contexts (`INV-11`) while `5 MiB` JSON / `512 MiB` NDJSON chunk streams bound RAM.

## 5. Invariants, Concurrency & Edge Conditions

Twelve invariants (`INV-01`–`INV-12`) enforce determinism, zero missing/duplicate periods, unique bullet principal, clean+accrued=dirty identity, yield monotonicity, trust/rounding gating, `INV-11` sequential vs. pool parity with per-item error isolation, and `INV-12` blocked replay. Suites verify Excel (`PRICE=94.63436162`) and ISDA `30U/360` Jan-31/Feb-29/stub edges, `Fraction`/500-digit differential checks, `15/15` live AST/monkeypatch source mutants killed (`0` survivors), depth `>64` JSON DoS, symlink/`O_NOFOLLOW`, malformed UTF-8, `+10^-60` ties (`193` pytest / `89.11%` cov, `30` Vitest, `4/4` Playwright E2E, `0` CVEs).

## 6. Empirical Benchmarks & Performance Metrics

Measured on frozen SHA `6aa0338` (`Darwin-27.2.0` `arm64`, 10 CPUs, Python `3.12.13`, `uv.lock`, `4` workers, corpora `20261205`/`20261206`; non-root `uid=999` Python `3.12.16` `make docker-test`: `2.80s <= 180s`):
- **Single-Bond (`5Y USD 30/360`, warm):** `1.242 ms` P50 / `1.348 ms` P95 / `1.362 ms` P99 with receipt (`805.4 val/s`), `0.446 ms` P50 kernel-only (`2,242.6 val/s`), `1.921 ms` P50 receipt+ARSC (`520.5 val/s`).
- **Batch Scaling (`INV-11` PASS):** Startup `138.61 ms`, break-even `N >= 250` (`1.40x`); `N=10,000` full `1,508.5 val/s` (`2.51x`); lean `10x` scaling (`emit_receipt=OFF`): `N=10,000` (`5,357.8 val/s`, `2.76x`) to `N=100,000` (`50.70s` seq / `1,972.5 val/s` vs. `17.76s` pool / `5,632.2 val/s`, `2.86x`).
- **C2D:** `76.00 bps` max dirty error, `0.060270` max NIAD, `0.8336` clearing shift (`ABL-02` stub delta `1.8025`/100).

## 7. Trade-Off Analysis & Scalability Limits

Release 1 prioritizes deterministic auditability over breadth (excluding FRNs, callables/putables, amortizers, curves, live feeds, asymmetric signatures) and ~2.7x receipt serialization cost vs. kernel-only pricing. At scale, top `cProfile` frames are `canonical_json_encode` (`15.09%`), `decimals.py:<genexpr>` (`6.79%`), `Decimal.exp` (`6.49%`), and `isinstance` (`6.23%`), while monolithic `~51 KB` receipt sweeps peak at `1,488,752 KiB` RSS. Using `--lean --ndjson-out --chunk-size` yields `O(chunk_size)` RAM; next 10x speedup is fingerprint-keyed schedule caching across quote ticks.

## 8. AI Assistance Audit Log (Mandatory)

- **AI Engines / Tools:** Google Antigravity IDE multi-agent system (Gemini models with specialized coding/audit subagents) under human verification gates.
- **Defects Caught & Fixed:** (1) Early `ACT_ACT_ICMA` discounting used `n_i + w_i`, corrected to `m * alpha_ICMA` against first-principles DCF; (2) `MappingProxyType` dicts broke `spawn` pickling, fixed with `_SerializedWorkItem`; (3) benchmark fixtures omitted `SHORT_INITIAL` `BACKWARD` direction; (4) audit uncovered raw UI JSON float coercion, unnormalized `dv01_per_100`, and mid-flight UI staleness, fixed via `requestRawJson`, `0.0001 / h` normalization, and monotonic cancellation.
