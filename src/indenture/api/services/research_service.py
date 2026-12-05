"""Reproducible research suite and benchmark artifact loading services."""

from __future__ import annotations

import json
from typing import Any

from indenture.api.dependencies import resolve_repo_root
from indenture.benchmark import benchmark_to_canonical_dict, run_benchmark_suite
from indenture.research import run_all_research_experiments, suite_to_canonical_dict

_CACHED_RESEARCH_SUITE: dict[str, Any] | None = None
_CACHED_QUICK_BENCHMARK: dict[str, Any] | None = None


def get_or_run_research_suite(*, force_refresh: bool = False) -> dict[str, Any]:
    """Execute deterministic C2D, ARSC, demand-recovery, and ablation research suite."""
    global _CACHED_RESEARCH_SUITE
    if _CACHED_RESEARCH_SUITE is None or force_refresh:
        suite = run_all_research_experiments()
        payload = dict(suite_to_canonical_dict(suite))
        payload["reproduction_command"] = "indenture research run --out-dir experiments/output"
        _CACHED_RESEARCH_SUITE = payload
    return _CACHED_RESEARCH_SUITE


def get_benchmark_results() -> dict[str, Any]:
    """Return verified recorded standard benchmark JSON or live quick-profile benchmark output."""
    global _CACHED_QUICK_BENCHMARK
    repo_root = resolve_repo_root()
    raw_artifact = repo_root / "experiments" / "output" / "raw_benchmark_results.json"
    if raw_artifact.is_file():
        parsed = json.loads(raw_artifact.read_text(encoding="utf-8"))
        if isinstance(parsed, dict) and "scaling_curve" in parsed:
            out = dict(parsed)
            out["source"] = "RECORDED_STANDARD_ARTIFACT"
            out["reproduction_command"] = (
                "indenture benchmark --profile standard --out-dir experiments/output"
            )
            return out

    if _CACHED_QUICK_BENCHMARK is None:
        quick_suite = run_benchmark_suite(profile="quick")
        quick_payload = dict(benchmark_to_canonical_dict(quick_suite))
        quick_payload["source"] = "LIVE_QUICK_PROFILE"
        quick_payload["reproduction_command"] = (
            "indenture benchmark --profile standard --out-dir experiments/output"
        )
        _CACHED_QUICK_BENCHMARK = quick_payload
    return _CACHED_QUICK_BENCHMARK
