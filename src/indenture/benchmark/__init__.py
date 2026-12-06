"""Reproducible latency, throughput, scaling break-even, and cProfile benchmark harness."""

from __future__ import annotations

from indenture.benchmark.api_load import ApiBenchmarkSummary, ApiScenarioMetrics
from indenture.benchmark.api_matrix import (
    WORKER_CONCURRENCY_MATRIX,
    MultiWorkerMatrixSummary,
    SustainedWindowResult,
    WorkerCellResult,
    compute_scaling_efficiency,
    run_multi_worker_api_benchmark,
)
from indenture.benchmark.runner import (
    BenchmarkSuiteResult,
    EnvironmentManifest,
    ProfileHotspotRecord,
    ScalingPointRecord,
    SingleWorkloadMetrics,
    benchmark_to_canonical_dict,
    render_benchmark_markdown,
    run_benchmark_suite,
)
from indenture.benchmark.workloads import (
    BENCHMARK_AS_OF_ISO,
    BENCHMARK_SCHEMA_VERSION,
    BENCHMARK_SEED,
    BenchmarkWorkloadSpec,
    build_benchmark_quality_policy,
    build_mixed_batch_items,
    build_single_workloads,
    to_batch_manifest_dict,
)

__all__ = [
    "BENCHMARK_AS_OF_ISO",
    "BENCHMARK_SCHEMA_VERSION",
    "BENCHMARK_SEED",
    "WORKER_CONCURRENCY_MATRIX",
    "ApiBenchmarkSummary",
    "ApiScenarioMetrics",
    "BenchmarkSuiteResult",
    "BenchmarkWorkloadSpec",
    "EnvironmentManifest",
    "MultiWorkerMatrixSummary",
    "ProfileHotspotRecord",
    "ScalingPointRecord",
    "SingleWorkloadMetrics",
    "SustainedWindowResult",
    "WorkerCellResult",
    "benchmark_to_canonical_dict",
    "build_benchmark_quality_policy",
    "build_mixed_batch_items",
    "build_single_workloads",
    "compute_scaling_efficiency",
    "render_benchmark_markdown",
    "run_benchmark_suite",
    "run_multi_worker_api_benchmark",
    "to_batch_manifest_dict",
]
