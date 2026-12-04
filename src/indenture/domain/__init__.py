"""Pure financial domain layer for Indenture."""

from __future__ import annotations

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
    AuctionMethod,
    BusinessDayConvention,
    DataProvenance,
    DayCountConvention,
    DemandEstimationMode,
    GenerationDirection,
    InstrumentType,
    MarketDataType,
    NonCompetitiveAllocationMode,
    ObservationType,
    OrderLimitType,
    PriceBasis,
    QuoteBasis,
    RoundingMode,
    StubRule,
    TieBreakingRule,
    YieldCompoundingMethod,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

__all__ = [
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
    "YieldCompoundingMethod",
    "YieldConventionSpec",
    "canonical_decimal_str",
    "parse_strict_decimal",
    "safe_value_preview",
]
