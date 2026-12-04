"""Immutable schedule models keeping unadjusted accrual and adjusted payment dates distinct."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class CouponPeriod:
    """Single contractual coupon period with unadjusted accrual and adjusted payment dates."""

    period_index: int
    accrual_start: date
    accrual_end: date
    payment_date: date
    is_stub: bool
    nominal_reference_grid: tuple[date, ...]


@dataclass(frozen=True, slots=True)
class BondSchedule:
    """Compiled bond schedule preserving accrual boundaries, payment dates, and reference grid."""

    instrument_id: str
    periods: tuple[CouponPeriod, ...]
    unadjusted_dates: tuple[date, ...]
    adjusted_payment_dates: tuple[date, ...]
    full_reference_grid: tuple[date, ...]
    settlement_date: date
    calendar_id: str
    calendar_version: str
    is_weekend_only_calendar: bool
