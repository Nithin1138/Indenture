"""Convention registry discovery, axiom conformance, and calendar boundary tests."""

from __future__ import annotations

from datetime import date
from decimal import Context, Decimal, localcontext
from fractions import Fraction

import pytest

from indenture.conventions.calendars import (
    DEFAULT_CALENDAR_REGISTRY,
    BusinessCalendar,
    adjust_date,
    advance_business_days,
    resolve_settlement_date,
)
from indenture.conventions.day_count import DEFAULT_DAY_COUNT_REGISTRY, DayCountContext
from indenture.conventions.day_count.base import fraction_to_decimal
from indenture.domain.contract import SettlementSpec
from indenture.domain.enums import BusinessDayConvention, DayCountConvention
from indenture.domain.errors import ErrorCode, IndentureError


@pytest.mark.conformance
def test_registry_discovers_all_six_day_count_conventions() -> None:
    """All six PRD day-count conventions are registered, frozen, and inspectable."""
    registered = set(DEFAULT_DAY_COUNT_REGISTRY.supported_ids())
    assert registered == set(DayCountConvention)
    assert len(DEFAULT_DAY_COUNT_REGISTRY.list_conventions()) == 6
    assert DEFAULT_DAY_COUNT_REGISTRY.is_frozen is True
    assert DEFAULT_CALENDAR_REGISTRY.is_frozen is True
    assert ("WEEKEND_ONLY", "2026.1") in DEFAULT_CALENDAR_REGISTRY.list_calendars()

    for conv_id in DayCountConvention:
        entry = DEFAULT_DAY_COUNT_REGISTRY.get(conv_id)
        assert entry.convention_id == conv_id
        assert entry.version
        assert entry.has_conformance_vectors is True

    with pytest.raises(IndentureError) as exc_frozen_dc:
        DEFAULT_DAY_COUNT_REGISTRY.register(
            DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_365F)
        )
    assert exc_frozen_dc.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    with pytest.raises(IndentureError) as exc_frozen_cal:
        DEFAULT_CALENDAR_REGISTRY.register(DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1"))
    assert exc_frozen_cal.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT


@pytest.mark.conformance
def test_day_count_zero_length_and_invalid_order_axioms() -> None:
    """Every convention returns 0 when start == end and rejects start > end."""
    d = date(2025, 6, 15)
    grid = (date(2025, 1, 15), date(2025, 7, 15))
    ctx = DayCountContext(end_of_month=False, frequency=2, reference_grid=grid)

    for conv_id in DayCountConvention:
        impl = DEFAULT_DAY_COUNT_REGISTRY.get(conv_id)
        zero_res = impl.fraction(d, d, ctx)
        assert zero_res.exact_numerator == 0

        with pytest.raises(IndentureError) as exc_info:
            impl.fraction(date(2025, 6, 16), d, ctx)
        assert exc_info.value.details[0].code == ErrorCode.INVALID_DATE_ORDER


@pytest.mark.conformance
def test_day_count_context_enforcement_rejects_missing_context() -> None:
    """Context-dependent conventions reject missing required context visibly."""
    nasd = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.THIRTY_360_US_NASD)
    with pytest.raises(IndentureError) as exc_nasd:
        nasd.fraction(date(2025, 2, 28), date(2025, 3, 31))
    assert exc_nasd.value.details[0].code == ErrorCode.MISSING_CONVENTION_CONTEXT

    icma = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_ACT_ICMA)
    with pytest.raises(IndentureError) as exc_icma_missing:
        icma.fraction(date(2025, 1, 15), date(2025, 7, 15))
    assert exc_icma_missing.value.details[0].code == ErrorCode.MISSING_CONVENTION_CONTEXT

    # Grid that does not enclose [start, end) fails with UNSUPPORTED_CONVENTION_CONTEXT
    with pytest.raises(IndentureError) as exc_icma_grid:
        icma.fraction(
            date(2025, 1, 15),
            date(2025, 7, 15),
            DayCountContext(frequency=2, reference_grid=(date(2025, 2, 1), date(2025, 7, 15))),
        )
    assert exc_icma_grid.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    # Unsupported ICMA frequency, duplicate grid dates, and non-nominal grid intervals fail
    with pytest.raises(IndentureError) as exc_freq:
        icma.fraction(
            date(2025, 1, 15),
            date(2025, 5, 15),
            DayCountContext(frequency=3, reference_grid=(date(2025, 1, 15), date(2025, 5, 15))),
        )
    assert exc_freq.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    with pytest.raises(IndentureError) as exc_dup:
        icma.fraction(
            date(2025, 1, 15),
            date(2025, 7, 15),
            DayCountContext(
                frequency=2,
                reference_grid=(date(2025, 1, 15), date(2025, 1, 15), date(2025, 7, 15)),
            ),
        )
    assert exc_dup.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    with pytest.raises(IndentureError) as exc_unsplit:
        icma.fraction(
            date(2024, 11, 1),
            date(2025, 7, 15),
            DayCountContext(
                frequency=2,
                reference_grid=(date(2024, 7, 15), date(2025, 7, 15)),
            ),
        )
    assert exc_unsplit.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    # fraction_to_decimal validates precision bounds and isolates from active thread Context
    with pytest.raises(IndentureError) as exc_prec_zero:
        fraction_to_decimal(Fraction(1, 3), 0)
    assert exc_prec_zero.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_prec_bool:
        fraction_to_decimal(Fraction(1, 3), True)
    assert exc_prec_bool.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with localcontext(Context(prec=2, Emax=0, Emin=0)):
        isolated = fraction_to_decimal(Fraction(1, 3), 50)
        assert isolated == Decimal("0." + ("3" * 50))


