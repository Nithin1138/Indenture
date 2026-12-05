"""Implementations of the six Release 1 fixed-income day-count conventions."""

from __future__ import annotations

import calendar
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache

from indenture.conventions.day_count.base import (
    DEFAULT_DAY_COUNT_PRECISION,
    DayCountContext,
    DayCountResult,
    DayCountSlice,
    fraction_to_decimal,
    validate_half_open_dates,
)
from indenture.domain.enums import DayCountConvention
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

_SUPPORTED_FREQUENCIES = frozenset({1, 2, 4, 12})


def _is_leap_year(year: int) -> bool:
    return calendar.isleap(year)


def _is_end_of_february(d: date) -> bool:
    return d.month == 2 and d.day == calendar.monthrange(d.year, 2)[1]


def _is_valid_icma_step(d0: date, d1: date, step_months: int) -> bool:
    month_diff = (d1.year * 12 + d1.month) - (d0.year * 12 + d0.month)
    if month_diff != step_months:
        return False
    if d0.day == d1.day:
        return True
    d0_eom = d0.day == calendar.monthrange(d0.year, d0.month)[1]
    d1_eom = d1.day == calendar.monthrange(d1.year, d1.month)[1]
    return (d0_eom and d1.day > d0.day) or (d1_eom and d0.day > d1.day)


@lru_cache(maxsize=64)
def _validate_icma_reference_grid(grid: tuple[date, ...], freq: int) -> str | None:
    if len(grid) < 2 or any(grid[i] >= grid[i + 1] for i in range(len(grid) - 1)):
        return "ordering"
    step_months = 12 // freq
    if any(
        not _is_valid_icma_step(grid[idx], grid[idx + 1], step_months)
        for idx in range(len(grid) - 1)
    ):
        return "spacing"
    all_eom = all(d.day == calendar.monthrange(d.year, d.month)[1] for d in grid)
    if not all_eom:
        roll_day = max(d.day for d in grid)
        if any(d.day != min(roll_day, calendar.monthrange(d.year, d.month)[1]) for d in grid):
            return "spacing"
    return None


def _thirty_360_numerator(y1: int, m1: int, d1: int, y2: int, m2: int, d2: int) -> int:
    return 360 * (y2 - y1) + 30 * (m2 - m1) + (d2 - d1)


def _zero_result(
    convention_id: DayCountConvention,
    version: str,
    start: date,
    reference_grid: tuple[date, ...] | None = None,
) -> DayCountResult:
    return DayCountResult(
        convention_id=convention_id,
        version=version,
        start_date=start,
        end_date=start,
        fraction=Decimal("0"),
        exact_numerator=0,
        exact_denominator=1,
        slices=(),
        reference_grid=reference_grid,
    )


@dataclass(frozen=True, slots=True)
class Thirty360USNasd:
    """30/360 US / SIA / NASD with explicit end-of-month February rule."""

    convention_id: DayCountConvention = DayCountConvention.THIRTY_360_US_NASD
    version: str = "1.0"
    required_context_fields: tuple[str, ...] = ("end_of_month",)
    supports_additivity: bool = False
    is_period_independent: bool = True
    has_conformance_vectors: bool = True

    def fraction(
        self,
        start: date,
        end: date,
        context: DayCountContext | None = None,
        *,
        decimal_prec: int = DEFAULT_DAY_COUNT_PRECISION,
    ) -> DayCountResult:
        """Calculate 30/360 US NASD fraction requiring explicit ``end_of_month``."""
        validate_half_open_dates(start, end, self.convention_id)
        if context is None or context.end_of_month is None:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.MISSING_CONVENTION_CONTEXT,
                        field_path="day_count.context.end_of_month",
                        message="30_360_US_NASD requires explicit end_of_month boolean.",
                        remediation="Pass DayCountContext(end_of_month=True|False).",
                    )
                ]
            )
        if start == end:
            return _zero_result(self.convention_id, self.version, start)

        d1 = start.day
        d2 = end.day
        if context.end_of_month:
            if _is_end_of_february(start) and _is_end_of_february(end):
                d2 = 30
            if _is_end_of_february(start):
                d1 = 30
        if d2 == 31 and d1 in {30, 31}:
            d2 = 30
        if d1 == 31:
            d1 = 30

        num = _thirty_360_numerator(start.year, start.month, d1, end.year, end.month, d2)
        exact = Fraction(num, 360)
        return DayCountResult(
            convention_id=self.convention_id,
            version=self.version,
            start_date=start,
            end_date=end,
            fraction=fraction_to_decimal(exact, decimal_prec),
            exact_numerator=exact.numerator,
            exact_denominator=exact.denominator,
            slices=(DayCountSlice("30U/360", start, end, num, 360),),
        )


