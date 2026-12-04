"""Immutable bond risk sensitivity outputs with explicit sign and bump conventions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from indenture.domain.enums import (
    DayCountConvention,
    PriceBasis,
    YieldCompoundingMethod,
)
from indenture.numerics.context import DecimalPolicy


@dataclass(frozen=True, slots=True)
class RiskMetricsResult:
    """Duration, convexity, DV01, and finite-difference repricing checks."""

    instrument_id: str
    currency: str
    face_value_per_unit: Decimal
    settlement_date: date
    yield_annual: Decimal
    compounding_method: YieldCompoundingMethod
    compounding_frequency_per_year: int
    yield_time_basis: DayCountConvention
    dirty_price_per_100: Decimal
    clean_price_per_100: Decimal
    macaulay_duration_years: Decimal
    modified_duration_years: Decimal
    convexity: Decimal
    bump_size: Decimal
    bump_method: str
    dv01_price_basis: PriceBasis
    dv01_sign_convention: str
    dv01_per_100: Decimal
    dv01_down_per_100: Decimal
    dv01_contractual: Decimal
    fd_modified_duration_years: Decimal
    fd_convexity: Decimal
    decimal_policy: DecimalPolicy
    arithmetic_flags: tuple[str, ...]
