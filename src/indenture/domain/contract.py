"""Immutable canonical domain models for Indenture bond contracts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from indenture.domain.decimals import canonical_decimal_str
from indenture.domain.enums import (
    BusinessDayConvention,
    DayCountConvention,
    DiscountDateBasis,
    GenerationDirection,
    InstrumentType,
    QuoteBasis,
    RoundingMode,
    StubRule,
    YieldCompoundingMethod,
)


@dataclass(frozen=True, slots=True)
class ScheduleSpec:
    """Canonical immutable schedule specification."""

    generation_direction: GenerationDirection
    roll_convention: str
    end_of_month: bool
    stub_rule: StubRule
    business_day_convention: BusinessDayConvention
    calendar_id: str
    calendar_version: str
    holidays: tuple[date, ...] | None = None

    def to_canonical_dict(self) -> dict[str, object]:
        """Return canonical deterministic dictionary for hashing."""
        out: dict[str, object] = {
            "business_day_convention": self.business_day_convention.value,
            "calendar_id": self.calendar_id,
            "calendar_version": self.calendar_version,
            "end_of_month": self.end_of_month,
            "generation_direction": self.generation_direction.value,
            "roll_convention": self.roll_convention,
            "stub_rule": self.stub_rule.value,
        }
        if self.holidays is not None:
            out["holidays"] = [d.isoformat() for d in sorted(set(self.holidays))]
        return out


@dataclass(frozen=True, slots=True)
class SettlementSpec:
    """Canonical immutable settlement specification."""

    trade_date: date | None
    settlement_date: date | None
    settlement_lag_business_days: int | None
    settlement_calendar_id: str | None

    def to_canonical_dict(self) -> dict[str, object]:
        """Return canonical deterministic dictionary for hashing."""
        return {
            "settlement_calendar_id": self.settlement_calendar_id,
            "settlement_date": (
                self.settlement_date.isoformat() if self.settlement_date is not None else None
            ),
            "settlement_lag_business_days": self.settlement_lag_business_days,
            "trade_date": self.trade_date.isoformat() if self.trade_date is not None else None,
        }


@dataclass(frozen=True, slots=True)
class YieldConventionSpec:
    """Canonical immutable yield compounding and time-basis specification."""

    method: YieldCompoundingMethod
    compounding_frequency_per_year: int
    time_basis: DayCountConvention
    discount_date_basis: DiscountDateBasis | None = None

    def to_canonical_dict(self) -> dict[str, object]:
        """Return canonical deterministic dictionary for hashing."""
        out: dict[str, object] = {
            "compounding_frequency_per_year": self.compounding_frequency_per_year,
            "method": self.method.value,
            "time_basis": self.time_basis.value,
        }
        if self.discount_date_basis is not None:
            out["discount_date_basis"] = self.discount_date_basis.value
        return out


@dataclass(frozen=True, slots=True)
class QuoteSpec:
    """Canonical immutable quote basis and output rounding specification."""

    basis: QuoteBasis
    tick: Decimal
    rounding_mode: RoundingMode

    def to_canonical_dict(self) -> dict[str, object]:
        """Return canonical deterministic dictionary for hashing."""
        return {
            "basis": self.basis.value,
            "rounding_mode": self.rounding_mode.value,
            "tick": canonical_decimal_str(self.tick),
        }


@dataclass(frozen=True, slots=True)
class CanonicalBondContract:
    """Immutable canonical representation of a validated fixed-income contract."""

    schema_version: str
    instrument_id: str
    instrument_type: InstrumentType
    currency: str
    face_value_per_unit: Decimal
    coupon_rate: Decimal
    coupon_frequency_per_year: int | None
    issue_date: date
    accrual_start_date: date
    first_coupon_date: date | None
    last_coupon_date: date | None
    maturity_date: date
    schedule: ScheduleSpec
    accrual_day_count: DayCountConvention
    settlement: SettlementSpec
    yield_convention: YieldConventionSpec
    quote: QuoteSpec

    def to_canonical_dict(self) -> dict[str, object]:
        """Return recursively canonicalized contract data for deterministic hashing."""
        return {
            "accrual_day_count": self.accrual_day_count.value,
            "accrual_start_date": self.accrual_start_date.isoformat(),
            "coupon_frequency_per_year": self.coupon_frequency_per_year,
            "coupon_rate": canonical_decimal_str(self.coupon_rate),
            "currency": self.currency,
            "face_value_per_unit": canonical_decimal_str(self.face_value_per_unit),
            "first_coupon_date": (
                self.first_coupon_date.isoformat() if self.first_coupon_date is not None else None
            ),
            "instrument_id": self.instrument_id,
            "instrument_type": self.instrument_type.value,
            "issue_date": self.issue_date.isoformat(),
            "last_coupon_date": (
                self.last_coupon_date.isoformat() if self.last_coupon_date is not None else None
            ),
            "maturity_date": self.maturity_date.isoformat(),
            "quote": self.quote.to_canonical_dict(),
            "schedule": self.schedule.to_canonical_dict(),
            "schema_version": self.schema_version,
            "settlement": self.settlement.to_canonical_dict(),
            "yield_convention": self.yield_convention.to_canonical_dict(),
        }
