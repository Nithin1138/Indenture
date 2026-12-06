# Demand Elasticity Statistical Validation

> **Status:** Implemented & Tested (`src/indenture/demand/observed/regression.py`, `tests/demand/test_observed_elasticity.py`)

---

## 1. Methodological Separation & Identification Boundary

Indenture enforces strict separation across estimation mode and data provenance:

1. **Observed Price-Quantity (`OBSERVED_PRICE_QUANTITY`):** Estimates two-point midpoint arc elasticity (`estimate_two_point_arc_elasticity`) or gated multi-point log-log OLS (`estimate_log_log_elasticity`: $\ln Q_i = \alpha + \varepsilon \ln P_i + u_i$). Estimates represent **conditional sample association**, never automatic causal demand elasticities, because equilibrium prices and quantities are jointly determined unless an exogenous supply instrument exists.
2. **Order-Book-Implied (`ORDERBOOK_IMPLIED`):** Maps investor reservation yields strictly through the bond-pricing kernel without linear duration approximation; cumulative demand $Q(P)$ is stepwise constant, so local interval arc elasticity is computed explicitly rather than non-existent derivatives.
3. **Synthetic Provenance (`SYNTHETIC_EXPERIMENT`):** Deterministic seeded generators in [`src/indenture/demand/synthetic.py`](../../src/indenture/demand/synthetic.py) tag every manifest and UI/API payload with `SYNTHETIC_EXPERIMENT`.

---

## 2. Implemented Statistical Inference & Small-Sample Controls

For gated log-log OLS ($\text{df} = n - 2$, eligibility gate $n \ge 5$, distinct prices $\ge 3$, $P_i, Q_i > 0$, $S_{xx} > 0$):

1. **Exact Student-$t$ 95% Confidence Intervals (`ci_95_lower_student_t`, `ci_95_upper_student_t`):** Inverts the exact Student-$t$ CDF for $\text{df} = n - 2$ directly in pure `Decimal(prec=50)` arithmetic (e.g., $t_{0.975, 3} = 3.1824463053$ vs. Normal `1.96`, preventing severe small-sample under-coverage).
2. **Heteroscedasticity-Robust HC3 Standard Errors (`elasticity_se_hc3`, `ci_95_lower_hc3_student_t`, `ci_95_upper_hc3_student_t`):** Implements MacKinnon–White / Long–Ervin HC3 jackknife-scaled variance $\frac{1}{S_{xx}^2}\sum_{i=1}^n (x_i - \bar{x})^2 \frac{\hat{e}_i^2}{(1 - h_i)^2}$ paired with $t_{0.975, n-2}$, suppressing HC3 with a typed warning if any $1 - h_i \le 10^{-24}$.
3. **Deterministic Pairs Bootstrap (`ci_95_lower_bootstrap`, `ci_95_upper_bootstrap`):** Draws $B = 1{,}000$ seeded resamples (`seed=20261205`) of $(x_i, z_i)$ pairs in pure `Decimal`, discarding collinear draws ($S_{xx}^* \le 10^{-24}$) and requiring $\ge 200$ surviving draws.
4. **Outlier & High-Leverage Diagnostics (`leverages`, `cooks_distances`, `influential_observation_ids`):** Flags high leverage ($h_i > 4/n$) and high Cook's Distance ($D_i > 4/n$ moderate warning; $D_i > 1$ severe `INFLUENTIAL_OBSERVATION_DETECTED` warning).
5. **Sample-Size & Identification Signal Warnings:** Emits `SMALL_SAMPLE_OLS_WARNING` whenever $n < 15$, `NARROW_PRICE_DISPERSION_WARNING` whenever $\text{log\_price\_span} = \ln(P_{\max}/P_{\min}) < 0.05$ (`S_xx` denominator instability), and `UNIDENTIFIED_ELASTICITY_SIGN_WARNING` whenever the 95% Student-$t$ or HC3 confidence interval spans zero (`ci_lower <= 0 <= ci_upper`), flagging sign-flip susceptibility directly on the API/CLI/UI payload. Zero/negative values never receive arbitrary $+1$ log offsets.

---

## 3. Empirical Coverage & Limitations

- Under $n \in \{5, 6\}$ isoelastic simulations with $\eta_i \sim \text{Triangular}(-0.04, 0.04)$ across 10 independent seeds (`DEVELOPMENT_SEED + 200..209`), Student-$t$, HC3-$t$, and pairs bootstrap CIs each covered true $\varepsilon = -2.50$ in **`10/10`** wide-support (`92..112`) and **`10/10`** narrow-support (`99.5..100.5`) seeds—even when narrow-support point estimates degraded to `41.35%` median / `111.07%` max error.
- **Remaining Limitations:** Small-$n$ bootstrap quantiles are discrete (`n=5` has at most $5^5$ unordered configurations); autocorrelation/serial correlation in time-ordered auctions is not adjusted by HC3; and observational endogeneity still prevents causal interpretation without external instruments.
