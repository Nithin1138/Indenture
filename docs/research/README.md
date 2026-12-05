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
- Hypotheses are evaluated against independent ground-truth fixtures and fixed random seeds; null or negative findings are reported transparently.
- **Observed Demand Noise Sensitivity (`isoelastic_noisy_narrow`):** Under narrow price dispersion (`99.50`–`100.50`) with log-quantity noise (`0.04`), log-log OLS variance amplifies relative to signal (reported dynamically with true `-2.50` baseline and relative error), demonstrating fragile slope estimation when price dispersion is small compared to demand noise.
- **Concentrated Order-Book Step Cliff (`concentrated_whale_stress_book`):** Comparing a sparse whale-dominated discretization of $Q = 10^8 P^{-2.50}$ against the exact smooth demand curve slope `-2.50` demonstrates how localized step thresholds distort interval arc elasticity relative to continuous demand assumptions; empirical causal identification also remains limited by endogeneity and unobserved demand shifts.
- See [`RESEARCH.md`](RESEARCH.md) for the full charter and [`SOURCES.md`](SOURCES.md) for authoritative references.