@dataclass(frozen=True, slots=True)
class ThirtyE360Euro:
    """30E/360 Eurobond Basis (2006 ISDA Section 4.16(g))."""

    convention_id: DayCountConvention = DayCountConvention.THIRTY_E_360_EURO
    version: str = "1.0"
    required_context_fields: tuple[str, ...] = ()
    supports_additivity: bool = False
    is_period_independent: bool = True
    has_conformance_vectors: bool = True

    def fraction(
        self,
        start: date,
        end: date,
        context: DayCountContext | None = None,
        *,
        decimal_prec: int = DEFAULT_DAY_COUNT_PRECISION,
    ) -> DayCountResult:
        """Calculate 30E/360 Eurobond fraction."""
        del context
        validate_half_open_dates(start, end, self.convention_id)
        if start == end:
            return _zero_result(self.convention_id, self.version, start)

        d1 = 30 if start.day == 31 else start.day
        d2 = 30 if end.day == 31 else end.day
        num = _thirty_360_numerator(start.year, start.month, d1, end.year, end.month, d2)
        exact = Fraction(num, 360)
        return DayCountResult(
            convention_id=self.convention_id,
            version=self.version,
            start_date=start,
            end_date=end,
            fraction=fraction_to_decimal(exact, decimal_prec),
            exact_numerator=exact.numerator,
            exact_denominator=exact.denominator,
            slices=(DayCountSlice("30E/360", start, end, num, 360),),
        )


@dataclass(frozen=True, slots=True)
class Actual360:
    """Actual/360 money-market day-count convention."""

    convention_id: DayCountConvention = DayCountConvention.ACT_360
    version: str = "1.0"
    required_context_fields: tuple[str, ...] = ()
    supports_additivity: bool = True
    is_period_independent: bool = True
    has_conformance_vectors: bool = True

    def fraction(
        self,
        start: date,
        end: date,
        context: DayCountContext | None = None,
        *,
        decimal_prec: int = DEFAULT_DAY_COUNT_PRECISION,
    ) -> DayCountResult:
        """Calculate Actual/360 year fraction."""
        del context
        validate_half_open_dates(start, end, self.convention_id)
        if start == end:
            return _zero_result(self.convention_id, self.version, start)

        days = (end - start).days
        exact = Fraction(days, 360)
        return DayCountResult(
            convention_id=self.convention_id,
            version=self.version,
            start_date=start,
            end_date=end,
            fraction=fraction_to_decimal(exact, decimal_prec),
            exact_numerator=exact.numerator,
            exact_denominator=exact.denominator,
            slices=(DayCountSlice("ACT/360", start, end, days, 360),),
        )


@dataclass(frozen=True, slots=True)
class Actual365Fixed:
    """Actual/365 Fixed day-count convention."""

    convention_id: DayCountConvention = DayCountConvention.ACT_365F
    version: str = "1.0"
    required_context_fields: tuple[str, ...] = ()
    supports_additivity: bool = True
    is_period_independent: bool = True
    has_conformance_vectors: bool = True

    def fraction(
        self,
        start: date,
        end: date,
        context: DayCountContext | None = None,
        *,
        decimal_prec: int = DEFAULT_DAY_COUNT_PRECISION,
    ) -> DayCountResult:
        """Calculate Actual/365 Fixed year fraction."""
        del context
        validate_half_open_dates(start, end, self.convention_id)
        if start == end:
            return _zero_result(self.convention_id, self.version, start)

        days = (end - start).days
        exact = Fraction(days, 365)
        return DayCountResult(
            convention_id=self.convention_id,
            version=self.version,
            start_date=start,
            end_date=end,
            fraction=fraction_to_decimal(exact, decimal_prec),
            exact_numerator=exact.numerator,
            exact_denominator=exact.denominator,
            slices=(DayCountSlice("ACT/365F", start, end, days, 365),),
        )


@dataclass(frozen=True, slots=True)
class ActualActualISDA:
    """Actual/Actual ISDA (year-splitting across 365/366-day calendar years)."""

    convention_id: DayCountConvention = DayCountConvention.ACT_ACT_ISDA
    version: str = "1.0"
    required_context_fields: tuple[str, ...] = ()
    supports_additivity: bool = True
    is_period_independent: bool = True
    has_conformance_vectors: bool = True

    def fraction(
        self,
        start: date,
        end: date,
        context: DayCountContext | None = None,
        *,
        decimal_prec: int = DEFAULT_DAY_COUNT_PRECISION,
    ) -> DayCountResult:
        """Calculate Actual/Actual ISDA year fraction by splitting calendar years."""
        del context
        validate_half_open_dates(start, end, self.convention_id)
        if start == end:
            return _zero_result(self.convention_id, self.version, start)

        slices: list[DayCountSlice] = []
        total = Fraction(0, 1)
        for year in range(start.year, end.year + 1):
            y_start = max(start, date(year, 1, 1))
            y_end = end if year == date.max.year else min(end, date(year + 1, 1, 1))
            if y_start >= y_end:
                continue
            num = (y_end - y_start).days
            den = 366 if _is_leap_year(year) else 365
            total += Fraction(num, den)
            slices.append(DayCountSlice(f"year_{year}", y_start, y_end, num, den))

        return DayCountResult(
            convention_id=self.convention_id,
            version=self.version,
            start_date=start,
            end_date=end,
            fraction=fraction_to_decimal(total, decimal_prec),
            exact_numerator=total.numerator,
            exact_denominator=total.denominator,
            slices=tuple(slices),
        )


