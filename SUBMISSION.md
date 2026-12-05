# Indenture — Challenge Submission

- **Submission Header:** Problem 1 — High-Precision Bond Pricing Engine
- **Candidate Name:** Isunuri Veera Nithin
- **Institution & Roll Identifier:** VIT-AP University | 23BCE20064
- **GitHub Repository Link:** https://github.com/Nithin1138/Indenture
- **Target Commit Hash:** `d2f13aba83fb7f1b5c239ea5cf1a33671e066903` *(frozen code SHA; final docs commit on `main` has zero code diff)*

## 1. Problem Definition

Bond pricing fails quietly when conventions—day counts (`ACT/ACT ICMA`, `ACT/ACT ISDA`, `30/360 US`, `30E/360`), unadjusted accrual versus adjusted payment dates, stubs, and settlement lags—are guessed or evaluated in `float64`. Those errors corrupt prices, yields, demand curves, and clearing levels. **Indenture** enforces strict contract parsing, exact `Decimal` valuation, rounding interval proofs, tamper-evident receipts, and convention-sensitivity experiments for fixed-rate bullet and zero-coupon bonds.

## 2. Solution Approach with usecase

**Analyst Workflow:**
1. Submit term sheets and quotes; schemas tokenize JSON numbers into `Decimal` and hash an immutable contract fingerprint.
2. Day-count and calendar registries build schedules honoring `discount_date_basis`.
3. Market data passes an `ACCEPT`/`WARN`/`REJECT` trust gate before pricing, solving, `1 bp`-normalized `dv01_per_100` risk, and Adaptive Rounding Stability Certificates (`ARSC`, interval bounds proving rounding avoids tick-midpoint ambiguity).
4. Separate pipelines model observed elasticity vs. order-book clearing (Hamilton lot allocation), isolating synthetic runs.
5. Deterministic SHA-256 receipts enable offline replay.

**Decision Trade-off & Rationale:** Python with trapped `Decimal` was chosen over binary floats and Java verbosity for native base-10 rounding and rational verification; inputs reject floats, missing conventions, and ambiguous ties rather than guessing.

## 3. User Interface Design wherever applicable

Indenture ships an offline CLI (`validate`, `price`, `replay`, `verify`, `batch` `--lean --ndjson-out --chunk-size`, `benchmark`, `demand`, `research run`, `evaluate`) and a local 8-route Next.js workbench (`/workspace/{pricing,demand,verify,batch,research,docs}`) over FastAPI (`/api/v1/*`, raw JSON string transport, stale-edit request cancellation, safe CSV export). Failures omit receipts; `Dockerfile` packages only the Python engine.

## 4. System Architecture & Technical Approach

Four AST-verified acyclic layers combine rational day counts, periodic discounting `(1 + y/m)^(-m * alpha_ICMA)`, outward interval escalation (`50..256` digits), and stepwise clearing in frozen dataclasses under `Decimal(prec=50, ROUND_HALF_EVEN)`. A safeguarded Newton-bisection solver handles negative yields (`1 + y/m > 0`). Canonical JSON (`_SAFE_ASCII_JSON_RE`) seals stage hashes; `spawn` pools isolate worker contexts (`DEFAULT_PARALLEL_THRESHOLD=250`).

## 5. Invariants, Concurrency & Edge Conditions

Twelve invariants (`INV-01`–`INV-12`) guarantee determinism, complete schedules, unique principal redemption, clean+accrued=dirty identity, yield monotonicity, sequential/pool batch parity with isolated item errors, and blocked replay on tampering or unresolved ties. Verification spans Excel `94.63436162` and ISDA `30U/360` Jan-31/Feb-29/stub vectors, `Fraction`/500-digit checks, **`15/15` live source mutants killed (`0` survivors)**, JSON depth `>64` DoS, symlink/`O_NOFOLLOW`, malformed UTF-8, `+10^-60` ties (**`194` pytest / `87.99%` cov**, **`30` Vitest**, **`4/4` Playwright E2E**, `0` CVEs).

## 6. Empirical Benchmarks & Performance Metrics

Measured on `d2f13ab` (`Darwin-27.2.0 arm64`, 10 CPUs, Python `3.12.13`, `uv.lock`, corpora `20261205`/`20261206`; Docker `uid=999` Python `3.12.16` `make docker-test`: `3.12s <= 180s`):
- **Single-Bond (`5Y USD 30/360`):** P50 `1.274 ms` / P95 `1.344 ms` / P99 `1.443 ms` (`784.7 val/s`) with receipt; `0.456 ms` kernel-only (`2,192.1 val/s`); `1.975 ms` receipt+ARSC (`506.4 val/s`).
- **Batch (`4` workers, `INV-11` PASS):** Startup `147.24 ms`, break-even `N >= 250` (`1.36x`); `10k` full `1,444.8 val/s` (`2.41x`); lean `10x`: `10k` (`5,281.2 val/s`, `2.72x`) to `100k` (`51.33s` seq / `1,948.1 val/s` vs. `18.59s` pool / `5,380.6 val/s`, `2.76x`).
- **HTTP API (`Uvicorn` loopback, `4,176.82 ms` CPU, `79,328 KiB` RSS):** Conc=8 `/valuations/price`: baseline `462.9 req/s` (`17.082 ms` P50 / `23.561 ms` P99), receipt+risk+ARSC `300.8 req/s` (`26.001 ms` P50), stale `422` `2,006.3 req/s` (`3.913 ms` P50), invalid `422` `5,463.2 req/s` (`1.412 ms` P50); 50-item batch `575.2 val/s` (`341.096 ms` P50).
- **Convention Sensitivity:** Swaps reached `76.00 bps` price error, `0.060270` normalized demand shift (`NIAD`), and `1.8025`/100 stub delta.

## 7. Trade-Off Analysis & Scalability Limits

Release 1 trades breadth (excluding FRNs, callables, curves, live feeds, asymmetric signatures) and ~2.8x receipt cost for auditability. Top `cProfile` hotspots are `canonical_json_encode` (`15.76%`), `decimals.py:<genexpr>` (`6.65%`), `Decimal.exp` (`6.40%`), and `isinstance` (`6.16%`). Monolithic `10k`-receipt runs peak at `1,326,336 KiB` RSS; `--lean --ndjson-out` uses **`O(chunk_size + N)`** host RAM (`O(chunk_size)` worker state + `O(N)` 32-byte item-ID hashes), with schedule caching next for 10x scale.

## 8. AI Assistance Audit Log (Mandatory)

- **AI Tools & Models:** Google Antigravity IDE multi-agent system (Google Gemini LLMs and coding/verification subagents), plus OpenAI ChatGPT for external review.
- **Independent Catches & Fixes:** (1) Differential checks caught `ACT_ACT_ICMA` summing `n_i + w_i` instead of `m * alpha_ICMA`; (2) `spawn` failed pickling `MappingProxyType`, resolved via `_SerializedWorkItem`; (3) audit caught unnormalized `dv01_per_100`, UI JSON float coercion, and mismatched batch-benchmark keys (`50/50` masked item failures), fixed via `0.0001 / h`, `requestRawJson`, and body-level benchmark assertions.
