"""Validation, comparability, provenance labeling, and disclaimer helpers for demand."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Context, Decimal, Overflow
from fractions import Fraction

from indenture.demand.models import (
    AuctionConfig,
    AuctionConfigLike,
    InvestorOrder,
    InvestorOrderLike,
    ObservedDataPoint,
    ObservedDemandManifest,
    ObservedDemandManifestLike,
    OrderBookDemandManifest,
    OrderBookDemandManifestLike,
)
from indenture.domain.enums import DataProvenance, DemandEstimationMode, ObservationType
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.numerics.context import fraction_to_policy_decimal, reject_float_value

LOG_LOG_CAVEATS: tuple[str, ...] = (
    (
        "ASSOCIATION_NOT_CAUSAL: Log-log OLS estimates conditional correlation in this sample, "
        "not automatically a causal structural demand curve."
    ),
    (
        "ENDOGENEITY_AND_IDENTIFICATION_LIMITATION: Observed market prices and quantities may be "
        "jointly determined by supply shifts."
    ),
    (
        "QUANTITY_PROXY_CAVEAT: Elasticity applies solely to the declared ObservationType "
        "and normalized quantity_unit."
    ),
)

CHAIN_RULE_CAVEATS: tuple[str, ...] = (
    (
        "CHAIN_RULE_IDENTITY_NOT_EMPIRICAL_GUARANTEE: "
        "d ln Q / d ln P = (d ln Q / dy) / (d ln P / dy) is exact for the modelled "
        "smooth yield-demand function only."
    ),
)


def provenance_banner(
    estimation_mode: DemandEstimationMode,
    data_provenance: DataProvenance,
) -> str:
    """Return explicit prominent provenance and mode label (FR-DEM-01 / ADR-003)."""
    if data_provenance == DataProvenance.SYNTHETIC_EXPERIMENT:
        return f"[SYNTHETIC_EXPERIMENT | {estimation_mode.value}]"
    return f"[EMPIRICAL | {estimation_mode.value}]"


def coerce_observed_manifest(raw: ObservedDemandManifestLike) -> ObservedDemandManifest:
    """Convert structural ObservedDemandManifestLike into pure immutable ObservedDemandManifest."""
    if isinstance(raw, ObservedDemandManifest):
        return raw
    if raw.estimation_mode != DemandEstimationMode.OBSERVED_PRICE_QUANTITY:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="estimation_mode",
                    message=(
                        f"Expected estimation_mode OBSERVED_PRICE_QUANTITY, got "
                        f"{raw.estimation_mode.value}."
                    ),
                    remediation="Do not coerce ORDERBOOK_IMPLIED inputs into observed estimators.",
                )
            ]
        )
    points = tuple(
        ObservedDataPoint(
            observation_id=pt.observation_id,
            observed_at=pt.observed_at,
            price=pt.price,
            quantity=pt.quantity,
            observation_type=pt.observation_type,
        )
        for pt in raw.observations
    )
    return ObservedDemandManifest(
        schema_version=raw.schema_version,
        instrument_id=raw.instrument_id,
        estimation_mode=raw.estimation_mode,
        data_provenance=raw.data_provenance,
        price_basis=raw.price_basis,
        quantity_unit=raw.quantity_unit,
        observations=points,
    )


def coerce_auction_config(raw: AuctionConfigLike) -> AuctionConfig:
    """Convert structural AuctionConfigLike into pure immutable AuctionConfig."""
    if isinstance(raw, AuctionConfig):
        return raw
    return AuctionConfig(
        supply_quantity=raw.supply_quantity,
        auction_method=raw.auction_method,
        lot_size=raw.lot_size,
        tie_breaking=raw.tie_breaking,
        non_competitive_allocation=raw.non_competitive_allocation,
        non_competitive_cap=raw.non_competitive_cap,
        cut_off_price_floor=raw.cut_off_price_floor,
    )


def coerce_orderbook_manifest(raw: OrderBookDemandManifestLike) -> OrderBookDemandManifest:
    """Convert structural OrderBookDemandManifestLike into pure OrderBookDemandManifest."""
    if isinstance(raw, OrderBookDemandManifest):
        return raw
    if raw.estimation_mode != DemandEstimationMode.ORDERBOOK_IMPLIED:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="estimation_mode",
                    message=(
                        f"Expected estimation_mode ORDERBOOK_IMPLIED, got "
                        f"{raw.estimation_mode.value}."
                    ),
                    remediation=(
                        "Do not coerce OBSERVED_PRICE_QUANTITY inputs into order-book analytics."
                    ),
                )
            ]
        )
    orders = tuple(_coerce_order(o) for o in raw.orders)
    auction_cfg = coerce_auction_config(raw.auction) if raw.auction is not None else None
    return OrderBookDemandManifest(
        schema_version=raw.schema_version,
        instrument_id=raw.instrument_id,
        estimation_mode=raw.estimation_mode,
        data_provenance=raw.data_provenance,
        price_basis=raw.price_basis,
        quantity_unit=raw.quantity_unit,
        orders=orders,
        auction=auction_cfg,
    )


def _coerce_order(raw: InvestorOrderLike) -> InvestorOrder:
    if isinstance(raw, InvestorOrder):
        return raw
    return InvestorOrder(
        order_id=raw.order_id,
        instrument_id=raw.instrument_id,
        quantity=raw.quantity,
        quantity_unit=raw.quantity_unit,
        limit_type=raw.limit_type,
        limit_value=raw.limit_value,
        valid_from=raw.valid_from,
        valid_until=raw.valid_until,
        source_type=raw.source_type,
        is_non_competitive=raw.is_non_competitive,
    )


def resolve_quantity_scale_factor(
    source_unit: str,
    target_unit: str,
    unit_conversion_factors: Mapping[str, Decimal | str | int] | None,
) -> Fraction:
    """Resolve explicit quantity scaling ratio into target_unit without silent guessing."""
    if source_unit == target_unit:
        return Fraction(1, 1)
    if (
        unit_conversion_factors is None
        or source_unit not in unit_conversion_factors
        or target_unit not in unit_conversion_factors
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MISSING_CONVENTION_CONTEXT,
                    field_path="quantity_unit",
                    message=(
                        f"Cannot normalize quantity_unit '{source_unit}' to '{target_unit}' "
                        "without explicit conversion factors for both units."
                    ),
                    remediation="Supply consistent units or explicit unit_conversion_factors.",
                )
            ]
        )
    src_dec = reject_float_value(unit_conversion_factors[source_unit], "unit_conversion.source")
    tgt_dec = reject_float_value(unit_conversion_factors[target_unit], "unit_conversion.target")
    if src_dec <= Decimal("0") or tgt_dec <= Decimal("0"):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="unit_conversion_factors",
                    message="Quantity unit conversion factors must be strictly positive (> 0).",
                    remediation="Supply positive unit scale factors.",
                )
            ]
        )
    return Fraction(src_dec) / Fraction(tgt_dec)


def fraction_to_demand_decimal(exact: Fraction, ctx: Context, field_path: str) -> Decimal:
    """Convert an exact Fraction to Decimal under ``ctx``, mapping Overflow cleanly."""
    try:
        return fraction_to_policy_decimal(exact, ctx)
    except Overflow as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=field_path,
                    message="Quantity or price value overflows DecimalPolicy exponent limits.",
                    remediation="Supply bounded magnitudes or widen DecimalPolicy emax.",
                )
            ]
        ) from exc


def validate_observation_type_comparability(
    observation_types: Sequence[ObservationType],
    *,
    allow_mixed_observation_types: bool = False,
) -> tuple[str, ...]:
    """Ensure demand observations do not mix incompatible quantity meanings (FR-DEM-10)."""
    distinct = sorted({t.value for t in observation_types})
    if len(distinct) > 1:
        if not allow_mixed_observation_types:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INSUFFICIENT_DEMAND_DATA,
                        field_path="observations.observation_type",
                        message=(
                            f"Observations mix non-interchangeable types {distinct}; "
                            "indications, submitted bids, accepted bids, and executed proxies "
                            "are not comparable without explicit override."
                        ),
                        remediation="Filter to a single ObservationType.",
                    )
                ]
            )
        return (
            (
                f"MIXED_OBSERVATION_TYPES: Pooled {distinct} under explicit override; "
                "interpret with caution."
            ),
        )
    return ()
