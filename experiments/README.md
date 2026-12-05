# Experiments

> **Status:** C2D perturbation, ARSC vs. 600-digit oracle, synthetic demand recovery, component ablation (`indenture research run`, `make test-research`), and throughput/scaling/cProfile benchmark runners (`indenture benchmark`, `make bench`, `make test-benchmark`) implemented.

Implemented experiment & benchmark suites (executed deterministically with frozen seed `20261205` / held-out seed `20261206`):

- **C2D Propagation (`indenture.research.c2d`):** Single-factor and factorial convention-to-demand error propagation across regular and irregular/boundary bonds (`RQ1`, `RQ2`, `H1`, `H2`).
- **ARSC Stability (`indenture.research.arsc_study`):** Fixed `prec=28/50/100/256` vs. adaptive ARSC and `600`-digit oracle reference evaluation (`RQ3`, `H3`).
- **Demand Recovery (`indenture.research.demand_recovery`):** Clean wide isoelastic, yield-exponential chain-rule, narrow noisy, and whale-concentrated stress books (`RQ4`, `H4`).
- **Component Ablations (`indenture.research.ablation`):** `ABL-01`–`ABL-05` safeguard removal impact measurements (`RQ5`, `H5`, `FR-RES-05`).
- **Performance & Scalability (`indenture.benchmark`):** Single-bond cold/warm P50/P95/P99 latency, receipt/ARSC overhead, `1..10,000` sequential vs. spawn process-pool scaling (`INV-11` parity), empirical break-even measurement (`N >= 250`), and `cProfile` bottleneck breakdown.

To regenerate raw JSON and Markdown reports locally:

```bash
uv run --locked --no-editable indenture research run --out-dir experiments/output
uv run --locked --no-editable indenture benchmark --profile standard --out-dir experiments/output
```

Generated experiment outputs belong in `experiments/output/` (Git-ignored); verified public summaries are tracked at [`reports/EXPERIMENT_RESULTS.md`](../reports/EXPERIMENT_RESULTS.md) and [`reports/BENCHMARK_RESULTS.md`](../reports/BENCHMARK_RESULTS.md).