@dataclass(frozen=True, slots=True)
class ActualActualICMA:
    """Actual/Actual ICMA (Rule 251) requiring frequency and anchored reference grid."""

    convention_id: DayCountConvention = DayCountConvention.ACT_ACT_ICMA
    version: str = "1.0"
    required_context_fields: tuple[str, ...] = ("frequency", "reference_grid")
    supports_additivity: bool = True
    is_period_independent: bool = False
    has_conformance_vectors: bool = True

    def fraction(
        self,
        start: date,
        end: date,
        context: DayCountContext | None = None,
        *,
        decimal_prec: int = DEFAULT_DAY_COUNT_PRECISION,
    ) -> DayCountResult:
        """Calculate Actual/Actual ICMA year fraction over nominal reference periods."""
        validate_half_open_dates(start, end, self.convention_id)
        if context is None or context.frequency is None or context.reference_grid is None:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.MISSING_CONVENTION_CONTEXT,
                        field_path="day_count.context",
                        message=(
                            "ACT_ACT_ICMA requires explicit frequency and nominal reference_grid."
                        ),
                        remediation="Supply DayCountContext(frequency=..., reference_grid=(...)).",
                    )
                ]
            )

        freq = context.frequency
        grid = context.reference_grid
        if freq not in _SUPPORTED_FREQUENCIES:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                        field_path="day_count.context.frequency",
                        message=f"Unsupported ACT_ACT_ICMA frequency {freq}.",
                        remediation="Use supported frequency in {1, 2, 4, 12}.",
                        value_preview=str(freq),
                    )
                ]
            )
        grid_status = _validate_icma_reference_grid(grid, freq)
        if grid_status == "ordering":
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                        field_path="day_count.context.reference_grid",
                        message=(
                            "ACT_ACT_ICMA reference_grid must have >= 2 strictly increasing dates."
                        ),
                        remediation="Supply ordered quasi-coupon boundary dates r_0 < r_1 < ...",
                    )
                ]
            )
        if grid[0] > start or end > grid[-1]:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                        field_path="day_count.context.reference_grid",
                        message=(
                            f"ACT_ACT_ICMA reference_grid [{grid[0].isoformat()}, "
                            f"{grid[-1].isoformat()}] does not cover [{start.isoformat()}, "
                            f"{end.isoformat()})."
                        ),
                        remediation=(
                            "Ensure nominal reference grid spans the full accrual interval."
                        ),
                    )
                ]
            )
        if grid_status == "spacing":
            step_months = 12 // freq
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                        field_path="day_count.context.reference_grid",
                        message=(
                            f"ACT_ACT_ICMA reference_grid intervals do not match nominal "
                            f"{step_months}-month period spacing for frequency={freq}."
                        ),
                        remediation=(
                            "Supply quasi-coupon boundaries spaced evenly by 12/frequency months."
                        ),
                    )
                ]
            )

        if start == end:
            return _zero_result(self.convention_id, self.version, start, reference_grid=grid)

        slices: list[DayCountSlice] = []
        total = Fraction(0, 1)
        idx_start = max(0, bisect_right(grid, start) - 1)
        idx_end = min(len(grid) - 1, bisect_left(grid, end))
        for idx in range(idx_start, idx_end):
            ref_start = grid[idx]
            ref_end = grid[idx + 1]
            sub_start = max(start, ref_start)
            sub_end = min(end, ref_end)
            if sub_start >= sub_end:
                continue
            num = (sub_end - sub_start).days
            ref_days = (ref_end - ref_start).days
            den = freq * ref_days
            total += Fraction(num, den)
            slices.append(
                DayCountSlice(
                    label=f"icma_ref_{idx + 1}",
                    start_date=sub_start,
                    end_date=sub_end,
                    numerator=num,
                    denominator=den,
                )
            )

        return DayCountResult(
            convention_id=self.convention_id,
            version=self.version,
            start_date=start,
            end_date=end,
            fraction=fraction_to_decimal(total, decimal_prec),
            exact_numerator=total.numerator,
            exact_denominator=total.denominator,
            slices=tuple(slices),
            reference_grid=grid,
        )
