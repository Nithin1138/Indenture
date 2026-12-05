# Indenture — Challenge Submission

- **Submission Header:** Problem 1 — High-Precision Bond Pricing Engine
- **Candidate Name:** Isunuri Veera Nithin
- **Institution & Roll Identifier:** VIT-AP University | 23BCE20064
- **GitHub Repository Link:** https://github.com/Nithin1138/Indenture
- **Target Commit Hash:** `f16af6f2b3c13ca177b6567f490aea65f6f0d072` *(frozen code SHA; final docs commit on `main` has zero code diff)*

## 1. Problem Definition

Bond pricing fails quietly when conventions—day counts (`ACT/ACT ICMA`, `ACT/ACT ISDA`, `30/360 US`, `30E/360`), unadjusted accrual versus adjusted payment dates, stubs, and settlement lags—are guessed or evaluated in `float64`. Those errors corrupt prices, yields, demand curves, and clearing levels. **Indenture** enforces strict contract parsing, exact `Decimal` pricing, rounding interval proofs, tamper-evident receipts, and convention-sensitivity experiments for fixed-rate bullet and zero-coupon bonds.

## 2. Solution Approach with usecase

**Analyst Workflow:**
1. Submit term sheets and quotes; schemas tokenize JSON numbers into `Decimal` and hash an immutable contract fingerprint.
2. Day-count and calendar registries build schedules honoring `discount_date_basis`.
3. Quotes pass an `ACCEPT`/`WARN`/`REJECT` trust gate before pricing, solving, `1 bp`-normalized `dv01_per_100` risk, and Adaptive Rounding Stability Certificates (`ARSC`, forward periodic interval bounds preventing tick-midpoint ambiguity).
4. Separate pipelines model observed elasticity vs. order-book clearing (Hamilton lot allocation), keeping synthetic runs isolated (`H4` confirmed `PARTIALLY_SUPPORTED`: clean recovery `<=0.04%` error, noisy narrow OLS `114.93%` inverted & whale stress `7.34%`).
5. Deterministic SHA-256 receipts enable offline replay.

**Decision Trade-off & Rationale:** Python with trapped `Decimal` was chosen over binary floats and Java verbosity for native base-10 rounding and rational verification; inputs reject floats, missing conventions, and ambiguous ties rather than guessing.

## 3. User Interface Design wherever applicable

Indenture ships an offline CLI (`validate`, `price`, `replay`, `verify`, `batch` `--lean --ndjson-out --chunk-size`, `benchmark`, `demand`, `research run`, `evaluate`) and a local 8-route Next.js workbench (`/workspace/{pricing,demand,verify,batch,research,docs}`) over FastAPI (`/api/v1/*`, raw JSON transport, stale-edit cancellation, safe CSV export). Failures omit receipts; `Dockerfile` runs only the Python engine.

## 4. System Architecture & Technical Approach

Four AST-verified acyclic layers combine rational day counts, periodic discounting `(1 + y/m)^(-m * alpha_ICMA)`, outward interval escalation (`50..256` digits), and stepwise clearing in frozen dataclasses under `Decimal(prec=50, ROUND_HALF_EVEN)`. A safeguarded Newton-bisection solver handles negative yields (`1 + y/m > 0`). Canonical JSON (`_SAFE_ASCII_JSON_RE`) seals stage hashes; `spawn` pools isolate worker contexts, and disk-backed `DiskBackedItemIdIndex` preserves `O(chunk_size)` RAM across NDJSON streams.

## 5. Invariants, Concurrency & Edge Conditions

Twelve invariants (`INV-01`–`INV-12`) enforce determinism, complete schedules (`<= 2,400` periods / `73,050` days), unique principal redemption, clean+accrued=dirty identity, yield monotonicity, sequential/pool batch parity with isolated item errors, cross-chunk uniqueness, and blocked replay on tampering/ties. Verification spans Excel `94.63436162` & ISDA `30U/360` vectors, `Fraction`/500-digit checks, **scoped live mutation suite (`15/15` targeted mutants killed, not whole-codebase exhaustive)**, JSON depth `>64` DoS, symlink/`O_NOFOLLOW`, malformed UTF-8, `+10^-60` ties (**`196` pytest / `87.93%` cov**, **`30` Vitest**, **`4/4` Playwright E2E**, `0` CVEs).

## 6. Empirical Benchmarks & Performance Metrics

Measured on `f16af6f` (`Darwin-27.2.0 arm64`, 10 CPUs, Python `3.12.13`, `uv.lock`, corpora `20261205`/`20261206`; Docker `uid=999` Python `3.12.16` `make docker-test`: `3.25s <= 180s`):
- **Single-Bond (`5Y USD 30/360`):** P50 `1.594 ms` / P95 `1.808 ms` / P99 `1.955 ms` (`627.5 val/s`) with receipt; `0.768 ms` kernel-only (`1,302.8 val/s`); `2.293 ms` receipt+ARSC (`436.1 val/s`).
- **Batch (`4` workers, `INV-11` PASS):** Startup `161.00 ms`, `N >= 250` break-even (`1.26x`); `10k` full `1,419.6 val/s` (`2.35x`); lean `10x`: `10k` (`5,136.3 val/s`, `2.63x`) to `100k` (`51.82s` seq / `1,929.8 val/s` vs. `20.09s` pool / `4,978.1 val/s`, `2.58x`).
- **HTTP API (`Uvicorn` loopback, `4,210.10 ms` CPU, `78,800 KiB` RSS):** Conc=8 `/valuations/price`: baseline `466.0 req/s` (`17.012 ms` P50 / `25.738 ms` P99), receipt+risk+ARSC `294.9 req/s` (`26.448 ms` P50), stale `422` `2,014.9 req/s` (`3.804 ms` P50), invalid `422` `5,572.8 req/s` (`1.400 ms` P50); 50-item batch `574.7 val/s` (`344.627 ms` P50).
- **Convention Sensitivity:** Swaps hit `76.00 bps` error, `0.060224` `NIAD`, and `1.8025`/100 stub delta.

## 7. Trade-Off Analysis & Scalability Limits

Release 1 trades breadth (excluding FRNs, callables, curves, live feeds, asymmetric signatures) and ~2.8x receipt overhead for auditability. Top `cProfile` hotspots are `canonical_json_encode` (`14.69%`), `_encode_json_string` (`9.61%`), `decimals.py:<genexpr>` (`6.43%`), and `Decimal.exp` (`6.11%`). Monolithic `10k`-receipt sweeps peak at `1,325,952 KiB` RSS; `--lean --ndjson-out` uses **`O(chunk_size)`** RAM via `DiskBackedItemIdIndex` (`<= 1 MiB` SQLite cache, `O(N)` disk); `ACT/ACT ICMA` discounting scales empirically as $\Theta(P^2)$ up to `3.03s` at $P=2,400$.

## 8. AI Assistance Audit Log (Mandatory)

- **AI Tools & Models:** Google Antigravity IDE multi-agent system (Google Gemini LLMs and coding/verification subagents), plus OpenAI ChatGPT external audits.
- **Independent Catches & Fixes:** (1) Differential review caught `ACT_ACT_ICMA` using `n_i + w_i` instead of `m * alpha_ICMA`; (2) `spawn` failed pickling `MappingProxyType`, fixed via `_SerializedWorkItem`; (3) audits caught unnormalized `dv01_per_100`, UI JSON float coercion, masked batch-benchmark keys (`50/50`), and NDJSON `seen_ids=None` bypassing cross-chunk uniqueness, resolved via `0.0001 / h`, `requestRawJson`, body-level HTTP assertions, and `DiskBackedItemIdIndex`.
