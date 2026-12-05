"""Separated observed and order-book demand elasticity analytics package."""

from __future__ import annotations

from indenture.demand.diagnostics import (
    CHAIN_RULE_CAVEATS,
    LOG_LOG_CAVEATS,
    coerce_auction_config,
    coerce_observed_manifest,
    coerce_orderbook_manifest,
    provenance_banner,
    resolve_quantity_scale_factor,
    validate_observation_type_comparability,
)
from indenture.demand.models import (
    AuctionClearingResult,
    AuctionConfig,
    AuctionOrderAllocation,
    DemandCurveStep,
    InvestorOrder,
    LogLogRegressionResult,
    MappedInvestorOrder,
    ObservedDataPoint,
    ObservedDemandManifest,
    OrderBookDemandCurveResult,
    OrderBookDemandManifest,
    SamePriceAggregationMode,
    StepCurveArcElasticityResult,
    SyntheticDemandDataset,
    TwoPointArcElasticityResult,
    YieldSpaceChainRuleResult,
)
from indenture.demand.observed import (
    estimate_log_log_elasticity,
    estimate_two_point_arc_elasticity,
)
from indenture.demand.orderbook import (
    build_orderbook_demand_curve,
    clear_order_book_auction,
    compute_stepwise_arc_elasticity,
    query_cumulative_demand,
    transform_yield_elasticity_to_price,
)
from indenture.demand.synthetic import (
    SYNTHETIC_GENERATOR_VERSION,
    generate_concentrated_stress_order_book,
    generate_heterogeneous_order_book,
    generate_isoelastic_observed_demand,
    generate_yield_exponential_demand,
)

__all__ = [
    "CHAIN_RULE_CAVEATS",
    "LOG_LOG_CAVEATS",
    "SYNTHETIC_GENERATOR_VERSION",
    "AuctionClearingResult",
    "AuctionConfig",
    "AuctionOrderAllocation",
    "DemandCurveStep",
    "InvestorOrder",
    "LogLogRegressionResult",
    "MappedInvestorOrder",
    "ObservedDataPoint",
    "ObservedDemandManifest",
    "OrderBookDemandCurveResult",
    "OrderBookDemandManifest",
    "SamePriceAggregationMode",
    "StepCurveArcElasticityResult",
    "SyntheticDemandDataset",
    "TwoPointArcElasticityResult",
    "YieldSpaceChainRuleResult",
    "build_orderbook_demand_curve",
    "clear_order_book_auction",
    "coerce_auction_config",
    "coerce_observed_manifest",
    "coerce_orderbook_manifest",
    "compute_stepwise_arc_elasticity",
    "estimate_log_log_elasticity",
    "estimate_two_point_arc_elasticity",
    "generate_concentrated_stress_order_book",
    "generate_heterogeneous_order_book",
    "generate_isoelastic_observed_demand",
    "generate_yield_exponential_demand",
    "provenance_banner",
    "query_cumulative_demand",
    "resolve_quantity_scale_factor",
    "transform_yield_elasticity_to_price",
    "validate_observation_type_comparability",
]
