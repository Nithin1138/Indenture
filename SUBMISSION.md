# Indenture — Challenge Submission

- **Submission Header:** Problem 1 — High-Precision Bond Pricing Engine
- **Candidate Name:** Isunuri Veera Nithin
- **Institution & Roll Identifier:** VIT-AP University | 23BCE20064
- **GitHub Repository Link:** https://github.com/Nithin1138/Indenture
- **Target Commit Hash:** `d4f8933a4ee790ff893ff56cc2b2e59548750f69` *(frozen code SHA, directly verified green on CI `#47613686390` & Security `#47613686370`; docs-only HEAD commit has zero code diff)*

## 1. Problem Definition

Bond pricing fails quietly when conventions—day counts (`ACT/ACT ICMA`, `ACT/ACT ISDA`, `30/360 US`, `30E/360`), unadjusted accrual versus adjusted payment dates, stubs, and settlement lags—are guessed or evaluated in `float64`. Those errors corrupt prices, yields, demand curves, and clearing levels. **Indenture** enforces strict contract parsing, exact `Decimal` pricing, interval proofs, tamper-evident receipts, and convention-sensitivity experiments for fixed-rate bullet and zero-coupon bonds.

## 2. Solution Approach with usecase

**Analyst Workflow:**
1. Parse term sheets and quotes; tokenize JSON numbers strictly into `Decimal` and hash an immutable contract fingerprint.
2. Day-count and calendar registries build schedules honoring `discount_date_basis` with $O(1)$ month-span limit guarding.
3. Quotes pass an `ACCEPT`/`WARN`/`REJECT` trust gate before pricing, YTM solving, `1 bp`-normalized `dv01_per_100`, and Adaptive Rounding Stability Certificates (`ARSC`).
4. Observed elasticity (Student-$t$, HC3 robust SEs, SplitMix64 `B=1000` bootstrap, Cook's-$D$, `log_price_span` dispersion/zero-crossing CI gates) and order-book clearing remain strictly separated; `H4` is `PARTIALLY_SUPPORTED` (`<=0.04%` clean vs. flagged `114.93%` noisy narrow OLS & `7.34%` whale stress).
5. Deterministic SHA-256 receipts enable offline replay.

**Decision Trade-off & Rationale:** Python `3.12+` was chosen over binary `float64` and JVM `BigDecimal` because JDK `BigDecimal` lacks stdlib arbitrary-precision `ln`/`exp` and trapped `Inexact`/`Overflow` flags for real-exponent discounting and outward intervals, whereas Python unifies stdlib `fractions.Fraction`, trapped base-10 `Decimal`, `Hypothesis`, and dev-only `QuantLib` inside one `uv.lock` runtime; inputs reject floats and ambiguous ties rather than guessing.

## 3. User Interface Design wherever applicable

Indenture ships an offline CLI (`validate`, `price`, `replay`, `verify`, `batch` `--lean --ndjson-out --chunk-size`, `benchmark` `--include-api-matrix`, `demand`, `research run`, `evaluate`) and a local 8-route Next.js workbench (`/workspace/{pricing,demand,verify,batch,research,docs}`) over FastAPI (`/api/v1/*`, lossless `requestRawJson`, stale-edit cancellation, CSV escaping). Failures omit receipts; `Dockerfile` runs only the Python engine (`--no-dev`).

## 4. System Architecture & Technical Approach

Four AST-verified acyclic layers (`QuantLib` AST-banned from `src/`) implement explicit precision tiers: **`prec=50` `ROUND_HALF_EVEN` production kernel**; **escalating `50..256`-digit outward `DecimalInterval` ARSC forward bounds**; safeguarded Newton-bisection solver (`1 + y/m > 0`); and Hamilton lot allocation. Canonical JSON (`_SAFE_ASCII_JSON_RE`) seals hashes; `spawn` pools isolate workers; SQLite `DiskBackedItemIdIndex` bounds NDJSON RAM.

## 5. Invariants, Concurrency & Edge Conditions

Twelve invariants (`INV-01`–`INV-12`) enforce determinism, complete schedules (`<= 2,400` periods / `73,050` days), single redemption, clean+accrued=dirty identity, monotonicity, sequential/pool parity, cross-chunk uniqueness, and blocked replay. Five-tier numerical verification separates **`QuantLib 1.44` + `120`-digit `Fraction`/Decimal oracle** (`180` DC vectors; `520` bonds `<= 1e-40` price/AI), **`500`-digit differential targets** (`<= 1e-28` YTM), and **`600`-digit ARSC ground truth** (`23` cases, `0` under-enclosures) from `50`/`50..256`-digit production, plus Excel/ISDA vectors, **`15/15` scoped live mutants killed (not exhaustive)**, DoS depth `>64`, symlink/`O_NOFOLLOW`, UTF-8 checks, and `make verify-release` (`210` pytest / `86.50%` branch cov, `30` Vitest, `4/4` Playwright E2E, `0` CVEs).

## 6. Empirical Benchmarks & Performance Metrics

Measured on `d4f8933`/`ce36aa6` (`Darwin-arm64`, 10 CPUs, Python `3.12.13`; `make run`: `2.33s`; clean `--no-dev` Docker `uid=999` Python `3.12.16`: `3.15s <= 180s`):
- **Single-Bond (`5Y USD 30/360`):** P50 `1.593 ms` (`627.6 val/s`) with receipt; `0.781 ms` kernel-only (`1,280.0 val/s`); `2.304 ms` receipt+ARSC.
- **Batch & Streaming (`INV-11` PASS):** Break-even `N >= 250` (`159.83 ms` startup); `10k` full `1,504.4 val/s` (`2.47x`); `100k` lean `5,325.6 val/s` (`18.78s` vs. `51.40s`, `2.74x`). `/usr/bin/time -l` NDJSON RSS holds flat across `50x` scale: **`56.61 MiB` (`2k`) -> `57.11 MiB` (`10k`) -> `57.94 MiB` (`30k`) -> `59.16 MiB` (`100k`, `248.62 MiB` input)** vs. **`199.42 MiB` (`10k` JSON)**.
- **Multi-Worker API (`Uvicorn` TCP, `0%` errs, `128/128` byte-equal):** `w=1` `467.5`, `w=4` `1,528.1` (`38.82 ms` P99), `w=8` `2,051.0 req/s`; `1,600` sustained `1,428.0 req/s` (`+32 KiB` RSS); stale `422` `5,507 req/s`, invalid `422` `12,122 req/s`.
- **Sensitivity:** Swaps reach `76.00 bps` error and `1.8025`/100 stub delta.

## 7. Trade-Off Analysis & Scalability Limits

Release 1 omits FRNs, callables, curves, live feeds, and asymmetric signatures, paying ~2.9x receipt overhead for auditability. Top `cProfile` hotspots: `canonical_json_encode` (`15.60%`), `decimals.py:<genexpr>` (`6.86%`), `Decimal.exp` (`6.41%`). Monolithic `10k`-receipt batching hits `1,331,984 KiB` RSS (`--lean --ndjson-out` avoids this via `1 MiB` SQLite cache); `ACT/ACT ICMA` discounting scales empirically as $\Theta(P^2)$ up to `3.03s` at $P=2,400$.

## 8. AI Assistance Audit Log (Mandatory)

- **AI Tools & Models:** Google Antigravity IDE multi-agent system (Google Gemini LLMs and subagents) plus OpenAI ChatGPT external audits.
- **Independent Catches & Fixes:** (1) `ACT_ACT_ICMA` formula bug (`n_i + w_i` vs `m * alpha_ICMA`); (2) `MappingProxyType` spawn pickling failure; (3) unnormalized `dv01_per_100`; (4) UI float coercion; (5) masked batch-benchmark payload mismatch; (6) NDJSON `seen_ids=None` fixed via `DiskBackedItemIdIndex`; (7) unary `-term` ambient Decimal context leak in Student-$t$ inversion; (8) Uvicorn `daemon=True` child-worker spawn crash caught via live matrix run.
