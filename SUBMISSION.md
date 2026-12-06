# Indenture — Challenge Submission

- **Submission Header:** Problem 1 — High-Precision Bond Pricing Engine
- **Candidate Name:** Isunuri Veera Nithin
- **Institution & Roll Identifier:** VIT-AP University | 23BCE20064
- **GitHub Repository Link:** https://github.com/Nithin1138/Indenture
- **Target Commit Hash:** `d00aae65ba198c657067b63a3b5779e326ba4628` *(frozen code SHA; final docs commit on `main` has zero code diff)*

## 1. Problem Definition

Bond pricing fails quietly when conventions—day counts (`ACT/ACT ICMA`, `ACT/ACT ISDA`, `30/360 US`, `30E/360`), unadjusted accrual versus adjusted payment dates, stubs, and settlement lags—are guessed or evaluated in `float64`. Those errors corrupt prices, yields, demand curves, and clearing levels. **Indenture** enforces strict contract parsing, exact `Decimal` pricing, rounding interval proofs, tamper-evident receipts, and convention-sensitivity experiments for fixed-rate bullet and zero-coupon bonds.

## 2. Solution Approach with usecase

**Analyst Workflow:**
1. Submit term sheets and quotes; schemas tokenize JSON numbers into `Decimal` and hash an immutable contract fingerprint.
2. Day-count and calendar registries build schedules honoring `discount_date_basis` with $O(1)$ month-span schedule-limit guarding.
3. Quotes pass an `ACCEPT`/`WARN`/`REJECT` trust gate before pricing, solving, `1 bp`-normalized `dv01_per_100` risk, and Adaptive Rounding Stability Certificates (`ARSC`, forward periodic interval bounds preventing tick-midpoint ambiguity).
4. Separate pipelines model observed elasticity (Student-$t$, HC3 robust SEs, SplitMix64 `B=1000` bootstrap CIs, Cook's-$D$) vs. order-book clearing (Hamilton lot allocation), keeping synthetic runs isolated (`H4` confirmed `PARTIALLY_SUPPORTED`: clean recovery `<=0.04%`, noisy narrow OLS `114.93%` inverted & whale stress `7.34%`).
5. Deterministic SHA-256 receipts enable offline replay.

**Decision Trade-off & Rationale:** Python with trapped `Decimal` was chosen over binary floats and Java verbosity for native base-10 rounding and rational verification; inputs reject floats, missing conventions, and ambiguous ties rather than guessing.

## 3. User Interface Design wherever applicable

Indenture ships an offline CLI (`validate`, `price`, `replay`, `verify`, `batch` `--lean --ndjson-out --chunk-size`, `benchmark`, `demand`, `research run`, `evaluate`) and a local 8-route Next.js workbench (`/workspace/{pricing,demand,verify,batch,research,docs}`) over FastAPI (`/api/v1/*`, raw JSON transport, stale-edit cancellation, safe CSV export). Failures omit receipts; `Dockerfile` runs only the Python engine (`--no-dev`).

## 4. System Architecture & Technical Approach

Four AST-verified acyclic layers (`QuantLib` AST-banned from `src/`) combine rational day counts, periodic discounting `(1 + y/m)^(-m * alpha_ICMA)`, outward interval escalation (`50..256` digits), and stepwise clearing in frozen dataclasses under `Decimal(prec=50, ROUND_HALF_EVEN)`. A safeguarded Newton-bisection solver handles negative yields (`1 + y/m > 0`). Canonical JSON (`_SAFE_ASCII_JSON_RE`) seals stage hashes; `spawn` pools isolate worker contexts, and disk-backed `DiskBackedItemIdIndex` bounds NDJSON host RSS to `O(chunk_size)`.

## 5. Invariants, Concurrency & Edge Conditions

Twelve invariants (`INV-01`–`INV-12`) enforce determinism, complete schedules (`<= 2,400` periods / `73,050` days), unique principal redemption, clean+accrued=dirty identity, yield monotonicity, sequential/pool batch parity with isolated item errors, cross-chunk uniqueness, and blocked replay on tampering/ties. Verification spans `QuantLib 1.44` differential suites (`180` day-count vectors; `520` diverse bonds vs. 120-digit oracle), Excel `94.63436162` & ISDA `30U/360` vectors, `ACT/ACT ICMA` properties, **scoped live mutation suite (`15/15` targeted mutants killed, not whole-codebase exhaustive)**, JSON depth `>64` DoS, symlink/`O_NOFOLLOW`, malformed UTF-8, and `+10^-60` ties (**`210` pytest / `86.63%` branch cov**, **`30` Vitest**, **`4/4` Playwright E2E**, `0` CVEs).

## 6. Empirical Benchmarks & Performance Metrics

Measured on `d00aae6` (`Darwin-27.2.0 arm64`, 10 CPUs, Python `3.12.13`, `uv.lock`; Docker `uid=999` Python `3.12.16`: `3.23s <= 180s`, `make run`: `2.25s`):
- **Single-Bond (`5Y USD 30/360`):** P50 `1.593 ms` / P95 `1.653 ms` (`627.6 val/s`) with receipt; `0.781 ms` kernel-only (`1,280.0 val/s`); `2.304 ms` receipt+ARSC (`434.1 val/s`).
- **Batch (`4` workers, `INV-11` PASS):** Startup `159.83 ms`, `N >= 250` break-even (`1.24x`); `10k` full `1,504.4 val/s` (`2.47x`); lean `10x`: `10k` (`5,247.6 val/s`, `2.70x`) to `100k` (`51.40s` seq / `1,945.5 val/s` vs. `18.78s` pool / `5,325.6 val/s`, `2.74x`). NDJSON streaming holds flat `57.7–59.8 MiB` RSS across `2k–30k` bonds.
- **Multi-Worker API (`Uvicorn` TCP, `0%` errors, `128/128` concurrent byte-equal):** `w=1` `467.5 req/s`, `w=4` `1,528.1 req/s` (`c=32`, `38.82 ms` P99), `w=8` `2,051.0 req/s` (`c=64`); `1,600` sustained reqs `1,428.0 req/s` (`+32 KiB` RSS); invalid `422` `12,122 req/s`, stale `422` `5,507 req/s`.
- **Convention Sensitivity:** Swaps hit `76.00 bps` error, `0.060224` `NIAD`, and `1.8025`/100 stub delta.

## 7. Trade-Off Analysis & Scalability Limits

Release 1 trades breadth (excluding FRNs, callables, curves, live feeds, asymmetric signatures) and ~2.9x receipt overhead for auditability. Top `cProfile` hotspots are `canonical_json_encode` (`15.60%`), `decimals.py:<genexpr>` (`6.86%`), and `Decimal.exp` (`6.41%`). Monolithic `10k`-receipt sweeps peak at `1,331,984 KiB` RSS; `--lean --ndjson-out` bounds RAM via `DiskBackedItemIdIndex`; `ACT/ACT ICMA` discounting scales empirically as $\Theta(P^2)$ up to `3.03s` at $P=2,400$.

## 8. AI Assistance Audit Log (Mandatory)

- **AI Tools & Models:** Google Antigravity IDE multi-agent system (Google Gemini LLMs and coding/verification subagents), plus OpenAI ChatGPT external audits.
- **Independent Catches & Fixes:** (1) Differential review caught `ACT_ACT_ICMA` using `n_i + w_i` instead of `m * alpha_ICMA`; (2) `spawn` failed pickling `MappingProxyType`, fixed via `_SerializedWorkItem`; (3) audits caught unnormalized `dv01_per_100`, UI float coercion, masked batch-benchmark keys, NDJSON `seen_ids=None` bypassing cross-chunk uniqueness (fixed via `DiskBackedItemIdIndex`), and unary `-term` ambient Decimal context leak in Student-$t$ inversion (fixed via explicit `ctx.minus`).
