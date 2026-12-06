"""Multi-worker Uvicorn API concurrency, workload, and sustained stress matrix."""

from __future__ import annotations

import copy
import http.client
import json
import multiprocessing
import os
import subprocess
import time
from dataclasses import dataclass
from decimal import Decimal
from multiprocessing.process import BaseProcess
from typing import Any

import uvicorn

from indenture.benchmark.api_load import _execute_concurrent_requests, _percentile_ms, _rate_per_sec
from indenture.benchmark.workloads import (
    BENCHMARK_AS_OF_ISO,
    build_mixed_batch_items,
    build_single_workloads,
    to_batch_manifest_dict,
)
from indenture.numerics import DEFAULT_DECIMAL_POLICY, build_decimal_context

_CTX = build_decimal_context(DEFAULT_DECIMAL_POLICY)

WORKER_CONCURRENCY_MATRIX: tuple[tuple[int, int], ...] = (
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


@dataclass(frozen=True, slots=True)
class WorkerCellResult:
    """Measured latency, throughput, scaling efficiency, and RSS for one (workers, conc) cell."""

    workers: int
    concurrency: int
    workload_id: str
    label: str
    total_requests: int
    items_per_request: int
    succeeded_count: int
    failed_count: int
    error_rate_pct: Decimal
    wall_ms: Decimal
    p50_ms: Decimal
    p95_ms: Decimal
    p99_ms: Decimal
    throughput_req_per_sec: Decimal
    effective_valuations_per_sec: Decimal
    server_startup_ms: Decimal
    server_peak_rss_kib: int
    server_cpu_delta_ms: Decimal
    cpu_utilization_pct: Decimal
    scaling_efficiency: Decimal | None = None


@dataclass(frozen=True, slots=True)
class SustainedWindowResult:
    """First-half vs second-half sustained multi-worker stress comparison."""

    workers: int
    concurrency: int
    total_requests: int
    succeeded_count: int
    failed_count: int
    wall_ms: Decimal
    window1_p50_ms: Decimal
    window1_p99_ms: Decimal
    window2_p50_ms: Decimal
    window2_p99_ms: Decimal
    throughput_req_per_sec: Decimal
    rss_before_kib: int
    rss_after_kib: int
    cpu_utilization_pct: Decimal


@dataclass(frozen=True, slots=True)
class MultiWorkerMatrixSummary:
    """Complete multi-worker benchmark sweep, 8-workload breakdown, and sustained load results."""

    hardware_cpus: int
    matrix_cells: tuple[WorkerCellResult, ...]
    workload_cells: tuple[WorkerCellResult, ...]
    sustained: SustainedWindowResult
    identical_concurrent_all_equal: bool


def _parse_ps_cputime_ms(raw_time: str) -> int:
    """Parse BSD/Linux ps elapsed CPU time (`M:SS.cc`, `MM:SS`, or `HH:MM:SS`) to ms."""
    token = raw_time.strip()
    if not token:
        return 0
    if "-" in token:
        days_str, rest = token.split("-", 1)
        days = int(days_str)
    else:
        days = 0
        rest = token
    parts = rest.split(":")
    hours = 0
    minutes = 0
    sec_str = "0"
    if len(parts) == 3:
        hours, minutes, sec_str = int(parts[0]), int(parts[1]), parts[2]
    elif len(parts) == 2:
        minutes, sec_str = int(parts[0]), parts[1]
    elif len(parts) == 1:
        sec_str = parts[0]
    sec_dec = Decimal(sec_str)
    total_sec = Decimal(days * 86400 + hours * 3600 + minutes * 60) + sec_dec
    return int(_CTX.multiply(total_sec, Decimal("1000")))


def _sample_process_tree_stats(root_pid: int) -> tuple[int, int]:
    """Return `(total_rss_kib, total_cpu_ms)` for `root_pid` and all descendant processes."""
    ps_out = subprocess.check_output(
        ["/bin/ps", "-axo", "pid=,ppid=,rss=,time="],
        text=True,
    )
    children_map: dict[int, list[int]] = {}
    metrics: dict[int, tuple[int, int]] = {}
    for line in ps_out.splitlines():
        cols = line.split()
        if len(cols) < 4:
            continue
        pid = int(cols[0])
        ppid = int(cols[1])
        rss_kib = int(cols[2])
        cpu_ms = _parse_ps_cputime_ms(cols[3])
        children_map.setdefault(ppid, []).append(pid)
        metrics[pid] = (rss_kib, cpu_ms)

    seen: set[int] = set()
    stack = [root_pid]
    total_rss = 0
    total_cpu = 0
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        if cur in metrics:
            r_kib, c_ms = metrics[cur]
            total_rss += r_kib
            total_cpu += c_ms
        stack.extend(children_map.get(cur, ()))
    return total_rss, total_cpu


def _reserve_ephemeral_port() -> int:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _build_workload_payloads() -> dict[str, tuple[str, str, int, bytes, int]]:
    reg = build_single_workloads()[0]
    base_payload: dict[str, Any] = {
        "termsheet": reg.termsheet,
        "market": reg.market_observation,
        "as_of": BENCHMARK_AS_OF_ISO,
        "policy": reg.quality_policy,
        "target_data_type": "YIELD",
        "include_arsc": False,
        "include_risk": False,
    }
    risk_only_payload = {**base_payload, "include_risk": True}
    arsc_only_payload = {**base_payload, "include_arsc": True}
    full_payload = {**base_payload, "include_risk": True, "include_arsc": True}
    stale_payload = {**base_payload, "as_of": "2027-01-01T00:00:00Z"}
    bad_ts = copy.deepcopy(reg.termsheet)
    bad_ts.pop("accrual_day_count", None)
    invalid_payload = {**base_payload, "termsheet": bad_ts}

    batch_items = build_mixed_batch_items(
        50, include_arsc=False, include_risk=False, emit_receipt=True
    )
    batch_payload = to_batch_manifest_dict(batch_items, batch_id="API-MATRIX-BATCH-50")
    batch_payload["execution_mode"] = "SEQUENTIAL"
    batch_payload["workers"] = 1
    batch_payload["parallel_threshold"] = 250

    return {
        "normal": (
            "Normal Bond Valuation (receipt=ON, risk=OFF, ARSC=OFF)",
            "/api/v1/valuations/price",
            200,
            json.dumps(base_payload).encode("utf-8"),
            1,
        ),
        "risk": (
            "Valuation + Risk Metrics (receipt=ON, risk=ON, ARSC=OFF)",
            "/api/v1/valuations/price",
            200,
            json.dumps(risk_only_payload).encode("utf-8"),
            1,
        ),
        "arsc": (
            "Valuation + ARSC (receipt=ON, risk=OFF, ARSC=ON)",
            "/api/v1/valuations/price",
            200,
            json.dumps(arsc_only_payload).encode("utf-8"),
            1,
        ),
        "risk_arsc": (
            "Valuation + Risk + ARSC (receipt=ON, risk=ON, ARSC=ON)",
            "/api/v1/valuations/price",
            200,
            json.dumps(full_payload).encode("utf-8"),
            1,
        ),
        "mixed_batch_50": (
            "Mixed 50-Item Batch (receipt=ON)",
            "/api/v1/valuations/batch",
            200,
            json.dumps(batch_payload).encode("utf-8"),
            50,
        ),
        "invalid_422": (
            "Invalid Contract Schema Reject (HTTP 422)",
            "/api/v1/valuations/price",
            422,
            json.dumps(invalid_payload).encode("utf-8"),
            1,
        ),
        "stale_422": (
            "Stale Market Data Reject (HTTP 422)",
            "/api/v1/valuations/price",
            422,
            json.dumps(stale_payload).encode("utf-8"),
            1,
        ),
    }


def compute_scaling_efficiency(
    throughput_k: Decimal,
    workers: int,
    throughput_1: Decimal,
) -> Decimal | None:
    """Compute Scaling Efficiency(k) = Throughput(k) / (k * Throughput(1))."""
    if workers < 1 or throughput_1 <= Decimal("0"):
        return None
    denom = _CTX.multiply(Decimal(workers), throughput_1)
    return _CTX.divide(throughput_k, denom)


def _uvicorn_server_entry(port: int, workers: int) -> None:
    """Spawn target executing a real multi-worker Uvicorn master process."""
    uvicorn.run(
        "indenture.api.app:create_app",
        factory=True,
        host="127.0.0.1",
        port=port,
        workers=workers,
        log_level="critical",
        access_log=False,
    )


def _start_uvicorn_workers(workers: int) -> tuple[BaseProcess, int, int, Decimal]:
    port = _reserve_ephemeral_port()
    mp_ctx = multiprocessing.get_context("spawn")
    t0_ns = time.perf_counter_ns()
    proc = mp_ctx.Process(
        target=_uvicorn_server_entry,
        args=(port, workers),
        daemon=False,
    )
    proc.start()
    pid = proc.pid
    if pid is None:
        raise RuntimeError("Uvicorn master process PID unavailable after start().")
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        if not proc.is_alive():
            raise RuntimeError(f"Uvicorn exited early (workers={workers}, rc={proc.exitcode}).")
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
            conn.request("GET", "/api/v1/health")
            resp = conn.getresponse()
            _ = resp.read()
            conn.close()
            if resp.status == 200:
                startup_ms = _CTX.divide(
                    Decimal(time.perf_counter_ns() - t0_ns), Decimal("1000000")
                )
                return proc, pid, port, startup_ms
        except OSError:
            time.sleep(1 / 20)
    _stop_uvicorn(proc)
    raise TimeoutError(f"Uvicorn workers={workers} failed readiness probe within 25s.")


def _stop_uvicorn(proc: BaseProcess) -> None:
    proc.terminate()
    proc.join(timeout=10)
    if proc.is_alive():
        proc.kill()
        proc.join(timeout=5)


def run_multi_worker_api_benchmark() -> MultiWorkerMatrixSummary:
    """Execute real multi-worker Uvicorn TCP matrix, 8 workloads, and sustained load stress."""
    hw_cpus = os.cpu_count() or 1
    payloads = _build_workload_payloads()

    matrix_results_raw: list[WorkerCellResult] = []
    workload_results: list[WorkerCellResult] = []
    sustained_res: SustainedWindowResult | None = None
    identical_all_equal = False

    by_workers: dict[int, list[int]] = {}
    for w, c in WORKER_CONCURRENCY_MATRIX:
        by_workers.setdefault(w, []).append(c)

    for w, concs in by_workers.items():
        proc, server_pid, port, startup_ms = _start_uvicorn_workers(w)
        try:
            label_n, path_n, status_n, body_n, items_n = payloads["normal"]
            for c in concs:
                total_reqs = max(160, c * 16)
                warmup_reqs = min(32, c * 2)
                _rss0, cpu0_ms = _sample_process_tree_stats(server_pid)
                lats_ns, ok_cnt, fail_cnt, wall_ns = _execute_concurrent_requests(
                    port=port,
                    method="POST",
                    path=path_n,
                    body_bytes=body_n,
                    expected_status=status_n,
                    items_per_request=items_n,
                    concurrency=c,
                    total_requests=total_reqs,
                    warmup_requests=warmup_reqs,
                )
                rss1, cpu1_ms = _sample_process_tree_stats(server_pid)
                wall_ms = _CTX.divide(Decimal(wall_ns), Decimal("1000000"))
                cpu_delta_ms = Decimal(max(0, cpu1_ms - cpu0_ms))
                cpu_util_pct = (
                    _CTX.multiply(
                        _CTX.divide(cpu_delta_ms, _CTX.multiply(wall_ms, Decimal(w))),
                        Decimal("100"),
                    )
                    if wall_ms > Decimal("0")
                    else Decimal("0")
                )
                req_rate = _rate_per_sec(ok_cnt, wall_ns)
                err_rate_pct = _CTX.multiply(
                    _CTX.divide(Decimal(fail_cnt), Decimal(total_reqs)), Decimal("100")
                )
                matrix_results_raw.append(
                    WorkerCellResult(
                        workers=w,
                        concurrency=c,
                        workload_id="normal",
                        label=label_n,
                        total_requests=total_reqs,
                        items_per_request=items_n,
                        succeeded_count=ok_cnt,
                        failed_count=fail_cnt,
                        error_rate_pct=err_rate_pct,
                        wall_ms=wall_ms,
                        p50_ms=_percentile_ms(lats_ns, 50),
                        p95_ms=_percentile_ms(lats_ns, 95),
                        p99_ms=_percentile_ms(lats_ns, 99),
                        throughput_req_per_sec=req_rate,
                        effective_valuations_per_sec=_CTX.multiply(req_rate, Decimal(items_n)),
                        server_startup_ms=startup_ms,
                        server_peak_rss_kib=rss1,
                        server_cpu_delta_ms=cpu_delta_ms,
                        cpu_utilization_pct=cpu_util_pct,
                    )
                )

            if w == 4:
                for wid, (wlabel, wpath, wstatus, wbody, witems) in payloads.items():
                    w_conc = 8 if wid == "mixed_batch_50" else 32
                    w_reqs = 40 if wid == "mixed_batch_50" else 320
                    _rss0, cpu0_ms = _sample_process_tree_stats(server_pid)
                    lats_ns, ok_cnt, fail_cnt, wall_ns = _execute_concurrent_requests(
                        port=port,
                        method="POST",
                        path=wpath,
                        body_bytes=wbody,
                        expected_status=wstatus,
                        items_per_request=witems,
                        concurrency=w_conc,
                        total_requests=w_reqs,
                        warmup_requests=min(32, w_conc * 2),
                    )
                    rss1, cpu1_ms = _sample_process_tree_stats(server_pid)
                    wall_ms = _CTX.divide(Decimal(wall_ns), Decimal("1000000"))
                    cpu_delta_ms = Decimal(max(0, cpu1_ms - cpu0_ms))
                    cpu_util_pct = (
                        _CTX.multiply(
                            _CTX.divide(cpu_delta_ms, _CTX.multiply(wall_ms, Decimal(w))),
                            Decimal("100"),
                        )
                        if wall_ms > Decimal("0")
                        else Decimal("0")
                    )
                    req_rate = _rate_per_sec(ok_cnt, wall_ns)
                    err_rate_pct = _CTX.multiply(
                        _CTX.divide(Decimal(fail_cnt), Decimal(w_reqs)), Decimal("100")
                    )
                    workload_results.append(
                        WorkerCellResult(
                            workers=w,
                            concurrency=w_conc,
                            workload_id=wid,
                            label=wlabel,
                            total_requests=w_reqs,
                            items_per_request=witems,
                            succeeded_count=ok_cnt,
                            failed_count=fail_cnt,
                            error_rate_pct=err_rate_pct,
                            wall_ms=wall_ms,
                            p50_ms=_percentile_ms(lats_ns, 50),
                            p95_ms=_percentile_ms(lats_ns, 95),
                            p99_ms=_percentile_ms(lats_ns, 99),
                            throughput_req_per_sec=req_rate,
                            effective_valuations_per_sec=_CTX.multiply(req_rate, Decimal(witems)),
                            server_startup_ms=startup_ms,
                            server_peak_rss_kib=rss1,
                            server_cpu_delta_ms=cpu_delta_ms,
                            cpu_utilization_pct=cpu_util_pct,
                        )
                    )

                # Workload 7: Concurrent identical requests determinism & contention probe (c=64)
                from concurrent.futures import ThreadPoolExecutor

                def _fetch_identical(
                    target_port: int = port,
                    req_path: str = path_n,
                    req_body: bytes = body_n,
                ) -> str:
                    conn = http.client.HTTPConnection("127.0.0.1", target_port, timeout=15)
                    try:
                        conn.request(
                            "POST",
                            req_path,
                            body=req_body,
                            headers={"Content-Type": "application/json"},
                        )
                        resp = conn.getresponse()
                        data = resp.read().decode("utf-8")
                        return data if resp.status == 200 else f"ERR:{resp.status}"
                    finally:
                        conn.close()

                with ThreadPoolExecutor(max_workers=64) as id_pool:
                    ident_bodies = list(id_pool.map(lambda _i: _fetch_identical(), range(128)))
                identical_all_equal = len(set(ident_bodies)) == 1 and not ident_bodies[
                    0
                ].startswith("ERR:")

                # Workload 8: Sustained multi-worker stress wave (1,600 requests, c=32)
                rss_before, cpu_before = _sample_process_tree_stats(server_pid)
                s_lats, s_ok, s_fail, s_wall_ns = _execute_concurrent_requests(
                    port=port,
                    method="POST",
                    path=path_n,
                    body_bytes=body_n,
                    expected_status=status_n,
                    items_per_request=items_n,
                    concurrency=32,
                    total_requests=1600,
                    warmup_requests=32,
                )
                rss_after, cpu_after = _sample_process_tree_stats(server_pid)
                s_wall_ms = _CTX.divide(Decimal(s_wall_ns), Decimal("1000000"))
                s_cpu_ms = Decimal(max(0, cpu_after - cpu_before))
                s_cpu_util = _CTX.multiply(
                    _CTX.divide(s_cpu_ms, _CTX.multiply(s_wall_ms, Decimal("4"))),
                    Decimal("100"),
                )
                half = len(s_lats) // 2
                sustained_res = SustainedWindowResult(
                    workers=4,
                    concurrency=32,
                    total_requests=1600,
                    succeeded_count=s_ok,
                    failed_count=s_fail,
                    wall_ms=s_wall_ms,
                    window1_p50_ms=_percentile_ms(s_lats[:half], 50),
                    window1_p99_ms=_percentile_ms(s_lats[:half], 99),
                    window2_p50_ms=_percentile_ms(s_lats[half:], 50),
                    window2_p99_ms=_percentile_ms(s_lats[half:], 99),
                    throughput_req_per_sec=_rate_per_sec(s_ok, s_wall_ns),
                    rss_before_kib=rss_before,
                    rss_after_kib=rss_after,
                    cpu_utilization_pct=s_cpu_util,
                )
        finally:
            _stop_uvicorn(proc)

    # Attach exact Scaling Efficiency(k) = Throughput(k, conc) / (k * Throughput(1, conc))
    baseline_1w: dict[int, Decimal] = {
        cell.concurrency: cell.throughput_req_per_sec
        for cell in matrix_results_raw
        if cell.workers == 1
    }
    max_1w = baseline_1w.get(32, Decimal("0"))
    final_cells: list[WorkerCellResult] = []
    for cell in matrix_results_raw:
        ref_1w = baseline_1w.get(cell.concurrency, max_1w)
        eff = compute_scaling_efficiency(cell.throughput_req_per_sec, cell.workers, ref_1w)
        final_cells.append(
            WorkerCellResult(
                workers=cell.workers,
                concurrency=cell.concurrency,
                workload_id=cell.workload_id,
                label=cell.label,
                total_requests=cell.total_requests,
                items_per_request=cell.items_per_request,
                succeeded_count=cell.succeeded_count,
                failed_count=cell.failed_count,
                error_rate_pct=cell.error_rate_pct,
                wall_ms=cell.wall_ms,
                p50_ms=cell.p50_ms,
                p95_ms=cell.p95_ms,
                p99_ms=cell.p99_ms,
                throughput_req_per_sec=cell.throughput_req_per_sec,
                effective_valuations_per_sec=cell.effective_valuations_per_sec,
                server_startup_ms=cell.server_startup_ms,
                server_peak_rss_kib=cell.server_peak_rss_kib,
                server_cpu_delta_ms=cell.server_cpu_delta_ms,
                cpu_utilization_pct=cell.cpu_utilization_pct,
                scaling_efficiency=eff,
            )
        )

    if sustained_res is None:
        raise RuntimeError("Sustained benchmark result missing")
    return MultiWorkerMatrixSummary(
        hardware_cpus=hw_cpus,
        matrix_cells=tuple(final_cells),
        workload_cells=tuple(workload_results),
        sustained=sustained_res,
        identical_concurrent_all_equal=identical_all_equal,
    )
