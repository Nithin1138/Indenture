"""Snapshot-bound bond pricing endpoint."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from indenture.api.errors import require_strict_json_dict
from indenture.api.schemas.requests import PriceValuationRequest
from indenture.api.schemas.responses import ApiErrorResponse
from indenture.api.services.valuation_service import price_single_bond

router = APIRouter(prefix="/api/v1", tags=["valuation"])


@router.post(
    "/valuations/price",
    responses={
        400: {"model": ApiErrorResponse},
        413: {"model": ApiErrorResponse},
        422: {"model": ApiErrorResponse},
    },
    summary="Compute full snapshot-bound bond valuation, cash flows, risk, ARSC, and receipt",
)
def price_valuation(
    body: PriceValuationRequest,
    request: Request,
) -> dict[str, Any]:
    """Execute complete deterministic single-bond valuation and issue evidence receipt."""
    _ = body
    raw_dict = require_strict_json_dict(getattr(request.state, "strict_json_dict", None))
    return price_single_bond(raw_dict)
