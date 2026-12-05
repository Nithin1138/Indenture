"""Reproducible C2D, ARSC, demand-recovery, ablation, and benchmark endpoints."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import APIRouter, Request

from indenture.api.schemas.responses import ApiErrorResponse
from indenture.api.services.research_service import (
    get_benchmark_results,
    get_or_run_research_suite,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

router = APIRouter(prefix="/api/v1", tags=["research"])


@router.post(
    "/research/run",
    responses={400: {"model": ApiErrorResponse}},
    summary="Execute or retrieve deterministic C2D, ARSC, demand recovery, and ablation suite",
)
def run_research(request: Request) -> dict[str, Any]:
    """Run or return cached deterministic research experiments with seeded provenance."""
    raw_dict = getattr(request.state, "strict_json_dict", None)
    force_refresh = False
    if raw_dict is not None:
        if not isinstance(raw_dict, Mapping):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INPUT_FILE_ERROR,
                        field_path="<body_json>",
                        message="Optional request body must be a JSON object.",
                        remediation="Send {} or omit request body.",
                    )
                ]
            )
        extra = set(raw_dict.keys()) - {"force_refresh"}
        if extra:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNKNOWN_FIELD_FORBIDDEN,
                        field_path="<root>",
                        message=f"Unknown request field(s): {sorted(extra)}.",
                        remediation="Only optional boolean 'force_refresh' is accepted.",
                    )
                ]
            )
        fr = raw_dict.get("force_refresh", False)
        if not isinstance(fr, bool):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="force_refresh",
                        message="force_refresh must be a strict boolean.",
                        remediation="Supply true or false.",
                    )
                ]
            )
        force_refresh = fr
    return get_or_run_research_suite(force_refresh=force_refresh)


@router.get(
    "/research/benchmarks",
    summary="Retrieve recorded standard benchmark telemetry or live quick-profile metrics",
)
def get_benchmarks() -> dict[str, Any]:
    """Serve verified throughput, latency percentiles, cProfile hotspots, and host metadata."""
    return get_benchmark_results()
