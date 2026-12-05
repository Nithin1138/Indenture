# Research Methodology

> **Status:** Reproducible research suite (`indenture.research`, `indenture research run`) implemented with frozen development/held-out seeds (`20261205` / `20261206`) and independent analytical ground truth; verified outputs published in [`reports/EXPERIMENT_RESULTS.md`](../../reports/EXPERIMENT_RESULTS.md). Performance scaling benchmarks remain planned.

Indenture investigates how contractual bond conventions, numerical rounding policies, and demand-estimation methodologies interact in an applied, reproducible computational-finance framework.

## Core Research Questions

- **RQ1 (Convention Sensitivity):** Under which bond structures and date/convention combinations do incorrect contractual assumptions materially change accrued interest, cash flows, and price?
- **RQ2 (Convention-to-Demand Propagation — C2D):** How do convention-induced price/yield perturbations propagate into investor reservation prices, cumulative demand curves, elasticity estimates, and clearing outcomes?
- **RQ3 (Adaptive Rounding Stability — ARSC):** Can adaptive interval evaluation certify quote-tick rounding stability at lower precision than a fixed maximum precision, and at what runtime overhead?
- **RQ4 (Demand Estimator Recovery):** Under what order-book conditions do two-point arc elasticity and multi-point estimators accurately recover known synthetic demand parameters or fail?
- **RQ5 (Verification Effectiveness):** Which verification components detect which classes of injected defects?

## Provenance Rules

- Demand estimation (`OBSERVED_PRICE_QUANTITY` vs. `ORDERBOOK_IMPLIED`) and data provenance (`EMPIRICAL` vs. `SYNTHETIC_EXPERIMENT`) are tracked as separate fields and prominently labelled.
- Hypotheses are evaluated against independent ground-truth fixtures and fixed random seeds; null or negative findings are reported transparently.
- See [`RESEARCH.md`](RESEARCH.md) for the full charter and [`SOURCES.md`](SOURCES.md) for authoritative references.
