"""Independent first-principles rational and closed-form differential reference tests."""

from __future__ import annotations

from copy import deepcopy
from datetime import date
from decimal import ROUND_HALF_EVEN, Context, Decimal
from fractions import Fraction
from typing import Any

import pytest

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import DEFAULT_CALENDAR_REGISTRY
from indenture.domain import ArscStatus, BusinessDayConvention, DayCountConvention, PriceBasis
from indenture.numerics import DecimalPolicy
from indenture.pricing import (
    certify_forward_price_stability,
    price_bond_from_yield,
    solve_yield_from_price,
)
from indenture.risk import calculate_risk_metrics
from indenture.schedule import compile_schedule


def _indep_thirty_360_us(d1: date, d2: date) -> Fraction:
    """First-principles ISDA/NASD 30/360 day count independent of production conventions."""
    y1, m1, day1 = d1.year, d1.month, d1.day
    y2, m2, day2 = d2.year, d2.month, d2.day

    def _is_last_feb(dt: date) -> bool:
        if dt.month != 2:
            return False
        leap = dt.year % 4 == 0 and (dt.year % 100 != 0 or dt.year % 400 == 0)
        return dt.day == (29 if leap else 28)

    d1_feb_end = _is_last_feb(d1)
    if d1_feb_end and _is_last_feb(d2):
        day2 = 30
    if d1_feb_end:
        day1 = 30
    if day2 == 31 and day1 >= 30:
        day2 = 30
    if day1 == 31:
        day1 = 30
    numerator = 360 * (y2 - y1) + 30 * (m2 - m1) + (day2 - day1)
    return Fraction(numerator, 360)


def _indep_closed_form_annuity_price(
    *,
    coupon_rate: Fraction,
    freq: int,
    remaining_periods: int,
    yield_annual: Fraction,
) -> Fraction:
    """Closed-form geometric series bullet price on a coupon date: exact Fraction arithmetic."""
    if remaining_periods <= 0:
        raise ValueError("Need positive remaining_periods")
    c_per_period = (coupon_rate / freq) * 100
    r = yield_annual / freq
    if r == 0:
        return c_per_period * remaining_periods + Fraction(100)
    base = Fraction(1) + r
    inv_pow = Fraction(1) / (base**remaining_periods)
    annuity = (Fraction(1) - inv_pow) / r
    return c_per_period * annuity + Fraction(100) * inv_pow


def _indep_high_prec_bond_oracle(
    *,
    settlement: date,
    periods: list[tuple[date, date, date]],
    coupon_rate: Fraction,
    freq: int,
    yield_annual: Fraction,
    prec: int = 500,
) -> tuple[Decimal, Decimal, Decimal]:
    """Independent 500-digit oracle for ACT/365F bullet pricing using direct Fraction accruals."""
    ctx = Context(prec=prec, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999)
    total_dirty = Decimal("0")
    accrued = Decimal("0")
    r_dec = ctx.divide(Decimal(yield_annual.numerator), Decimal(yield_annual.denominator * freq))
    base = ctx.add(Decimal("1"), r_dec)

    for idx, (u_start, u_end, p_date) in enumerate(periods):
        if u_end <= settlement:
            continue
        days_period = (u_end - u_start).days
        coupon_cf = Fraction(100) * coupon_rate * Fraction(days_period, 365)
        principal_cf = Fraction(100) if idx == len(periods) - 1 else Fraction(0)
        cf_total = coupon_cf + principal_cf
        tau_years = Fraction((p_date - settlement).days, 365)
        exp_frac = freq * tau_years
        exp_dec = ctx.divide(Decimal(exp_frac.numerator), Decimal(exp_frac.denominator))
        df = ctx.power(base, ctx.minus(exp_dec))
        cf_dec = ctx.divide(Decimal(cf_total.numerator), Decimal(cf_total.denominator))
        total_dirty = ctx.add(total_dirty, ctx.multiply(cf_dec, df))

        if u_start <= settlement < u_end:
            ai_frac = Fraction(100) * coupon_rate * Fraction((settlement - u_start).days, 365)
            accrued = ctx.divide(Decimal(ai_frac.numerator), Decimal(ai_frac.denominator))

    clean = ctx.subtract(total_dirty, accrued)
    return total_dirty, accrued, clean


