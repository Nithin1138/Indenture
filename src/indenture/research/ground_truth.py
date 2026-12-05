"""Independent first-principles analytical ground-truth valuation (FR-RES-02)."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_EVEN, Context, Decimal
from fractions import Fraction

from indenture.domain.contract import CanonicalBondContract
from indenture.domain.enums import (
    BusinessDayConvention,
    DayCountConvention,
    InstrumentType,
)


def _is_leap_year(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _last_day_of_month(year: int, month: int) -> int:
    if month in {1, 3, 5, 7, 8, 10, 12}:
        return 31
    if month in {4, 6, 9, 11}:
        return 30
    return 29 if _is_leap_year(year) else 28


def _add_months(anchor: date, delta_months: int, eom: bool) -> date:
    total = (anchor.year * 12 + (anchor.month - 1)) + delta_months
    year, zero_m = divmod(total, 12)
    month = zero_m + 1
    max_d = _last_day_of_month(year, month)
    day = max_d if eom else min(anchor.day, max_d)
    return date(year, month, day)


def _independent_thirty_360_us(d1: date, d2: date, eom: bool) -> Fraction:
    y1, m1, day1 = d1.year, d1.month, d1.day
    y2, m2, day2 = d2.year, d2.month, d2.day
    d1_feb_end = m1 == 2 and day1 == _last_day_of_month(y1, 2)
    d2_feb_end = m2 == 2 and day2 == _last_day_of_month(y2, 2)
    if eom and d1_feb_end and d2_feb_end:
        day2 = 30
    if eom and d1_feb_end:
        day1 = 30
    if day2 == 31 and day1 >= 30:
        day2 = 30
    if day1 == 31:
        day1 = 30
    return Fraction(360 * (y2 - y1) + 30 * (m2 - m1) + (day2 - day1), 360)


def _independent_act_isda(d1: date, d2: date) -> Fraction:
    if d1 == d2:
        return Fraction(0)
    total = Fraction(0)
    cur = d1
    while cur < d2:
        yr_end = date(cur.year + 1, 1, 1)
        nxt = min(d2, yr_end)
        denom = 366 if _is_leap_year(cur.year) else 365
        total += Fraction((nxt - cur).days, denom)
        cur = nxt
    return total


def _independent_fraction(d1: date, d2: date, dc: DayCountConvention, eom: bool) -> Fraction:
    if dc == DayCountConvention.ACT_365F:
        return Fraction((d2 - d1).days, 365)
    if dc == DayCountConvention.ACT_360:
        return Fraction((d2 - d1).days, 360)
    if dc == DayCountConvention.THIRTY_360_US_NASD:
        return _independent_thirty_360_us(d1, d2, eom)
    if dc == DayCountConvention.ACT_ACT_ISDA:
        return _independent_act_isda(d1, d2)
    if dc == DayCountConvention.THIRTY_E_360_EURO:
        d1_d = 30 if d1.day == 31 else d1.day
        d2_d = 30 if d2.day == 31 else d2.day
        return Fraction(360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (d2_d - d1_d), 360)
    raise ValueError(f"Independent closed-form helper does not evaluate {dc.value}.")


def independent_analytic_dirty_price_per_100(
    contract: CanonicalBondContract,
    yield_annual: Decimal,
) -> Decimal | None:
    """Evaluate baseline contract independently via Fraction cashflows and 120-digit Decimal."""
    if contract.schedule.business_day_convention != BusinessDayConvention.UNADJUSTED:
        return None
    if contract.settlement.settlement_date is None:
        return None
    if contract.accrual_day_count == DayCountConvention.ACT_ACT_ICMA:
        return None
    if contract.yield_convention.time_basis == DayCountConvention.ACT_ACT_ICMA:
        return None

    settlement = contract.settlement.settlement_date
    freq = contract.coupon_frequency_per_year
    rate = Fraction(contract.coupon_rate)
    m_y = contract.yield_convention.compounding_frequency_per_year
    ctx = Context(prec=120, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999)
    r_dec = ctx.divide(yield_annual, Decimal(m_y))
    base = ctx.add(Decimal("1"), r_dec)

    if contract.instrument_type == InstrumentType.ZERO_COUPON:
        tau = _independent_fraction(
            settlement,
            contract.maturity_date,
            contract.yield_convention.time_basis,
            contract.schedule.end_of_month,
        )
        exp_frac = -m_y * tau
        exp_dec = ctx.divide(Decimal(exp_frac.numerator), Decimal(exp_frac.denominator))
        df = ctx.power(base, exp_dec)
        return ctx.multiply(Decimal("100"), df)

    if (
        freq is None
        or contract.first_coupon_date is not None
        or contract.last_coupon_date is not None
    ):
        return None

    # Regular unadjusted backward periods check
    step_months = 12 // freq
    dates_desc: list[date] = [contract.maturity_date]
    k = 1
    while dates_desc[-1] > contract.accrual_start_date:
        dates_desc.append(
            _add_months(contract.maturity_date, -k * step_months, contract.schedule.end_of_month)
        )
        k += 1
    if dates_desc[-1] != contract.accrual_start_date:
        return None
    dates = list(reversed(dates_desc))

    total_dirty = Decimal("0")
    eom = contract.schedule.end_of_month
    for idx in range(len(dates) - 1):
        u_start, u_end = dates[idx], dates[idx + 1]
        if u_end <= settlement:
            continue
        alpha = _independent_fraction(u_start, u_end, contract.accrual_day_count, eom)
        cf = Fraction(100) * rate * alpha
        if idx == len(dates) - 2:
            cf += Fraction(100)
        tau = _independent_fraction(settlement, u_end, contract.yield_convention.time_basis, eom)
        exp_frac = -m_y * tau
        exp_dec = ctx.divide(Decimal(exp_frac.numerator), Decimal(exp_frac.denominator))
        df = ctx.power(base, exp_dec)
        cf_dec = ctx.divide(Decimal(cf.numerator), Decimal(cf.denominator))
        total_dirty = ctx.add(total_dirty, ctx.multiply(cf_dec, df))
    return total_dirty
