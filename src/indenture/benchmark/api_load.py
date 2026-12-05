"""Concurrent live HTTP API load benchmark over FastAPI + Uvicorn loopback TCP."""

from __future__ import annotations

import asyncio
import contextlib
import copy
import http.client
import json
import multiprocessing
import platform
import resource
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import uvicorn

from indenture.benchmark.workloads import (
    BENCHMARK_AS_OF_ISO,
    build_mixed_batch_items,
    build_single_workloads,
    to_batch_manifest_dict,
)
from indenture.numerics import DEFAULT_DECIMAL_POLICY, build_decimal_context

_CTX = build_decimal_context(DEFAULT_DECIMAL_POLICY)


@dataclass(frozen=True, slots=True)
class ApiScenarioMetrics:
    """Concurrent HTTP request latency percentiles, throughput, and status counts."""

    scenario_id: str
    label: str
    method: str
    path: str
    expected_status: int
    concurrency: int
    total_requests: int
    items_per_request: int
    succeeded_count: int
    failed_count: int
    wall_ms: Decimal
    p50_ms: Decimal
    p95_ms: Decimal
    p99_ms: Decimal
    throughput_req_per_sec: Decimal
    effective_valuations_per_sec: Decimal


@dataclass(frozen=True, slots=True)
class ApiBenchmarkSummary:
    """Aggregate HTTP benchmark suite including server CPU time and peak RSS."""

    server_workers: int
    server_cpu_ms: Decimal
    server_peak_rss_kib: int
    scenarios: tuple[ApiScenarioMetrics, ...]
    transport: str = "UVICORN_LOOPBACK_TCP"


def _ns_to_ms(ns: int) -> Decimal:
    return _CTX.divide(Decimal(ns), Decimal("1000000"))


def _percentile_ms(samples_ns: list[int], pct: int) -> Decimal:
    if not samples_ns:
        return Decimal("0")
    ordered = sorted(samples_ns)
    if len(ordered) == 1:
        return _ns_to_ms(ordered[0])
    idx_num = pct * (len(ordered) - 1)
    lo = idx_num // 100
    hi = min(len(ordered) - 1, lo + 1)
    rem = _CTX.divide(Decimal(idx_num % 100), Decimal("100"))
    interp_ns = _CTX.add(
        Decimal(ordered[lo]),
        _CTX.multiply(Decimal(ordered[hi] - ordered[lo]), rem),
    )
    return _CTX.divide(interp_ns, Decimal("1000000"))


def _rate_per_sec(count: int, elapsed_ns: int) -> Decimal:
    if elapsed_ns <= 0:
        return Decimal("0")
    return _CTX.divide(
        _CTX.multiply(Decimal(count), Decimal("1000000000")),
        Decimal(elapsed_ns),
    )


class _SignalingUvicornServer(uvicorn.Server):
    """Uvicorn server subclass signaling readiness immediately after socket bind."""

    def __init__(
        self,
        config: uvicorn.Config,
        ready_q: Any,
        bound_port: int,
    ) -> None:
        super().__init__(config)
        self._ready_q = ready_q
        self._bound_port = bound_port

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets=sockets)
        self._ready_q.put(self._bound_port)


def _run_api_server_process(
    ready_q: Any,
    stats_q: Any,
    stop_event: Any,
) -> None:
    """Host FastAPI ASGI app over real loopback TCP in an isolated spawn process."""
    from indenture.api.app import create_app

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(256)
    port = int(sock.getsockname()[1])

    app = create_app()
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="critical",
        access_log=False,
    )
    server = _SignalingUvicornServer(config=config, ready_q=ready_q, bound_port=port)

    def _watch_stop() -> None:
        stop_event.wait()
        server.should_exit = True

    watcher = threading.Thread(target=_watch_stop, daemon=True)
    watcher.start()

    cpu_start_ns = time.process_time_ns()
    try:
        server.run(sockets=[sock])
    finally:
        sock.close()
    cpu_elapsed_ns = max(0, time.process_time_ns() - cpu_start_ns)
    raw_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_rss_kib = raw_rss // 1024 if platform.system() == "Darwin" else raw_rss
    stats_q.put((cpu_elapsed_ns, peak_rss_kib))


