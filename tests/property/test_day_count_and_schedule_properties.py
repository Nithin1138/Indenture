"""Property-based tests for day-count axioms and schedule invariants."""

from __future__ import annotations

from datetime import date, timedelta
from fractions import Fraction
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from indenture.compiler import compile_term_sheet
from indenture.conventions.calendars import DEFAULT_CALENDAR_REGISTRY
from indenture.conventions.day_count import DEFAULT_DAY_COUNT_REGISTRY, DayCountContext
from indenture.domain.enums import DayCountConvention
from indenture.schedule import compile_schedule


@pytest.mark.property
@given(
    start=st.dates(min_value=date(2000, 1, 1), max_value=date(2040, 12, 31)),
    span1=st.integers(min_value=0, max_value=730),
    span2=st.integers(min_value=0, max_value=730),
)
def test_actual_day_counts_non_negative_monotone_and_additive(
    start: date,
    span1: int,
    span2: int,
) -> None:
    """ACT_360, ACT_365F, and ACT_ACT_ISDA satisfy non-negativity, monotonicity, and additivity."""
    mid = start + timedelta(days=span1)
    end = mid + timedelta(days=span2)

    for conv_id in (
        DayCountConvention.ACT_360,
        DayCountConvention.ACT_365F,
        DayCountConvention.ACT_ACT_ISDA,
    ):
        impl = DEFAULT_DAY_COUNT_REGISTRY.get(conv_id)
        f_sm = impl.fraction(start, mid)
        f_me = impl.fraction(mid, end)
        f_se = impl.fraction(start, end)

        q_sm = Fraction(f_sm.exact_numerator, f_sm.exact_denominator)
        q_me = Fraction(f_me.exact_numerator, f_me.exact_denominator)
        q_se = Fraction(f_se.exact_numerator, f_se.exact_denominator)

        assert q_sm >= 0
        assert q_me >= 0
        assert q_se == q_sm + q_me
        assert q_se >= q_sm


@pytest.mark.property
@given(
    start=st.dates(min_value=date(2000, 1, 1), max_value=date(2040, 12, 31)),
    span=st.integers(min_value=0, max_value=1500),
    eom=st.booleans(),
)
def test_thirty_360_variants_are_non_negative(
    start: date,
    span: int,
    eom: bool,
) -> None:
    """30/360 US and 30E/360 Euro never return negative fractions for start <= end."""
    end = start + timedelta(days=span)
    r_us = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.THIRTY_360_US_NASD).fraction(
        start, end, DayCountContext(end_of_month=eom)
    )
    r_eu = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.THIRTY_E_360_EURO).fraction(start, end)
    assert r_us.exact_numerator >= 0
    assert r_eu.exact_numerator >= 0


