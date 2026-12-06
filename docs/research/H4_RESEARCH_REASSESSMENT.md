# H4 Research Reassessment: Demand Estimator Recovery & Breakdown Regimes

> **Final H4 Verdict:** **`PARTIALLY_SUPPORTED`** (controlled wide-support synthetic recovery succeeds; noisy narrow-support OLS and whale-concentrated step-arc stress fail reliability bounds).

---

## 1. Hypothesis Statement, Estimator, and Ground Truth

- **Hypothesis (`H4`, [`RESEARCH.md`](RESEARCH.md)):** Demand parameter recovery degrades predictably under sparse price levels, narrow dispersion, high order concentration, rounding noise, and step discontinuities.
- **Estimators Evaluated:**
  - `estimate_log_log_elasticity` (`OBSERVED_PRICE_QUANTITY`) on seeded isoelastic and yield-exponential synthetic cohorts.
  - `compute_stepwise_arc_elasticity` (`ORDERBOOK_IMPLIED`) over a concentrated 3-order discrete order book discretizing smooth ground-truth $Q(P) = 10^8 P^{-2.50}$.
- **Explicit Pre-Evaluation Acceptance Criteria:**
  1. Noise-free wide-support isoelastic recovery error $\le 5\%$.
  2. Stress regimes demonstrate monotonic error increase above the clean baseline.
  3. Any regime exceeding $5\%$ relative error—or showing sign inversion or severe step-window instability—must be reported explicitly as unsupported for point-estimate deployment.

---

## 2. Observed Single-Seed Benchmark Results (`indenture research run`)

| Regime ID | Mode | True $\varepsilon$ | Estimated $\hat{\varepsilon}$ | Abs Rel Diff | Meets $\le 5\%$? |
|---|---|---:|---:|---:|:---:|
| `isoelastic_clean_wide` (`92..112`) | `OBSERVED_PRICE_QUANTITY` | `-2.5000` | `-2.5000` | `0.000000` (`0.00%`) | Pass |
| `yield_exponential_chain_rule` | `OBSERVED_PRICE_QUANTITY` | `-4.5012` | `-4.5028` | `0.000372` (`0.04%`) | Pass |
| `isoelastic_noisy_narrow` (`99.5..100.5`, noise `0.04`) | `OBSERVED_PRICE_QUANTITY` | `-2.5000` | `+0.3733` | `1.149320` (**`114.93%`**, sign flip) | **Fail** |
| `concentrated_whale_stress_book` (window `[98, 104]`) | `ORDERBOOK_IMPLIED` | `-2.5000` | `-2.6836` | `0.073432` (**`7.34%`**) | **Fail** |

---

## 3. Multi-Seed Stability & Concentration-Window Sensitivity

### 3.1 Independent 10-Seed OLS Sweep (`DEVELOPMENT_SEED + 200..209`, noise `= 0.04`)

| Price Dispersion Support | Min Rel Err | Median Rel Err | Max Rel Err | Student-$t$ / HC3 / Bootstrap 95% Coverage |
|---|---:|---:|---:|---|
| Wide (`92..112`, `n=6`) | `0.29%` | `1.33%` | `4.00%` | `10/10` |
| Narrow (`99.5..100.5`, `n=5`) | `17.65%` | `41.35%` | `111.07%` | `10/10` (wide CIs span sign flips) |

### 3.2 Concentrated Whale Step-Arc Window Sensitivity (Smooth Reference `-2.5000`)

Discretizing $Q(P)$ into three lumped orders at `[97.00, 98.50, 105.00]` creates severe localized cliff distortion depending solely on query endpoints:
- **Window `[98, 104]`:** `Q(98)=1038.51`, `Q(104)=885.17` $\rightarrow$ $\hat{\varepsilon}_{\text{arc}} = -2.6836$ (`7.34%` diff).
- **Window `[98, 100]`:** crosses the `98.50` whale cliff over a narrow denominator $\rightarrow$ $\hat{\varepsilon}_{\text{arc}} = -7.8913$ (**`215.65%`** diff).
- **Window `[99, 104]`:** lies on a flat step plateau (`885.17 -> 885.17`) $\rightarrow$ $\hat{\varepsilon}_{\text{arc}} = 0.0000$ (`100.00%` diff).

---

## 4. Honest Assessment & Usage Boundaries

- **Where Estimator Utility Holds:** Log-log OLS recovers true parameters reliably (`<= 4.00%` worst-case across 10 noisy wide-support seeds; `0.00%` clean) **only** when price dispersion $\Delta \ln P$ strongly exceeds log-quantity noise and confounding supply shifts are absent.
- **Where Estimator Fails:** Narrow price spreads under realistic observation noise produce catastrophic variance inflation and positive sign inversions (`+0.3733`, `114.93%`), while lumpy whale order books distort smooth elasticity benchmarks (`7.34%` to `215.65%`) whenever query intervals straddle or miss isolated step thresholds.
- **Active Consumer Protection (`log_price_span` & CI Sign Gate):** Observed regression now surfaces `log_price_span` ($\ln(P_{\max}/P_{\min})$) and emits `NARROW_PRICE_DISPERSION_WARNING` ($\text{span} < 0.05$) plus `UNIDENTIFIED_ELASTICITY_SIGN_WARNING` whenever the 95% Student-$t$ or HC3 CI straddles zero—flagging narrow-support failures (`ln(100.5/99.5) = 0.0100`, CIs crossing `0`) automatically instead of returning silent distorted slopes.
- **Classification:** **`H4` is `PARTIALLY_SUPPORTED`**, not universally validated, and `H4` outputs carry prominent warnings and wide Student-$t$/HC3/bootstrap bounds rather than point-estimate confidence.
