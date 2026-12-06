# Verification, Differential Reference, Adversarial, and Fault-Injection Report

**Product:** Indenture  
**Scope:** System Invariants (`INV-01`–`INV-12`), Independent Differential Oracles, Adversarial Input Hygiene, and Controlled Defect Injection  
**Status:** Active and offline-verified (`pytest -m "not external"`, Vitest, and Chromium Playwright E2E)

---

## 1. Named System Invariants Traceability (`INV-01`–`INV-12`)

Every named invariant defined in `docs/product/PRD.md` Section 14.2 maps directly to an executable test marked `@pytest.mark.invariant` and selected by `make test-invariant`:

| ID | Invariant Statement | Test Function | Location |
|---|---|---|---|
| `INV-01` | Fixed versioned inputs and config yield identical canonical output (isolated from non-deterministic metadata) | `test_replay_is_deterministic` | `tests/replay/test_receipts_and_replay.py` |
| `INV-02` | Every supported contractual coupon period is represented exactly once | `test_schedule_has_no_missing_or_duplicate_periods` | `tests/invariant/test_system_invariants.py` |
| `INV-03` | Bullet principal is redeemed exactly once at maturity | `test_bullet_principal_redeemed_once` | `tests/invariant/test_system_invariants.py` |
| `INV-04` | Dirty price equals clean price plus accrued interest under declared conventions and context | `test_clean_dirty_reconciliation` | `tests/invariant/test_system_invariants.py` |
| `INV-05` | For positive fixed cash flows, price strictly decreases as yield increases | `test_price_monotonic_in_yield` | `tests/invariant/test_system_invariants.py` |
| `INV-06` | Payment adjustment preserves unadjusted accrual boundaries across business-day rules | `test_schedule_date_adjustments` | `tests/invariant/test_system_invariants.py` |
| `INV-07` | Invalid or stale required market data cannot silently pass | `test_market_trust_gate_rejects_invalid_required_data` | `tests/unit/test_market_trust_gate.py` |
| `INV-08` | Precision and quote rounding follow the explicit declared policy only | `test_rounding_policy_is_explicit` | `tests/invariant/test_system_invariants.py` |
| `INV-09` | One valuation binds strictly to one immutable market snapshot | `test_valuation_binds_single_snapshot` | `tests/unit/test_market_trust_gate.py` |
| `INV-10` | Receipt/replay identity includes schema, engine, and all algorithm versions | `test_fingerprint_prevents_incompatible_replay` | `tests/replay/test_receipts_and_replay.py` |
| `INV-11` | Process-pool parallel execution matches sequential order and canonical outputs identically | `test_parallel_equals_sequential` | `tests/invariant/test_system_invariants.py` |
| `INV-12` | Verification mismatches and `ROUNDING_UNRESOLVED` ARSC outcomes block `VERIFIED` status | `test_verification_failure_blocks_verified_status` | `tests/replay/test_receipts_and_replay.py` |

---

## 2. Independent Differential Verification (`make test-differential`)

[`tests/differential/test_independent_reference.py`](../../tests/differential/test_independent_reference.py) implements independent first-principles calculators without importing `conventions`, `schedule`, `cashflows`, or `pricing.kernel`:

1. **Exact Rational Closed-Form Geometric Annuity & Zero-Coupon Reference (`fractions.Fraction`):**
   - Evaluates exact closed-form geometric series $100 \left(\frac{c}{m}\frac{1-(1+y/m)^{-N}}{y/m} + (1+y/m)^{-N}\right)$ across `freq` in `{1, 2, 4, 12}` and yields `{-0.02, 0, 0.05, 0.0725, 0.14}`, verifying differential agreement within `1e-42` and strict inclusion inside `ArscCertificate` intervals.
   - Evaluates exact rational zero-coupon discounting `(1 + y/m)^{-m*tau}`.
