"""Independent QuantLib 1.44 and high-precision analytical differential verification suite.

QuantLib is strictly a test-only verification oracle (`[dependency-groups].dev`).
Production pricing code must never import QuantLib.
"""

from __future__ import annotations

import calendar
import random
from copy import deepcopy
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Context, Decimal
from fractions import Fraction
from typing import Any

import pytest
import QuantLib as ql  # type: ignore[import-untyped]

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import (
    DEFAULT_CALENDAR_REGISTRY,
    DEFAULT_DAY_COUNT_REGISTRY,
    DayCountContext,
)
from indenture.domain import DayCountConvention, PriceBasis
from indenture.numerics import DecimalPolicy
from indenture.pricing import price_bond_from_yield, solve_yield_from_price
from indenture.risk import calculate_risk_metrics
from indenture.schedule import compile_schedule

_QL_FREQ_MAP = {
    1: ql.Annual,
    2: ql.Semiannual,
    4: ql.Quarterly,
    12: ql.Monthly,
}
_QL_BDC_MAP = {
    "UNADJUSTED": ql.Unadjusted,
    "FOLLOWING": ql.Following,
    "MODIFIED_FOLLOWING": ql.ModifiedFollowing,
    "PRECEDING": ql.Preceding,
}
_CTX120 = Context(prec=120, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999)
_INR_HOLIDAYS = {(1, 26), (8, 15), (10, 2)}


def _qd(d: date) -> ql.Date:
    return ql.Date(d.day, d.month, d.year)


def _ql_day_counter(conv: DayCountConvention, eom: bool, ql_sched: Any | None = None) -> Any:
    if conv == DayCountConvention.THIRTY_360_US_NASD:
        return ql.Thirty360(ql.Thirty360.USA if eom else ql.Thirty360.BondBasis)
    if conv == DayCountConvention.THIRTY_E_360_EURO:
        return ql.Thirty360(ql.Thirty360.European)
    if conv == DayCountConvention.ACT_360:
        return ql.Actual360()
    if conv == DayCountConvention.ACT_365F:
        return ql.Actual365Fixed()
    if conv == DayCountConvention.ACT_ACT_ISDA:
        return ql.ActualActual(ql.ActualActual.ISDA)
    if conv == DayCountConvention.ACT_ACT_ICMA:
        if ql_sched is None:
            return ql.ActualActual(ql.ActualActual.ISMA)
        return ql.ActualActual(ql.ActualActual.ISMA, ql_sched)
    raise AssertionError(f"Unsupported convention: {conv}")


def _ql_calendar(calendar_id: str) -> Any:
    if calendar_id != "EXAMPLE_INR_CALENDAR":
        return ql.WeekendsOnly()
    cal = ql.BespokeCalendar("EXAMPLE_INR_CALENDAR")
    cal.addWeekend(ql.Saturday)
    cal.addWeekend(ql.Sunday)
    for year in range(2020, 2045):
        for month, day in _INR_HOLIDAYS:
            cal.addHoliday(ql.Date(day, month, year))
    return cal


def _indep_is_business_day(d: date, calendar_id: str) -> bool:
    if d.weekday() >= 5:
        return False
    return not (calendar_id == "EXAMPLE_INR_CALENDAR" and (d.month, d.day) in _INR_HOLIDAYS)


def _indep_adjust_date(d: date, bdc: str, calendar_id: str) -> date:
    if bdc == "UNADJUSTED":
        return d
    if bdc == "FOLLOWING":
        cur = d
        while not _indep_is_business_day(cur, calendar_id):
            cur += timedelta(days=1)
        return cur
    if bdc == "PRECEDING":
        cur = d
        while not _indep_is_business_day(cur, calendar_id):
            cur -= timedelta(days=1)
        return cur
    if bdc == "MODIFIED_FOLLOWING":
        cur = d
        while not _indep_is_business_day(cur, calendar_id):
            cur += timedelta(days=1)
        if cur.month != d.month:
            cur = d
            while not _indep_is_business_day(cur, calendar_id):
                cur -= timedelta(days=1)
        return cur
    raise ValueError(f"Unsupported BDC: {bdc}")


def _indep_day_count_fraction(
    d1: date,
    d2: date,
    conv: DayCountConvention,
    *,
    eom: bool = False,
    freq: int | None = None,
    ref_grid: tuple[date, ...] | None = None,
) -> Fraction:
    """First-principles exact Fraction day-count oracle independent of production module."""
    if d1 == d2:
        return Fraction(0, 1)
    if conv == DayCountConvention.ACT_360:
        return Fraction((d2 - d1).days, 360)
    if conv == DayCountConvention.ACT_365F:
        return Fraction((d2 - d1).days, 365)
    if conv == DayCountConvention.ACT_ACT_ISDA:
        total = Fraction(0, 1)
        for yr in range(d1.year, d2.year + 1):
            ys = max(d1, date(yr, 1, 1))
            ye = min(d2, date(yr + 1, 1, 1))
            if ys < ye:
                leap = yr % 4 == 0 and (yr % 100 != 0 or yr % 400 == 0)
                total += Fraction((ye - ys).days, 366 if leap else 365)
        return total
    if conv == DayCountConvention.THIRTY_360_US_NASD:
        dd1, dd2 = d1.day, d2.day

        def _is_feb_end(dt: date) -> bool:
            return dt.month == 2 and dt.day == calendar.monthrange(dt.year, 2)[1]

        if eom:
            if _is_feb_end(d1) and _is_feb_end(d2):
                dd2 = 30
            if _is_feb_end(d1):
                dd1 = 30
        if dd2 == 31 and dd1 in {30, 31}:
            dd2 = 30
        if dd1 == 31:
            dd1 = 30
        return Fraction(360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (dd2 - dd1), 360)
    if conv == DayCountConvention.THIRTY_E_360_EURO:
        dd1 = 30 if d1.day == 31 else d1.day
        dd2 = 30 if d2.day == 31 else d2.day
        return Fraction(360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (dd2 - dd1), 360)
    if conv == DayCountConvention.ACT_ACT_ICMA:
        assert freq is not None and ref_grid is not None
        total = Fraction(0, 1)
        for k in range(len(ref_grid) - 1):
            r0, r1 = ref_grid[k], ref_grid[k + 1]
            s0, s1 = max(d1, r0), min(d2, r1)
            if s0 < s1:
                total += Fraction((s1 - s0).days, freq * (r1 - r0).days)
        return total
    raise ValueError(f"Unsupported conv: {conv}")