def _validate_api_response(
    *,
    status_code: int,
    body_bytes: bytes,
    expected_status: int,
    items_per_request: int,
    path: str,
) -> bool:
    """Verify HTTP status and canonical JSON response semantics."""
    if status_code != expected_status:
        return False
    try:
        parsed = json.loads(body_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False
    if not isinstance(parsed, dict):
        return False
    if expected_status == 422:
        errs = parsed.get("errors")
        return parsed.get("status") == "ERROR" and isinstance(errs, list) and len(errs) >= 1
    if path.endswith("/valuations/batch"):
        return (
            parsed.get("succeeded_count") == items_per_request
            and parsed.get("failed_count") == 0
            and parsed.get("total_items") == items_per_request
        )
    return parsed.get("status") == "SUCCEEDED"


def _execute_concurrent_requests(
    *,
    port: int,
    method: str,
    path: str,
    body_bytes: bytes,
    expected_status: int,
    items_per_request: int,
    concurrency: int,
    total_requests: int,
    warmup_requests: int,
) -> tuple[list[int], int, int, int]:
    """Execute concurrent keep-alive HTTP requests via ThreadPoolExecutor."""
    headers = {"Content-Type": "application/json", "Connection": "keep-alive"}
    local_state = threading.local()
    conns_lock = threading.Lock()
    opened_conns: list[http.client.HTTPConnection] = []

    def _get_conn() -> http.client.HTTPConnection:
        conn = getattr(local_state, "conn", None)
        if conn is None:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
            local_state.conn = conn
            with conns_lock:
                opened_conns.append(conn)
        return conn

    def _send_once() -> tuple[int, bool]:
        conn = _get_conn()
        t0 = time.perf_counter_ns()
        try:
            conn.request(method, path, body=body_bytes, headers=headers)
            resp = conn.getresponse()
            resp_body = resp.read()
            elapsed = time.perf_counter_ns() - t0
            ok = _validate_api_response(
                status_code=resp.status,
                body_bytes=resp_body,
                expected_status=expected_status,
                items_per_request=items_per_request,
                path=path,
            )
            return elapsed, ok
        except (http.client.HTTPException, OSError):
            with contextlib.suppress(OSError):
                conn.close()
            local_state.conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
            with conns_lock:
                opened_conns.append(local_state.conn)
            elapsed = time.perf_counter_ns() - t0
            return elapsed, False

    try:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            warm_futs = [pool.submit(_send_once) for _ in range(warmup_requests)]
            for wf in warm_futs:
                _ = wf.result()

            t_wall0 = time.perf_counter_ns()
            futs = [pool.submit(_send_once) for _ in range(total_requests)]
            results = [f.result() for f in futs]
            wall_ns = time.perf_counter_ns() - t_wall0
    finally:
        for conn in opened_conns:
            with contextlib.suppress(OSError):
                conn.close()

    latencies_ns: list[int] = []
    succeeded = 0
    failed = 0
    for elapsed_ns, ok in results:
        latencies_ns.append(elapsed_ns)
        if ok:
            succeeded += 1
        else:
            failed += 1
    return latencies_ns, succeeded, failed, wall_ns


def _build_api_scenarios(
    *,
    single_requests: int,
    batch_requests: int,
    concurrency: int,
) -> list[tuple[str, str, str, str, int, bytes, int, int, int]]:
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
    full_payload = {
        **base_payload,
        "include_arsc": True,
        "include_risk": True,
    }
    stale_payload: dict[str, Any] = {
        **base_payload,
        "as_of": "2027-01-01T00:00:00Z",
    }
    invalid_termsheet = copy.deepcopy(reg.termsheet)
    invalid_termsheet.pop("accrual_day_count", None)
    invalid_payload: dict[str, Any] = {
        **base_payload,
        "termsheet": invalid_termsheet,
    }

    batch_items_raw = build_mixed_batch_items(
        50, include_arsc=False, include_risk=False, emit_receipt=True
    )
    batch_payload = to_batch_manifest_dict(batch_items_raw, batch_id="API-LOAD-50")
    batch_payload["execution_mode"] = "SEQUENTIAL"
    batch_payload["workers"] = 1
    batch_payload["parallel_threshold"] = 250

    batch_conc = max(2, concurrency // 2)
    return [
        (
            "api_price_baseline",
            "POST /valuations/price (receipt=ON, risk=OFF, ARSC=OFF)",
            "POST",
            "/api/v1/valuations/price",
            200,
            json.dumps(base_payload).encode("utf-8"),
            concurrency,
            single_requests,
            1,
        ),
        (
            "api_price_full_arsc_risk",
            "POST /valuations/price (receipt=ON, risk=ON, ARSC=ON)",
            "POST",
            "/api/v1/valuations/price",
            200,
            json.dumps(full_payload).encode("utf-8"),
            concurrency,
            single_requests,
            1,
        ),
        (
            "api_price_stale_reject",
            "POST /valuations/price Stale Quote Reject (HTTP 422)",
            "POST",
            "/api/v1/valuations/price",
            422,
            json.dumps(stale_payload).encode("utf-8"),
            concurrency,
            single_requests,
            1,
        ),
        (
            "api_price_invalid_contract",
            "POST /valuations/price Invalid Schema Reject (HTTP 422)",
            "POST",
            "/api/v1/valuations/price",
            422,
            json.dumps(invalid_payload).encode("utf-8"),
            concurrency,
            single_requests,
            1,
        ),
        (
            "api_batch_50",
            "POST /valuations/batch (50 items/req, receipt=ON)",
            "POST",
            "/api/v1/valuations/batch",
            200,
            json.dumps(batch_payload).encode("utf-8"),
            batch_conc,
            batch_requests,
            50,
        ),
    ]


def _can_loopback_tcp() -> bool:
    """Return True when OS policy permits binding and connecting on 127.0.0.1."""
    srv: socket.socket | None = None
    cli: socket.socket | None = None
    try:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(4)
        port = int(srv.getsockname()[1])
        cli = socket.create_connection(("127.0.0.1", port), timeout=2)
        return True
    except OSError:
        return False
    finally:
        if cli is not None:
            with contextlib.suppress(OSError):
                cli.close()
        if srv is not None:
            with contextlib.suppress(OSError):
                srv.close()


def _execute_concurrent_asgi_requests(
    *,
    app: Any,
    method: str,
    path: str,
    body_bytes: bytes,
    expected_status: int,
    items_per_request: int,
    concurrency: int,
    total_requests: int,
    warmup_requests: int,
) -> tuple[list[int], int, int, int]:
    """Execute concurrent full-middleware ASGI requests when TCP loopback is sandbox-blocked."""

    async def _call_asgi() -> tuple[int, bytes]:
        status_code = 500
        sent = False
        body_chunks: list[bytes] = []
        scope: dict[str, Any] = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": b"",
            "root_path": "",
            "headers": [
                (b"host", b"127.0.0.1"),
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body_bytes)).encode("ascii")),
            ],
            "client": ("127.0.0.1", 0),
            "server": ("127.0.0.1", 8000),
        }

        async def _receive() -> dict[str, Any]:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body_bytes, "more_body": False}
            return {"type": "http.disconnect"}

        async def _send(message: dict[str, Any]) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
            elif message["type"] == "http.response.body":
                chunk = message.get("body", b"")
                if isinstance(chunk, bytes):
                    body_chunks.append(chunk)

        await app(scope, _receive, _send)
        return status_code, b"".join(body_chunks)

    def _send_once() -> tuple[int, bool]:
        t0 = time.perf_counter_ns()
        code, resp_body = asyncio.run(_call_asgi())
        elapsed = time.perf_counter_ns() - t0
        ok = _validate_api_response(
            status_code=code,
            body_bytes=resp_body,
            expected_status=expected_status,
            items_per_request=items_per_request,
            path=path,
        )
        return elapsed, ok

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        warm_futs = [pool.submit(_send_once) for _ in range(warmup_requests)]
        for wf in warm_futs:
            _ = wf.result()

        t_wall0 = time.perf_counter_ns()
        futs = [pool.submit(_send_once) for _ in range(total_requests)]
        results = [f.result() for f in futs]
        wall_ns = time.perf_counter_ns() - t_wall0

    latencies_ns: list[int] = []
    succeeded = 0
    failed = 0
    for elapsed_ns, ok in results:
        latencies_ns.append(elapsed_ns)
        if ok:
            succeeded += 1
        else:
            failed += 1
    return latencies_ns, succeeded, failed, wall_ns


