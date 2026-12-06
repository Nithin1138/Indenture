"""Reproducible latency, throughput, break-even, cProfile, and CLI benchmark tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from indenture.batch import BatchItemSpec
from indenture.benchmark import (
    BENCHMARK_SCHEMA_VERSION,
    benchmark_to_canonical_dict,
    build_mixed_batch_items,
    build_single_workloads,
    render_benchmark_markdown,
    run_benchmark_suite,
    to_batch_manifest_dict,
)
from indenture.cli import main
from indenture.domain.errors import IndentureError
from indenture.marketdata import parse_quality_policy_mapping


@pytest.mark.benchmark
def test_quick_benchmark_suite_collects_percentiles_scaling_parity_and_hotspots() -> None:
    """Quick benchmark profile produces finite metrics, INV-11 parity, and cProfile frames."""
    res = run_benchmark_suite(profile="quick", workers=2)
    assert res.schema_version == BENCHMARK_SCHEMA_VERSION
    assert res.profile == "quick"
    assert len(res.single_workloads) == 5
    assert len(res.overhead_comparisons) == 3
    assert len(res.scaling_curve) == 3
    assert all(pt.parity_verified for pt in res.scaling_curve)
    assert all(
        pt.succeeded_count == pt.batch_size and pt.failed_count == 0 for pt in res.scaling_curve
    )
    assert len(res.cprofile_hotspots) >= 3
    assert res.peak_rss_kib > 0

    canonical = benchmark_to_canonical_dict(res)
    assert "environment" in canonical
    assert "scaling_curve" in canonical
    md = render_benchmark_markdown(res)
    assert "Sequential vs. Spawn Process-Pool Scaling Curve" in md
    assert "Measured `cProfile` Top CPU Hotspots" in md

    lean_res = run_benchmark_suite(profile="quick", workers=2, lean=True)
    assert all(pt.emit_receipt is False and pt.parity_verified for pt in lean_res.scaling_curve)
    assert all(
        wl.label.startswith("End-to-End Batch 5Y") or "Batch" not in wl.label
        for wl in lean_res.single_workloads
    )
    assert any("End-to-End Batch 5Y" in ov.label for ov in lean_res.overhead_comparisons)
    assert res.max_worker_rss_kib >= 0
    assert len(res.ipc_cprofile_hotspots) >= 1


@pytest.mark.benchmark
@pytest.mark.integration
def test_cli_benchmark_writes_reports_and_refuses_symlink_outdir(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`indenture benchmark --profile quick --out-dir` writes files & blocks symlinks."""
    out_dir = tmp_path / "bench_out"
    exit_ok = main(["benchmark", "--profile", "quick", "--workers", "2", "--out-dir", str(out_dir)])
    payload = json.loads(capsys.readouterr().out)
    assert exit_ok == 0
    assert payload["status"] == "COMPLETED"
    assert payload["profile"] == "quick"
    assert all(
        sc["failed_count"] == 0 and sc["succeeded_count"] > 0 for sc in payload["scaling_curve"]
    )
    assert (out_dir / "raw_benchmark_results.json").is_file()
    assert (out_dir / "BENCHMARK_RESULTS.md").is_file()

    target_dir = tmp_path / "real_target"
    target_dir.mkdir()
    sym_dir = tmp_path / "sym_bench"
    sym_dir.symlink_to(target_dir)
    exit_sym = main(["benchmark", "--profile", "quick", "--out-dir", str(sym_dir)])
    capsys.readouterr()
    assert exit_sym == 1
    assert not (target_dir / "raw_benchmark_results.json").exists()


