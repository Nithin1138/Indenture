"""Financial conventions package (day counts and business-day calendars)."""

from __future__ import annotations

from indenture.conventions.calendars import (
    DEFAULT_CALENDAR_REGISTRY,
    BusinessCalendar,
    CalendarRegistry,
    adjust_date,
    advance_business_days,
    resolve_contract_calendars,
    resolve_settlement_date,
)
from indenture.conventions.day_count import (
    DEFAULT_DAY_COUNT_PRECISION,
    DEFAULT_DAY_COUNT_REGISTRY,
    DayCountContext,
    DayCountRegistry,
    DayCountResult,
    DayCountSlice,
    DayCountSpec,
)

__all__ = [
    "DEFAULT_CALENDAR_REGISTRY",
    "DEFAULT_DAY_COUNT_PRECISION",
    "DEFAULT_DAY_COUNT_REGISTRY",
    "BusinessCalendar",
    "CalendarRegistry",
    "DayCountContext",
    "DayCountRegistry",
    "DayCountResult",
    "DayCountSlice",
    "DayCountSpec",
    "adjust_date",
    "advance_business_days",
    "resolve_contract_calendars",
    "resolve_settlement_date",
]
