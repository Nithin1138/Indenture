"""Base interfaces, context objects, and trace structures for day-count conventions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Context, Decimal, DivisionByZero, InvalidOperation, Overflow
from fractions import Fraction
from typing import Protocol

from indenture.domain.enums import DayCountConvention
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

DEFAULT_DAY_COUNT_PRECISION = 50
_MAX_DAY_COUNT_PRECISION = 1000


@dataclass(frozen=True, slots=True)
class DayCountContext:
    """Explicit contextual parameters required by schedule-aware day-count rules."""

    end_of_month: bool | None = None
    frequency: int | None = None
    reference_grid: tuple[date, ...] | None = None


@dataclass(frozen=True, slots=True)
class DayCountSlice:
    """Decomposed rational sub-interval contributing to a day-count fraction."""

    label: str
    start_date: date
    end_date: date
    numerator: int
    denominator: int


@dataclass(frozen=True, slots=True)
class DayCountResult:
    """Year fraction and explainable provenance returned by a day-count calculation."""

    convention_id: DayCountConvention
    version: str
    start_date: date
    end_date: date
    fraction: Decimal
    exact_numerator: int
    exact_denominator: int
    slices: tuple[DayCountSlice, ...]
    reference_grid: tuple[date, ...] | None = None


class DayCountSpec(Protocol):
    """Protocol implemented by every registered day-count convention."""

    @property
    def convention_id(self) -> DayCountConvention: ...

    @property
    def version(self) -> str: ...

    @property
    def required_context_fields(self) -> tuple[str, ...]: ...

    @property
    def supports_additivity(self) -> bool: ...

    @property
    def is_period_independent(self) -> bool: ...

    @property
    def has_conformance_vectors(self) -> bool: ...

    def fraction(
        self,
        start: date,
        end: date,
        context: DayCountContext | None = None,
        *,
        decimal_prec: int = DEFAULT_DAY_COUNT_PRECISION,
    ) -> DayCountResult: ...


def validate_half_open_dates(start: date, end: date, convention_id: DayCountConvention) -> None:
    """Enforce half-open [start, end) precondition start <= end."""
    if start > end:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_DATE_ORDER,
                    field_path="day_count.dates",
                    message=(
                        f"Start date {start.isoformat()} exceeds end date {end.isoformat()} "
                        f"for {convention_id.value}."
                    ),
                    remediation="Ensure start <= end for half-open accrual interval [start, end).",
                    value_preview=f"{start.isoformat()}..{end.isoformat()}",
                )
            ]
        )


def fraction_to_decimal(exact: Fraction, decimal_prec: int) -> Decimal:
    """Convert an exact rational Fraction into a Decimal under an isolated explicit Context."""
    if (
        isinstance(decimal_prec, bool)
        or decimal_prec <= 0
        or decimal_prec > _MAX_DAY_COUNT_PRECISION
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="decimal_prec",
                    message=(
                        f"decimal_prec must be an integer in [1, {_MAX_DAY_COUNT_PRECISION}]."
                    ),
                    remediation="Supply a positive integer Decimal precision (e.g., 50).",
                    value_preview=str(decimal_prec),
                )
            ]
        )
    ctx = Context(
        prec=decimal_prec,
        rounding=ROUND_HALF_EVEN,
        Emin=-999999,
        Emax=999999,
        clamp=0,
        traps=[InvalidOperation, DivisionByZero, Overflow],
    )
    return ctx.divide(Decimal(exact.numerator), Decimal(exact.denominator))
