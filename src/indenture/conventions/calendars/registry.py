"""Versioned calendar registry with weekend-only and sample calendars."""

from __future__ import annotations

from datetime import date

from indenture.conventions.calendars.models import BusinessCalendar
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

_STANDARD_WEEKEND = frozenset({5, 6})  # Saturday, Sunday


class CalendarRegistry:
    """Registry storing immutable named and versioned business-day calendars."""

    def __init__(self) -> None:
        self._entries: dict[tuple[str, str], BusinessCalendar] = {}
        self._frozen = False

    @property
    def is_frozen(self) -> bool:
        """Return True once the registry has been locked against further writes."""
        return self._frozen

    def freeze(self) -> None:
        """Lock the registry so built-in calendars cannot be mutated globally."""
        self._frozen = True

    def register(self, calendar: BusinessCalendar) -> None:
        """Register a versioned business-day calendar."""
        if self._frozen:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                        field_path="calendar.registry",
                        message="CalendarRegistry is frozen and cannot be mutated.",
                        remediation="Create a new CalendarRegistry instance for custom calendars.",
                    )
                ]
            )
        self._entries[(calendar.calendar_id, calendar.version)] = calendar

    def get(self, calendar_id: str, version: str) -> BusinessCalendar:
        """Fetch an exact (calendar_id, version) calendar or raise UNSUPPORTED_CONVENTION."""
        key = (calendar_id, version)
        if key not in self._entries:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION,
                        field_path="schedule.calendar_id",
                        message=f"Unknown calendar ({calendar_id!r}, version={version!r}).",
                        remediation="Use a registered calendar ID and version.",
                        value_preview=f"{calendar_id}@{version}",
                    )
                ]
            )
        return self._entries[key]

    def list_calendars(self) -> tuple[tuple[str, str], ...]:
        """Return sorted registered (calendar_id, version) pairs."""
        return tuple(sorted(self._entries.keys()))


def _build_default_calendar_registry() -> CalendarRegistry:
    registry = CalendarRegistry()
    registry.register(
        BusinessCalendar(
            calendar_id="WEEKEND_ONLY",
            version="2026.1",
            weekend_days=_STANDARD_WEEKEND,
            holidays=frozenset(),
            is_weekend_only=True,
            description=(
                "Synthetic weekend-only (Saturday/Sunday) test calendar; "
                "not an official market holiday schedule."
            ),
        )
    )

    sample_inr_holidays = frozenset(
        date(year, month, day)
        for year in range(2020, 2041)
        for month, day in ((1, 26), (8, 15), (10, 2))
    )
    registry.register(
        BusinessCalendar(
            calendar_id="EXAMPLE_INR_CALENDAR",
            version="2026.1",
            weekend_days=_STANDARD_WEEKEND,
            holidays=sample_inr_holidays,
            is_weekend_only=False,
            description=(
                "Illustrative sample INR calendar (Sat/Sun + fixed national holidays Jan 26, "
                "Aug 15, Oct 2) for deterministic offline testing; not an exhaustive RBI circular."
            ),
        )
    )
    registry.freeze()
    return registry


DEFAULT_CALENDAR_REGISTRY = _build_default_calendar_registry()


def resolve_contract_calendars(
    contract: CanonicalBondContract,
    registry: CalendarRegistry = DEFAULT_CALENDAR_REGISTRY,
) -> tuple[BusinessCalendar, BusinessCalendar | None]:
    """Resolve schedule and settlement calendars, supporting explicit inline holiday lists."""
    sched_key = (contract.schedule.calendar_id, contract.schedule.calendar_version)
    inline_holidays = contract.schedule.holidays

    if inline_holidays is None:
        schedule_cal = registry.get(*sched_key)
    else:
        extra_holidays = frozenset(inline_holidays)
        try:
            base_cal = registry.get(*sched_key)
        except IndentureError:
            schedule_cal = BusinessCalendar(
                calendar_id=contract.schedule.calendar_id,
                version=contract.schedule.calendar_version,
                weekend_days=_STANDARD_WEEKEND,
                holidays=extra_holidays,
                is_weekend_only=(len(extra_holidays) == 0),
                description=(
                    f"Inline term-sheet calendar ({contract.schedule.calendar_id}@"
                    f"{contract.schedule.calendar_version}) with {len(extra_holidays)} "
                    "explicit holiday date(s)."
                ),
            )
        else:
            merged_holidays = base_cal.holidays | extra_holidays
            schedule_cal = BusinessCalendar(
                calendar_id=base_cal.calendar_id,
                version=base_cal.version,
                weekend_days=base_cal.weekend_days,
                holidays=merged_holidays,
                is_weekend_only=(len(merged_holidays) == 0),
                description=(
                    f"{base_cal.description} (extended with {len(extra_holidays)} "
                    "inline holiday date(s))"
                ),
            )

    settle_cal_id = contract.settlement.settlement_calendar_id
    if settle_cal_id is None:
        settlement_cal: BusinessCalendar | None = None
    elif settle_cal_id == contract.schedule.calendar_id:
        settlement_cal = schedule_cal
    else:
        settlement_cal = registry.get(settle_cal_id, contract.schedule.calendar_version)

    return schedule_cal, settlement_cal
