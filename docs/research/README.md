# Research Methodology

> **Status:** Active & Implemented — Reproducible C2D, ARSC, demand-recovery, ablation, and performance/scaling runners (`indenture.research`, `indenture.benchmark`) implemented with frozen seeds (`20261205` / `20261206`) and independent ground truth; verified outputs published in [`reports/EXPERIMENT_RESULTS.md`](../../reports/EXPERIMENT_RESULTS.md) and [`reports/BENCHMARK_RESULTS.md`](../../reports/BENCHMARK_RESULTS.md).

Indenture investigates how contractual bond conventions, numerical rounding policies, and demand-estimation methodologies interact in an applied, reproducible computational-finance framework.

## Core Research Questions

- **RQ1 (Convention Sensitivity):** Under which bond structures and date/convention combinations do incorrect contractual assumptions materially change accrued interest, cash flows, and price?
- **RQ2 (Convention-to-Demand Propagation — C2D):** How do convention-induced price/yield perturbations propagate into investor reservation prices, cumulative demand curves, elasticity estimates, and clearing outcomes?
- **RQ3 (Adaptive Rounding Stability — ARSC):** Can adaptive interval evaluation certify quote-tick rounding stability at lower precision than a fixed maximum precision, and at what runtime overhead?
- **RQ4 (Demand Estimator Recovery):** Under what order-book conditions do two-point arc elasticity and multi-point estimators accurately recover known synthetic demand parameters or fail?
- **RQ5 (Verification Effectiveness):** Which verification components detect which classes of injected defects?

## Provenance Rules & Empirical Limitations

- Demand estimation (`OBSERVED_PRICE_QUANTITY` vs. `ORDERBOOK_IMPLIED`) and data provenance (`EMPIRICAL` vs. `SYNTHETIC_EXPERIMENT`) are tracked as separate fields and prominently labelled.
- Hypotheses are evaluated against independent ground-truth fixtures and fixed random seeds; null, negative, or partial findings are reported transparently (`H4` is classified **`PARTIALLY_SUPPORTED`** because recovery succeeds on clean wide-support synthetic distributions (`<= 0.04%` error) while exceeding `5%` distortion under whale-concentrated step books (`7.34%`) and failing completely on narrow noisy OLS).
- **Observed Demand Noise Sensitivity (`isoelastic_noisy_narrow`):** Under narrow price dispersion (`99.50`–`100.50`) with log-quantity noise (`0.04`), log-log OLS variance overwhelms signal, producing a **`114.93%` relative error with inverted positive elasticity (`+0.3733` vs. true `-2.5000`)** — demonstrating severe estimator unreliability outside clean wide-support regimes.
- **Concentrated Order-Book Step Cliff (`concentrated_whale_stress_book`):** Comparing a sparse whale-dominated discretization of $Q = 10^8 P^{-2.50}$ against smooth elasticity `-2.5000` demonstrates localized step cliffs distorting interval arc elasticity (`-2.6836`, `7.34%` relative diff over `[98, 104]`; up to `215.65%` over `[98, 100]`); empirical causal identification also remains limited by endogeneity and unobserved demand shifts.
- See [`RESEARCH.md`](RESEARCH.md), [`H4_RESEARCH_REASSESSMENT.md`](H4_RESEARCH_REASSESSMENT.md), [`DEMAND_ELASTICITY_STATISTICAL_VALIDATION.md`](DEMAND_ELASTICITY_STATISTICAL_VALIDATION.md), and [`SOURCES.md`](SOURCES.md) for full methodology, statistical diagnostics, and authoritative references.
