"""Strictly separated Mode A observed & Mode B order-book demand endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from indenture.api.errors import require_strict_json_dict
from indenture.api.schemas.requests import ObservedDemandRequest, OrderBookDemandRequest
from indenture.api.schemas.responses import ApiErrorResponse
from indenture.api.services.demand_service import (
    execute_observed_demand,
    execute_orderbook_demand,
)

router = APIRouter(prefix="/api/v1", tags=["demand"])


@router.post(
    "/demand/observed",
    responses={400: {"model": ApiErrorResponse}, 422: {"model": ApiErrorResponse}},
    summary="Mode A: Observed price/quantity arc elasticity or gated log-log OLS",
)
def demand_observed(
    body: ObservedDemandRequest,
    request: Request,
) -> dict[str, Any]:
    """Estimate elasticity strictly from observed price/quantity series with provenance."""
    _ = body
    raw_dict = require_strict_json_dict(getattr(request.state, "strict_json_dict", None))
    return execute_observed_demand(raw_dict)


@router.post(
    "/demand/orderbook",
    responses={400: {"model": ApiErrorResponse}, 422: {"model": ApiErrorResponse}},
    summary="Mode B: Nonlinear kernel order-book reservation curve and optional auction clearing",
)
def demand_orderbook(
    body: OrderBookDemandRequest,
    request: Request,
) -> dict[str, Any]:
    """Build stepwise reservation demand curve and run optional uniform/discriminatory auction."""
    _ = body
    raw_dict = require_strict_json_dict(getattr(request.state, "strict_json_dict", None))
    return execute_orderbook_demand(raw_dict)