2. **Independent 500-Digit Schedule & Multi-Convention Differential Reference (`ACT/365F`, `ACT/360`, `30E/360`, `ACT/ACT ISDA`, `ACT/ACT ICMA`):**
   - Independently derives unadjusted coupon anchors, `FOLLOWING` weekend shifts, accrual fractions across leap boundaries, adjusted/unadjusted discounting under `Context(prec=500)`, solver inversion within `1e-28` (against quantized 500-digit oracle targets under explicit `1e-32` tolerances), modified-duration agreement within `1e-10`, and zero ARSC under-enclosures.

---

## 3. Adversarial Input & Extreme Boundary Suite (`make test-adversarial`)

[`tests/adversarial/test_malformed_and_extreme_inputs.py`](../../tests/adversarial/test_malformed_and_extreme_inputs.py) tests boundary resistance against:
- Oversized JSON files (`> 5 MiB` cap), 2000-level nested JSON (`RecursionError`), duplicate JSON keys, bare non-finite constants (`NaN`, `Infinity`, `-Infinity`), invalid UTF-8 bytes, non-object JSON roots, directories, live symlinks and dangling symlinks on `--out`, malformed `--policy` files, and empty `--trusted-digest ""`.
- Underscore/scientific strings, Arabic-Indic and fullwidth Unicode digits, 5000-digit integer strings, strict boolean rejection inside numeric/integer fields, missing required conventions, exact `UNKNOWN_FIELD_FORBIDDEN` enforcement, and mixed valid/invalid batch error isolation.
- Extreme financial regimes: 50-year monthly bond (`600` periods) with `10^15` face value under `+25.0` yield, `-1.9999999` near-singularity ARSC overflow recovery, `1e-12` tick rounding of tiny decimals (`1e-500`), and `> 4300`-digit `round_to_tick` integer-bound protection.

---

## 4. Controlled Fault-Injection Matrix & Survivor Analysis (`make test-fault-injection`)

[`tests/fault_injection/test_fault_injection_matrix.py`](../../tests/fault_injection/test_fault_injection_matrix.py) evaluates 14 controlled defect-contract probes (test-only copies verifying what each assertion discriminates), while [`tests/fault_injection/test_real_mutation_suite.py`](../../tests/fault_injection/test_real_mutation_suite.py) executes **real in-memory source/monkeypatch mutations (`M-01`–`M-15`) against live `src/indenture/` modules** (including AST constant swaps in `ActualActualISDA`, day-count `31/31` and ICMA frequency rules, single-period `FORWARD` schedule compilation, `INV-04` clean/dirty reconciliation, Newton solver path, custom `bump_size` 1 bp DV01 normalization, interval outward rounding, ARSC component gates, replay trust-gate and hash checks, fractional `1/3` auction lot scaling, float rejection, duplicate batch ID hashes, and canonical JSON key ordering).

