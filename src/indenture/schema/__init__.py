"""Untrusted boundary validation schemas for Indenture."""

from __future__ import annotations

from indenture.schema.common import StrictSchemaModel, translate_pydantic_error
from indenture.schema.demand import (
    AuctionConfigInput,
    InvestorOrderInput,
    ObservedDataPointInput,
    ObservedDemandInput,
    OrderBookDemandInput,
    parse_observed_demand,
    parse_orderbook_demand,
)
from indenture.schema.marketdata import (
    MarketQualityMetadataSchema,
    MarketSnapshotInput,
    parse_market_snapshot,
)
from indenture.schema.termsheet import (
    QuoteConfigSchema,
    ScheduleConfigSchema,
    SettlementConfigSchema,
    TermSheetInput,
    TermSheetProvenanceSchema,
    YieldConventionSchema,
)

__all__ = [
    "AuctionConfigInput",
    "InvestorOrderInput",
    "MarketQualityMetadataSchema",
    "MarketSnapshotInput",
    "ObservedDataPointInput",
    "ObservedDemandInput",
    "OrderBookDemandInput",
    "QuoteConfigSchema",
    "ScheduleConfigSchema",
    "SettlementConfigSchema",
    "StrictSchemaModel",
    "TermSheetInput",
    "TermSheetProvenanceSchema",
    "YieldConventionSchema",
    "parse_market_snapshot",
    "parse_observed_demand",
    "parse_orderbook_demand",
    "translate_pydantic_error",
]
