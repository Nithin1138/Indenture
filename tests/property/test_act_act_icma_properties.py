"""Dedicated ACT/ACT ICMA (Rule 251) property-based and financial edge-case suite."""

from __future__ import annotations

import calendar
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

import pytest
import QuantLib as ql  # type: ignore[import-untyped]
from hypothesis import given, settings
from hypothesis import strategies as st

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import (
    DEFAULT_CALENDAR_REGISTRY,
    DEFAULT_DAY_COUNT_REGISTRY,
    DayCountContext,
)
from indenture.domain import (
    ArscStatus,
    DayCountConvention,
    ErrorCode,
    IndentureError,
    PriceBasis,
)
from indenture.numerics import build_decimal_context
from indenture.pricing import (
    certify_forward_price_stability,
    price_bond_from_yield,
    solve_yield_from_price,
)
from indenture.schedule import compile_schedule


def _add_months_roll(anchor: date, months_delta: int, roll_day: int, eom: bool) -> date:
    tot = (anchor.year * 12 + (anchor.month - 1)) + months_delta
    yr, m0 = divmod(tot, 12)
    mo = m0 + 1
    max_d = calendar.monthrange(yr, mo)[1]
    day = max_d if eom else min(roll_day, max_d)
    return date(yr, mo, day)


@pytest.mark.property
@settings(max_examples=80, deadline=None)
@given(
    freq=st.sampled_from([1, 2, 4, 12]),
    anchor_year=st.sampled_from([2023, 2024, 2025, 2028]),
    anchor_month=st.sampled_from([1, 2, 3, 6, 8, 12]),
    eom=st.booleans(),
    day_pref=st.sampled_from([1, 15, 28, 30, 31]),
    stub_kind=st.sampled_from(
        ["NONE", "SHORT_INITIAL", "LONG_INITIAL", "SHORT_FINAL", "LONG_FINAL"]
    ),
    stub_days=st.sampled_from([5, 19]),
    n_reg=st.integers(min_value=2, max_value=6),
    coupon_bp=st.integers(min_value=100, max_value=1000),
    yield_bp=st.integers(min_value=-100, max_value=1200),
    settle_frac_pct=st.integers(min_value=5, max_value=95),
)
def test_act_act_icma_full_stub_leap_eom_and_bond_consistency(
    valid_bullet_termsheet_dict: dict[str, Any],
    freq: int,
    anchor_year: int,
    anchor_month: int,
    eom: bool,
    day_pref: int,
    stub_kind: str,
    stub_days: int,
    n_reg: int,
    coupon_bp: int,
    yield_bp: int,
    settle_frac_pct: int,
) -> None:
    """Verify ACT/ACT ICMA across regular/stub, forward/backward, leap, EOM, solver, and ARSC."""
    direction = "FORWARD" if "FINAL" in stub_kind else "BACKWARD"
    max_d = calendar.monthrange(anchor_year, anchor_month)[1]
    if eom:
        anchor = date(anchor_year, anchor_month, max_d)
        roll_conv = "EOM"
        roll_day = max_d
    else:
        day_val = min(day_pref, max_d)
        anchor = date(anchor_year, anchor_month, day_val)
        roll_conv = f"DAY_{day_val:02d}"
        roll_day = day_val

    step = 12 // freq
    sign = 1 if direction == "FORWARD" else -1
    other = _add_months_roll(anchor, sign * n_reg * step, roll_day, eom)

    if stub_kind == "NONE":
        delta = 0
    elif "SHORT" in stub_kind:
        delta = stub_days
    else:
        delta = -stub_days

    if direction == "BACKWARD":
        mat_d = anchor
        acc0_d = other + timedelta(days=delta)
    else:
        acc0_d = anchor
        mat_d = other - timedelta(days=delta)

    if acc0_d >= mat_d:
        return

    payload = deepcopy(valid_bullet_termsheet_dict)
    payload["coupon_rate"] = f"{Decimal(coupon_bp) / Decimal('10000'):f}"
    payload["coupon_frequency_per_year"] = freq
    payload["issue_date"] = acc0_d.isoformat()
    payload["accrual_start_date"] = acc0_d.isoformat()
    payload["first_coupon_date"] = None
    payload["last_coupon_date"] = None
    payload["maturity_date"] = mat_d.isoformat()
    payload["accrual_day_count"] = DayCountConvention.ACT_ACT_ICMA.value
    payload["schedule"]["generation_direction"] = direction
    payload["schedule"]["end_of_month"] = eom
    payload["schedule"]["roll_convention"] = roll_conv
    payload["schedule"]["stub_rule"] = stub_kind
    payload["schedule"]["business_day_convention"] = "UNADJUSTED"
    payload["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    payload["yield_convention"] = {
        "method": "NOMINAL_PERIODIC",
        "compounding_frequency_per_year": freq,
        "time_basis": DayCountConvention.ACT_ACT_ICMA.value,
        "discount_date_basis": "UNADJUSTED_ACCRUAL_DATE",
    }

    # Test settlement inside the first or last period (covering mid-initial and mid-final stubs)
    cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    probe_settle = acc0_d + timedelta(days=1)
    if probe_settle >= mat_d:
        return
    payload["settlement"]["settlement_date"] = probe_settle.isoformat()
    try:
        c0 = compile_term_sheet(payload).contract
        s0 = compile_schedule(c0, cal)
    except IndentureError:
        return

    target_period = s0.periods[-1] if "FINAL" in stub_kind else s0.periods[0]
    p_len = (target_period.accrual_end - target_period.accrual_start).days
    if p_len < 2:
        return
    settle_d = target_period.accrual_start + timedelta(
        days=max(1, min(p_len - 1, (p_len * settle_frac_pct) // 100))
    )
    payload["settlement"]["settlement_date"] = settle_d.isoformat()
    contract = compile_term_sheet(payload).contract
    sched = compile_schedule(contract, cal)
    ledger = generate_cash_flows(contract, sched)

    icma = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_ACT_ICMA)
    y_str = f"{Decimal(yield_bp) / Decimal('10000'):f}"
    val = price_bond_from_yield(contract, sched, ledger, y_str)

    # 1. Fixed nominal reference grid additivity within settlement period [u_{k-1}, u_k)
    # Only applies when all three fractions share the SAME fixed period nominal_reference_grid!
    p_ctx = DayCountContext(frequency=freq, reference_grid=target_period.nominal_reference_grid)
    f_acc = icma.fraction(target_period.accrual_start, settle_d, p_ctx)
    f_rem = icma.fraction(settle_d, target_period.accrual_end, p_ctx)
    f_full = icma.fraction(target_period.accrual_start, target_period.accrual_end, p_ctx)
    q_acc = Fraction(f_acc.exact_numerator, f_acc.exact_denominator)
    q_rem = Fraction(f_rem.exact_numerator, f_rem.exact_denominator)
    q_full = Fraction(f_full.exact_numerator, f_full.exact_denominator)
    assert q_acc + q_rem == q_full
    if not target_period.is_stub:
        assert q_full == Fraction(1, freq)

    # 2. Cash-flow and clean/dirty reconciliation under 50-digit context
    with localcontext(build_decimal_context(val.decimal_policy)):
        assert (
            val.dirty_price_per_100 - val.accrued_interest.accrued_interest_per_100
            == val.clean_price_per_100
        )
        assert val.accrued_interest.accrued_interest_per_100 > Decimal("0")

    # 3. QuantLib ActualActual.ISMA independent parity for accrued interest & dirty price
    ql_settle = ql.Date(settle_d.day, settle_d.month, settle_d.year)
    ql.Settings.instance().evaluationDate = ql_settle
    ql_freq_map = {1: ql.Annual, 2: ql.Semiannual, 4: ql.Quarterly, 12: ql.Monthly}
    first_ql = (
        ql.Date(
            sched.periods[0].accrual_end.day,
            sched.periods[0].accrual_end.month,
            sched.periods[0].accrual_end.year,
        )
        if stub_kind in {"LONG_INITIAL", "SHORT_INITIAL"}
        else ql.Date()
    )
    last_ql = (
        ql.Date(
            sched.periods[-1].accrual_start.day,
            sched.periods[-1].accrual_start.month,
            sched.periods[-1].accrual_start.year,
        )
        if stub_kind in {"LONG_FINAL", "SHORT_FINAL"}
        else ql.Date()
    )
    ql_sched = ql.Schedule(
        ql.Date(acc0_d.day, acc0_d.month, acc0_d.year),
        ql.Date(mat_d.day, mat_d.month, mat_d.year),
        ql.Period(ql_freq_map[freq]),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Forward if direction == "FORWARD" else ql.DateGeneration.Backward,
        eom,
        first_ql,
        last_ql,
    )
    if [d.ISO() for d in ql_sched] == [d.isoformat() for d in sched.unadjusted_dates]:
        ql_dc = ql.ActualActual(ql.ActualActual.ISMA, ql_sched)
        ql_bond = ql.FixedRateBond(
            0,
            100.0,
            ql_sched,
            [float(payload["coupon_rate"])],
            ql_dc,
            ql.Unadjusted,
            100.0,
            ql.Date(acc0_d.day, acc0_d.month, acc0_d.year),
        )
        # QuantLib FixedRateCoupon derives local stub referencePeriodStart/End without preserving
        # explicit DAY_31 roll when eom=False (e.g., Nov 30 - 1M -> Oct 30 instead of Oct 31).
        ql_cpn_idx = -1 if "FINAL" in stub_kind else 0
        ql_cpn = ql.as_fixed_rate_coupon(ql_bond.cashflows()[ql_cpn_idx if ql_cpn_idx == 0 else -2])
        ql_ref_start = ql_cpn.referencePeriodStart().ISO()
        ql_ref_end = ql_cpn.referencePeriodEnd().ISO()
        ind_ref_start = target_period.nominal_reference_grid[0].isoformat()
        ind_ref_end = target_period.nominal_reference_grid[-1].isoformat()
        if (ql_ref_start, ql_ref_end) == (ind_ref_start, ind_ref_end):
            assert (
                abs(
                    float(val.accrued_interest.accrued_interest_per_100)
                    - ql_bond.accruedAmount(ql_settle)
                )
                <= 1e-12
            )
            ql_dirty = ql_bond.dirtyPrice(
                float(y_str), ql_dc, ql.Compounded, ql_freq_map[freq], ql_settle
            )
            assert abs(float(val.dirty_price_per_100) - ql_dirty) <= 1e-11

    # 4. Yield solver round-trip and ARSC interval soundness
    solved = solve_yield_from_price(
        contract, sched, ledger, val.clean_price_per_100, PriceBasis.CLEAN_PRICE
    )
    with localcontext(build_decimal_context()):
        assert abs(solved.yield_annual - Decimal(y_str)) <= Decimal("1e-12")
    cert = certify_forward_price_stability(contract, sched, ledger, y_str)
    assert cert.dirty_interval is not None
    if cert.status == ArscStatus.STABLE:
        assert cert.dirty_interval.contains(val.dirty_price_per_100)


@pytest.mark.property
def test_act_act_icma_rejects_mismatched_reference_grid_and_non_fixed_additivity() -> None:
    """Verify ACT/ACT ICMA refuses uncovered intervals and does NOT fake cross-grid additivity."""
    icma = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_ACT_ICMA)
    bad_ctx = DayCountContext(frequency=2, reference_grid=(date(2025, 1, 15), date(2025, 7, 15)))
    with pytest.raises(IndentureError) as exc:
        icma.fraction(date(2025, 1, 15), date(2025, 8, 1), bad_ctx)
    assert exc.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    # Adding across two DIFFERENT single-period nominal reference periods with unequal lengths
    # is ONLY exact when both are subintervals of a single shared nominal grid!
    a, b, c = date(2024, 11, 1), date(2025, 1, 15), date(2025, 7, 15)
    grid_shared = (date(2024, 7, 15), date(2025, 1, 15), date(2025, 7, 15))
    f_ab = icma.fraction(a, b, DayCountContext(frequency=2, reference_grid=grid_shared))
    f_bc = icma.fraction(b, c, DayCountContext(frequency=2, reference_grid=grid_shared))
    f_ac = icma.fraction(a, c, DayCountContext(frequency=2, reference_grid=grid_shared))
    assert (
        Fraction(f_ab.exact_numerator, f_ab.exact_denominator)
        + Fraction(f_bc.exact_numerator, f_bc.exact_denominator)
    ) == Fraction(f_ac.exact_numerator, f_ac.exact_denominator)