| Defect ID | Subsystem | Injected Defect | Detected? |
|---|---|---|---|
| `D-01` | Day Count | `30_360_US_NASD` omits February end-of-month adjustment | Yes (`30/360` vs `33/360`) |
| `D-02` | Day Count | `ACT_ACT_ISDA` replaced silently with `ACT_365F` across leap year `2024` | Yes (`182/366` vs `182/365`) |
| `D-03` | Day Count | `ACT_365F` off-by-one inclusive endpoint bug (`+ 1` day) | Yes (`30/365` vs `31/365`) |
| `D-04` | Pricing | `ACT_ACT_ICMA` discounts to adjusted `payment_date` instead of unadjusted `accrual_end` | Yes (Jan 26 holiday trace check) |
| `D-05` | Schedule | Schedule leaks adjusted `payment_date` (`2029-01-29`) into next period `accrual_start` | Yes (contiguity invariant check) |
| `D-06` | Cash Flows | Bullet bond redeems principal twice instead of once at maturity | Yes (`INV-03` principal check) |
| `D-07` | Pricing | Clean price adds accrued interest instead of subtracting under explicit context | Yes (`INV-04` identity check) |
| `D-08` | Risk | Analytical/FD DV01 sign inverted for long bullet bond | Yes (`dv01_per_100 > 0` sign check) |
| `D-09` | Market Data | Trust gate accepts stale quote beyond `reject_max_age_seconds` | Yes (`INV-07` staleness guard) |
| `D-10` | Numerics | `round_to_tick` suffers intermediate `Context(prec=8)` rounding across tick midpoint | Yes (midpoint rational boundary) |
| `D-11` | ARSC | Fixed `prec=50` drops `+10^-60` tie-break (`100.0001` vs exact `100.0000` resolved at `prec=80`) | Yes (escalating ladder check) |
| `D-12` | Receipts | `calculation_hash` leaks `non_deterministic_metadata` | Yes (`INV-01` metadata isolation) |
| `D-13` | Replay | Mutant verifier ignores `BLOCKED_ROUNDING_UNRESOLVED` (`INV-12` bypass on identical hashes) | Yes (`INV-12` replay block) |
| `D-14` | Replay | Mutant verifier trusts untrusted receipt `algorithm_versions` header (`INV-10` bypass) | Yes (`UNSUPPORTED_VERSION` gate) |

- **Observed Detection Rate:** `14 / 14` controlled defect-contract probes (`test_fault_injection_matrix.py`) plus **`15 / 15` killed (`0` survivors) on the scoped live source mutation suite (`M-01`–`M-15` in `test_real_mutation_suite.py`)** targeting critical day-count, schedule, reconciliation, solver, DV01, interval, ARSC, replay, auction, float-rejection, batch-dedup, and canonicalization paths. *(Note: this is a targeted scoped mutation suite, not an exhaustive whole-codebase mutation coverage run across every helper line.)*
- **Documented Naive-Check Survivor & Scope Boundaries:** `test_documented_mutant_survivors_under_naive_checks` explicitly demonstrates two methodological limits:
  1. Checking `ACT_ACT_ISDA` exclusively inside a non-leap year lets mutant `D-02` (`ACT_365F` substitution) survive because both yield `181/365` — leap-year and cross-year vectors are mandatory.
  2. Par-at-coupon (`clean == 100`) is bounded to regular periods matching compounding frequency; asserting it globally inside a short-stub period fails even on clean unmutated code.

---

## 5. Independent Mathematical, Boundary & Complexity Audit

Direct code inspection and isolated script verification confirm:
- **DV01 Normalization (`risk/metrics.py`):** Central finite difference `(P(y - h) - P(y + h)) / 2 * (0.0001 / h)` scales consistently to 1 basis point across arbitrary positive bumps ($h \in [10^{-6}, 10^{-2}]$) with $O(h^2)$ convergence toward $-P'(y) \cdot 10^{-4}$ (`1.061e-5` at $h=10^{-2}$, `1.060e-7` at $10^{-3}$, `1.060e-9` at $10^{-4}$, `1.060e-11` at $10^{-5}$, `1.060e-13` at $10^{-6}$).
- **ARSC Precision Behavior (`pricing/arsc.py`):** Re-encloses the **forward periodic yield-to-price** expression (solver loop excluded) via outward-rounded `DecimalInterval` evaluation over `precision_ladder=(50, 80, 120, 180, 256)`, short-circuiting early at `prec=50` on interior bonds with zero under-enclosures vs. 600-digit references (`zero_under_enclosures=True`) and returning `ROUNDING_UNRESOLVED` (`INV-12`-blocked replay) on tick-midpoint straddles.
- **Schedule-Period Limits (`compiler/` & `schedule/compiler.py`):** Hard ceiling enforces `<= 73,050` days (`200` years) and `MAX_SCHEDULE_PERIODS = 2,400` post-stub periods (`2,400` monthly periods accepted; `2,401` rejected with `IndentureError`, with an $O(1)$ pre-generation month-span guard in `schedule/compiler.py`).
- **`ACT_ACT_ICMA` Complexity (`pricing/kernel.py` & `day_count/implementations.py`):** Because cumulative valuation evaluates `ActualActualICMA.fraction(settlement_date, u_k)` from scratch over `full_reference_grid` for each flow $k=1 \dots P$ (summing $k$ `Fraction` slices and hashing $P$-length `grid` tuples in `@lru_cache`), `ACT_ACT_ICMA` valuation scales empirically as **$\Theta(P^2)$** (`0.59 ms` at $P=20$, `8.98 ms` at $P=120$, `187.82 ms` at $P=600$, `762.11 ms` at $P=1200$, `3034.17 ms` at $P=2400$ monthly periods).

