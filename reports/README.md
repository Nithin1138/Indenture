# Reports

> **Status:** Research experiments (`EXPERIMENT_RESULTS.md`) and performance/scaling benchmarks (`BENCHMARK_RESULTS.md`) generated directly from executed CLI runners (`indenture research run`, `indenture benchmark`).

Verified summaries produced by the committed reproducible runners:

- [`EXPERIMENT_RESULTS.md`](EXPERIMENT_RESULTS.md) — Verified C2D perturbation, ARSC vs. 600-digit oracle, synthetic demand estimator recovery, and `ABL-01`–`ABL-05` component ablation findings (`indenture research run --out-dir experiments/output`).
- [`BENCHMARK_RESULTS.md`](BENCHMARK_RESULTS.md) — Verified single-bond cold/warm P50/P95/P99 latency, receipt/ARSC overhead, `1..10,000` sequential vs. spawn process-pool scaling (`INV-11` parity), break-even analysis, and `cProfile` hotspots (`indenture benchmark --profile standard --out-dir experiments/output`).

Ephemeral local outputs belong in `experiments/output/`, `reports/generated/`, `coverage.xml`, `junit.xml`, `test-results/`, and `benchmark-results/`, all of which are Git-ignored.
