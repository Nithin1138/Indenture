# Experiments

> **Status:** C2D perturbation, ARSC vs. 600-digit oracle, synthetic demand recovery, and component ablation runners implemented under `indenture.research` (`indenture research run`, `make test-research`); standalone throughput/multiprocessing benchmarks remain planned.

Implemented experiment suites (executed deterministically with frozen development seed `20261205` and held-out seed `20261206`):

- **C2D Propagation (`indenture.research.c2d`):** Single-factor and factorial convention-to-demand error propagation across regular and irregular/boundary bonds (`RQ1`, `RQ2`, `H1`, `H2`).
- **ARSC Stability (`indenture.research.arsc_study`):** Fixed `prec=28/50/100/256` vs. adaptive ARSC and `600`-digit oracle reference evaluation (`RQ3`, `H3`).
- **Demand Recovery (`indenture.research.demand_recovery`):** Clean wide isoelastic, yield-exponential chain-rule, narrow noisy, and whale-concentrated stress books (`RQ4`, `H4`).
- **Component Ablations (`indenture.research.ablation`):** `ABL-01`–`ABL-05` safeguard removal impact measurements (`RQ5`, `H5`, `FR-RES-05`).
- `performance/` *(Planned)* — Throughput, tail-latency, and multiprocessing break-even benchmarks.

To regenerate raw JSON (`raw_results.json`) and Markdown (`EXPERIMENT_RESULTS.md`) locally:

```bash
uv run --locked --no-editable indenture research run --out-dir experiments/output
```

Generated experiment outputs belong in `experiments/output/` (Git-ignored); the verified public summary is tracked at [`reports/EXPERIMENT_RESULTS.md`](../reports/EXPERIMENT_RESULTS.md).
