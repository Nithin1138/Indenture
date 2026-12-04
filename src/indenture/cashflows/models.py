"""Immutable cash-flow event and ledger models without discounting logic."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from indenture.domain.enums import DayCountConvention, InstrumentType
from indenture.numerics.context import DecimalPolicy


class CashFlowType(StrEnum):
    """Contractual cash-flow event classification."""

    COUPON = "COUPON"
    PRINCIPAL = "PRINCIPAL"
    COUPON_AND_PRINCIPAL = "COUPON_AND_PRINCIPAL"


@dataclass(frozen=True, slots=True)
class CashFlowEvent:
    """Single contractual coupon and/or principal payment event with accrual provenance."""

    event_index: int
    period_index: int
    flow_type: CashFlowType
    accrual_start: date
    accrual_end: date
    payment_date: date
    accrual_fraction: Decimal
    accrual_fraction_numerator: int
    accrual_fraction_denominator: int
    nominal_reference_grid: tuple[date, ...]
    coupon_per_100: Decimal
    principal_per_100: Decimal
    total_per_100: Decimal
    coupon_amount: Decimal
    principal_amount: Decimal
    total_amount: Decimal


@dataclass(frozen=True, slots=True)
class CashFlowLedger:
    """Complete ordered contractual cash-flow ledger anchored to a compiled schedule."""

    instrument_id: str
    instrument_type: InstrumentType
    currency: str
    face_value_per_unit: Decimal
    coupon_rate: Decimal
    settlement_date: date
    accrual_day_count: DayCountConvention
    events: tuple[CashFlowEvent, ...]
    remaining_events: tuple[CashFlowEvent, ...]
    total_coupon_per_100: Decimal
    total_principal_per_100: Decimal
    total_coupon_amount: Decimal
    total_principal_amount: Decimal
    decimal_policy: DecimalPolicy
    arithmetic_flags: tuple[str, ...]