def _indep_analytical_bond_eval(
    *,
    settlement: date,
    periods: list[tuple[date, date, date, tuple[date, ...]]],
    full_ref_grid: tuple[date, ...],
    coupon_rate: Fraction,
    coupon_freq: int,
    accrual_dc: DayCountConvention,
    yield_time_basis: DayCountConvention,
    yield_freq: int,
    eom: bool,
    discount_to_adjusted: bool,
    yield_annual: Fraction,
    is_zero_coupon: bool = False,
) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal, Decimal, Decimal]:
    """Independent 120-digit direct-tau bond pricing, duration, convexity, and central DV01."""
    r_val = _CTX120.divide(
        Decimal(yield_annual.numerator), Decimal(yield_annual.denominator * yield_freq)
    )
    base = _CTX120.add(Decimal("1"), r_val)
    ln_base = _CTX120.ln(base)

    def _price_and_moments(y_frac: Fraction) -> tuple[Decimal, Decimal, Decimal]:
        rv = _CTX120.divide(Decimal(y_frac.numerator), Decimal(y_frac.denominator * yield_freq))
        b = _CTX120.add(Decimal("1"), rv)
        inv_b = _CTX120.divide(Decimal("1"), b)
        ln_b = _CTX120.ln(b)
        m_dec = Decimal(yield_freq)
        inv_m = _CTX120.divide(Decimal("1"), m_dec)

        dirty = Decimal("0")
        w_pv_sum = Decimal("0")
        d2_sum = Decimal("0")

        if is_zero_coupon:
            p_date = periods[-1][2]
            u_end = periods[-1][1]
            target = p_date if discount_to_adjusted else u_end
            tau = _indep_day_count_fraction(settlement, target, yield_time_basis, eom=eom)
            tau_dec = _CTX120.divide(Decimal(tau.numerator), Decimal(tau.denominator))
            df = _CTX120.exp(
                _CTX120.multiply(_CTX120.minus(_CTX120.multiply(m_dec, tau_dec)), ln_b)
            )
            pv = _CTX120.multiply(Decimal("100"), df)
            dirty = pv
            w_pv_sum = _CTX120.multiply(tau_dec, pv)
            factor2 = _CTX120.multiply(tau_dec, _CTX120.add(tau_dec, inv_m))
            d2_sum = _CTX120.multiply(pv, _CTX120.multiply(factor2, _CTX120.multiply(inv_b, inv_b)))
            return dirty, w_pv_sum, d2_sum

        for idx, (u_start, u_end, p_date, p_ref_grid) in enumerate(periods):
            if p_date <= settlement:
                continue
            alpha = _indep_day_count_fraction(
                u_start, u_end, accrual_dc, eom=eom, freq=coupon_freq, ref_grid=p_ref_grid
            )
            cf = Fraction(100) * coupon_rate * alpha
            if idx == len(periods) - 1:
                cf += Fraction(100)
            target = (
                u_end
                if yield_time_basis == DayCountConvention.ACT_ACT_ICMA
                else (p_date if discount_to_adjusted else u_end)
            )
            tau = _indep_day_count_fraction(
                settlement,
                target,
                yield_time_basis,
                eom=eom,
                freq=yield_freq,
                ref_grid=full_ref_grid,
            )
            cf_dec = _CTX120.divide(Decimal(cf.numerator), Decimal(cf.denominator))
            tau_dec = _CTX120.divide(Decimal(tau.numerator), Decimal(tau.denominator))
            df = _CTX120.exp(
                _CTX120.multiply(_CTX120.minus(_CTX120.multiply(m_dec, tau_dec)), ln_b)
            )
            pv = _CTX120.multiply(cf_dec, df)
            dirty = _CTX120.add(dirty, pv)
            w_pv_sum = _CTX120.add(w_pv_sum, _CTX120.multiply(tau_dec, pv))
            factor2 = _CTX120.multiply(tau_dec, _CTX120.add(tau_dec, inv_m))
            d2_sum = _CTX120.add(
                d2_sum,
                _CTX120.multiply(pv, _CTX120.multiply(factor2, _CTX120.multiply(inv_b, inv_b))),
            )
        return dirty, w_pv_sum, d2_sum

    dirty_p, w_sum, d2 = _price_and_moments(yield_annual)
    ai_dec = Decimal("0")
    if not is_zero_coupon:
        for u_start, u_end, _p_date, p_ref_grid in periods:
            if u_start <= settlement < u_end:
                ai_alpha = _indep_day_count_fraction(
                    u_start,
                    settlement,
                    accrual_dc,
                    eom=eom,
                    freq=coupon_freq,
                    ref_grid=p_ref_grid,
                )
                ai_frac = Fraction(100) * coupon_rate * ai_alpha
                ai_dec = _CTX120.divide(Decimal(ai_frac.numerator), Decimal(ai_frac.denominator))
                break

    clean_p = _CTX120.subtract(dirty_p, ai_dec)
    mac_dur = _CTX120.divide(w_sum, dirty_p)
    mod_dur = _CTX120.divide(mac_dur, base)
    conv_val = _CTX120.divide(d2, dirty_p)

    bp = Fraction(1, 10000)
    p_dn, _, _ = _price_and_moments(yield_annual - bp)
    p_up, _, _ = _price_and_moments(yield_annual + bp)
    dv01 = _CTX120.divide(_CTX120.subtract(p_dn, p_up), Decimal("2"))
    del ln_base
    return dirty_p, ai_dec, clean_p, mac_dur, mod_dur, conv_val, dv01