@pytest.mark.benchmark
def test_benchmark_rejects_invalid_worker_bounds_and_serializes_policy_object(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Invalid worker counts raise typed errors cleanly & MarketQualityPolicy objects round-trip."""
    with pytest.raises(IndentureError):
        run_benchmark_suite(profile="quick", workers=0)
    with pytest.raises(IndentureError):
        run_benchmark_suite(profile="quick", workers=17)

    for bad_w in ("0", "17"):
        exit_bad = main(["benchmark", "--profile", "quick", "--workers", bad_w])
        err_payload = json.loads(capsys.readouterr().out)
        assert exit_bad == 1
        assert err_payload["status"] == "ERROR"

    wl = build_single_workloads()[0]
    typed_policy = parse_quality_policy_mapping(wl.quality_policy)
    base_item = build_mixed_batch_items(1)[0]
    typed_item = BatchItemSpec(
        item_id="TYPED-POL-01",
        termsheet=base_item.termsheet,
        observations=base_item.observations,
        as_of=base_item.as_of,
        quality_policy=typed_policy,
        target_data_type=base_item.target_data_type,
    )
    manifest = to_batch_manifest_dict((typed_item,), batch_id="TYPED-MANIFEST")
    rows = manifest["items"]
    assert isinstance(rows, list)
    assert isinstance(rows[0]["quality_policy"], dict)
    assert rows[0]["quality_policy"]["policy_id"] == typed_policy.policy_id


@pytest.mark.benchmark
def test_api_concurrency_benchmark_measures_load_rejects_and_server_resources() -> None:
    """Concurrent Uvicorn HTTP benchmark measures valid/ARSC, stale/invalid 422s, and RSS/CPU."""
    res = run_benchmark_suite(profile="quick", workers=2, include_api=True)
    assert res.api_benchmarks is not None
    ab = res.api_benchmarks
    assert ab.server_workers == 1
    assert ab.server_peak_rss_kib > 0
    assert ab.server_cpu_ms > 0
    assert [sc.scenario_id for sc in ab.scenarios] == [
        "api_price_baseline",
        "api_price_full_arsc_risk",
        "api_price_stale_reject",
        "api_price_invalid_contract",
        "api_batch_50",
    ]
    assert all(
        sc.failed_count == 0 and sc.succeeded_count == sc.total_requests for sc in ab.scenarios
    )
    assert all(
        sc.p50_ms > 0 and sc.p95_ms >= sc.p50_ms and sc.p99_ms >= sc.p95_ms for sc in ab.scenarios
    )
    assert all(sc.throughput_req_per_sec > 0 for sc in ab.scenarios)

    canonical = benchmark_to_canonical_dict(res)
    assert canonical["api_benchmarks"] is not None
    assert canonical["api_benchmarks"]["server_peak_rss_kib"] == ab.server_peak_rss_kib
    md = render_benchmark_markdown(res)
    assert "## 5. Concurrent HTTP API Service Benchmarks" in md
    assert "DiskBackedItemIdIndex" in md
    assert "O(chunk_size)" in md


@pytest.mark.benchmark
def test_multi_worker_matrix_efficiency_and_ps_parser() -> None:
    """Verify multi-worker matrix coordinates, ps CPU-time parser, and efficiency formula."""
    from decimal import Decimal

    from indenture.benchmark import WORKER_CONCURRENCY_MATRIX, compute_scaling_efficiency
    from indenture.benchmark.api_matrix import _parse_ps_cputime_ms

    assert WORKER_CONCURRENCY_MATRIX == (
        (1, 1),
        (1, 8),
        (1, 32),
        (2, 1),
        (2, 8),
        (2, 32),
        (4, 1),
        (4, 8),
        (4, 32),
        (4, 64),
        (8, 8),
        (8, 32),
        (8, 64),
    )
    assert _parse_ps_cputime_ms("0:04.25") == 4250
    assert _parse_ps_cputime_ms("1:02:03.50") == 3723500
    eff = compute_scaling_efficiency(Decimal("1200"), 4, Decimal("400"))
    assert eff == Decimal("0.75")

    from indenture.cli import build_parser

    parser = build_parser()
    parsed = parser.parse_args(["benchmark", "--profile", "quick", "--include-api-matrix"])
    assert parsed.include_api_matrix is True
