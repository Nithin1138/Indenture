"""Bounded synchronous batch valuation endpoint."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from indenture.api.errors import require_strict_json_dict
from indenture.api.schemas.requests import BatchValuationRequest
from indenture.api.schemas.responses import ApiErrorResponse
from indenture.api.services.batch_service import run_http_batch

router = APIRouter(prefix="/api/v1", tags=["batch"])


@router.post(
    "/valuations/batch",
    responses={
        400: {"model": ApiErrorResponse},
        413: {"model": ApiErrorResponse},
        422: {"model": ApiErrorResponse},
    },
    summary="Execute bounded deterministic sequential or process-pool batch valuation",
)
def batch_valuation(
    body: BatchValuationRequest,
    request: Request,
) -> dict[str, Any]:
    """Run error-isolated deterministic batch valuations respecting HTTP item/byte bounds."""
    _ = body
    raw_dict = require_strict_json_dict(getattr(request.state, "strict_json_dict", None))
    return run_http_batch(raw_dict)
