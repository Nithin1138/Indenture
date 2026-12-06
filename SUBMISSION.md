# Indenture — Challenge Submission

- **Submission Header:** Problem 1 — High-Precision Bond Pricing Engine
- **Candidate Name:** Isunuri Veera Nithin
- **Institution & Roll Identifier:** VIT-AP University | 23BCE20064
- **GitHub Repository Link:** https://github.com/Nithin1138/Indenture
- **Target Commit Hash:** `8c4aadb3c1e5ca202b6cc0ef86c00f5e6052332e` *(frozen runtime SHA, `CI #47616285214`/`Security #47616285179` green; grade `main` `HEAD` for this doc sync, 0 code diff)*

## 1. Problem Definition

Bond pricing fails quietly when conventions—day counts (`ACT/ACT ICMA`, `ACT/ACT ISDA`, `30/360 US`, `30E/360`), unadjusted accrual versus adjusted payment dates, stubs, and settlement lags—are guessed or evaluated in `float64`. Those errors corrupt prices, yields, demand curves, and clearing levels. **Indenture** enforces strict contract parsing, exact `Decimal` pricing, interval proofs, tamper-evident receipts, and convention sensitivity for fixed-rate bullet and zero-coupon bonds.

## 2. Solution Approach with usecase

**Analyst Workflow:**
1. Parse term sheets and quotes; tokenize JSON numbers into `Decimal` and hash an immutable contract fingerprint.
2. Day-count and calendar registries build schedules honoring `discount_date_basis`, custom `holidays`, and $O(1)$ span checks.
3. Quotes pass an `ACCEPT`/`WARN`/`REJECT` trust gate before pricing, solving, `1 bp`-normalized `dv01_per_100`, and Adaptive Rounding Stability Certificates (`ARSC`).
4. Observed log-log regression (`Student-t` 95% intervals, leverage/outlier warnings, narrow-spread and zero-crossing CI flags) and stepwise order-book clearing stay strictly separated so noisy narrow spreads warn rather than fake precision.
5. Deterministic SHA-256 receipts enable offline replay.

**Decision Trade-off & Rationale:** Python `3.12+` was chosen over binary floats and JVM `BigDecimal` because JDK `BigDecimal` lacks stdlib `ln`/`exp` and trapped `Inexact`/`Overflow` flags for real-exponent discounting and outward intervals, whereas Python pairs stdlib `Fraction`, trapped `Decimal`, `Hypothesis`, and dev-only `QuantLib` inside one `uv.lock` runtime; inputs reject floats and ambiguous ties rather than guessing.

## 3. User Interface Design wherever applicable

Indenture provides an offline CLI (`validate`, `price`, `replay`, `verify`, `batch` `--lean --ndjson-out --chunk-size`, `benchmark` `--include-api-matrix`, `demand`, `research run`, `evaluate`) and a local 8-route Next.js workbench (`/workspace/{pricing,demand,verify,batch,research,docs}`) over FastAPI (`make web` runs both; raw JSON boundaries, stale-edit cancellation, CSV escaping). Failures omit receipts; `Dockerfile` runs Python only (`--no-dev`).

## 4. System Architecture & Technical Approach

Four AST-verified acyclic layers (`QuantLib` AST-banned from `src/`) separate **`prec=50` `ROUND_HALF_EVEN` production**, **`50..256`-digit outward `DecimalInterval` ARSC forward bounds**, safeguarded Newton-bisection solving (`1 + y/m > 0`), and Hamilton lot clearing. Canonical JSON (`_SAFE_ASCII_JSON_RE`) seals hashes; `spawn` pools isolate workers; SQLite `DiskBackedItemIdIndex` bounds NDJSON RAM.

## 5. Invariants, Concurrency & Edge Conditions

