"""Versioned business-day calendars, date adjustment algorithms, and settlement lags."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from indenture.domain.contract import SettlementSpec
from indenture.domain.enums import BusinessDayConvention
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

_MAX_ADJUST_SEARCH_DAYS = 3660


@dataclass(frozen=True, slots=True)
class BusinessCalendar:
    """Immutable versioned holiday and weekend calendar."""

    calendar_id: str
    version: str
    weekend_days: frozenset[int]
    holidays: frozenset[date]
    is_weekend_only: bool
    description: str

    def __post_init__(self) -> None:
        if any(day < 0 or day > 6 for day in self.weekend_days) or len(self.weekend_days) >= 7:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                        field_path="calendar.weekend_days",
                        message="Calendar must define valid weekday indices (0..6) with < 7 days.",
                        remediation="Ensure at least one weekday in 0..6 is a business day.",
                    )
                ]
            )
        if self.is_weekend_only and self.holidays:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                        field_path="calendar.holidays",
                        message="Weekend-only calendar cannot declare additional holidays.",
                        remediation="Set is_weekend_only=False or clear holidays.",
                    )
                ]
            )

    def is_business_day(self, d: date) -> bool:
        """Return True iff ``d`` is neither a configured weekend day nor a holiday."""
        return d.weekday() not in self.weekend_days and d not in self.holidays


def _step_to_business_day(d: date, step_days: int, calendar: BusinessCalendar) -> date:
    current = d
    for _ in range(_MAX_ADJUST_SEARCH_DAYS):
        if calendar.is_business_day(current):
            return current
        try:
            current = current + timedelta(days=step_days)
        except OverflowError as exc:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                        field_path="calendar",
                        message=(
                            f"Date adjustment exceeded supported calendar range near {current}."
                        ),
                        remediation="Supply dates safely within Python calendar bounds.",
                    )
                ]
            ) from exc
    raise IndentureError(
        [
            ErrorDetail(
                code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                field_path="calendar",
                message=(
                    f"Unable to locate a business day within {_MAX_ADJUST_SEARCH_DAYS} days "
                    f"of {d.isoformat()} on calendar {calendar.calendar_id!r}."
                ),
                remediation="Verify calendar weekend_days and holiday set are non-degenerate.",
                value_preview=calendar.calendar_id,
            )
        ]
    )


def adjust_date(
    d: date,
    convention: BusinessDayConvention,
    calendar: BusinessCalendar,
) -> date:
    """Adjust ``d`` according to the selected business-day convention and calendar."""
    if convention == BusinessDayConvention.UNADJUSTED:
        return d
    if convention == BusinessDayConvention.FOLLOWING:
        return _step_to_business_day(d, 1, calendar)
    if convention == BusinessDayConvention.PRECEDING:
        return _step_to_business_day(d, -1, calendar)
    if convention == BusinessDayConvention.MODIFIED_FOLLOWING:
        shifted = _step_to_business_day(d, 1, calendar)
        if shifted.month != d.month or shifted.year != d.year:
            return _step_to_business_day(d, -1, calendar)
        return shifted
    raise IndentureError(  # pragma: no cover - exhaustive enum guard
        [
            ErrorDetail(
                code=ErrorCode.UNSUPPORTED_CONVENTION,
                field_path="business_day_convention",
                message=f"Unsupported business-day convention {convention!r}.",
                remediation="Use UNADJUSTED, FOLLOWING, MODIFIED_FOLLOWING, or PRECEDING.",
            )
        ]
    )


def advance_business_days(start: date, business_days: int, calendar: BusinessCalendar) -> date:
    """Normalize ``start`` via FOLLOWING then advance ``business_days`` business days."""
    if isinstance(business_days, bool) or business_days < 0:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="settlement_lag_business_days",
                    message="Settlement lag business days cannot be negative.",
                    remediation="Supply a non-negative integer lag (>= 0).",
                    value_preview=str(business_days),
                )
            ]
        )

    current = _step_to_business_day(start, 1, calendar)
    remaining = business_days
    steps = 0
    while remaining > 0:
        try:
            current = current + timedelta(days=1)
        except OverflowError as exc:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                        field_path="calendar",
                        message=f"Date advancement exceeded calendar range near {current}.",
                        remediation="Supply dates safely within Python calendar bounds.",
                    )
                ]
            ) from exc
        steps += 1
        if steps > _MAX_ADJUST_SEARCH_DAYS:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                        field_path="calendar",
                        message=(
                            f"Exceeded {_MAX_ADJUST_SEARCH_DAYS} days advancing "
                            f"{business_days} business days on {calendar.calendar_id!r}."
                        ),
                        remediation="Verify calendar configuration.",
                    )
                ]
            )
        if calendar.is_business_day(current):
            remaining -= 1
    return current


def resolve_settlement_date(
    settlement: SettlementSpec,
    settlement_calendar: BusinessCalendar | None,
) -> date:
    """Resolve explicit or lag-based settlement date without hidden calendar defaults."""
    if settlement.settlement_date is not None:
        if (
            settlement.trade_date is not None
            or settlement.settlement_lag_business_days is not None
            or settlement.settlement_calendar_id is not None
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.AMBIGUOUS_SETTLEMENT,
                        field_path="settlement",
                        message=(
                            "Provide either explicit settlement_date or lag-based settlement, "
                            "not both."
                        ),
                        remediation="Remove settlement lag/trade_date fields or settlement_date.",
                    )
                ]
            )
        return settlement.settlement_date

    if (
        settlement.settlement_lag_business_days is None
        or settlement.trade_date is None
        or settlement.settlement_calendar_id is None
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM,
                    field_path="settlement",
                    message="Lag-based settlement requires trade_date, lag, and calendar_id.",
                    remediation="Provide complete settlement lag specification.",
                )
            ]
        )

    if settlement_calendar is None:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MISSING_CONVENTION_CONTEXT,
                    field_path="settlement.settlement_calendar_id",
                    message=(
                        f"Calendar object for {settlement.settlement_calendar_id!r} "
                        "must be supplied explicitly."
                    ),
                    remediation="Look up the named calendar in CalendarRegistry.",
                    value_preview=settlement.settlement_calendar_id,
                )
            ]
        )
    if settlement_calendar.calendar_id != settlement.settlement_calendar_id:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                    field_path="settlement.settlement_calendar_id",
                    message=(
                        f"Provided calendar {settlement_calendar.calendar_id!r} does not match "
                        f"contract settlement_calendar_id {settlement.settlement_calendar_id!r}."
                    ),
                    remediation="Supply the exact calendar matching settlement_calendar_id.",
                )
            ]
        )

    return advance_business_days(
        settlement.trade_date,
        settlement.settlement_lag_business_days,
        settlement_calendar,
    )