---

## 6. Companion Independent Validation Reports

- [`INDEPENDENT_FINANCIAL_VALIDATION.md`](INDEPENDENT_FINANCIAL_VALIDATION.md) — `QuantLib 1.44` + independent 120-digit `Fraction`/Decimal reference cross-check across `180` day-count vectors and `520` diverse bonds (`480` bullets + `40` ZCBs).
- [`ACT_ACT_ICMA_VERIFICATION.md`](ACT_ACT_ICMA_VERIFICATION.md) — Deep property & edge-case suite (`tests/property/test_act_act_icma_properties.py`) covering regular, short/long initial & final stubs, `EOM` + leap years, and `QuantLib` `ISMA` alignment.
- [`STREAMING_MEMORY_VALIDATION.md`](STREAMING_MEMORY_VALIDATION.md) — Kernel peak RSS measurements (`N=2,000..100,000`), within-chunk and cross-chunk duplicate `item_id` enforcement, error isolation, and atomic NDJSON stream parity.
- [`AI_DEVELOPMENT_TRANSPARENCY.md`](AI_DEVELOPMENT_TRANSPARENCY.md) — Complete engineering ledger of AI-assisted development, caught failure modes, and deterministic verification gates.
- **Independent Differential References (`120`-, `500`-, and `600`-Digit Tiers):**
  - `QuantLib 1.44` (`float64`) + **120-digit** `Fraction`/Decimal analytical oracle in [`test_quantlib_reference_suite.py`](../../tests/differential/test_quantlib_reference_suite.py) (`180` day-count vectors + `520` bonds; prices/AI `<= 1e-40` vs. oracle, `<= 1e-11` vs. QuantLib).
  - **500-digit** independent schedule & quantized target oracle in [`test_independent_reference.py`](../../tests/differential/test_independent_reference.py) (`<= 1e-32` prices, `<= 1e-28` solver).
  - **600-digit** ARSC boundary ground truth in [`arsc_study.py`](../../src/indenture/research/arsc_study.py) (`zero_under_enclosures=True` vs. escalating `50..256`-digit `DecimalInterval` certificates).

---

## 7. Complete Independent Reproducibility Runbook

External reviewers can reproduce every backend, frontend, QuantLib differential, E2E, streaming, benchmark, and container claim deterministically from the pinned lockfiles:

```bash
# 1. Full one-command release suite (Python tests w/ QuantLib + frontend + Playwright E2E + evaluate + Docker)
make verify-release

# 2. Standalone QuantLib + 120/500-digit differential & ACT/ACT ICMA property suites
uv sync --locked --all-groups --no-editable
uv run --locked --no-editable pytest -v tests/differential tests/property/test_act_act_icma_properties.py

# 3. Clean runtime Docker container verification (--no-dev excludes QuantLib & Node.js)
docker build --no-cache -t indenture:local .
docker run --rm indenture:local

# 4. Research + 100k batch scaling + multi-worker HTTP API scaling matrix
uv run --locked --no-editable indenture research run --out-dir experiments/output
uv run --locked --no-editable indenture benchmark --profile standard --include-100k --include-api-matrix --workers 4 --out-dir experiments/output
```