Twelve invariants (`INV-01`–`INV-12`) enforce determinism, complete schedules (`<= 2,400` periods / `73,050` days), single redemption, clean+accrued=dirty identity, monotonicity, sequential/pool parity, cross-chunk uniqueness, and blocked replay. Five precision tiers separate **`QuantLib 1.44` + `120`-digit oracle** (`180` DC vectors; `520` bonds `<= 1e-40` price/AI), **`500`-digit differential targets** (`<= 1e-28` YTM), and **`600`-digit ARSC truth** (`23` cases, `0` under-enclosures) from `50`/`50..256`-digit production, plus Excel `94.63436162` & ISDA vectors, **`15/15` scoped mutants (not exhaustive)**, DoS depth `>64`, symlink/`O_NOFOLLOW`, UTF-8 checks, and `make verify-release` (`210` pytest / `86.50%` branch cov, `30` Vitest, `4/4` E2E, `0` CVEs).

## 6. Empirical Benchmarks & Performance Metrics

Measured on `ce36aa6`/`d4f8933` (`Darwin-arm64`, 10 CPUs, Python `3.12.13`; `make run`: `2.33s`; fresh GitHub clone **`docker build --no-cache && docker run --rm`: `8.49s <= 180s` (`2.4s` build + `3.14s` Python `3.12.16` `uid=999` run)**):
- **Single-Bond (`5Y USD 30/360`):** P50 `1.593 ms` (`627.6 val/s`) with receipt; `0.781 ms` kernel-only; `2.304 ms` receipt+ARSC.
- **Batch & Streaming (`INV-11` PASS):** Break-even `N >= 250` (`159.83 ms` startup); `10k` full `1,504.4 val/s` (`2.47x`); `100k` lean `5,325.6 val/s` (`18.78s` vs. `51.40s`, `2.74x`). `/usr/bin/time -l` NDJSON RSS holds flat across `50x` scale (`56.61` -> `59.16 MiB` at `100k`, `248.62 MiB` input) vs. `199.42 MiB` (`10k` JSON).
- **Multi-Worker API (`0%` errs, `128/128` byte-equal):** `w=1` `467.5`, `w=4` `1,528.1` (`38.82 ms` P99), `w=8` `2,051.0 req/s`; `1,600` sustained `1,428.0 req/s` (`+32 KiB` RSS); invalid `422` `12,122 req/s`.
- **Sensitivity:** Swaps reach `76.00 bps` error and `1.8025`/100 stub delta.

## 7. Trade-Off Analysis & Scalability Limits

Release 1 omits FRNs, callables, curves, live feeds, and asymmetric signatures, paying ~2.9x receipt overhead for auditability. Top `cProfile` hotspots: `canonical_json_encode` (`15.60%`), `decimals.py:<genexpr>` (`6.86%`), `Decimal.exp` (`6.41%`). Monolithic `10k`-receipt batching hits `1,331,984 KiB` RSS (`--lean --ndjson-out` bounds RAM via `1 MiB` SQLite cache); `ACT/ACT ICMA` scales as $\Theta(P^2)$ up to `3.03s` at $P=2,400$.

## 8. AI Assistance Audit Log (Mandatory)

- **AI Tools Used:** Google Antigravity IDE (`Gemini`), **Anthropic `Claude`** (numeric JSON literals, `holidays`, `discount_date_basis`, `--lean` batch, Excel vector), and **OpenAI `ChatGPT`** (adversarial reviews).
- **Technical Diagnoses & Fixes:**
  1. **`ACT/ACT ICMA` exponent (`pricing/kernel.py`):** Initial code used `n_i + w_i`, breaking stub discounting; I diagnosed period mis-indexing against ICMA Rule 251 and fixed it using anchored `m * alpha_ICMA(settle, target_i)`.
  2. **NDJSON `seen_ids=None` (`cli.py`):** Streaming skipped cross-chunk deduplication to avoid $O(N)$ RAM; fixed via disk-backed SQLite unique index capped at `1 MiB` cache (`59.16 MiB` at `100k`).
  3. **Precision/CI fixes:** Fixed `MappingProxyType` pickling, `0.0001/h` DV01 scaling, UI floats, unary `-term` context leaks (`ctx.minus`), and 2-CPU Vitest cleanup/`requestAnimationFrame` races.