@pytest.mark.conformance
def test_additive_conventions_satisfy_split_invariance() -> None:
    """Strictly additive conventions preserve alpha(a, b) + alpha(b, c) == alpha(a, c)."""
    a, b, c = date(2023, 11, 15), date(2024, 3, 10), date(2024, 12, 20)
    for conv_id in (
        DayCountConvention.ACT_360,
        DayCountConvention.ACT_365F,
        DayCountConvention.ACT_ACT_ISDA,
    ):
        impl = DEFAULT_DAY_COUNT_REGISTRY.get(conv_id)
        r_ab = impl.fraction(a, b)
        r_bc = impl.fraction(b, c)
        r_ac = impl.fraction(a, c)
        assert (
            Fraction(r_ab.exact_numerator, r_ab.exact_denominator)
            + Fraction(r_bc.exact_numerator, r_bc.exact_denominator)
        ) == Fraction(r_ac.exact_numerator, r_ac.exact_denominator)


@pytest.mark.conformance
def test_calendar_business_day_adjustments_and_weekend_flag() -> None:
    """Weekend-only and sample calendars adjust month-end weekends accurately."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    assert weekend_cal.is_weekend_only is True

    inr_cal = DEFAULT_CALENDAR_REGISTRY.get("EXAMPLE_INR_CALENDAR", "2026.1")
    assert inr_cal.is_weekend_only is False

    # 2026-10-31 is Saturday: FOLLOWING -> Mon 2026-11-02; MODIFIED_FOLLOWING -> Fri 2026-10-30
    sat_month_end = date(2026, 10, 31)
    assert (
        adjust_date(sat_month_end, BusinessDayConvention.UNADJUSTED, weekend_cal) == sat_month_end
    )
    assert adjust_date(sat_month_end, BusinessDayConvention.FOLLOWING, weekend_cal) == date(
        2026, 11, 2
    )
    assert adjust_date(
        sat_month_end, BusinessDayConvention.MODIFIED_FOLLOWING, weekend_cal
    ) == date(2026, 10, 30)
    assert adjust_date(sat_month_end, BusinessDayConvention.PRECEDING, weekend_cal) == date(
        2026, 10, 30
    )

    # Holiday on 2026-01-26 (Monday) in EXAMPLE_INR_CALENDAR rolls forward to Tuesday 2026-01-27
    assert adjust_date(date(2026, 1, 26), BusinessDayConvention.FOLLOWING, inr_cal) == date(
        2026, 1, 27
    )
    # 2026-01-26 T+0 normalizes to 2026-01-27; T+1 advances to 2026-01-28
    assert advance_business_days(date(2026, 1, 26), 0, inr_cal) == date(2026, 1, 27)
    assert advance_business_days(date(2026, 1, 26), 1, inr_cal) == date(2026, 1, 28)

    # Same-month MODIFIED_FOLLOWING advances forward; Dec 31 wraps back to Dec 30
    assert adjust_date(
        date(2026, 2, 7), BusinessDayConvention.MODIFIED_FOLLOWING, weekend_cal
    ) == date(2026, 2, 9)
    year_end_cal = BusinessCalendar(
        calendar_id="YEAR_END_HOLIDAY",
        version="2026.1",
        weekend_days=frozenset({5, 6}),
        holidays=frozenset({date(2026, 12, 31)}),
        is_weekend_only=False,
        description="Synthetic year-end holiday calendar",
    )
    assert adjust_date(
        date(2026, 12, 31), BusinessDayConvention.MODIFIED_FOLLOWING, year_end_cal
    ) == date(2026, 12, 30)


@pytest.mark.conformance
def test_calendar_and_settlement_validation_guardrails() -> None:
    """Calendars and settlement resolvers reject invalid configs and date overflows."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")

    with pytest.raises(IndentureError) as exc_all_weekend:
        BusinessCalendar(
            calendar_id="BAD_7DAY",
            version="1.0",
            weekend_days=frozenset(range(7)),
            holidays=frozenset(),
            is_weekend_only=True,
            description="Invalid all-weekend calendar",
        )
    assert exc_all_weekend.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    with pytest.raises(IndentureError) as exc_hol_mismatch:
        BusinessCalendar(
            calendar_id="BAD_WEO_HOL",
            version="1.0",
            weekend_days=frozenset({5, 6}),
            holidays=frozenset({date(2026, 1, 26)}),
            is_weekend_only=True,
            description="Invalid weekend-only calendar with holidays",
        )
    assert exc_hol_mismatch.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    with pytest.raises(IndentureError) as exc_neg_lag:
        advance_business_days(date(2026, 2, 10), -1, weekend_cal)
    assert exc_neg_lag.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_bool_lag:
        advance_business_days(date(2026, 2, 10), True, weekend_cal)
    assert exc_bool_lag.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    # Long closed stretch (> _MAX_ADJUST_SEARCH_DAYS) fails loudly instead of looping forever
    long_closed = BusinessCalendar(
        calendar_id="LONG_CLOSED",
        version="1.0",
        weekend_days=frozenset({0, 1, 2, 3, 4, 5}),
        holidays=frozenset(),
        is_weekend_only=True,
        description="Sundays only",
    )
    with pytest.raises(IndentureError) as exc_max_steps:
        advance_business_days(date(2026, 1, 1), 600, long_closed)
    assert exc_max_steps.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    # Bounds near date.max fail loudly with IndentureError rather than raw OverflowError
    sun_max = BusinessCalendar(
        calendar_id="ALL_WEEKEND_NEAR_MAX",
        version="1.0",
        weekend_days=frozenset({4}),  # 9999-12-31 is Friday (weekday=4)
        holidays=frozenset(),
        is_weekend_only=True,
        description="Friday non-business",
    )
    with pytest.raises(IndentureError) as exc_overflow:
        adjust_date(date(9999, 12, 31), BusinessDayConvention.FOLLOWING, sun_max)
    assert exc_overflow.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    # Direct resolve_settlement_date validation failures
    with pytest.raises(IndentureError) as exc_ambig:
        resolve_settlement_date(
            SettlementSpec(
                trade_date=date(2026, 2, 10),
                settlement_date=date(2026, 2, 11),
                settlement_lag_business_days=1,
                settlement_calendar_id="WEEKEND_ONLY",
            ),
            weekend_cal,
        )
    assert exc_ambig.value.details[0].code == ErrorCode.AMBIGUOUS_SETTLEMENT

    with pytest.raises(IndentureError) as exc_missing_cal:
        resolve_settlement_date(
            SettlementSpec(
                trade_date=date(2026, 2, 10),
                settlement_date=None,
                settlement_lag_business_days=1,
                settlement_calendar_id="WEEKEND_ONLY",
            ),
            None,
        )
    assert exc_missing_cal.value.details[0].code == ErrorCode.MISSING_CONVENTION_CONTEXT

    with pytest.raises(IndentureError) as exc_incomplete:
        resolve_settlement_date(SettlementSpec(None, None, None, None), None)
    assert exc_incomplete.value.details[0].code == ErrorCode.MISSING_REQUIRED_TERM

    inr_cal = DEFAULT_CALENDAR_REGISTRY.get("EXAMPLE_INR_CALENDAR", "2026.1")
    with pytest.raises(IndentureError) as exc_mismatch:
        resolve_settlement_date(
            SettlementSpec(
                trade_date=date(2026, 2, 10),
                settlement_date=None,
                settlement_lag_business_days=1,
                settlement_calendar_id="WEEKEND_ONLY",
            ),
            inr_cal,
        )
    assert exc_mismatch.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT
