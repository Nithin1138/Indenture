"""Immutable pure-domain models and structural protocols for demand analytics."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Protocol, runtime_checkable

from indenture.domain.decimals import safe_value_preview
from indenture.domain.enums import (
    AuctionMethod,
    DataProvenance,
    DemandEstimationMode,
    NonCompetitiveAllocationMode,
    ObservationType,
    OrderLimitType,
    PriceBasis,
    TieBreakingRule,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.numerics.context import (
    DEFAULT_DECIMAL_POLICY,
    DecimalPolicy,
    reject_float_value,
)


class SamePriceAggregationMode(StrEnum):
    """Explicit documented rule for handling repeated price observations in OLS."""

    NONE = "NONE"
    SUM_QUANTITIES = "SUM_QUANTITIES"
    MEAN_QUANTITY = "MEAN_QUANTITY"


@runtime_checkable
class ObservedDataPointLike(Protocol):
    """Structural protocol satisfied by schema and domain observed demand points."""

    @property
    def observation_id(self) -> str: ...

    @property
    def observed_at(self) -> datetime: ...

    @property
    def price(self) -> Decimal: ...

    @property
    def quantity(self) -> Decimal: ...

    @property
    def observation_type(self) -> ObservationType: ...


@runtime_checkable
class ObservedDemandManifestLike(Protocol):
    """Structural protocol satisfied by observed demand manifests."""

    @property
    def schema_version(self) -> str: ...

    @property
    def instrument_id(self) -> str: ...

    @property
    def estimation_mode(self) -> DemandEstimationMode: ...

    @property
    def data_provenance(self) -> DataProvenance: ...

    @property
    def price_basis(self) -> PriceBasis: ...

    @property
    def quantity_unit(self) -> str: ...

    @property
    def observations(self) -> Sequence[ObservedDataPointLike]: ...


@runtime_checkable
class InvestorOrderLike(Protocol):
    """Structural protocol satisfied by investor orders."""

    @property
    def order_id(self) -> str: ...

    @property
    def instrument_id(self) -> str: ...

    @property
    def quantity(self) -> Decimal: ...

    @property
    def quantity_unit(self) -> str: ...

    @property
    def limit_type(self) -> OrderLimitType | None: ...

    @property
    def limit_value(self) -> Decimal | None: ...

    @property
    def valid_from(self) -> datetime: ...

    @property
    def valid_until(self) -> datetime: ...

    @property
    def source_type(self) -> str: ...

    @property
    def is_non_competitive(self) -> bool: ...


@runtime_checkable
class AuctionConfigLike(Protocol):
    """Structural protocol satisfied by auction clearing configurations."""

    @property
    def supply_quantity(self) -> Decimal: ...

    @property
    def auction_method(self) -> AuctionMethod: ...

    @property
    def lot_size(self) -> Decimal: ...

    @property
    def tie_breaking(self) -> TieBreakingRule: ...

    @property
    def non_competitive_allocation(self) -> NonCompetitiveAllocationMode: ...

    @property
    def non_competitive_cap(self) -> Decimal | None: ...

    @property
    def cut_off_price_floor(self) -> Decimal | None: ...


@runtime_checkable
class OrderBookDemandManifestLike(Protocol):
    """Structural protocol satisfied by order-book demand manifests."""

    @property
    def schema_version(self) -> str: ...

    @property
    def instrument_id(self) -> str: ...

    @property
    def estimation_mode(self) -> DemandEstimationMode: ...

    @property
    def data_provenance(self) -> DataProvenance: ...

    @property
    def price_basis(self) -> PriceBasis: ...

    @property
    def quantity_unit(self) -> str: ...

    @property
    def orders(self) -> Sequence[InvestorOrderLike]: ...

    @property
    def auction(self) -> AuctionConfigLike | None: ...


def _require_non_empty(value: object, field_path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM,
                    field_path=field_path,
                    message=f"Required field '{field_path}' must be a non-empty string.",
                    remediation=f"Provide a non-empty string for {field_path}.",
                    value_preview=safe_value_preview(value),
                )
            ]
        )
    return value.strip()


def _require_aware_dt(value: object, field_path: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=field_path,
                    message=f"Timestamp '{field_path}' must be timezone-aware.",
                    remediation="Supply a timezone-aware datetime.",
                    value_preview=safe_value_preview(value),
                )
            ]
        )
    return value


@dataclass(frozen=True, slots=True)
class ObservedDataPoint:
    """Single immutable observed price/quantity point with quantity provenance."""

    observation_id: str
    observed_at: datetime
    price: Decimal
    quantity: Decimal
    observation_type: ObservationType
    decimal_policy: DecimalPolicy = field(
        default=DEFAULT_DECIMAL_POLICY, kw_only=True, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "observation_id",
            _require_non_empty(self.observation_id, "observation.observation_id"),
        )
        _require_aware_dt(self.observed_at, "observation.observed_at")
        p = reject_float_value(self.price, "observation.price", policy=self.decimal_policy)
        q = reject_float_value(self.quantity, "observation.quantity", policy=self.decimal_policy)
        if p <= Decimal("0"):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="observation.price",
                        message="Observed price must be strictly positive (> 0).",
                        remediation="Supply price > 0.",
                        value_preview=safe_value_preview(p),
                    )
                ]
            )
        if q < Decimal("0"):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="observation.quantity",
                        message="Observed quantity cannot be negative.",
                        remediation="Supply quantity >= 0.",
                        value_preview=safe_value_preview(q),
                    )
                ]
            )
        if not isinstance(self.observation_type, ObservationType):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="observation.observation_type",
                        message="Expected ObservationType enum.",
                        remediation="Provide a supported ObservationType.",
                    )
                ]
            )
        object.__setattr__(self, "price", p)
        object.__setattr__(self, "quantity", q)


@dataclass(frozen=True, slots=True)
class ObservedDemandManifest:
    """Pure immutable manifest for observed price/quantity elasticity estimation."""

    schema_version: str
    instrument_id: str
    estimation_mode: DemandEstimationMode
    data_provenance: DataProvenance
    price_basis: PriceBasis
    quantity_unit: str
    observations: tuple[ObservedDataPoint, ...]

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "schema_version", _require_non_empty(self.schema_version, "schema_version")
        )
        object.__setattr__(
            self, "instrument_id", _require_non_empty(self.instrument_id, "instrument_id")
        )
        object.__setattr__(
            self, "quantity_unit", _require_non_empty(self.quantity_unit, "quantity_unit")
        )
        if self.estimation_mode != DemandEstimationMode.OBSERVED_PRICE_QUANTITY:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="estimation_mode",
                        message=(
                            "ObservedDemandManifest requires estimation_mode "
                            "OBSERVED_PRICE_QUANTITY."
                        ),
                        remediation="Use OBSERVED_PRICE_QUANTITY without cross-mode coercion.",
                    )
                ]
            )
        if not isinstance(self.data_provenance, DataProvenance):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="data_provenance",
                        message="Expected DataProvenance enum.",
                        remediation="Supply EMPIRICAL or SYNTHETIC_EXPERIMENT.",
                    )
                ]
            )
        if not isinstance(self.price_basis, PriceBasis):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="price_basis",
                        message="Expected PriceBasis enum.",
                        remediation="Supply CLEAN_PRICE or DIRTY_PRICE.",
                    )
                ]
            )
        if not self.observations:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INSUFFICIENT_DEMAND_DATA,
                        field_path="observations",
                        message="observations cannot be empty.",
                        remediation="Provide at least one observation.",
                    )
                ]
            )
        seen_obs: set[str] = set()
        for pt in self.observations:
            if not isinstance(pt, ObservedDataPoint):
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path="observations",
                            message="Each observation must be an ObservedDataPoint instance.",
                            remediation="Construct ObservedDataPoint items cleanly.",
                        )
                    ]
                )
            if pt.observation_id in seen_obs:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path="observations.observation_id",
                            message=f"Duplicate observation_id '{pt.observation_id}'.",
                            remediation="Ensure every observation_id in manifest is unique.",
                        )
                    ]
                )
            seen_obs.add(pt.observation_id)


@dataclass(frozen=True, slots=True)
class InvestorOrder:
    """Pure immutable investor order supporting limit yield, limit price, or non-competitive."""

    order_id: str
    instrument_id: str
    quantity: Decimal
    quantity_unit: str
    limit_type: OrderLimitType | None
    limit_value: Decimal | None
    valid_from: datetime
    valid_until: datetime
    source_type: str
    is_non_competitive: bool = False
    decimal_policy: DecimalPolicy = field(
        default=DEFAULT_DECIMAL_POLICY, kw_only=True, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        object.__setattr__(self, "order_id", _require_non_empty(self.order_id, "order.order_id"))
        object.__setattr__(
            self, "instrument_id", _require_non_empty(self.instrument_id, "order.instrument_id")
        )
        object.__setattr__(
            self, "quantity_unit", _require_non_empty(self.quantity_unit, "order.quantity_unit")
        )
        object.__setattr__(
            self, "source_type", _require_non_empty(self.source_type, "order.source_type")
        )
        q = reject_float_value(self.quantity, "order.quantity", policy=self.decimal_policy)
        if q <= Decimal("0"):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="order.quantity",
                        message="Order quantity must be > 0.",
                        remediation="Provide a positive order quantity.",
                    )
                ]
            )
        object.__setattr__(self, "quantity", q)
        _require_aware_dt(self.valid_from, "order.valid_from")
        _require_aware_dt(self.valid_until, "order.valid_until")
        if self.valid_from >= self.valid_until:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_DATE_ORDER,
                        field_path="order.valid_window",
                        message="valid_from must precede valid_until.",
                        remediation="Ensure valid_from < valid_until.",
                    )
                ]
            )
        if not isinstance(self.is_non_competitive, bool):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="order.is_non_competitive",
                        message="is_non_competitive must be bool.",
                        remediation="Use True or False.",
                    )
                ]
            )
        if self.is_non_competitive:
            if self.limit_type is not None or self.limit_value is not None:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path="order.limit_value",
                            message=(
                                "Non-competitive order must set limit_type and limit_value to None."
                            ),
                            remediation="Clear competitive limits for non-competitive orders.",
                        )
                    ]
                )
        else:
            if self.limit_type is None or self.limit_value is None:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.MISSING_REQUIRED_TERM,
                            field_path="order.limit_value",
                            message="Competitive order requires both limit_type and limit_value.",
                            remediation="Provide MINIMUM_YIELD or MAXIMUM_PRICE limit.",
                        )
                    ]
                )
            if not isinstance(self.limit_type, OrderLimitType):
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path="order.limit_type",
                            message="Expected OrderLimitType enum.",
                            remediation="Supply MINIMUM_YIELD or MAXIMUM_PRICE.",
                        )
                    ]
                )
            lv = reject_float_value(
                self.limit_value, "order.limit_value", policy=self.decimal_policy
            )
            if self.limit_type == OrderLimitType.MAXIMUM_PRICE and lv <= Decimal("0"):
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path="order.limit_value",
                            message="MAXIMUM_PRICE limit_value must be > 0.",
                            remediation="Supply positive maximum price.",
                        )
                    ]
                )
            object.__setattr__(self, "limit_value", lv)


@dataclass(frozen=True, slots=True)
class AuctionConfig:
    """Explicit auction clearing configuration without hidden defaults."""

    supply_quantity: Decimal
    auction_method: AuctionMethod
    lot_size: Decimal
    tie_breaking: TieBreakingRule
    non_competitive_allocation: NonCompetitiveAllocationMode
    non_competitive_cap: Decimal | None = None
    cut_off_price_floor: Decimal | None = None

    def __post_init__(self) -> None:
        sq = reject_float_value(self.supply_quantity, "auction.supply_quantity")
        ls = reject_float_value(self.lot_size, "auction.lot_size")
        if sq <= Decimal("0") or ls <= Decimal("0"):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="auction",
                        message="supply_quantity and lot_size must both be > 0.",
                        remediation="Supply positive auction supply and lot_size.",
                    )
                ]
            )
        object.__setattr__(self, "supply_quantity", sq)
        object.__setattr__(self, "lot_size", ls)
        if (
            not isinstance(self.auction_method, AuctionMethod)
            or not isinstance(self.tie_breaking, TieBreakingRule)
            or not isinstance(self.non_competitive_allocation, NonCompetitiveAllocationMode)
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="auction",
                        message=(
                            "auction_method, tie_breaking, and non_competitive_allocation "
                            "must be valid explicit enum values."
                        ),
                        remediation=(
                            "Supply AuctionMethod, TieBreakingRule, NonCompetitiveAllocationMode."
                        ),
                    )
                ]
            )
        if self.non_competitive_allocation == NonCompetitiveAllocationMode.CAPPED_PRO_RATA:
            if self.non_competitive_cap is None:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.MISSING_REQUIRED_TERM,
                            field_path="auction.non_competitive_cap",
                            message="CAPPED_PRO_RATA requires non_competitive_cap.",
                            remediation="Specify 0 < non_competitive_cap <= supply_quantity.",
                        )
                    ]
                )
            cap = reject_float_value(self.non_competitive_cap, "auction.non_competitive_cap")
            if cap <= Decimal("0") or cap > sq:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path="auction.non_competitive_cap",
                            message="non_competitive_cap must satisfy 0 < cap <= supply_quantity.",
                            remediation="Keep cap within total auction supply.",
                        )
                    ]
                )
            object.__setattr__(self, "non_competitive_cap", cap)
        elif self.non_competitive_cap is not None:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="auction.non_competitive_cap",
                        message="non_competitive_cap must be None when mode is NONE.",
                        remediation="Set cap=None or mode=CAPPED_PRO_RATA.",
                    )
                ]
            )
        if self.cut_off_price_floor is not None:
            floor = reject_float_value(self.cut_off_price_floor, "auction.cut_off_price_floor")
            if floor <= Decimal("0"):
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path="auction.cut_off_price_floor",
                            message="cut_off_price_floor must be > 0.",
                            remediation="Specify positive floor price or None.",
                        )
                    ]
                )
            object.__setattr__(self, "cut_off_price_floor", floor)


@dataclass(frozen=True, slots=True)
class OrderBookDemandManifest:
    """Pure immutable manifest for order-book-implied demand and auction clearing."""

    schema_version: str
    instrument_id: str
    estimation_mode: DemandEstimationMode
    data_provenance: DataProvenance
    price_basis: PriceBasis
    quantity_unit: str
    orders: tuple[InvestorOrder, ...]
    auction: AuctionConfig | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "schema_version", _require_non_empty(self.schema_version, "schema_version")
        )
        object.__setattr__(
            self, "instrument_id", _require_non_empty(self.instrument_id, "instrument_id")
        )
        object.__setattr__(
            self, "quantity_unit", _require_non_empty(self.quantity_unit, "quantity_unit")
        )
        if self.estimation_mode != DemandEstimationMode.ORDERBOOK_IMPLIED:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="estimation_mode",
                        message=(
                            "OrderBookDemandManifest requires estimation_mode ORDERBOOK_IMPLIED."
                        ),
                        remediation="Use ORDERBOOK_IMPLIED without cross-mode coercion.",
                    )
                ]
            )
        if not isinstance(self.data_provenance, DataProvenance):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="data_provenance",
                        message="Expected DataProvenance enum.",
                        remediation="Supply EMPIRICAL or SYNTHETIC_EXPERIMENT.",
                    )
                ]
            )
        if not isinstance(self.price_basis, PriceBasis):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="price_basis",
                        message="Expected PriceBasis enum.",
                        remediation="Supply CLEAN_PRICE or DIRTY_PRICE.",
                    )
                ]
            )
        if not self.orders:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INSUFFICIENT_DEMAND_DATA,
                        field_path="orders",
                        message="orders cannot be empty.",
                        remediation="Provide at least one investor order.",
                    )
                ]
            )
        seen_orders: set[str] = set()
        for order in self.orders:
            if not isinstance(order, InvestorOrder):
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path="orders",
                            message="Each entry in orders must be an InvestorOrder instance.",
                            remediation="Construct InvestorOrder entries cleanly.",
                        )
                    ]
                )
            if order.instrument_id != self.instrument_id:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path=f"orders.{order.order_id}.instrument_id",
                            message=(
                                f"Order '{order.order_id}' targets '{order.instrument_id}', "
                                f"expected '{self.instrument_id}'."
                            ),
                            remediation="Ensure every order targets the manifest instrument_id.",
                        )
                    ]
                )
            if order.order_id in seen_orders:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path="orders.order_id",
                            message=f"Duplicate order_id '{order.order_id}'.",
                            remediation="Ensure every order_id in manifest is unique.",
                        )
                    ]
                )
            seen_orders.add(order.order_id)


@dataclass(frozen=True, slots=True)
class TwoPointArcElasticityResult:
    """Result of two-point observed midpoint arc elasticity (FR-DEM-02)."""

    instrument_id: str
    estimation_mode: DemandEstimationMode
    data_provenance: DataProvenance
    provenance_label: str
    price_basis: PriceBasis
    quantity_unit: str
    observation_types: tuple[ObservationType, ObservationType]
    price_1: Decimal
    quantity_1: Decimal
    price_2: Decimal
    quantity_2: Decimal
    price_midpoint: Decimal
    quantity_midpoint: Decimal
    pct_change_quantity: Decimal
    pct_change_price: Decimal
    signed_elasticity: Decimal
    abs_elasticity: Decimal
    warnings: tuple[str, ...]
    decimal_policy: DecimalPolicy


@dataclass(frozen=True, slots=True)
class LogLogRegressionResult:
    """Result and full diagnostics of gated multi-point log-log OLS (FR-DEM-03)."""

    instrument_id: str
    estimation_mode: DemandEstimationMode
    data_provenance: DataProvenance
    provenance_label: str
    price_basis: PriceBasis
    quantity_unit: str
    observation_types: tuple[ObservationType, ...]
    aggregation_mode: SamePriceAggregationMode
    sample_size: int
    distinct_price_count: int
    excluded_non_positive_count: int
    estimated_elasticity: Decimal
    abs_elasticity: Decimal
    intercept_ln_scale: Decimal
    r_squared: Decimal
    residual_sum_of_squares: Decimal
    total_sum_of_squares: Decimal
    residual_standard_error: Decimal
    elasticity_standard_error: Decimal
    ci_95_lower_normal: Decimal
    ci_95_upper_normal: Decimal
    degrees_of_freedom: int
    uncertainty_method: str
    residuals: tuple[Decimal, ...]
    warnings: tuple[str, ...]
    caveats: tuple[str, ...]
    decimal_policy: DecimalPolicy
    arithmetic_flags: tuple[str, ...]
    student_t_critical_95: Decimal = Decimal("0")
    ci_95_lower_student_t: Decimal = Decimal("0")
    ci_95_upper_student_t: Decimal = Decimal("0")
    elasticity_se_hc3: Decimal | None = None
    ci_95_lower_hc3_student_t: Decimal | None = None
    ci_95_upper_hc3_student_t: Decimal | None = None
    ci_95_lower_bootstrap: Decimal | None = None
    ci_95_upper_bootstrap: Decimal | None = None
    bootstrap_valid_draws: int = 0
    leverages: tuple[Decimal, ...] = ()
    cooks_distances: tuple[Decimal, ...] = ()
    max_leverage: Decimal = Decimal("0")
    max_cooks_distance: Decimal = Decimal("0")
    influential_observation_ids: tuple[str, ...] = ()
    log_price_span: Decimal = Decimal("0")


@dataclass(frozen=True, slots=True)
class MappedInvestorOrder:
    """Investor order mapped into consistent bond reservation price via production kernel."""

    order_id: str
    instrument_id: str
    quantity: Decimal
    quantity_unit: str
    source_type: str
    valid_from: datetime
    valid_until: datetime
    is_non_competitive: bool
    limit_type: OrderLimitType | None
    limit_value: Decimal | None
    reservation_price_per_100: Decimal | None
    price_basis: PriceBasis
    is_active: bool


@dataclass(frozen=True, slots=True)
class DemandCurveStep:
    """Single step threshold in a cumulative right-continuous/left-threshold book curve."""

    price_threshold_per_100: Decimal
    cumulative_quantity: Decimal
    marginal_quantity_at_threshold: Decimal


@dataclass(frozen=True, slots=True)
class OrderBookDemandCurveResult:
    """Stepwise cumulative demand curve constructed from mapped competitive bids."""

    instrument_id: str
    estimation_mode: DemandEstimationMode
    data_provenance: DataProvenance
    provenance_label: str
    price_basis: PriceBasis
    quantity_unit: str
    mapped_orders: tuple[MappedInvestorOrder, ...]
    non_competitive_total_quantity: Decimal
    steps: tuple[DemandCurveStep, ...]
    is_step_function: bool
    point_derivative_exists: bool
    decimal_policy: DecimalPolicy


@dataclass(frozen=True, slots=True)
class StepCurveArcElasticityResult:
    """Interval arc elasticity between two distinct prices on a stepwise book curve."""

    instrument_id: str
    estimation_mode: DemandEstimationMode
    data_provenance: DataProvenance
    provenance_label: str
    price_basis: PriceBasis
    quantity_unit: str
    price_low: Decimal
    price_high: Decimal
    quantity_at_low: Decimal
    quantity_at_high: Decimal
    signed_elasticity: Decimal
    abs_elasticity: Decimal
    is_step_function: bool
    point_derivative_exists: bool
    notes: tuple[str, ...]
    decimal_policy: DecimalPolicy


@dataclass(frozen=True, slots=True)
class YieldSpaceChainRuleResult:
    """Yield-to-price demand elasticity via analytical chain rule (FR-DEM-08)."""

    instrument_id: str
    estimation_mode: DemandEstimationMode
    data_provenance: DataProvenance
    provenance_label: str
    price_basis: PriceBasis
    yield_annual: Decimal
    d_ln_q_dy: Decimal
    dirty_price_per_100: Decimal
    basis_price_per_100: Decimal
    modified_duration_years: Decimal
    d_ln_p_basis_dy: Decimal
    price_elasticity: Decimal
    abs_price_elasticity: Decimal
    fd_d_ln_p_basis_dy: Decimal | None
    fd_price_elasticity: Decimal | None
    fd_bump_size: Decimal | None
    caveats: tuple[str, ...]
    decimal_policy: DecimalPolicy


@dataclass(frozen=True, slots=True)
class AuctionOrderAllocation:
    """Per-order clearing allocation, fill status, and settlement price."""

    order_id: str
    is_non_competitive: bool
    submitted_quantity: Decimal
    allocated_quantity: Decimal
    unfilled_quantity: Decimal
    reservation_price_per_100: Decimal | None
    pay_price_per_100: Decimal | None
    fill_status: str


@dataclass(frozen=True, slots=True)
class AuctionClearingResult:
    """Complete deterministic auction allocation output (FR-DEM-09)."""

    instrument_id: str
    estimation_mode: DemandEstimationMode
    data_provenance: DataProvenance
    provenance_label: str
    price_basis: PriceBasis
    quantity_unit: str
    auction_method: AuctionMethod
    tie_breaking: TieBreakingRule
    non_competitive_allocation: NonCompetitiveAllocationMode
    lot_size: Decimal
    supply_quantity: Decimal
    non_competitive_allocated: Decimal
    competitive_supply_available: Decimal
    competitive_allocated: Decimal
    total_allocated: Decimal
    clearing_price_per_100: Decimal | None
    weighted_avg_competitive_price_per_100: Decimal | None
    is_undersubscribed: bool
    allocations: tuple[AuctionOrderAllocation, ...]
    warnings: tuple[str, ...]
    decimal_policy: DecimalPolicy


@dataclass(frozen=True, slots=True)
class SyntheticDemandDataset:
    """Deterministic seeded synthetic demand fixture preserving ground truth parameters."""

    generator_name: str
    generator_version: str
    seed: int
    data_provenance: DataProvenance
    provenance_label: str
    true_parameters: Mapping[str, object] = field(default_factory=dict)
    observed_manifest: ObservedDemandManifest | None = None
    orderbook_manifest: OrderBookDemandManifest | None = None

    def __post_init__(self) -> None:
        if self.data_provenance != DataProvenance.SYNTHETIC_EXPERIMENT:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="synthetic.data_provenance",
                        message="Synthetic dataset must carry DataProvenance.SYNTHETIC_EXPERIMENT.",
                        remediation="Never relabel synthetic data as EMPIRICAL.",
                    )
                ]
            )
        if not isinstance(self.true_parameters, MappingProxyType):
            object.__setattr__(
                self, "true_parameters", MappingProxyType(dict(self.true_parameters))
            )