@pytest.mark.property
@given(
    freq=st.sampled_from([1, 2, 4, 12]),
    d1_offset=st.integers(min_value=0, max_value=360),
    d2_offset=st.integers(min_value=0, max_value=360),
)
def test_act_act_icma_fixed_grid_additivity(
    freq: int,
    d1_offset: int,
    d2_offset: int,
) -> None:
    """INV-03: ACT_ACT_ICMA is exact and additive across splits under a fixed reference grid."""
    r0 = date(2024, 1, 15)
    step_months = 12 // freq
    grid_dates: list[date] = [r0]
    for k in range(1, freq * 2 + 1):
        tot = (r0.year * 12 + (r0.month - 1)) + k * step_months
        grid_dates.append(date(tot // 12, (tot % 12) + 1, 15))
    grid = tuple(grid_dates)

    total_days = (grid[-1] - r0).days
    start = r0 + timedelta(days=min(d1_offset, d2_offset, total_days))
    end = r0 + timedelta(days=min(max(d1_offset, d2_offset), total_days))
    mid = start + timedelta(days=(end - start).days // 2)

    icma = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_ACT_ICMA)
    ctx = DayCountContext(frequency=freq, reference_grid=grid)
    f_sm = icma.fraction(start, mid, ctx)
    f_me = icma.fraction(mid, end, ctx)
    f_se = icma.fraction(start, end, ctx)

    assert (
        Fraction(f_sm.exact_numerator, f_sm.exact_denominator)
        + Fraction(f_me.exact_numerator, f_me.exact_denominator)
    ) == Fraction(f_se.exact_numerator, f_se.exact_denominator)


@pytest.mark.property
@given(
    anchor_year=st.integers(min_value=2025, max_value=2030),
    anchor_month=st.integers(min_value=1, max_value=12),
    day_choice=st.sampled_from([1, 15, 28, 30, 31]),
    eom=st.booleans(),
    freq=st.sampled_from([1, 2, 4, 12]),
    n_periods=st.integers(min_value=2, max_value=6),
    direction=st.sampled_from(["BACKWARD", "FORWARD"]),
    stub_kind=st.sampled_from(["NONE", "SHORT", "LONG"]),
    stub_days=st.sampled_from([5, 15]),
    bdc=st.sampled_from(["UNADJUSTED", "FOLLOWING", "MODIFIED_FOLLOWING", "PRECEDING"]),
)
def test_schedule_compiler_determinism_partition_and_unadjusted_invariance(
    valid_bullet_termsheet_dict: dict[str, Any],
    anchor_year: int,
    anchor_month: int,
    day_choice: int,
    eom: bool,
    freq: int,
    n_periods: int,
    direction: str,
    stub_kind: str,
    stub_days: int,
    bdc: str,
) -> None:
    """INV-01, INV-02, INV-06: Schedule compilation is deterministic, contiguous, and BDC-clean."""
    import calendar as std_calendar
    from copy import deepcopy as clone_payload

    max_day = std_calendar.monthrange(anchor_year, anchor_month)[1]
    if eom:
        anchor = date(anchor_year, anchor_month, max_day)
        roll_conv = "EOM"
        roll_day = None
    else:
        anchor = date(anchor_year, anchor_month, min(day_choice, max_day))
        roll_conv = f"DAY_{day_choice:02d}"
        roll_day = day_choice

    step_months = 12 // freq
    total_delta = n_periods * step_months * (-1 if direction == "BACKWARD" else 1)
    tot = (anchor.year * 12 + (anchor.month - 1)) + total_delta
    other_year, other_m0 = divmod(tot, 12)
    other_month = other_m0 + 1
    other_max = std_calendar.monthrange(other_year, other_month)[1]
    other_day = other_max if eom or roll_day is None else min(roll_day, other_max)
    other_date = date(other_year, other_month, other_day)

    if stub_kind == "NONE":
        signed_days = 0
        expected_periods = n_periods
        stub_rule = "NONE"
    elif stub_kind == "SHORT":
        signed_days = stub_days
        expected_periods = n_periods
        stub_rule = "SHORT_INITIAL" if direction == "BACKWARD" else "SHORT_FINAL"
    else:
        signed_days = -stub_days
        expected_periods = n_periods
        stub_rule = "LONG_INITIAL" if direction == "BACKWARD" else "LONG_FINAL"

    if direction == "BACKWARD":
        maturity = anchor
        accrual_start = other_date + timedelta(days=signed_days)
    else:
        accrual_start = anchor
        maturity = other_date - timedelta(days=signed_days)

    payload = clone_payload(valid_bullet_termsheet_dict)
    payload["coupon_frequency_per_year"] = freq
    payload["issue_date"] = accrual_start.isoformat()
    payload["accrual_start_date"] = accrual_start.isoformat()
    payload["first_coupon_date"] = None
    payload["last_coupon_date"] = None
    payload["maturity_date"] = maturity.isoformat()
    payload["settlement"]["settlement_date"] = (accrual_start + timedelta(days=1)).isoformat()
    payload["schedule"]["generation_direction"] = direction
    payload["schedule"]["end_of_month"] = eom
    payload["schedule"]["roll_convention"] = roll_conv
    payload["schedule"]["stub_rule"] = stub_rule
    payload["schedule"]["business_day_convention"] = bdc
    payload["schedule"]["calendar_id"] = "WEEKEND_ONLY"

    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    inr_cal = DEFAULT_CALENDAR_REGISTRY.get("EXAMPLE_INR_CALENDAR", "2026.1")

    contract = compile_term_sheet(payload).contract
    sched_1 = compile_schedule(contract, weekend_cal)
    sched_2 = compile_schedule(contract, weekend_cal)
    assert sched_1 == sched_2

    assert sched_1.periods[0].accrual_start == accrual_start
    assert sched_1.periods[-1].accrual_end == maturity
    assert len(sched_1.periods) == expected_periods
    for idx, period in enumerate(sched_1.periods):
        assert period.period_index == idx + 1
        assert period.accrual_start < period.accrual_end
        if idx > 0:
            assert period.accrual_start == sched_1.periods[idx - 1].accrual_end

    # INV-06: unadjusted accrual boundaries do not mutate under BDC=UNADJUSTED or calendar swap
    payload_unadj = clone_payload(payload)
    payload_unadj["schedule"]["business_day_convention"] = "UNADJUSTED"
    payload_unadj["schedule"]["calendar_id"] = "EXAMPLE_INR_CALENDAR"
    sched_unadj = compile_schedule(compile_term_sheet(payload_unadj).contract, inr_cal)
    assert sched_unadj.unadjusted_dates == sched_1.unadjusted_dates
    assert [(p.accrual_start, p.accrual_end) for p in sched_unadj.periods] == [
        (p.accrual_start, p.accrual_end) for p in sched_1.periods
    ]
