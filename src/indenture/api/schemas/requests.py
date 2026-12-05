"""Strict HTTP request models rejecting unknown keys, coercion, and hidden defaults."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from indenture.batch.models import DEFAULT_PARALLEL_THRESHOLD, BatchExecutionMode
from indenture.demand.models import SamePriceAggregationMode
from indenture.domain.enums import MarketDataType
from indenture.schema.common import AwareISODatetime, ExactBool, NonEmptyStr, PositiveInt
from indenture.schema.demand import ObservedDemandInput, OrderBookDemandInput
from indenture.schema.marketdata import MarketSnapshotInput
from indenture.schema.termsheet import TermSheetInput


class ApiStrictModel(BaseModel):
    """Base HTTP schema forbidding unknown fields without breaking JSON StrEnum parsing."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class ValidateTermSheetRequest(ApiStrictModel):
    """Request envelope for POST /api/v1/termsheets/validate."""

    termsheet: dict[str, Any]


class PriceValuationRequest(ApiStrictModel):
    """Request envelope for POST /api/v1/valuations/price."""

    termsheet: TermSheetInput
    market: MarketSnapshotInput | list[MarketSnapshotInput]
    as_of: AwareISODatetime
    policy: dict[str, Any]
    target_data_type: MarketDataType | None = None
    include_arsc: ExactBool = False
    include_risk: ExactBool = True


class BatchValuationRequest(ApiStrictModel):
    """Request envelope for POST /api/v1/valuations/batch."""

    manifest_version: NonEmptyStr
    batch_id: NonEmptyStr
    items: list[dict[str, Any]]
    execution_mode: BatchExecutionMode = BatchExecutionMode.AUTO
    workers: PositiveInt = 4
    parallel_threshold: PositiveInt = DEFAULT_PARALLEL_THRESHOLD


class ObservedDemandRequest(ApiStrictModel):
    """Request envelope for POST /api/v1/demand/observed."""

    demand: ObservedDemandInput
    aggregation_mode: SamePriceAggregationMode = SamePriceAggregationMode.NONE
    exclude_non_positive: ExactBool = False
    allow_mixed_observation_types: ExactBool = False


class OrderBookDemandRequest(ApiStrictModel):
    """Request envelope for POST /api/v1/demand/orderbook."""

    termsheet: TermSheetInput
    orderbook: OrderBookDemandInput
    as_of: AwareISODatetime | None = None


class ReceiptVerifyRequest(ApiStrictModel):
    """Request envelope for POST /api/v1/receipts/verify and /receipts/replay."""

    receipt: dict[str, Any]
    trusted_digest: str | None = Field(default=None)