@pytest.mark.differential
def test_differential_closed_form_geometric_annuity_and_zero_coupon(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Indenture matches exact rational closed-form geometric series and ZCB formulas."""
    # 1. Exact coupon-date evaluation across freq in (1, 2, 4, 12) with 30/360 US
    for freq in (1, 2, 4, 12):
        raw = deepcopy(valid_bullet_termsheet_dict)
        raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
        raw["schedule"]["business_day_convention"] = BusinessDayConvention.UNADJUSTED.value
        raw["coupon_frequency_per_year"] = freq
        raw["yield_convention"]["compounding_frequency_per_year"] = freq
        raw["first_coupon_date"] = None
        raw["last_coupon_date"] = None
        raw["accrual_start_date"] = "2025-01-15"
        raw["issue_date"] = "2025-01-15"
        raw["maturity_date"] = "2030-01-15"
        # Evaluate right on 2026-01-15 (exact coupon boundary -> 4 * freq remaining coupons)
        raw["settlement"]["settlement_date"] = "2026-01-15"

        contract = compile_term_sheet(raw).contract
        cal = DEFAULT_CALENDAR_REGISTRY.get(
            contract.schedule.calendar_id, contract.schedule.calendar_version
        )
        sched = compile_schedule(contract, cal)
        ledger = generate_cash_flows(contract, sched)

        for y_str in ("-0.02", "0", "0.05", "0.0725", "0.14"):
            indep_frac = _indep_closed_form_annuity_price(
                coupon_rate=Fraction("0.0725"),
                freq=freq,
                remaining_periods=4 * freq,
                yield_annual=Fraction(y_str),
            )
            res = price_bond_from_yield(contract, sched, ledger, y_str)
            # Check differential price matches exact closed-form Fraction within 1e-42
            err = abs(Fraction(res.dirty_price_per_100) - indep_frac)
            assert err <= Fraction(1, 10**42)
            assert res.accrued_interest.accrued_interest_per_100 == Decimal("0")

            # ARSC interval strictly contains exact closed-form Fraction
            cert = certify_forward_price_stability(contract, sched, ledger, y_str)
            assert cert.status == ArscStatus.STABLE
            assert cert.dirty_interval is not None
            assert (
                Fraction(cert.dirty_interval.lower)
                <= indep_frac
                <= Fraction(cert.dirty_interval.upper)
            )

    # 2. Exact rational zero-coupon bond formula vs Indenture (2025-03-01 .. 2027-03-01)
    zcb_raw = deepcopy(valid_zero_coupon_termsheet_dict)
    zcb_raw["settlement"]["trade_date"] = None
    zcb_raw["settlement"]["settlement_lag_business_days"] = None
    zcb_raw["settlement"]["settlement_calendar_id"] = None
    zcb_raw["settlement"]["settlement_date"] = "2026-03-01"
    # 365 days remaining under ACT_365F with freq=2 -> exponent m*tau = 2 * 1 = 2 (exact rational)
    zcb = compile_term_sheet(zcb_raw).contract
    zcb_cal = DEFAULT_CALENDAR_REGISTRY.get(zcb.schedule.calendar_id, zcb.schedule.calendar_version)
    zcb_sched = compile_schedule(zcb, zcb_cal)
    zcb_ledger = generate_cash_flows(zcb, zcb_sched)
    exact_zcb = Fraction(100) / ((Fraction(1) + Fraction("0.08") / 2) ** 2)
    zcb_val = price_bond_from_yield(zcb, zcb_sched, zcb_ledger, "0.08")
    assert abs(Fraction(zcb_val.dirty_price_per_100) - exact_zcb) <= Fraction(1, 10**45)


@pytest.mark.differential
def test_differential_midperiod_act365_and_analytic_sensitivity_oracle(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Differential check of mid-period ACT/365F, solver round-trip, and analytic DV01."""
    raw = deepcopy(valid_bullet_termsheet_dict)
    raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    raw["accrual_day_count"] = DayCountConvention.ACT_365F.value
    raw["yield_convention"]["time_basis"] = DayCountConvention.ACT_365F.value
    raw["settlement"]["settlement_date"] = "2026-02-10"

    contract = compile_term_sheet(raw).contract
    cal = DEFAULT_CALENDAR_REGISTRY.get(
        contract.schedule.calendar_id, contract.schedule.calendar_version
    )
    sched = compile_schedule(contract, cal)
    ledger = generate_cash_flows(contract, sched)
    period_bounds = [(p.accrual_start, p.accrual_end, p.payment_date) for p in sched.periods]

    ctx500 = Context(prec=500, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999)
    ctx50 = Context(prec=50, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999)

    for y_str in ("-0.015", "0.0725", "0.125"):
        oracle_dirty, oracle_ai, oracle_clean = _indep_high_prec_bond_oracle(
            settlement=sched.settlement_date,
            periods=period_bounds,
            coupon_rate=Fraction("0.0725"),
            freq=2,
            yield_annual=Fraction(y_str),
        )
        res = price_bond_from_yield(contract, sched, ledger, y_str, policy=DecimalPolicy(prec=50))
        assert ctx500.abs(ctx500.subtract(res.dirty_price_per_100, oracle_dirty)) <= Decimal(
            "1e-44"
        )
        assert ctx500.abs(
            ctx500.subtract(res.accrued_interest.accrued_interest_per_100, oracle_ai)
        ) <= Decimal("1e-44")
        assert ctx500.abs(ctx500.subtract(res.clean_price_per_100, oracle_clean)) <= Decimal(
            "1e-44"
        )

        # Verify solver inverts the independent 500-digit oracle clean price (quantized to prec=50)
        oracle_clean_50 = ctx50.plus(oracle_clean)
        solved = solve_yield_from_price(
            contract,
            sched,
            ledger,
            oracle_clean_50,
            PriceBasis.CLEAN_PRICE,
            price_tolerance=Decimal("1e-32"),
            yield_tolerance=Decimal("1e-32"),
        )
        assert ctx500.abs(ctx500.subtract(solved.yield_annual, Decimal(y_str))) <= Decimal("1e-28")

        # Verify ARSC interval strictly encloses 500-digit independent oracle
        cert = certify_forward_price_stability(contract, sched, ledger, y_str)
        assert cert.status == ArscStatus.STABLE
        assert cert.dirty_interval is not None and cert.dirty_interval.contains(oracle_dirty)
        assert cert.clean_interval is not None and cert.clean_interval.contains(oracle_clean)

    # Verify modified duration agrees with high-precision central difference of oracle prices
    h = Fraction(1, 1000000)
    y0 = Fraction("0.0725")
    p_plus, _, _ = _indep_high_prec_bond_oracle(
        settlement=sched.settlement_date,
        periods=period_bounds,
        coupon_rate=Fraction("0.0725"),
        freq=2,
        yield_annual=y0 + h,
    )
    p_minus, _, _ = _indep_high_prec_bond_oracle(
        settlement=sched.settlement_date,
        periods=period_bounds,
        coupon_rate=Fraction("0.0725"),
        freq=2,
        yield_annual=y0 - h,
    )
    p0, _, _ = _indep_high_prec_bond_oracle(
        settlement=sched.settlement_date,
        periods=period_bounds,
        coupon_rate=Fraction("0.0725"),
        freq=2,
        yield_annual=y0,
    )
    denom_500 = ctx500.multiply(Decimal("2e-6"), p0)
    indep_dmod = ctx500.minus(ctx500.divide(ctx500.subtract(p_plus, p_minus), denom_500))
    risk = calculate_risk_metrics(contract, sched, ledger, "0.0725")
    assert ctx500.abs(ctx500.subtract(risk.modified_duration_years, indep_dmod)) <= Decimal("1e-10")

    # Sanity check independent 30/360 US day count on Feb leap / non-leap edge
    assert _indep_thirty_360_us(date(2025, 2, 28), date(2025, 3, 31)) == Fraction(30, 360)
    assert _indep_thirty_360_us(date(2024, 2, 29), date(2025, 2, 28)) == Fraction(360, 360)


@pytest.mark.differential
def test_independent_schedule_and_multi_convention_pricing_differential(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Verify schedule boundaries, ACT_360, 30E_360_EURO, ACT_ACT_ISDA, & ACT_ACT_ICMA."""
    import calendar as std_calendar
    from datetime import timedelta

    def _indep_day_fraction(
        conv: DayCountConvention, d1: date, d2: date, freq: int = 2
    ) -> Fraction:
        if conv == DayCountConvention.ACT_360:
            return Fraction((d2 - d1).days, 360)
        if conv == DayCountConvention.ACT_365F:
            return Fraction((d2 - d1).days, 365)
        if conv == DayCountConvention.THIRTY_E_360_EURO:
            dd1 = 30 if d1.day == 31 else d1.day
            dd2 = 30 if d2.day == 31 else d2.day
            return Fraction(
                360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (dd2 - dd1), 360
            )
        if conv == DayCountConvention.ACT_ACT_ISDA:
            total = Fraction(0)
            cur = d1
            while cur < d2:
                y_end = date(cur.year + 1, 1, 1) if cur.year < d2.year else d2
                yr_len = 366 if std_calendar.isleap(cur.year) else 365
                total += Fraction((min(d2, y_end) - cur).days, yr_len)
                cur = y_end
            return total
        raise ValueError(conv)

    def _indep_price(
        *,
        periods: list[tuple[date, date, date]],
        settlement: date,
        conv: DayCountConvention,
        coupon_rate: Fraction,
        freq: int,
        yield_annual: Fraction,
    ) -> Decimal:
        ctx = Context(prec=500, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999)
        r_dec = ctx.divide(
            Decimal(yield_annual.numerator), Decimal(yield_annual.denominator * freq)
        )
        base = ctx.add(Decimal("1"), r_dec)
        total_dirty = Decimal("0")
        for idx, (u_start, u_end, p_date) in enumerate(periods):
            if p_date <= settlement:
                continue
            if conv == DayCountConvention.ACT_ACT_ICMA:
                # Regular full nominal coupon period inside test vectors -> frac = 1 / freq
                c_frac = Fraction(1, freq)
                tau_frac = Fraction((u_end - settlement).days, freq * (u_end - u_start).days)
                if idx > 0 and periods[idx - 1][0] <= settlement < periods[idx - 1][1]:
                    cur_s, cur_e, _ = periods[idx - 1]
                    tau_rem = Fraction((cur_e - settlement).days, freq * (cur_e - cur_s).days)
                    future_idx = idx - (periods.index((cur_s, cur_e, _)))
                    tau_frac = tau_rem + Fraction(future_idx, freq)
            else:
                c_frac = _indep_day_fraction(conv, u_start, u_end, freq)
                tau_frac = _indep_day_fraction(conv, settlement, p_date, freq)
            cf = Fraction(100) * coupon_rate * c_frac + (
                Fraction(100) if idx == len(periods) - 1 else Fraction(0)
            )
            exp_frac = freq * tau_frac
            exp_dec = ctx.divide(Decimal(exp_frac.numerator), Decimal(exp_frac.denominator))
            df = ctx.power(base, ctx.minus(exp_dec))
            cf_dec = ctx.divide(Decimal(cf.numerator), Decimal(cf.denominator))
            total_dirty = ctx.add(total_dirty, ctx.multiply(cf_dec, df))
        return total_dirty

    cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    ctx500 = Context(prec=500, rounding=ROUND_HALF_EVEN)

    # 1. Cross-check regular coupon schedule + multi-year ACT_360 / 30E_360_EURO / ACT_ACT_ISDA
    for conv in (
        DayCountConvention.ACT_360,
        DayCountConvention.THIRTY_E_360_EURO,
        DayCountConvention.ACT_ACT_ISDA,
    ):
        raw = deepcopy(valid_bullet_termsheet_dict)
        raw["issue_date"] = "2024-01-15"
        raw["accrual_start_date"] = "2024-01-15"
        raw["first_coupon_date"] = None
        raw["last_coupon_date"] = None
        raw["maturity_date"] = "2026-01-15"  # crosses 2024 leap year!
        raw["settlement"]["settlement_date"] = "2024-04-01"
        raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
        raw["schedule"]["business_day_convention"] = "FOLLOWING"
        raw["accrual_day_count"] = conv.value
        raw["yield_convention"]["time_basis"] = conv.value
        raw["yield_convention"]["discount_date_basis"] = "ADJUSTED_PAYMENT_DATE"
        c = compile_term_sheet(raw).contract
        s = compile_schedule(c, cal)
        # Verify unadjusted anchors + weekend FOLLOWING adjustment independently
        expected_u = [
            date(2024, 1, 15),
            date(2024, 7, 15),
            date(2025, 1, 15),
            date(2025, 7, 15),
            date(2026, 1, 15),
        ]
        assert s.unadjusted_dates == tuple(expected_u)
        for p, u0, u1 in zip(s.periods, expected_u[:-1], expected_u[1:], strict=True):
            assert (p.accrual_start, p.accrual_end) == (u0, u1)
            exp_pay = u1
            while exp_pay.weekday() >= 5:
                exp_pay += timedelta(days=1)
            assert p.payment_date == exp_pay

        periods = [(p.accrual_start, p.accrual_end, p.payment_date) for p in s.periods]
        oracle_dirty = _indep_price(
            periods=periods,
            settlement=s.settlement_date,
            conv=conv,
            coupon_rate=Fraction("0.0725"),
            freq=2,
            yield_annual=Fraction("0.065"),
        )
        res = price_bond_from_yield(c, s, generate_cash_flows(c, s), "0.065")
        assert ctx500.abs(ctx500.subtract(res.dirty_price_per_100, oracle_dirty)) <= Decimal(
            "1e-44"
        )

    # 2. Independent ACT_ACT_ICMA regular bond verification (182d/184d semi-annual periods)
    icma_raw = deepcopy(valid_bullet_termsheet_dict)
    icma_raw["issue_date"] = "2025-01-15"
    icma_raw["accrual_start_date"] = "2025-01-15"
    icma_raw["first_coupon_date"] = None
    icma_raw["last_coupon_date"] = None
    icma_raw["maturity_date"] = "2027-01-15"
    icma_raw["settlement"]["settlement_date"] = "2025-01-15"
    icma_raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    icma_raw["schedule"]["business_day_convention"] = "UNADJUSTED"
    icma_raw["accrual_day_count"] = DayCountConvention.ACT_ACT_ICMA.value
    icma_raw["yield_convention"]["time_basis"] = DayCountConvention.ACT_ACT_ICMA.value
    c_icma = compile_term_sheet(icma_raw).contract
    s_icma = compile_schedule(c_icma, cal)
    l_icma = generate_cash_flows(c_icma, s_icma)
    res_icma = price_bond_from_yield(c_icma, s_icma, l_icma, "0.06")
    oracle_icma = ctx500.divide(
        Decimal(
            _indep_closed_form_annuity_price(
                coupon_rate=Fraction("0.0725"),
                freq=2,
                remaining_periods=4,
                yield_annual=Fraction("0.06"),
            ).numerator
        ),
        Decimal(
            _indep_closed_form_annuity_price(
                coupon_rate=Fraction("0.0725"),
                freq=2,
                remaining_periods=4,
                yield_annual=Fraction("0.06"),
            ).denominator
        ),
    )
    assert ctx500.abs(ctx500.subtract(res_icma.dirty_price_per_100, oracle_icma)) <= Decimal(
        "1e-44"
    )
