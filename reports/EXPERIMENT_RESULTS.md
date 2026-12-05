# Indenture — Research Experiments & Ablation Results

- **Engine Version:** `0.1.0`
- **Generator Version:** `1.0` (dev seed `20261205`, held-out seed `20261206`)
- **Environment:** Python `3.12.13` (`Darwin-arm64`)
- **Config Hash:** `sha256:498c1506ceb0757ff0e38e8d61bfb5afee36d84f1edc6e11e3d019a50bb36271`
- **Dataset Hash:** `sha256:48c6b3511fe7241c05a510612ccaf258563088b7d80c3c1b7edfb7fc668aef4c`

## 1. Hypotheses Verification Summary (`H1`-`H5`)

| ID | Status | Evidence Summary | Limitations / Null Qualifications |
|---|---|---|---|
| `H1` | **SUPPORTED** | irregular_median_dirty_error=0.040795, regular_median_dirty_error=0.003895, max_dirty_price_error_bps=76.00 | 18 structurally inconsistent perturbations (e.g. stub_rule=NONE on indivisible dates) were rejected before valuation rather than silently repriced. |
| `H2` | **SUPPORTED** | single_factor_median_niad=0.001362, factorial_median_niad=0.025328, held_out_median_niad=0.002955, max_clearing_price_delta=0.8336 | 23/92 evaluated runs showed NIAD=0 (6 settle_direct_t0 no-ops on T+0 scenarios and 17 absorbed by discrete grid step resolution). |
| `H3` | **SUPPORTED** | zero_under_enclosures=True, interior_early_exit_rate=100.00%, prec28_mismatches=1, prec50_mismatches=1, median_runtime_ratio_vs_fixed256=0.60x | Covers forward periodic yield-to-price path only; solver loop excluded. |
| `H4` | **SUPPORTED** | clean_isoelastic_rel_err=0.000000, noisy_narrow_rel_err=1.1493, concentrated_stress_rel_diff=1.4062 | Synthetic recovery validates estimator behavior on controlled distributions only; empirical causal identification remains limited by endogeneity and unobserved demand shifts. |
| `H5` | **SUPPORTED** | ABL-01 & ABL-02 demonstrate concrete leap-year and short-stub mispricing deltas alongside ABL-05 replay version gating. | Naive non-leap single-year ACT/ACT ISDA checks allow ACT/365F substitution (181/365) to survive unless cross-year leap vectors are explicitly tested. |

## 2. Convention-to-Demand (C2D) Propagation Summary (`RQ1`, `RQ2`)

- **Total Perturbation Runs:** `110` (`evaluated=92`, `structurally_rejected=18`, `step_absorbed_null_niad=23`)
- **Regular Median Dirty Price Error (per 100):** `0.003895`
- **Irregular / Boundary Median Dirty Price Error (per 100):** `0.040795`
- **Max Dirty Price Error (bps):** `76.00`
- **Single-Factor Median NIAD:** `0.001362`
- **Factorial Median NIAD:** `0.025328`
- **Held-Out Split Median NIAD:** `0.002955`
- **Max NIAD / Clearing Price Delta (per 100):** `0.060270` / `0.8336`

## 3. Adaptive Rounding Stability Certificate (ARSC) Evaluation (`RQ3`)

- **Reference Oracle Precision:** `600` digits
- **Evaluated Cases:** `13` (`zero_under_enclosures=True`)
- **Interior Early Exit Rate (`prec=50`):** `100.00%`
- **Boundary Unresolved Midpoints Detected:** `1`
- **Fixed-Precision Tick Mismatches:** `prec=28` -> `1`, `prec=50` -> `1`
- **Median Wall-Clock Runtime Ratio (`ARSC / fixed prec=256`):** `0.60x`

## 4. Synthetic Demand Estimator Recovery (`RQ4`)

| Regime ID | Mode | Provenance | True Elasticity | Estimated | Rel Error / Diff | Stress Level |
|---|---|---|---:|---:|---:|---:|
| `isoelastic_clean_wide` | `OBSERVED_PRICE_QUANTITY` | `SYNTHETIC_EXPERIMENT` | `-2.5000` | `-2.5000` | `0.000000` | `0` |
| `yield_exponential_chain_rule` | `OBSERVED_PRICE_QUANTITY` | `SYNTHETIC_EXPERIMENT` | `-4.5012` | `-4.5028` | `0.000372` | `0` |
| `isoelastic_noisy_narrow` | `OBSERVED_PRICE_QUANTITY` | `SYNTHETIC_EXPERIMENT` | `-2.5000` | `0.3733` | `1.149320` | `1` |
| `concentrated_whale_stress_book` | `ORDERBOOK_IMPLIED` | `SYNTHETIC_EXPERIMENT` | `-13.9913` | `-33.6667` | `1.406250` | `2` |

## 5. Component Ablation Matrix (`FR-RES-05`)

| Ablation ID | Removed Safeguard | Metric | Baseline | Ablated | Delta |
|---|---|---|---:|---:|---:|
| `ABL-01-CONVENTION-CONTEXT` | Explicit ACT/ACT ISDA leap-year day count (substituted ACT/365F) | `dirty_price_per_100` | `100.276976` | `100.276888` | `0.000087` |
| `ABL-02-STUB-HANDLING` | Stub-aware day-count coupon scaling (using naive c/freq shortcut) | `initial_stub_coupon_per_100` | `1.822514` | `3.625000` | `1.802486` |
| `ABL-03-ARSC-ADAPTIVE-PRECISION` | Adaptive precision escalation (using fixed prec=50) | `rounded_dirty_price_per_100` | `100.000000` | `100.000100` | `0.000100` |
| `ABL-04-KERNEL-YIELD-MAPPING` | Exact nonlinear pricing kernel for order limits (using 1st-order D_mod) | `max_reservation_price_error_per_100` | `0.000000` | `0.434437` | `0.434437` |
| `ABL-05-RECEIPT-VERSION-GATING` | Pinned algorithm_versions check during replay verification (INV-10) | `incompatible_replay_blocked_indicator` | `1.000000` | `0.000000` | `1.000000` |