def run_api_concurrency_benchmark(
    *,
    profile: str,
    transport: str = "auto",
) -> ApiBenchmarkSummary:
    """Measure live concurrent HTTP throughput, percentiles, and server RSS/CPU."""
    if transport not in {"auto", "tcp", "asgi"}:
        raise ValueError(f"Unsupported API benchmark transport: {transport!r}")
    if profile == "quick":
        single_requests = 24
        batch_requests = 8
        concurrency = 4
        warmup_requests = 4
    else:
        single_requests = 200
        batch_requests = 24
        concurrency = 8
        warmup_requests = 16

    scenarios_spec = _build_api_scenarios(
        single_requests=single_requests,
        batch_requests=batch_requests,
        concurrency=concurrency,
    )
    use_tcp = _can_loopback_tcp() if transport == "auto" else (transport == "tcp")

    if not use_tcp:
        from indenture.api.app import create_app

        app = create_app()
        cpu_start_ns = time.process_time_ns()
        asgi_scenarios: list[ApiScenarioMetrics] = []
        for (
            sc_id,
            sc_label,
            method,
            path,
            exp_status,
            body_bytes,
            sc_conc,
            n_req,
            items_per_req,
        ) in scenarios_spec:
            lats_ns, ok_count, fail_count, wall_ns = _execute_concurrent_asgi_requests(
                app=app,
                method=method,
                path=path,
                body_bytes=body_bytes,
                expected_status=exp_status,
                items_per_request=items_per_req,
                concurrency=sc_conc,
                total_requests=n_req,
                warmup_requests=min(warmup_requests, sc_conc * 2),
            )
            req_rate = _rate_per_sec(ok_count, wall_ns)
            eff_rate = _CTX.multiply(req_rate, Decimal(items_per_req))
            asgi_scenarios.append(
                ApiScenarioMetrics(
                    scenario_id=sc_id,
                    label=sc_label,
                    method=method,
                    path=path,
                    expected_status=exp_status,
                    concurrency=sc_conc,
                    total_requests=n_req,
                    items_per_request=items_per_req,
                    succeeded_count=ok_count,
                    failed_count=fail_count,
                    wall_ms=_ns_to_ms(wall_ns),
                    p50_ms=_percentile_ms(lats_ns, 50),
                    p95_ms=_percentile_ms(lats_ns, 95),
                    p99_ms=_percentile_ms(lats_ns, 99),
                    throughput_req_per_sec=req_rate,
                    effective_valuations_per_sec=eff_rate,
                )
            )
        cpu_ns = max(1, time.process_time_ns() - cpu_start_ns)
        raw_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        peak_rss_kib = raw_rss // 1024 if platform.system() == "Darwin" else raw_rss
        return ApiBenchmarkSummary(
            server_workers=1,
            server_cpu_ms=_ns_to_ms(cpu_ns),
            server_peak_rss_kib=int(peak_rss_kib),
            scenarios=tuple(asgi_scenarios),
            transport="FASTAPI_ASGI_EXECUTOR",
        )

    ctx = multiprocessing.get_context("spawn")
    ready_q: Any = ctx.Queue()
    stats_q: Any = ctx.Queue()
    stop_event: Any = ctx.Event()

    proc = ctx.Process(
        target=_run_api_server_process,
        args=(ready_q, stats_q, stop_event),
    )
    proc.start()

    scenarios_out: list[ApiScenarioMetrics] = []
    cpu_elapsed_ns = 0
    peak_rss_kib = 0
    try:
        port = int(ready_q.get(timeout=20))
        # Sanity health probe before load sweep
        health_conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            health_conn.request("GET", "/api/v1/health")
            health_resp = health_conn.getresponse()
            _ = health_resp.read()
            if health_resp.status != 200:
                raise RuntimeError(f"Unexpected API health status {health_resp.status}")
        finally:
            health_conn.close()

        for (
            sc_id,
            sc_label,
            method,
            path,
            exp_status,
            body_bytes,
            sc_conc,
            n_req,
            items_per_req,
        ) in scenarios_spec:
            lats_ns, ok_count, fail_count, wall_ns = _execute_concurrent_requests(
                port=port,
                method=method,
                path=path,
                body_bytes=body_bytes,
                expected_status=exp_status,
                items_per_request=items_per_req,
                concurrency=sc_conc,
                total_requests=n_req,
                warmup_requests=min(warmup_requests, sc_conc * 2),
            )
            req_rate = _rate_per_sec(ok_count, wall_ns)
            eff_rate = _CTX.multiply(req_rate, Decimal(items_per_req))
            scenarios_out.append(
                ApiScenarioMetrics(
                    scenario_id=sc_id,
                    label=sc_label,
                    method=method,
                    path=path,
                    expected_status=exp_status,
                    concurrency=sc_conc,
                    total_requests=n_req,
                    items_per_request=items_per_req,
                    succeeded_count=ok_count,
                    failed_count=fail_count,
                    wall_ms=_ns_to_ms(wall_ns),
                    p50_ms=_percentile_ms(lats_ns, 50),
                    p95_ms=_percentile_ms(lats_ns, 95),
                    p99_ms=_percentile_ms(lats_ns, 99),
                    throughput_req_per_sec=req_rate,
                    effective_valuations_per_sec=eff_rate,
                )
            )
    finally:
        stop_event.set()
        proc.join(timeout=15)
        if proc.is_alive():
            proc.terminate()
            proc.join(timeout=5)
        if not stats_q.empty():
            cpu_elapsed_ns, peak_rss_kib = stats_q.get_nowait()

    return ApiBenchmarkSummary(
        server_workers=1,
        server_cpu_ms=_ns_to_ms(cpu_elapsed_ns),
        server_peak_rss_kib=int(peak_rss_kib),
        scenarios=tuple(scenarios_out),
        transport="UVICORN_LOOPBACK_TCP",
    )
