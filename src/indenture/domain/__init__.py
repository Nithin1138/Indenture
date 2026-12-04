"""Pure financial domain layer for Indenture."""

from __future__ import annotations

from indenture.domain.canonical import canonical_json_encode, sha256_canonical_json
from indenture.domain.contract import (
    CanonicalBondContract,
    QuoteSpec,
    ScheduleSpec,
    SettlementSpec,
    YieldConventionSpec,
)
from indenture.domain.decimals import (
    canonical_decimal_str,
    parse_strict_decimal,
    safe_value_preview,
)
from indenture.domain.enums import (
    ArscStatus,
    AuctionMethod,
    BusinessDayConvention,
    DataProvenance,
    DayCountConvention,
    DemandEstimationMode,
    GenerationDirection,
    InstrumentType,
    MarketDataType,
    MarketQuoteUnit,
    NonCompetitiveAllocationMode,
    ObservationType,
    OrderLimitType,
    PriceBasis,
    QuoteBasis,
    RoundingMode,
    StubRule,
    TieBreakingRule,
    TrustOutcome,
    TrustReasonCode,
    YieldCompoundingMethod,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

__all__ = [
    "ArscStatus",
    "AuctionMethod",
    "BusinessDayConvention",
    "CanonicalBondContract",
    "DataProvenance",
    "DayCountConvention",
    "DemandEstimationMode",
    "ErrorCode",
    "ErrorDetail",
    "GenerationDirection",
    "IndentureError",
    "InstrumentType",
    "MarketDataType",
    "MarketQuoteUnit",
    "NonCompetitiveAllocationMode",
    "ObservationType",
    "OrderLimitType",
    "PriceBasis",
    "QuoteBasis",
    "QuoteSpec",
    "RoundingMode",
    "ScheduleSpec",
    "SettlementSpec",
    "StubRule",
    "TieBreakingRule",
    "TrustOutcome",
    "TrustReasonCode",
    "YieldCompoundingMethod",
    "YieldConventionSpec",
    "canonical_decimal_str",
    "canonical_json_encode",
    "parse_strict_decimal",
    "safe_value_preview",
    "sha256_canonical_json",
]
