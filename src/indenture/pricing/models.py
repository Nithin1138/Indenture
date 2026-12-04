"""Immutable pricing results, accrued-interest breakdowns, and per-flow PV traces."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from indenture.cashflows.models import CashFlowType
from indenture.domain.enums import (
    DayCountConvention,
    PriceBasis,
    RoundingMode,
    YieldCompoundingMethod,
)
from indenture.numerics.context import DecimalPolicy


@dataclass(frozen=True, slots=True)
class AccruedInterestResult:
    """Explicit accrued interest breakdown under the contract's accrual day count."""

    accrued_period_index: int | None
    accrual_start_date: date
    accrual_end_date: date
    settlement_date: date
    accrual_fraction: Decimal
    accrual_fraction_numerator: int
    accrual_fraction_denominator: int
    accrued_interest_per_100: Decimal
    accrued_interest_amount: Decimal


@dataclass(frozen=True, slots=True)
class CashFlowPVTrace:
    """Single cash-flow discounting trace emitted by the baseline yield pricer."""

    event_index: int
    period_index: int
    flow_type: CashFlowType
    accrual_start: date
    accrual_end: date
    payment_date: date
    discount_target_date: date
    accrual_fraction: Decimal
    coupon_per_100: Decimal
    principal_per_100: Decimal
    total_per_100: Decimal
    coupon_amount: Decimal
    principal_amount: Decimal
    total_amount: Decimal
    discount_time_years: Decimal
    discount_time_numerator: int
    discount_time_denominator: int
    discount_exponent: Decimal
    discount_factor: Decimal
    pv_per_100: Decimal
    pv_amount: Decimal


@dataclass(frozen=True, slots=True)
class ValuationResult:
    """Complete deterministic valuation result with accrued interest and PV trace."""

    instrument_id: str
    currency: str
    face_value_per_unit: Decimal
    settlement_date: date
    yield_annual: Decimal
    compounding_method: YieldCompoundingMethod
    compounding_frequency_per_year: int
    yield_time_basis: DayCountConvention
    accrued_interest: AccruedInterestResult
    dirty_price_per_100: Decimal
    clean_price_per_100: Decimal
    quote_tick: Decimal
    quote_rounding_mode: RoundingMode
    rounded_dirty_price_per_100: Decimal
    rounded_clean_price_per_100: Decimal
    rounded_accrued_interest_per_100: Decimal
    dirty_consideration: Decimal
    clean_consideration: Decimal
    cash_flow_traces: tuple[CashFlowPVTrace, ...]
    decimal_policy: DecimalPolicy
    arithmetic_flags: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class YieldSolveResult:
    """Converged price-to-yield result with solver bracket, residual, and path evidence."""

    status: str
    yield_annual: Decimal
    target_price: Decimal
    target_price_basis: PriceBasis
    target_dirty_price_per_100: Decimal
    iterations: int
    final_bracket: tuple[Decimal, Decimal]
    final_price_residual: Decimal
    yield_step_delta: Decimal
    price_tolerance: Decimal
    yield_tolerance: Decimal
    solver_path: tuple[str, ...]
    valuation: ValuationResult
    decimal_policy: DecimalPolicy
    arithmetic_flags: tuple[str, ...]
