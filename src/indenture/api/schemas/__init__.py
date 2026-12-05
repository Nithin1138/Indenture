"""Strict Pydantic request/response models for Indenture HTTP API."""

from __future__ import annotations

from indenture.api.schemas.requests import (
    BatchValuationRequest,
    ObservedDemandRequest,
    OrderBookDemandRequest,
    PriceValuationRequest,
    ReceiptVerifyRequest,
    ValidateTermSheetRequest,
)
from indenture.api.schemas.responses import (
    ApiErrorResponse,
    CapabilitiesResponse,
    ErrorDetailModel,
    FixtureDetailResponse,
    FixtureListResponse,
    HealthResponse,
    ValidateTermSheetResponse,
)

__all__ = [
    "ApiErrorResponse",
    "BatchValuationRequest",
    "CapabilitiesResponse",
    "ErrorDetailModel",
    "FixtureDetailResponse",
    "FixtureListResponse",
    "HealthResponse",
    "ObservedDemandRequest",
    "OrderBookDemandRequest",
    "PriceValuationRequest",
    "ReceiptVerifyRequest",
    "ValidateTermSheetRequest",
    "ValidateTermSheetResponse",
]
