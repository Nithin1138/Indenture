"""Strict Pydantic input schemas for observed and order-book demand analytics."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Any, Literal

from pydantic import ValidationError, model_validator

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
from indenture.domain.errors import ErrorCode
from indenture.schema.common import (
    AwareISODatetime,
    ExactBool,
    NonEmptyStr,
    StrictFinancialDecimal,
    StrictSchemaModel,
    custom_validation_error,
    translate_pydantic_error,
)


class ObservedDataPointInput(StrictSchemaModel):
    """Single observed price/quantity data point."""

    observation_id: NonEmptyStr
    observed_at: AwareISODatetime
    price: StrictFinancialDecimal
    quantity: StrictFinancialDecimal
    observation_type: ObservationType

    @model_validator(mode="after")
    def _validate_bounds(self) -> ObservedDataPointInput:
        if self.price <= Decimal("0"):
            raise custom_validation_error(
                ErrorCode.INVALID_INPUT_TYPE,
                "Observed price must be strictly positive (> 0).",
                "Provide positive price observations.",
            )
        if self.quantity < Decimal("0"):
            raise custom_validation_error(
                ErrorCode.INVALID_INPUT_TYPE,
                "Observed quantity cannot be negative (< 0).",
                "Provide non-negative quantity observations.",
            )
        return self


class ObservedDemandInput(StrictSchemaModel):
    """Input manifest for observed price/quantity elasticity estimation."""

    schema_version: NonEmptyStr
    instrument_id: NonEmptyStr
    estimation_mode: Literal[DemandEstimationMode.OBSERVED_PRICE_QUANTITY]
    data_provenance: DataProvenance
    price_basis: PriceBasis
    quantity_unit: NonEmptyStr
    observations: tuple[ObservedDataPointInput, ...]

    @model_validator(mode="after")
    def _validate_observations(self) -> ObservedDemandInput:
        if not self.observations:
            raise custom_validation_error(
                ErrorCode.INSUFFICIENT_DEMAND_DATA,
                "observations cannot be empty.",
                "Supply at least one valid observation point.",
            )
        seen: set[str] = set()
        for obs in self.observations:
            if obs.observation_id in seen:
                raise custom_validation_error(
                    ErrorCode.INVALID_INPUT_TYPE,
                    f"Duplicate observation_id {obs.observation_id!r}.",
                    "Ensure every observation_id in the manifest is unique.",
                )
            seen.add(obs.observation_id)
        return self


class InvestorOrderInput(StrictSchemaModel):
    """Single investor order with limit yield, maximum price, or non-competitive flag."""

    order_id: NonEmptyStr
    instrument_id: NonEmptyStr
    quantity: StrictFinancialDecimal
    quantity_unit: NonEmptyStr
    limit_type: OrderLimitType | None = None
    limit_value: StrictFinancialDecimal | None = None
    valid_from: AwareISODatetime
    valid_until: AwareISODatetime
    source_type: NonEmptyStr
    is_non_competitive: ExactBool = False

    @model_validator(mode="after")
    def _validate_order(self) -> InvestorOrderInput:
        if self.quantity <= Decimal("0"):
            raise custom_validation_error(
                ErrorCode.INVALID_INPUT_TYPE,
                "Order quantity must be strictly positive (> 0).",
                "Provide a positive order quantity.",
            )
        if self.valid_from >= self.valid_until:
            raise custom_validation_error(
                ErrorCode.INVALID_DATE_ORDER,
                "Order valid_from must be strictly earlier than valid_until.",
                "Ensure valid_from < valid_until.",
            )
        if self.is_non_competitive:
            if self.limit_type is not None or self.limit_value is not None:
                raise custom_validation_error(
                    ErrorCode.INVALID_INPUT_TYPE,
                    "Non-competitive orders must set limit_type and limit_value to null.",
                    "Omit limit_type and limit_value when is_non_competitive=true.",
                )
        else:
            if self.limit_type is None or self.limit_value is None:
                raise custom_validation_error(
                    ErrorCode.MISSING_REQUIRED_TERM,
                    "Competitive investor orders require both limit_type and limit_value.",
                    "Provide MINIMUM_YIELD or MAXIMUM_PRICE with a finite limit_value.",
                )
            if self.limit_type == OrderLimitType.MAXIMUM_PRICE and self.limit_value <= Decimal("0"):
                raise custom_validation_error(
                    ErrorCode.INVALID_INPUT_TYPE,
                    "MAXIMUM_PRICE limit_value must be strictly positive (> 0).",
                    "Supply a positive maximum reservation price.",
                )
        return self


class AuctionConfigInput(StrictSchemaModel):
    """Explicit auction clearing configuration (no hidden defaults)."""

    supply_quantity: StrictFinancialDecimal
    auction_method: AuctionMethod
    lot_size: StrictFinancialDecimal
    tie_breaking: TieBreakingRule
    non_competitive_allocation: NonCompetitiveAllocationMode
    non_competitive_cap: StrictFinancialDecimal | None = None
    cut_off_price_floor: StrictFinancialDecimal | None = None

    @model_validator(mode="after")
    def _validate_auction(self) -> AuctionConfigInput:
        if self.supply_quantity <= Decimal("0"):
            raise custom_validation_error(
                ErrorCode.INVALID_INPUT_TYPE,
                "supply_quantity must be strictly positive (> 0).",
                "Specify positive total supply quantity.",
            )
        if self.lot_size <= Decimal("0"):
            raise custom_validation_error(
                ErrorCode.INVALID_INPUT_TYPE,
                "lot_size must be strictly positive (> 0).",
                "Specify a positive auction lot_size.",
            )
        if self.non_competitive_allocation == NonCompetitiveAllocationMode.CAPPED_PRO_RATA:
            if self.non_competitive_cap is None:
                raise custom_validation_error(
                    ErrorCode.MISSING_REQUIRED_TERM,
                    "CAPPED_PRO_RATA requires non_competitive_cap.",
                    "Supply non_competitive_cap (> 0 and <= supply_quantity).",
                )
            if (
                self.non_competitive_cap <= Decimal("0")
                or self.non_competitive_cap > self.supply_quantity
            ):
                raise custom_validation_error(
                    ErrorCode.INVALID_INPUT_TYPE,
                    "non_competitive_cap must satisfy 0 < cap <= supply_quantity.",
                    "Adjust non_competitive_cap within total auction supply.",
                )
        elif self.non_competitive_cap is not None:
            raise custom_validation_error(
                ErrorCode.INVALID_INPUT_TYPE,
                "non_competitive_cap must be null when non_competitive_allocation is NONE.",
                "Set non_competitive_cap to null or switch mode to CAPPED_PRO_RATA.",
            )
        if self.cut_off_price_floor is not None and self.cut_off_price_floor <= Decimal("0"):
            raise custom_validation_error(
                ErrorCode.INVALID_INPUT_TYPE,
                "cut_off_price_floor must be strictly positive (> 0).",
                "Specify a positive cut_off_price_floor or null.",
            )
        return self


class OrderBookDemandInput(StrictSchemaModel):
    """Input manifest for order-book-implied demand curve construction."""

    schema_version: NonEmptyStr
    instrument_id: NonEmptyStr
    estimation_mode: Literal[DemandEstimationMode.ORDERBOOK_IMPLIED]
    data_provenance: DataProvenance
    price_basis: PriceBasis
    quantity_unit: NonEmptyStr
    orders: tuple[InvestorOrderInput, ...]
    auction: AuctionConfigInput | None = None

    @model_validator(mode="after")
    def _validate_orders(self) -> OrderBookDemandInput:
        if not self.orders:
            raise custom_validation_error(
                ErrorCode.INSUFFICIENT_DEMAND_DATA,
                "orders cannot be empty.",
                "Supply at least one valid investor order.",
            )
        seen: set[str] = set()
        for order in self.orders:
            if order.order_id in seen:
                raise custom_validation_error(
                    ErrorCode.INVALID_INPUT_TYPE,
                    f"Duplicate order_id {order.order_id!r}.",
                    "Ensure every order_id in the book is unique.",
                )
            seen.add(order.order_id)
            if order.instrument_id != self.instrument_id:
                raise custom_validation_error(
                    ErrorCode.INVALID_INPUT_TYPE,
                    f"Order {order.order_id!r} instrument_id mismatch ({order.instrument_id!r}).",
                    "Ensure all orders target the manifest's instrument_id.",
                )
            if order.quantity_unit != self.quantity_unit:
                raise custom_validation_error(
                    ErrorCode.INVALID_INPUT_TYPE,
                    f"Order {order.order_id!r} quantity_unit mismatch ({order.quantity_unit!r}).",
                    "Normalize all order quantity units before submitting.",
                )
        return self


def parse_observed_demand(raw: Mapping[str, Any]) -> ObservedDemandInput:
    """Validate an observed-demand input mapping with typed errors."""
    try:
        return ObservedDemandInput.model_validate(raw)
    except ValidationError as exc:
        raise translate_pydantic_error(exc) from exc


def parse_orderbook_demand(raw: Mapping[str, Any]) -> OrderBookDemandInput:
    """Validate an order-book demand input mapping with typed errors."""
    try:
        return OrderBookDemandInput.model_validate(raw)
    except ValidationError as exc:
        raise translate_pydantic_error(exc) from exc
