# Indenture — Research Experiments & Ablation Results

- **Engine Version:** `0.1.0`
- **Generator Version:** `1.0` (dev seed `20261205`, held-out seed `20261206`)
- **Environment:** Python `3.12.13` (`Darwin-arm64`)
- **Config Hash:** `sha256:498c1506ceb0757ff0e38e8d61bfb5afee36d84f1edc6e11e3d019a50bb36271`
- **Dataset Hash:** `sha256:48c6b3511fe7241c05a510612ccaf258563088b7d80c3c1b7edfb7fc668aef4c`

## 1. Hypotheses Verification Summary (`H1`-`H5`)

| ID | Status | Evidence Summary | Limitations / Null Qualifications |
|---|---|---|---|
| `H1` | **SUPPORTED** | irregular_median_dirty_error=0.099419, regular_median_dirty_error=0.016362, max_dirty_price_error_bps=76.00 | 18 structurally inconsistent perturbations and 19 identity NO_OP perturbations were excluded from evaluated error medians. |
| `H2` | **SUPPORTED** | single_factor_median_niad=0.003246, factorial_median_niad=0.025175, held_out_median_niad=0.005824, max_clearing_price_delta=0.8336 | 4/73 active evaluated runs showed step-absorbed NIAD=0; 19 identity NO_OP runs were excluded. |
| `H3` | **SUPPORTED** | zero_under_enclosures=True, interior_early_exit_rate=100.00%, prec28_mismatches=1, prec50_mismatches=1, median_runtime_ratio_vs_fixed256=0.59x | Covers forward periodic yield-to-price path only; solver loop excluded. |
| `H4` | **PARTIALLY_SUPPORTED** | clean_isoelastic_rel_err=0.000000, noisy_narrow_rel_err=1.1493 (sign_inverted), concentrated_stress_rel_diff=0.0734 | Clean recovery succeeds on unconfounded wide-support synthetic books (<=0.04% error), whereas noisy narrow OLS fails sharply (114.93% error, positive slope inversion) and whale-concentrated books exceed 5% error (7.34% step-arc distortion); empirical causal identification remains bounded by endogeneity. |
| `H5` | **SUPPORTED** | oracle_ok=True, leap_isda_vs_365f_detected=True, arsc_zero_under_enclosures=True, ablations_detected=5/5 (dev_scenarios=5). | Naive non-leap single-year ACT/ACT ISDA checks allow ACT/365F substitution (181/365) to survive unless cross-year leap vectors are explicitly tested. |

## 2. Convention-to-Demand (C2D) Propagation Summary (`RQ1`, `RQ2`)

- **Total Perturbation Runs:** `110` (`evaluated=73`, `structurally_rejected=18`, `step_absorbed_null_niad=4`)
- **Regular Median Dirty Price Error (per 100):** `0.016362`
- **Irregular / Boundary Median Dirty Price Error (per 100):** `0.099419`
- **Max Dirty Price Error (bps):** `76.00`
- **Single-Factor Median NIAD:** `0.003246`
- **Factorial Median NIAD:** `0.025175`
- **Held-Out Split Median NIAD:** `0.005824`
- **Max NIAD / Clearing Price Delta (per 100):** `0.060224` / `0.8336`

## 3. Adaptive Rounding Stability Certificate (ARSC) Evaluation (`RQ3`)

- **Reference Oracle Precision:** `600` digits
- **Evaluated Cases:** `23` (`zero_under_enclosures=True`)
- **Interior Early Exit Rate (`prec=50`):** `100.00%`
- **Boundary Unresolved Midpoints Detected:** `1`
- **Fixed-Precision Tick Mismatches:** `prec=28` -> `1`, `prec=50` -> `1`
- **Median Wall-Clock Runtime Ratio (`ARSC / fixed prec=256`):** `0.59x`

## 4. Synthetic Demand Estimator Recovery (`RQ4`)

| Regime ID | Mode | Provenance | True Elasticity | Estimated | Rel Error / Diff | Stress Level |
|---|---|---|---:|---:|---:|---:|
| `isoelastic_clean_wide` | `OBSERVED_PRICE_QUANTITY` | `SYNTHETIC_EXPERIMENT` | `-2.5000` | `-2.5000` | `0.000000` | `0` |
| `yield_exponential_chain_rule` | `OBSERVED_PRICE_QUANTITY` | `SYNTHETIC_EXPERIMENT` | `-4.5012` | `-4.5028` | `0.000372` | `0` |
| `isoelastic_noisy_narrow` | `OBSERVED_PRICE_QUANTITY` | `SYNTHETIC_EXPERIMENT` | `-2.5000` | `0.3733` | `1.149320` | `1` |
| `concentrated_whale_stress_book` | `ORDERBOOK_IMPLIED` | `SYNTHETIC_EXPERIMENT` | `-2.5000` | `-2.6836` | `0.073432` | `2` |

## 5. Component Ablation Matrix (`FR-RES-05`)

| Ablation ID | Removed Safeguard | Metric | Baseline | Ablated | Delta |
|---|---|---|---:|---:|---:|
| `ABL-01-CONVENTION-CONTEXT` | Explicit ACT/ACT ISDA leap-year day count (substituted ACT/365F) | `dirty_price_per_100` | `100.276976` | `100.276888` | `0.000087` |
| `ABL-02-STUB-HANDLING` | Stub-aware day-count coupon scaling (using naive c/freq shortcut) | `initial_stub_coupon_per_100` | `1.822514` | `3.625000` | `1.802486` |
| `ABL-03-ARSC-ADAPTIVE-PRECISION` | Adaptive precision escalation (using fixed prec=50) | `rounded_dirty_price_per_100` | `100.000000` | `100.000100` | `0.000100` |
| `ABL-04-KERNEL-YIELD-MAPPING` | Exact nonlinear pricing kernel for order limits (using 1st-order D_mod) | `max_reservation_price_error_per_100` | `0.000000` | `0.434437` | `0.434437` |
| `ABL-05-RECEIPT-VERSION-GATING` | Pinned algorithm_versions check during replay verification (INV-10) | `incompatible_replay_blocked_indicator` | `1.000000` | `0.000000` | `1.000000` |

