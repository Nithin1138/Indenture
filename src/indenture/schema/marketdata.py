"""Strict Pydantic input schemas for market-data snapshots."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from pydantic import ValidationError, model_validator

from indenture.domain.enums import MarketDataType
from indenture.domain.errors import ErrorCode
from indenture.schema.common import (
    AwareISODatetime,
    CurrencyCode,
    ExactBool,
    NonEmptyStr,
    StrictFinancialDecimal,
    StrictSchemaModel,
    custom_validation_error,
    translate_pydantic_error,
)


class MarketQualityMetadataSchema(StrictSchemaModel):
    """Quality policy and provenance metadata for a market observation."""

    is_synthetic: ExactBool
    quality_policy_id: NonEmptyStr
    quality_policy_version: NonEmptyStr


class MarketSnapshotInput(StrictSchemaModel):
    """Immutable market-snapshot boundary schema."""

    snapshot_schema_version: NonEmptyStr
    snapshot_id: NonEmptyStr
    instrument_id: NonEmptyStr
    observed_at: AwareISODatetime
    received_at: AwareISODatetime
    data_type: MarketDataType
    value: StrictFinancialDecimal
    unit: NonEmptyStr
    currency: CurrencyCode
    source: NonEmptyStr
    quality_metadata: MarketQualityMetadataSchema

    @model_validator(mode="after")
    def _validate_positive_quote_value(self) -> MarketSnapshotInput:
        if self.data_type in {
            MarketDataType.CLEAN_PRICE,
            MarketDataType.DIRTY_PRICE,
            MarketDataType.DISCOUNT_FACTOR,
        } and self.value <= Decimal("0"):
            raise custom_validation_error(
                ErrorCode.INVALID_INPUT_TYPE,
                f"{self.data_type.value} snapshot value must be strictly positive (> 0).",
                "Supply a positive market quote value.",
            )
        return self


def parse_market_snapshot(raw: Mapping[str, Any]) -> MarketSnapshotInput:
    """Validate and parse a raw market-snapshot mapping with typed errors."""
    try:
        return MarketSnapshotInput.model_validate(raw)
    except ValidationError as exc:
        raise translate_pydantic_error(exc) from exc