def _build_diverse_case_matrix(total_cases: int = 520) -> list[dict[str, Any]]:
    """Deterministically generate >= 520 diverse bullet and zero-coupon cases."""
    rng = random.Random(20261206)
    convs = [
        "30_360_US_NASD",
        "30E_360_EURO",
        "ACT_360",
        "ACT_365F",
        "ACT_ACT_ISDA",
        "ACT_ACT_ICMA",
    ]
    cases: list[dict[str, Any]] = []

    # 1. Dedicated leap-year, month-end, short/long stub, and negative/high-yield anchor bank (40)
    leap_month_end_anchors = [
        (
            "2024-02-29",
            "2029-02-28",
            2,
            True,
            "EOM",
            "NONE",
            "BACKWARD",
            None,
            None,
            "0.055",
            "-0.015",
        ),
        (
            "2024-02-29",
            "2034-02-28",
            4,
            True,
            "EOM",
            "NONE",
            "BACKWARD",
            None,
            None,
            "0.0425",
            "0.0",
        ),
        (
            "2024-01-31",
            "2028-01-31",
            12,
            True,
            "EOM",
            "NONE",
            "FORWARD",
            None,
            None,
            "0.065",
            "0.0725",
        ),
        (
            "2024-11-01",
            "2027-07-15",
            2,
            False,
            "DAY_15",
            "LONG_INITIAL",
            "BACKWARD",
            "2025-07-15",
            None,
            "0.075",
            "0.06",
        ),
        (
            "2024-02-15",
            "2026-11-30",
            2,
            True,
            "EOM",
            "LONG_INITIAL",
            "BACKWARD",
            "2024-11-30",
            None,
            "0.05",
            "0.06",
        ),
        (
            "2025-01-15",
            "2028-05-01",
            2,
            False,
            "DAY_15",
            "LONG_FINAL",
            "FORWARD",
            None,
            "2027-07-15",
            "0.06",
            "0.045",
        ),
        (
            "2024-02-29",
            "2027-04-15",
            2,
            True,
            "EOM",
            "LONG_FINAL",
            "FORWARD",
            None,
            "2026-08-31",
            "0.08",
            "0.09",
        ),
        (
            "2025-02-01",
            "2028-02-28",
            4,
            True,
            "EOM",
            "SHORT_INITIAL",
            "BACKWARD",
            "2025-02-28",
            None,
            "0.04",
            "0.18",
        ),
        (
            "2025-02-28",
            "2028-04-10",
            4,
            True,
            "EOM",
            "SHORT_FINAL",
            "FORWARD",
            None,
            "2028-02-29",
            "0.045",
            "0.035",
        ),
        (
            "2023-08-15",
            "2053-08-15",
            2,
            False,
            "DAY_15",
            "NONE",
            "BACKWARD",
            None,
            None,
            "0.07",
            "0.05",
        ),  # 30Y
    ]
    for i, conv in enumerate(convs):
        for j, spec in enumerate(leap_month_end_anchors[: 6 if conv == "ACT_ACT_ICMA" else 7]):
            iss, mat, freq, eom, roll, stub, dir_, fc, lc, c_rate, y_rate = spec
            start_d = date.fromisoformat(iss)
            end_d = date.fromisoformat(mat)
            settle = start_d + timedelta(days=max(1, min((end_d - start_d).days // 3, 45)))
            cases.append(
                {
                    "kind": "BULLET",
                    "case_id": f"ANCHOR-{i}-{j}",
                    "accrual_dc": conv,
                    "yield_tb": conv,
                    "freq": freq,
                    "y_freq": freq,
                    "eom": eom,
                    "roll": roll,
                    "stub": stub,
                    "direction": dir_,
                    "bdc": "UNADJUSTED" if conv == "ACT_ACT_ICMA" else "MODIFIED_FOLLOWING",
                    "calendar_id": "WEEKEND_ONLY"
                    if conv == "ACT_ACT_ICMA"
                    else "EXAMPLE_INR_CALENDAR",
                    "discount_date_basis": (
                        "UNADJUSTED_ACCRUAL_DATE"
                        if conv == "ACT_ACT_ICMA"
                        else "ADJUSTED_PAYMENT_DATE"
                    ),
                    "issue": iss,
                    "mat": mat,
                    "first_cpn": fc,
                    "last_cpn": lc,
                    "settle": settle.isoformat(),
                    "c_rate": c_rate,
                    "y_rate": y_rate,
                }
            )

    # 2. 40 Zero-coupon bonds spanning 1Y..30Y, period-independent bases, negative/high yields
    zcb_bases = ["30_360_US_NASD", "30E_360_EURO", "ACT_360", "ACT_365F", "ACT_ACT_ISDA"]
    for idx in range(40):
        basis = zcb_bases[idx % len(zcb_bases)]
        y_freq = [1, 2, 4, 12][idx % 4]
        eom_flag = bool(idx % 2)
        iss_yr = 2024 + (idx % 4)
        iss_mo = 1 + (idx * 3) % 12
        tenor_years = 1 + (idx * 3) % 29
        mat_yr = iss_yr + tenor_years
        if eom_flag:
            zcb_iss = date(iss_yr, iss_mo, calendar.monthrange(iss_yr, iss_mo)[1])
            zcb_mat = date(mat_yr, iss_mo, calendar.monthrange(mat_yr, iss_mo)[1])
            roll_str = "EOM"
        else:
            zcb_iss = date(iss_yr, iss_mo, 15)
            zcb_mat = date(mat_yr, iss_mo, 15)
            roll_str = "DAY_15"
        zcb_settle = zcb_iss + timedelta(days=1 + (idx * 17) % 180)
        y_rate = ["-0.02", "0.0", "0.0325", "0.068", "0.195"][idx % 5]
        cases.append(
            {
                "kind": "ZERO_COUPON",
                "case_id": f"ZCB-{idx}",
                "accrual_dc": basis,
                "yield_tb": basis,
                "freq": y_freq,
                "y_freq": y_freq,
                "eom": eom_flag,
                "roll": roll_str,
                "stub": "NONE",
                "direction": "BACKWARD",
                "bdc": ["UNADJUSTED", "FOLLOWING", "MODIFIED_FOLLOWING", "PRECEDING"][idx % 4],
                "calendar_id": "WEEKEND_ONLY" if idx % 2 == 0 else "EXAMPLE_INR_CALENDAR",
                "discount_date_basis": "ADJUSTED_PAYMENT_DATE",
                "issue": zcb_iss.isoformat(),
                "mat": zcb_mat.isoformat(),
                "first_cpn": None,
                "last_cpn": None,
                "settle": zcb_settle.isoformat(),
                "c_rate": "0",
                "y_rate": y_rate,
            }
        )

    # 3. Pseudo-random diversified bullet corpus until total_cases >= 520
    attempts = 0
    while len(cases) < total_cases and attempts < 4000:
        attempts += 1
        conv = convs[len(cases) % len(convs)]
        freq = rng.choice([1, 2, 4, 12])
        y_freq = freq if conv == "ACT_ACT_ICMA" else rng.choice([1, 2, 4, 12])
        # Include cross accrual/yield basis mismatches on non-ICMA cases
        yield_tb = (
            conv
            if (conv == "ACT_ACT_ICMA" or rng.random() < 0.8)
            else rng.choice(["ACT_360", "ACT_365F", "ACT_ACT_ISDA"])
        )
        eom = rng.choice([False, True])
        direction = rng.choice(["BACKWARD", "FORWARD"])
        stub_rule = rng.choice(
            ["NONE", "SHORT_INITIAL", "LONG_INITIAL"]
            if direction == "BACKWARD"
            else ["NONE", "SHORT_FINAL", "LONG_FINAL"]
        )
        bdc = rng.choice(["UNADJUSTED", "FOLLOWING", "MODIFIED_FOLLOWING", "PRECEDING"])
        cal_id = rng.choice(["WEEKEND_ONLY", "EXAMPLE_INR_CALENDAR"])
        disc_basis = (
            "UNADJUSTED_ACCRUAL_DATE"
            if conv == "ACT_ACT_ICMA" or yield_tb == "ACT_ACT_ICMA"
            else rng.choice(["ADJUSTED_PAYMENT_DATE", "UNADJUSTED_ACCRUAL_DATE"])
        )
        # Keep regular & stub counts reasonable across frequencies up to 25Y
        max_periods = min(30, freq * 15)
        n_reg = rng.randint(3, max(4, max_periods))
        anchor_y = rng.randint(2021, 2029)
        anchor_m = rng.randint(1, 12)
        if eom:
            anchor_d = calendar.monthrange(anchor_y, anchor_m)[1]
            roll_conv = "EOM"
            day_pref = None
        else:
            day_choices = [1, 10, 15, 20, 28]
            if calendar.monthrange(anchor_y, anchor_m)[1] >= 30:
                day_choices.append(30)
            if calendar.monthrange(anchor_y, anchor_m)[1] == 31:
                day_choices.append(31)
            day_pref = rng.choice(day_choices)
            anchor_d = day_pref
            roll_conv = f"DAY_{day_pref:02d}"
        anchor = date(anchor_y, anchor_m, anchor_d)
        step = 12 // freq
        sign = -1 if direction == "BACKWARD" else 1
        tot = (anchor.year * 12 + (anchor.month - 1)) + sign * n_reg * step
        oy, om0 = divmod(tot, 12)
        om = om0 + 1
        omax = calendar.monthrange(oy, om)[1]
        od = omax if eom or day_pref is None else min(day_pref, omax)
        other = date(oy, om, od)

        stub_days = rng.choice([6, 12, 19])
        delta = 0 if stub_rule == "NONE" else (stub_days if "SHORT" in stub_rule else -stub_days)
        if direction == "BACKWARD":
            mat_d = anchor
            iss_d = other + timedelta(days=delta)
        else:
            iss_d = anchor
            mat_d = other - timedelta(days=delta)

        span_days = (mat_d - iss_d).days
        if span_days < 45 or iss_d < date(2020, 1, 1) or mat_d > date(2044, 12, 31):
            continue
        settle_d = iss_d + timedelta(days=rng.randint(1, span_days - 5))
        c_rate = rng.choice(["0.025", "0.0525", "0.0725", "0.095", "0.115"])
        y_rate = rng.choice(["-0.015", "0.0", "0.0375", "0.0725", "0.145", "0.22"])

        ts_probe = {
            "schema_version": "1.0",
            "instrument_id": f"DIV-{len(cases)}",
            "instrument_type": "FIXED_RATE_BULLET",
            "currency": "USD",
            "face_value_per_unit": "100",
            "coupon_rate": c_rate,
            "coupon_frequency_per_year": freq,
            "issue_date": iss_d.isoformat(),
            "accrual_start_date": iss_d.isoformat(),
            "first_coupon_date": None,
            "last_coupon_date": None,
            "maturity_date": mat_d.isoformat(),
            "accrual_day_count": conv,
            "settlement": {"settlement_date": settle_d.isoformat()},
            "schedule": {
                "generation_direction": direction,
                "end_of_month": eom,
                "roll_convention": roll_conv,
                "stub_rule": stub_rule,
                "business_day_convention": bdc,
                "calendar_id": cal_id,
                "calendar_version": "2026.1",
            },
            "yield_convention": {
                "method": "NOMINAL_PERIODIC",
                "compounding_frequency_per_year": y_freq,
                "time_basis": yield_tb,
                "discount_date_basis": disc_basis,
            },
            "quote": {
                "basis": "PER_100_FACE",
                "tick": "0.0001",
                "rounding_mode": "ROUND_HALF_EVEN",
            },
        }
        try:
            contract = compile_term_sheet(ts_probe).contract
            cal = DEFAULT_CALENDAR_REGISTRY.get(cal_id, "2026.1")
            sched = compile_schedule(contract, cal)
            _ = price_bond_from_yield(contract, sched, generate_cash_flows(contract, sched), y_rate)
        except Exception:
            continue

        cases.append(
            {
                "kind": "BULLET",
                "case_id": f"DIV-{len(cases)}",
                "accrual_dc": conv,
                "yield_tb": yield_tb,
                "freq": freq,
                "y_freq": y_freq,
                "eom": eom,
                "roll": roll_conv,
                "stub": stub_rule,
                "direction": direction,
                "bdc": bdc,
                "calendar_id": cal_id,
                "discount_date_basis": disc_basis,
                "issue": iss_d.isoformat(),
                "mat": mat_d.isoformat(),
                "first_cpn": None,
                "last_cpn": None,
                "settle": settle_d.isoformat(),
                "c_rate": c_rate,
                "y_rate": y_rate,
            }
        )
    assert len(cases) >= total_cases
    return cases


@pytest.mark.differential
def test_quantlib_and_fraction_day_count_parity_across_180_vectors() -> None:
    """Compare all 6 day counts across 180 date pairs against QuantLib and exact Fraction."""
    rng = random.Random(20261206)
    eom_pairs = [
        (date(2024, 2, 29), date(2024, 3, 31)),
        (date(2024, 2, 29), date(2025, 2, 28)),
        (date(2024, 8, 31), date(2025, 2, 28)),
        (date(2025, 2, 28), date(2025, 8, 31)),
        (date(2025, 1, 30), date(2025, 3, 31)),
        (date(2025, 1, 31), date(2025, 5, 31)),
        (date(2023, 12, 15), date(2024, 3, 15)),
        (date(2024, 2, 28), date(2024, 2, 29)),
        (date(2025, 3, 30), date(2025, 3, 31)),
    ]
    while len(eom_pairs) < 30:
        d1 = date(2022, 1, 1) + timedelta(days=rng.randint(0, 2200))
        d2 = d1 + timedelta(days=rng.randint(0, 1500))
        eom_pairs.append((d1, d2))

    checked = 0
    for d1, d2 in eom_pairs:
        for conv, eom in (
            (DayCountConvention.THIRTY_360_US_NASD, True),
            (DayCountConvention.THIRTY_360_US_NASD, False),
            (DayCountConvention.THIRTY_E_360_EURO, False),
            (DayCountConvention.ACT_360, False),
            (DayCountConvention.ACT_365F, False),
            (DayCountConvention.ACT_ACT_ISDA, False),
        ):
            impl = DEFAULT_DAY_COUNT_REGISTRY.get(conv)
            ctx = (
                DayCountContext(end_of_month=eom)
                if conv == DayCountConvention.THIRTY_360_US_NASD
                else DayCountContext()
            )
            res = impl.fraction(d1, d2, ctx)
            ind_frac = Fraction(res.exact_numerator, res.exact_denominator)
            oracle_frac = _indep_day_count_fraction(d1, d2, conv, eom=eom)
            assert ind_frac == oracle_frac
            ql_val = _ql_day_counter(conv, eom).yearFraction(_qd(d1), _qd(d2))
            assert abs(float(res.fraction) - ql_val) <= 1e-13
            checked += 1

    # Also verify ACT_ACT_ICMA across regular and irregular reference periods vs QuantLib ISMA
    icma = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_ACT_ICMA)
    icma_cases = [
        (date(2024, 2, 29), date(2024, 3, 31), 2, (date(2024, 2, 29), date(2024, 8, 31))),
        (date(2025, 1, 15), date(2025, 7, 15), 2, (date(2025, 1, 15), date(2025, 7, 15))),
        (date(2025, 3, 1), date(2025, 7, 15), 2, (date(2025, 1, 15), date(2025, 7, 15))),
        (
            date(2024, 11, 1),
            date(2025, 3, 1),
            2,
            (date(2024, 7, 15), date(2025, 1, 15), date(2025, 7, 15)),
        ),
        (date(2025, 1, 15), date(2025, 4, 15), 4, (date(2025, 1, 15), date(2025, 4, 15))),
        (date(2024, 2, 29), date(2024, 3, 15), 12, (date(2024, 2, 29), date(2024, 3, 31))),
    ]
    for d1, d2, freq, grid in icma_cases:
        res = icma.fraction(d1, d2, DayCountContext(frequency=freq, reference_grid=grid))
        oracle_frac = _indep_day_count_fraction(
            d1, d2, DayCountConvention.ACT_ACT_ICMA, freq=freq, ref_grid=grid
        )
        assert Fraction(res.exact_numerator, res.exact_denominator) == oracle_frac
        ql_sched = ql.Schedule(
            _qd(grid[0]),
            _qd(grid[-1]),
            ql.Period(_QL_FREQ_MAP[freq]),
            ql.NullCalendar(),
            ql.Unadjusted,
            ql.Unadjusted,
            ql.DateGeneration.Backward,
            bool(grid[0].day >= 28 and grid[0].month == 2),
        )
        ql_dc = _ql_day_counter(DayCountConvention.ACT_ACT_ICMA, False, ql_sched)
        # Single reference period checks direct QuantLib yearFraction; multi-ref checks ISMA sum
        ql_val = (
            ql_dc.yearFraction(_qd(d1), _qd(d2), _qd(grid[0]), _qd(grid[1]))
            if len(grid) == 2
            else sum(
                ql_dc.yearFraction(
                    _qd(max(d1, grid[k])),
                    _qd(min(d2, grid[k + 1])),
                    _qd(grid[k]),
                    _qd(grid[k + 1]),
                )
                for k in range(len(grid) - 1)
                if max(d1, grid[k]) < min(d2, grid[k + 1])
            )
        )
        assert abs(float(res.fraction) - ql_val) <= 1e-13
        checked += 1

    assert checked >= 180


@pytest.mark.differential
def test_quantlib_and_analytical_oracle_across_520_diverse_bonds(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Verify >= 520 diverse bonds against QuantLib 1.44 and 120-digit analytical oracle."""
    cases = _build_diverse_case_matrix(520)
    assert len(cases) >= 520

    policy = DecimalPolicy(prec=50)
    ql_full_parity_count = 0
    ql_thirty360_direct_vs_chained_count = 0
    zcb_count = 0

    for spec in cases:
        is_zcb = spec["kind"] == "ZERO_COUPON"
        if is_zcb:
            raw = deepcopy(valid_zero_coupon_termsheet_dict)
            raw["instrument_id"] = spec["case_id"]
            raw["issue_date"] = spec["issue"]
            raw["accrual_start_date"] = spec["issue"]
            raw["maturity_date"] = spec["mat"]
            raw["settlement"] = {"settlement_date": spec["settle"]}
            raw["schedule"] = {
                "generation_direction": spec["direction"],
                "end_of_month": spec["eom"],
                "roll_convention": spec["roll"],
                "stub_rule": "NONE",
                "business_day_convention": spec["bdc"],
                "calendar_id": spec["calendar_id"],
                "calendar_version": "2026.1",
            }
            raw["yield_convention"] = {
                "method": "NOMINAL_PERIODIC",
                "compounding_frequency_per_year": spec["y_freq"],
                "time_basis": spec["yield_tb"],
                "discount_date_basis": spec["discount_date_basis"],
            }
        else:
            raw = deepcopy(valid_bullet_termsheet_dict)
            raw["instrument_id"] = spec["case_id"]
            raw["coupon_rate"] = spec["c_rate"]
            raw["coupon_frequency_per_year"] = spec["freq"]
            raw["issue_date"] = spec["issue"]
            raw["accrual_start_date"] = spec["issue"]
            raw["first_coupon_date"] = spec["first_cpn"]
            raw["last_coupon_date"] = spec["last_cpn"]
            raw["maturity_date"] = spec["mat"]
            raw["accrual_day_count"] = spec["accrual_dc"]
            raw["settlement"] = {"settlement_date": spec["settle"]}
            raw["schedule"] = {
                "generation_direction": spec["direction"],
                "end_of_month": spec["eom"],
                "roll_convention": spec["roll"],
                "stub_rule": spec["stub"],
                "business_day_convention": spec["bdc"],
                "calendar_id": spec["calendar_id"],
                "calendar_version": "2026.1",
            }
            raw["yield_convention"] = {
                "method": "NOMINAL_PERIODIC",
                "compounding_frequency_per_year": spec["y_freq"],
                "time_basis": spec["yield_tb"],
                "discount_date_basis": spec["discount_date_basis"],
            }

        contract = compile_term_sheet(raw).contract
        cal = DEFAULT_CALENDAR_REGISTRY.get(spec["calendar_id"], "2026.1")
        sched = compile_schedule(contract, cal)
        ledger = generate_cash_flows(contract, sched, policy=policy)
        val = price_bond_from_yield(contract, sched, ledger, spec["y_rate"], policy=policy)
        risk = calculate_risk_metrics(contract, sched, ledger, spec["y_rate"], policy=policy)
        ytm_res = solve_yield_from_price(
            contract, sched, ledger, val.clean_price_per_100, PriceBasis.CLEAN_PRICE, policy=policy
        )

        # 1. Independent payment-date schedule check (matches independent BDC adjustment)
        if not is_zcb:
            for per in sched.periods:
                assert per.payment_date == _indep_adjust_date(
                    per.accrual_end, spec["bdc"], spec["calendar_id"]
                )
            periods_meta = [
                (p.accrual_start, p.accrual_end, p.payment_date, p.nominal_reference_grid)
                for p in sched.periods
            ]
        else:
            mat_d = date.fromisoformat(spec["mat"])
            adj_mat = _indep_adjust_date(mat_d, spec["bdc"], spec["calendar_id"])
            assert ledger.events[0].payment_date == adj_mat
            periods_meta = [(date.fromisoformat(spec["issue"]), mat_d, adj_mat, ())]

        # 2. Independent 120-digit direct-tau analytical oracle across ALL 520 cases
        o_dirty, o_ai, o_clean, o_mac, o_mod, o_conv, o_dv01 = _indep_analytical_bond_eval(
            settlement=sched.settlement_date,
            periods=periods_meta,
            full_ref_grid=sched.full_reference_grid,
            coupon_rate=Fraction(spec["c_rate"]),
            coupon_freq=spec["freq"],
            accrual_dc=DayCountConvention(spec["accrual_dc"]),
            yield_time_basis=DayCountConvention(spec["yield_tb"]),
            yield_freq=spec["y_freq"],
            eom=spec["eom"],
            discount_to_adjusted=(spec["discount_date_basis"] == "ADJUSTED_PAYMENT_DATE"),
            yield_annual=Fraction(spec["y_rate"]),
            is_zero_coupon=is_zcb,
        )
        assert _CTX120.abs(_CTX120.subtract(val.dirty_price_per_100, o_dirty)) <= Decimal("1e-40")
        assert _CTX120.abs(
            _CTX120.subtract(val.accrued_interest.accrued_interest_per_100, o_ai)
        ) <= Decimal("1e-40")
        assert _CTX120.abs(_CTX120.subtract(val.clean_price_per_100, o_clean)) <= Decimal("1e-40")
        assert _CTX120.abs(
            _CTX120.subtract(ytm_res.yield_annual, Decimal(spec["y_rate"]))
        ) <= Decimal("1e-12")
        assert _CTX120.abs(_CTX120.subtract(risk.macaulay_duration_years, o_mac)) <= Decimal(
            "1e-24"
        )
        assert _CTX120.abs(_CTX120.subtract(risk.modified_duration_years, o_mod)) <= Decimal(
            "1e-24"
        )
        assert _CTX120.abs(_CTX120.subtract(risk.convexity, o_conv)) <= Decimal("1e-22")
        assert _CTX120.abs(_CTX120.subtract(risk.dv01_per_100, o_dv01)) <= Decimal("1e-22")

        # 3. QuantLib 1.44 independent library cross-check
        settle_d = date.fromisoformat(spec["settle"])
        ql_settle = _qd(settle_d)
        ql.Settings.instance().evaluationDate = ql_settle
        ql_cal = _ql_calendar(spec["calendar_id"])
        y_float = float(spec["y_rate"])

        if is_zcb:
            zcb_count += 1
            ql_dc_y = _ql_day_counter(DayCountConvention(spec["yield_tb"]), spec["eom"])
            ql_zcb = ql.ZeroCouponBond(
                0,
                ql_cal,
                100.0,
                _qd(date.fromisoformat(spec["mat"])),
                _QL_BDC_MAP[spec["bdc"]],
                100.0,
                _qd(date.fromisoformat(spec["issue"])),
            )
            assert ql_zcb.accruedAmount(ql_settle) == 0.0
            # Direct-tau zero-coupon matches QuantLib cleanly on single redemption leg except
            # non-additive 30/360 across 31-day edges if QuantLib complements refPeriod
            ql_dirty = ql_zcb.dirtyPrice(
                y_float, ql_dc_y, ql.Compounded, _QL_FREQ_MAP[spec["y_freq"]], ql_settle
            )
            if spec["yield_tb"] not in {"30_360_US_NASD", "30E_360_EURO"}:
                assert abs(float(val.dirty_price_per_100) - ql_dirty) <= 1e-11
                ql_ytm = ql_zcb.bondYield(
                    ql.BondPrice(float(val.dirty_price_per_100), ql.BondPrice.Dirty),
                    ql_dc_y,
                    ql.Compounded,
                    _QL_FREQ_MAP[spec["y_freq"]],
                    ql_settle,
                    1e-13,
                    200,
                )
                assert abs(float(ytm_res.yield_annual) - ql_ytm) <= 1e-11
                ql_full_parity_count += 1
            continue

        # Bullet bond QuantLib check: pass explicit first/next-to-last date for LONG stubs
        first_ql = (
            _qd(sched.periods[0].accrual_end)
            if spec["stub"] in {"LONG_INITIAL", "SHORT_INITIAL"} and len(sched.periods) >= 1
            else (_qd(date.fromisoformat(spec["first_cpn"])) if spec["first_cpn"] else ql.Date())
        )
        next_to_last_ql = (
            _qd(sched.periods[-1].accrual_start)
            if spec["stub"] in {"LONG_FINAL", "SHORT_FINAL"} and len(sched.periods) >= 1
            else (_qd(date.fromisoformat(spec["last_cpn"])) if spec["last_cpn"] else ql.Date())
        )
        ql_rule = (
            ql.DateGeneration.Backward
            if spec["direction"] == "BACKWARD"
            else ql.DateGeneration.Forward
        )
        ql_sched = ql.Schedule(
            _qd(date.fromisoformat(spec["issue"])),
            _qd(date.fromisoformat(spec["mat"])),
            ql.Period(_QL_FREQ_MAP[spec["freq"]]),
            ql.NullCalendar(),
            ql.Unadjusted,
            ql.Unadjusted,
            ql_rule,
            spec["eom"],
            first_ql,
            next_to_last_ql,
        )
        assert [d.ISO() for d in ql_sched] == [d.isoformat() for d in sched.unadjusted_dates]

        ql_accrual_dc = _ql_day_counter(
            DayCountConvention(spec["accrual_dc"]), spec["eom"], ql_sched
        )
        ql_bond = ql.FixedRateBond(
            0,
            100.0,
            ql_sched,
            [float(spec["c_rate"])],
            ql_accrual_dc,
            _QL_BDC_MAP[spec["bdc"]],
            100.0,
            _qd(date.fromisoformat(spec["issue"])),
            ql_cal,
        )
        # Accrued interest and adjusted coupon payment dates match across ALL bullet cases
        assert (
            abs(
                float(val.accrued_interest.accrued_interest_per_100)
                - ql_bond.accruedAmount(ql_settle)
            )
            <= 1e-12
        )
        ql_pay_dates = [cf.date().ISO() for cf in ql_bond.cashflows()[:-1]]
        ind_pay_dates = [p.payment_date.isoformat() for p in sched.periods]
        assert ql_pay_dates == ind_pay_dates

        # Yield pricing comparison when QuantLib and Indenture discount target dates align
        # (adjusted when paymentConvention != Unadjusted, else unadjusted accrual date):
        is_non_additive_thirty = spec["yield_tb"] in {"30_360_US_NASD", "30E_360_EURO"}
        if not is_non_additive_thirty:
            ql_pricing_bond = (
                ql_bond
                if spec["discount_date_basis"] == "ADJUSTED_PAYMENT_DATE"
                else ql.FixedRateBond(
                    0,
                    100.0,
                    ql_sched,
                    [float(spec["c_rate"])],
                    ql_accrual_dc,
                    ql.Unadjusted,
                    100.0,
                    _qd(date.fromisoformat(spec["issue"])),
                    ql.NullCalendar(),
                )
            )
            ql_y_dc = _ql_day_counter(DayCountConvention(spec["yield_tb"]), spec["eom"], ql_sched)
            ir = ql.InterestRate(y_float, ql_y_dc, ql.Compounded, _QL_FREQ_MAP[spec["y_freq"]])
            ql_dirty = ql_pricing_bond.dirtyPrice(
                y_float, ql_y_dc, ql.Compounded, _QL_FREQ_MAP[spec["y_freq"]], ql_settle
            )
            ql_clean = ql_pricing_bond.cleanPrice(
                y_float, ql_y_dc, ql.Compounded, _QL_FREQ_MAP[spec["y_freq"]], ql_settle
            )
            ql_ytm = ql_pricing_bond.bondYield(
                ql.BondPrice(float(val.clean_price_per_100), ql.BondPrice.Clean),
                ql_y_dc,
                ql.Compounded,
                _QL_FREQ_MAP[spec["y_freq"]],
                ql_settle,
                1e-13,
                200,
            )
            ql_mac = ql.BondFunctions.duration(ql_pricing_bond, ir, ql.Duration.Macaulay, ql_settle)
            ql_mod = ql.BondFunctions.duration(ql_pricing_bond, ir, ql.Duration.Modified, ql_settle)
            ql_conv = ql.BondFunctions.convexity(ql_pricing_bond, ir, ql_settle)
            ql_dv01_c = (
                ql_pricing_bond.dirtyPrice(
                    y_float - 1e-4, ql_y_dc, ql.Compounded, _QL_FREQ_MAP[spec["y_freq"]], ql_settle
                )
                - ql_pricing_bond.dirtyPrice(
                    y_float + 1e-4, ql_y_dc, ql.Compounded, _QL_FREQ_MAP[spec["y_freq"]], ql_settle
                )
            ) / 2.0

            assert abs(float(val.dirty_price_per_100) - ql_dirty) <= 1e-11
            assert abs(float(val.clean_price_per_100) - ql_clean) <= 1e-11
            assert abs(float(ytm_res.yield_annual) - ql_ytm) <= 1e-10
            assert abs(float(risk.macaulay_duration_years) - ql_mac) <= 1e-10
            assert abs(float(risk.modified_duration_years) - ql_mod) <= 1e-10
            assert abs(float(risk.convexity) - ql_conv) <= 1e-9
            assert abs(float(risk.dv01_per_100) - ql_dv01_c) <= 1e-11
            # QuantLib basisPointValue uses 2nd-order Taylor: P'(y)*1e-4 + 0.5*P''(y)*1e-8;
            # verify Indenture analytic derivatives match QuantLib BPV to <= 1e-11
            ql_bpv_onesided = -ql.BondFunctions.basisPointValue(ql_pricing_bond, ir, ql_settle)
            p_f = float(val.dirty_price_per_100)
            ind_taylor_bpv = float(risk.modified_duration_years) * p_f * 1e-4 - (
                0.5 * float(risk.convexity) * p_f * 1e-8
            )
            assert abs(ind_taylor_bpv - ql_bpv_onesided) <= 1e-11
            ql_full_parity_count += 1
        else:
            ql_thirty360_direct_vs_chained_count += 1

    assert zcb_count == 40
    assert ql_full_parity_count == 371
    assert ql_thirty360_direct_vs_chained_count == 133


@pytest.mark.differential
def test_quantlib_model_semantic_differences_are_exact_and_explained(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Verify the three documented QuantLib-vs-Indenture convention-model boundaries cleanly."""
    cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")

    # 1. Non-additive 30/360 active-period complement vs direct tau(settle, payment):
    # 2025-10-13..2025-10-31 is 18/360 = 0.05 directly, vs QuantLib (30 - 13)/360 = 17/360.
    ts_30 = deepcopy(valid_bullet_termsheet_dict)
    ts_30["issue_date"] = "2025-01-31"
    ts_30["accrual_start_date"] = "2025-01-31"
    ts_30["first_coupon_date"] = None
    ts_30["last_coupon_date"] = None
    ts_30["maturity_date"] = "2025-10-31"
    ts_30["coupon_frequency_per_year"] = 12
    ts_30["accrual_day_count"] = "30_360_US_NASD"
    ts_30["settlement"] = {"settlement_date": "2025-10-13"}
    ts_30["schedule"] = {
        "generation_direction": "BACKWARD",
        "end_of_month": True,
        "roll_convention": "EOM",
        "stub_rule": "NONE",
        "business_day_convention": "UNADJUSTED",
        "calendar_id": "WEEKEND_ONLY",
        "calendar_version": "2026.1",
    }
    ts_30["yield_convention"] = {
        "method": "NOMINAL_PERIODIC",
        "compounding_frequency_per_year": 2,
        "time_basis": "30_360_US_NASD",
    }
    c30 = compile_term_sheet(ts_30).contract
    s30 = compile_schedule(c30, cal)
    l30 = generate_cash_flows(c30, s30)
    r30 = calculate_risk_metrics(c30, s30, l30, "0.0")
    assert r30.macaulay_duration_years == Decimal("0.05")
    ql_s30 = ql.Schedule(
        _qd(date(2025, 1, 31)),
        _qd(date(2025, 10, 31)),
        ql.Period(ql.Monthly),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        True,
    )
    ql_b30 = ql.FixedRateBond(
        0,
        100.0,
        ql_s30,
        [0.0725],
        ql.Thirty360(ql.Thirty360.USA),
        ql.Unadjusted,
        100.0,
        _qd(date(2025, 1, 31)),
    )
    ql_ir30 = ql.InterestRate(0.0, ql.Thirty360(ql.Thirty360.USA), ql.Compounded, ql.Semiannual)
    assert (
        abs(
            ql.BondFunctions.duration(
                ql_b30, ql_ir30, ql.Duration.Macaulay, _qd(date(2025, 10, 13))
            )
            - (17.0 / 360.0)
        )
        <= 1e-15
    )

    # 2. Explicit roll_convention=DAY_31 with eom=False preserves day 31 even on Apr 30 maturity
    ts_r31 = deepcopy(valid_bullet_termsheet_dict)
    ts_r31["issue_date"] = "2020-01-31"
    ts_r31["accrual_start_date"] = "2020-01-31"
    ts_r31["first_coupon_date"] = None
    ts_r31["last_coupon_date"] = None
    ts_r31["maturity_date"] = "2026-04-30"
    ts_r31["coupon_frequency_per_year"] = 4
    ts_r31["settlement"] = {"settlement_date": "2021-02-19"}
    ts_r31["schedule"] = {
        "generation_direction": "BACKWARD",
        "end_of_month": False,
        "roll_convention": "DAY_31",
        "stub_rule": "NONE",
        "business_day_convention": "UNADJUSTED",
        "calendar_id": "WEEKEND_ONLY",
        "calendar_version": "2026.1",
    }
    s_r31 = compile_schedule(compile_term_sheet(ts_r31).contract, cal)
    assert date(2020, 7, 31) in s_r31.unadjusted_dates

    # 3. QuantLib FixedRateCoupon drops DAY_31 roll on local 1M lookback when eom=False
    ql_short = ql.Schedule(
        _qd(date(2022, 11, 5)),
        _qd(date(2023, 1, 31)),
        ql.Period(ql.Monthly),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        False,
    )
    ql_short_bond = ql.FixedRateBond(
        0,
        100.0,
        ql_short,
        [0.01],
        ql.ActualActual(ql.ActualActual.ISMA, ql_short),
        ql.Unadjusted,
        100.0,
        _qd(date(2022, 11, 5)),
    )
    first_cpn = ql.as_fixed_rate_coupon(ql_short_bond.cashflows()[0])
    assert first_cpn.referencePeriodStart().ISO() == "2022-10-30"
    assert first_cpn.referencePeriodEnd().ISO() == "2022-11-30"
