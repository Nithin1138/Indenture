"""Golden tests verifying pricing, accrued interest, and cash flows vs analytic formulas."""

from __future__ import annotations

from copy import deepcopy as clone_payload
from datetime import date
from decimal import ROUND_HALF_EVEN, Context, Decimal, Inexact, localcontext
from typing import Any

import pytest

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions.calendars import DEFAULT_CALENDAR_REGISTRY
from indenture.domain.enums import PriceBasis
from indenture.pricing import price_bond_from_yield, solve_yield_from_price
from indenture.risk import calculate_risk_metrics
from indenture.schedule import compile_schedule


def _closed_form_regular_bullet_price(
    coupon_rate: Decimal,
    freq: int,
    periods: int,
    yield_annual: Decimal,
) -> Decimal:
    """Independent 200-digit closed-form geometric series formula for regular bonds."""
    ctx = Context(prec=200, rounding=ROUND_HALF_EVEN)
    r = ctx.divide(yield_annual, Decimal(freq))
    c_per_period = ctx.multiply(Decimal("100"), ctx.divide(coupon_rate, Decimal(freq)))
    one_plus_r = ctx.add(Decimal("1"), r)
    one_plus_r_neg_n = ctx.exp(ctx.multiply(Decimal(-periods), ctx.ln(one_plus_r)))
    if r == Decimal("0"):
        return ctx.add(ctx.multiply(Decimal(periods), c_per_period), Decimal("100"))
    annuity = ctx.divide(ctx.subtract(Decimal("1"), one_plus_r_neg_n), r)
    pv_coupons = ctx.multiply(c_per_period, annuity)
    pv_principal = ctx.multiply(Decimal("100"), one_plus_r_neg_n)
    return ctx.add(pv_coupons, pv_principal)


@pytest.mark.golden
def test_golden_worked_example_1_par_premium_discount_and_zero_yield(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """MATHEMATICAL_SPECIFICATION §6 Worked Example 1: 2Y 8% semiannual 30_360_US_NASD."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    ctx200 = Context(prec=200, rounding=ROUND_HALF_EVEN)
    payload = clone_payload(valid_bullet_termsheet_dict)
    payload["face_value_per_unit"] = "100"
    payload["coupon_rate"] = "0.08"
    payload["coupon_frequency_per_year"] = 2
    payload["issue_date"] = "2025-01-15"
    payload["accrual_start_date"] = "2025-01-15"
    payload["first_coupon_date"] = "2025-07-15"
    payload["last_coupon_date"] = "2026-07-15"
    payload["maturity_date"] = "2027-01-15"
    payload["settlement"]["settlement_date"] = "2025-01-15"
    payload["schedule"]["end_of_month"] = False
    payload["schedule"]["roll_convention"] = "DAY_15"
    payload["schedule"]["stub_rule"] = "NONE"
    payload["schedule"]["business_day_convention"] = "UNADJUSTED"
    payload["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    payload["accrual_day_count"] = "30_360_US_NASD"
    payload["yield_convention"] = {
        "method": "NOMINAL_PERIODIC",
        "compounding_frequency_per_year": 2,
        "time_basis": "30_360_US_NASD",
    }

    contract = compile_term_sheet(payload).contract
    sched = compile_schedule(contract, weekend_cal)
    ledger = generate_cash_flows(contract, sched)

    with localcontext(Context(prec=5, traps=[Inexact])):
        par_val = price_bond_from_yield(contract, sched, ledger, "0.08")
        prem_val = price_bond_from_yield(contract, sched, ledger, "0.06")
        disc_val = price_bond_from_yield(contract, sched, ledger, "0.10")
        zero_y_val = price_bond_from_yield(contract, sched, ledger, "0")

    # 1. Par yield y = 0.08 on coupon date: AI = 0, P_clean = P_dirty = 100
    assert par_val.accrued_interest.accrued_interest_per_100 == Decimal("0")
    assert ctx200.abs(ctx200.subtract(par_val.dirty_price_per_100, Decimal("100"))) < Decimal(
        "1e-45"
    )
    assert par_val.rounded_clean_price_per_100 == Decimal("100.0000")

    # 2. Premium yield y = 0.06 -> 103.71709840..., plus Worked Example 1 risk & solve round-trip
    oracle_prem = _closed_form_regular_bullet_price(Decimal("0.08"), 2, 4, Decimal("0.06"))
    assert ctx200.abs(ctx200.subtract(prem_val.dirty_price_per_100, oracle_prem)) < Decimal("1e-44")
    assert prem_val.rounded_dirty_price_per_100 == Decimal("103.7171")

    risk_ex1 = calculate_risk_metrics(contract, sched, ledger, "0.06")
    assert ctx200.abs(
        ctx200.subtract(risk_ex1.macaulay_duration_years, Decimal("1.88984"))
    ) < Decimal("0.00001")
    assert ctx200.abs(
        ctx200.subtract(risk_ex1.modified_duration_years, Decimal("1.83479"))
    ) < Decimal("0.00001")
    assert ctx200.abs(ctx200.subtract(risk_ex1.dv01_per_100, Decimal("0.019030"))) < Decimal(
        "0.000001"
    )
    solved_ex1 = solve_yield_from_price(
        contract, sched, ledger, prem_val.dirty_price_per_100, PriceBasis.DIRTY_PRICE
    )
    assert ctx200.abs(ctx200.subtract(solved_ex1.yield_annual, Decimal("0.06"))) < Decimal("1e-12")

    # 3. Discount yield y = 0.10 -> clean < 100
    oracle_disc = _closed_form_regular_bullet_price(Decimal("0.08"), 2, 4, Decimal("0.10"))
    assert ctx200.abs(ctx200.subtract(disc_val.dirty_price_per_100, oracle_disc)) < Decimal("1e-44")
    assert disc_val.clean_price_per_100 < Decimal("100")

    # 4. Zero yield y = 0 equals undiscounted sum of remaining cash flows (116.0000)
    assert ctx200.abs(ctx200.subtract(zero_y_val.dirty_price_per_100, Decimal("116"))) < Decimal(
        "1e-45"
    )


@pytest.mark.golden
def test_golden_worked_example_3_zero_coupon_negative_and_positive_yield(
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """MATHEMATICAL_SPECIFICATION §6 Worked Example 3: ZCB y=-0.015 (m=2, ACT_365F)."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    oracle_ctx = Context(prec=200, rounding=ROUND_HALF_EVEN)
    payload = clone_payload(valid_zero_coupon_termsheet_dict)
    payload["issue_date"] = "2025-03-01"
    payload["accrual_start_date"] = "2025-03-01"
    payload["maturity_date"] = "2026-03-01"
    payload["schedule"]["roll_convention"] = "DAY_01"
    payload["schedule"]["business_day_convention"] = "UNADJUSTED"
    payload["settlement"]["trade_date"] = None
    payload["settlement"]["settlement_lag_business_days"] = None
    payload["settlement"]["settlement_calendar_id"] = None
    payload["settlement"]["settlement_date"] = "2025-03-01"

    contract = compile_term_sheet(payload).contract
    sched = compile_schedule(contract, weekend_cal)
    ledger = generate_cash_flows(contract, sched)

    neg_val = price_bond_from_yield(contract, sched, ledger, "-0.015")
    denom_neg = oracle_ctx.multiply(Decimal("0.9925"), Decimal("0.9925"))
    expected_neg = oracle_ctx.divide(Decimal("100"), denom_neg)
    assert neg_val.accrued_interest.accrued_interest_per_100 == Decimal("0")
    assert oracle_ctx.abs(oracle_ctx.subtract(neg_val.dirty_price_per_100, expected_neg)) < (
        Decimal("1e-44")
    )
    assert neg_val.dirty_price_per_100 == neg_val.clean_price_per_100
    assert neg_val.rounded_clean_price_per_100 == Decimal("101.5170")

    pos_val = price_bond_from_yield(contract, sched, ledger, "0.05")
    denom_pos = oracle_ctx.multiply(Decimal("1.025"), Decimal("1.025"))
    expected_pos = oracle_ctx.divide(Decimal("100"), denom_pos)
    assert oracle_ctx.abs(oracle_ctx.subtract(pos_val.dirty_price_per_100, expected_pos)) < (
        Decimal("1e-44")
    )


@pytest.mark.golden
def test_golden_icma_stub_shifted_payments_conventions_and_edge_regimes(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Verify ICMA long/short stubs, p_i != u_i discounting, negative clean price, and tau=0."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    ctx200 = Context(prec=200, rounding=ROUND_HALF_EVEN)

    # 1. Long initial stub [2024-11-01, 2025-07-15) settled mid-stub at 2025-03-01 (ACT_ACT_ICMA)
    stub_payload = clone_payload(valid_bullet_termsheet_dict)
    stub_payload["face_value_per_unit"] = "100"
    stub_payload["coupon_rate"] = "0.08"
    stub_payload["issue_date"] = "2024-11-01"
    stub_payload["accrual_start_date"] = "2024-11-01"
    stub_payload["first_coupon_date"] = "2025-07-15"
    stub_payload["last_coupon_date"] = None
    stub_payload["maturity_date"] = "2026-07-15"
    stub_payload["accrual_day_count"] = "ACT_ACT_ICMA"
    stub_payload["yield_convention"]["time_basis"] = "ACT_ACT_ICMA"
    stub_payload["schedule"]["stub_rule"] = "LONG_INITIAL"
    stub_payload["schedule"]["business_day_convention"] = "MODIFIED_FOLLOWING"
    stub_payload["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    stub_payload["settlement"]["settlement_date"] = "2025-03-01"

    contract = compile_term_sheet(stub_payload).contract
    sched = compile_schedule(contract, weekend_cal)
    ledger = generate_cash_flows(contract, sched)
    val = price_bond_from_yield(contract, sched, ledger, "0.06")

    expected_ai = ctx200.divide(Decimal(8 * (75 * 362 + 45 * 368)), Decimal(368 * 362))
    assert ctx200.abs(
        ctx200.subtract(val.accrued_interest.accrued_interest_per_100, expected_ai)
    ) < Decimal("1e-45")

    base = Decimal("1.03")
    ln_b = ctx200.ln(base)
    c1 = ctx200.divide(Decimal(8 * (75 * 181 + 181 * 184)), Decimal(368 * 181))
    cf_amounts = [c1, Decimal("4"), Decimal("104")]
    m_taus = [
        ctx200.divide(Decimal("136"), Decimal("181")),
        ctx200.add(Decimal("1"), ctx200.divide(Decimal("136"), Decimal("181"))),
        ctx200.add(Decimal("2"), ctx200.divide(Decimal("136"), Decimal("181"))),
    ]
    oracle_dirty = Decimal("0")
    for cf, mt in zip(cf_amounts, m_taus, strict=True):
        oracle_dirty = ctx200.add(
            oracle_dirty,
            ctx200.multiply(cf, ctx200.exp(ctx200.multiply(ctx200.minus(mt), ln_b))),
        )
    assert ctx200.abs(ctx200.subtract(val.dirty_price_per_100, oracle_dirty)) < Decimal("1e-45")

    # 2. p_i != u_i test: maturity 2026-01-17 (Sat -> Mon 2026-01-19).
    # ACT_ACT_ICMA discounts to unadjusted u_2=2026-01-17 -> par=100 at y=c; ACT_365F uses p_2.
    shifted = clone_payload(valid_bullet_termsheet_dict)
    shifted["coupon_rate"] = "0.08"
    shifted["issue_date"] = "2025-01-17"
    shifted["accrual_start_date"] = "2025-01-17"
    shifted["first_coupon_date"] = "2025-07-17"
    shifted["last_coupon_date"] = None
    shifted["maturity_date"] = "2026-01-17"
    shifted["settlement"]["settlement_date"] = "2025-07-17"
    shifted["schedule"]["roll_convention"] = "DAY_17"
    shifted["schedule"]["business_day_convention"] = "FOLLOWING"
    shifted["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    shifted["accrual_day_count"] = "ACT_ACT_ICMA"
    shifted["yield_convention"]["time_basis"] = "ACT_ACT_ICMA"

    c_sh_icma = compile_term_sheet(shifted).contract
    s_sh = compile_schedule(c_sh_icma, weekend_cal)
    l_sh = generate_cash_flows(c_sh_icma, s_sh)
    assert s_sh.periods[-1].accrual_end == date(2026, 1, 17)
    assert s_sh.periods[-1].payment_date == date(2026, 1, 19)
    v_sh_icma = price_bond_from_yield(c_sh_icma, s_sh, l_sh, "0.08")
    assert v_sh_icma.cash_flow_traces[0].discount_target_date == date(2026, 1, 17)
    assert ctx200.abs(ctx200.subtract(v_sh_icma.dirty_price_per_100, Decimal("100"))) < Decimal(
        "1e-45"
    )

    shifted["yield_convention"]["time_basis"] = "ACT_365F"
    c_sh_365 = compile_term_sheet(shifted).contract
    v_sh_365 = price_bond_from_yield(c_sh_365, s_sh, l_sh, "0.08")
    assert v_sh_365.cash_flow_traces[0].discount_target_date == date(2026, 1, 19)
    assert v_sh_365.dirty_price_per_100 != v_sh_icma.dirty_price_per_100

    # 3. Short final stub (FORWARD + SHORT_FINAL) under ACT_ACT_ICMA
    short_final = clone_payload(valid_bullet_termsheet_dict)
    short_final["coupon_rate"] = "0.08"
    short_final["issue_date"] = "2025-01-15"
    short_final["accrual_start_date"] = "2025-01-15"
    short_final["first_coupon_date"] = None
    short_final["last_coupon_date"] = "2025-07-15"
    short_final["maturity_date"] = "2025-10-15"  # 92d inside [2025-07-15, 2026-01-15) (184d)
    short_final["settlement"]["settlement_date"] = "2025-07-15"
    short_final["schedule"]["generation_direction"] = "FORWARD"
    short_final["schedule"]["stub_rule"] = "SHORT_FINAL"
    short_final["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    short_final["accrual_day_count"] = "ACT_ACT_ICMA"
    short_final["yield_convention"]["time_basis"] = "ACT_ACT_ICMA"

    c_sf = compile_term_sheet(short_final).contract
    s_sf = compile_schedule(c_sf, weekend_cal)
    l_sf = generate_cash_flows(c_sf, s_sf)
    v_sf = price_bond_from_yield(c_sf, s_sf, l_sf, "0.08")
    assert len(l_sf.remaining_events) == 1
    assert l_sf.remaining_events[0].coupon_per_100 == Decimal("2")
    assert v_sf.cash_flow_traces[0].discount_time_numerator == 1
    assert v_sf.cash_flow_traces[0].discount_time_denominator == 4

    # 4. High-yield clean price can legitimately go negative while dirty > 0
    distressed = clone_payload(valid_bullet_termsheet_dict)
    distressed["coupon_rate"] = "0.08"
    distressed["issue_date"] = "2025-01-15"
    distressed["accrual_start_date"] = "2025-01-15"
    distressed["first_coupon_date"] = "2025-07-15"
    distressed["last_coupon_date"] = None
    distressed["maturity_date"] = "2026-01-15"
    distressed["settlement"]["settlement_date"] = "2025-07-01"
    distressed["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    c_dis = compile_term_sheet(distressed).contract
    s_dis = compile_schedule(c_dis, weekend_cal)
    l_dis = generate_cash_flows(c_dis, s_dis)
    v_dis = price_bond_from_yield(c_dis, s_dis, l_dis, "200.0")
    assert v_dis.dirty_price_per_100 > Decimal("0")
    assert v_dis.clean_price_per_100 < Decimal("0")

    # 5. Forward 30/360 tau == 0 boundary (day 30 -> day 31 of same month yields df = 1)
    tau_zero = clone_payload(valid_bullet_termsheet_dict)
    tau_zero["coupon_rate"] = "0.08"
    tau_zero["issue_date"] = "2024-07-31"
    tau_zero["accrual_start_date"] = "2024-07-31"
    tau_zero["first_coupon_date"] = None
    tau_zero["last_coupon_date"] = None
    tau_zero["maturity_date"] = "2025-01-31"
    tau_zero["settlement"]["settlement_date"] = "2025-01-30"
    tau_zero["schedule"]["end_of_month"] = False
    tau_zero["schedule"]["roll_convention"] = "DAY_31"
    tau_zero["schedule"]["business_day_convention"] = "UNADJUSTED"
    tau_zero["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    tau_zero["accrual_day_count"] = "30E_360_EURO"
    tau_zero["yield_convention"]["time_basis"] = "30E_360_EURO"
    c_tz = compile_term_sheet(tau_zero).contract
    s_tz = compile_schedule(c_tz, weekend_cal)
    l_tz = generate_cash_flows(c_tz, s_tz)
    v_tz_a = price_bond_from_yield(c_tz, s_tz, l_tz, "0.05")
    v_tz_b = price_bond_from_yield(c_tz, s_tz, l_tz, "0.25")
    assert v_tz_a.cash_flow_traces[0].discount_exponent == Decimal("0")
    assert v_tz_a.cash_flow_traces[0].discount_factor == Decimal("1")
    assert v_tz_a.dirty_price_per_100 == v_tz_b.dirty_price_per_100

    # 6. Cross-check closed-form geometric series across m in {1, 2, 4, 12} & ACT_360/ISDA support
    for freq in (1, 2, 4, 12):
        reg = clone_payload(valid_bullet_termsheet_dict)
        reg["face_value_per_unit"] = "2500"
        reg["coupon_frequency_per_year"] = freq
        reg["coupon_rate"] = "0.06"
        reg["issue_date"] = "2025-01-15"
        reg["accrual_start_date"] = "2025-01-15"
        reg["first_coupon_date"] = None
        reg["last_coupon_date"] = None
        reg["maturity_date"] = "2027-01-15"
        reg["settlement"]["settlement_date"] = "2025-01-15"
        reg["schedule"]["end_of_month"] = False
        reg["schedule"]["roll_convention"] = "DAY_15"
        reg["schedule"]["stub_rule"] = "NONE"
        reg["schedule"]["business_day_convention"] = "UNADJUSTED"
        reg["schedule"]["calendar_id"] = "WEEKEND_ONLY"
        reg["accrual_day_count"] = "30_360_US_NASD"
        reg["yield_convention"] = {
            "method": "NOMINAL_PERIODIC",
            "compounding_frequency_per_year": freq,
            "time_basis": "30_360_US_NASD",
        }
        c_reg = compile_term_sheet(reg).contract
        s_reg = compile_schedule(c_reg, weekend_cal)
        l_reg = generate_cash_flows(c_reg, s_reg)
        v_reg = price_bond_from_yield(c_reg, s_reg, l_reg, "0.075")
        oracle_f = _closed_form_regular_bullet_price(
            Decimal("0.06"), freq, 2 * freq, Decimal("0.075")
        )
        assert ctx200.abs(ctx200.subtract(v_reg.dirty_price_per_100, oracle_f)) < Decimal("1e-43")
        assert ctx200.abs(
            ctx200.subtract(
                v_reg.dirty_consideration,
                ctx200.multiply(v_reg.dirty_price_per_100, Decimal("25")),
            )
        ) < Decimal("1e-42")
        assert v_reg.accrued_interest.accrued_interest_per_100 == Decimal("0")

    for basis in ("ACT_360", "ACT_ACT_ISDA"):
        reg_alt = clone_payload(valid_bullet_termsheet_dict)
        reg_alt["accrual_day_count"] = basis
        reg_alt["yield_convention"]["time_basis"] = basis
        c_alt = compile_term_sheet(reg_alt).contract
        s_alt = compile_schedule(
            c_alt, DEFAULT_CALENDAR_REGISTRY.get("EXAMPLE_INR_CALENDAR", "2026.1")
        )
        l_alt = generate_cash_flows(c_alt, s_alt)
        v_alt = price_bond_from_yield(c_alt, s_alt, l_alt, "0.07")
        assert v_alt.yield_time_basis.value == basis
        # Independent high-precision check against direct event DCF summation
        oracle_p = Decimal("0")
        y_per = ctx200.divide(
            Decimal("0.07"), Decimal(c_alt.yield_convention.compounding_frequency_per_year)
        )
        base = ctx200.add(Decimal("1"), y_per)
        for ev, tr in zip(l_alt.remaining_events, v_alt.cash_flow_traces, strict=True):
            tau_q = ctx200.multiply(
                Decimal(tr.discount_time_numerator),
                ctx200.divide(Decimal("1"), Decimal(tr.discount_time_denominator)),
            )
            exp_val = ctx200.multiply(
                Decimal(-c_alt.yield_convention.compounding_frequency_per_year), tau_q
            )
            df_indep = ctx200.exp(ctx200.multiply(exp_val, ctx200.ln(base)))
            oracle_p = ctx200.add(oracle_p, ctx200.multiply(ev.total_per_100, df_indep))
        assert ctx200.abs(ctx200.subtract(v_alt.dirty_price_per_100, oracle_p)) < Decimal("1e-44")


@pytest.mark.golden
def test_golden_external_published_excel_price_and_yield_round_trip(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Published Excel PRICE(2008-02-15, 2017-11-15, 5.75%, 6.5%, 100, 2, 0) & YIELD oracle."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    ctx200 = Context(prec=200, rounding=ROUND_HALF_EVEN)
    payload = clone_payload(valid_bullet_termsheet_dict)
    payload["instrument_id"] = "MS-EXCEL-PRICE-DOC"
    payload["currency"] = "USD"
    payload["face_value_per_unit"] = "100"
    payload["coupon_rate"] = "0.0575"
    payload["coupon_frequency_per_year"] = 2
    payload["issue_date"] = "2007-11-15"
    payload["accrual_start_date"] = "2007-11-15"
    payload["first_coupon_date"] = "2008-05-15"
    payload["last_coupon_date"] = None
    payload["maturity_date"] = "2017-11-15"
    payload["settlement"]["settlement_date"] = "2008-02-15"
    payload["schedule"]["end_of_month"] = False
    payload["schedule"]["roll_convention"] = "DAY_15"
    payload["schedule"]["stub_rule"] = "NONE"
    payload["schedule"]["business_day_convention"] = "UNADJUSTED"
    payload["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    payload["accrual_day_count"] = "30_360_US_NASD"
    payload["yield_convention"] = {
        "method": "NOMINAL_PERIODIC",
        "compounding_frequency_per_year": 2,
        "time_basis": "30_360_US_NASD",
    }

    contract = compile_term_sheet(payload).contract
    sched = compile_schedule(contract, weekend_cal)
    ledger = generate_cash_flows(contract, sched)
    val = price_bond_from_yield(contract, sched, ledger, "0.065")
    risk = calculate_risk_metrics(contract, sched, ledger, "0.065")

    # Published Microsoft Excel PRICE reference value = 94.63436162
    assert ctx200.abs(
        ctx200.subtract(val.clean_price_per_100, Decimal("94.634361621322098625"))
    ) < Decimal("1e-16")
    assert round(val.clean_price_per_100, 8) == Decimal("94.63436162")
    assert val.accrued_interest.accrued_interest_per_100 == Decimal("1.4375")

    solved = solve_yield_from_price(
        contract,
        sched,
        ledger,
        val.clean_price_per_100,
        price_basis=PriceBasis.CLEAN_PRICE,
    )
    assert ctx200.abs(ctx200.subtract(solved.yield_annual, Decimal("0.065"))) < Decimal("1e-24")
    assert round(risk.macaulay_duration_years, 6) == Decimal("7.416485")
    assert round(risk.modified_duration_years, 6) == Decimal("7.183036")


@pytest.mark.golden
def test_golden_discount_date_basis_unadjusted_vs_adjusted_payment_date(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Explicit yield_convention.discount_date_basis switches weekend coupon discounting cleanly."""
    from indenture.domain.errors import ErrorCode, IndentureError

    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    base = clone_payload(valid_bullet_termsheet_dict)
    base["instrument_id"] = "WKND-COUPON-BASIS"
    base["currency"] = "USD"
    base["face_value_per_unit"] = "100"
    base["coupon_rate"] = "0.06"
    base["coupon_frequency_per_year"] = 2
    base["issue_date"] = "2026-02-15"
    base["accrual_start_date"] = "2026-02-15"
    base["first_coupon_date"] = "2026-08-15"
    base["last_coupon_date"] = None
    base["maturity_date"] = "2031-02-15"
    base["settlement"]["settlement_date"] = "2026-02-16"
    base["schedule"]["end_of_month"] = False
    base["schedule"]["roll_convention"] = "DAY_15"
    base["schedule"]["stub_rule"] = "NONE"
    base["schedule"]["business_day_convention"] = "FOLLOWING"
    base["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    base["accrual_day_count"] = "ACT_365F"

    adj_payload = clone_payload(base)
    adj_payload["yield_convention"] = {
        "method": "NOMINAL_PERIODIC",
        "compounding_frequency_per_year": 2,
        "time_basis": "ACT_365F",
        "discount_date_basis": "ADJUSTED_PAYMENT_DATE",
    }
    unadj_payload = clone_payload(base)
    unadj_payload["yield_convention"] = {
        "method": "NOMINAL_PERIODIC",
        "compounding_frequency_per_year": 2,
        "time_basis": "ACT_365F",
        "discount_date_basis": "UNADJUSTED_ACCRUAL_DATE",
    }

    c_adj = compile_term_sheet(adj_payload).contract
    s_adj = compile_schedule(c_adj, weekend_cal)
    l_adj = generate_cash_flows(c_adj, s_adj)
    v_adj = price_bond_from_yield(c_adj, s_adj, l_adj, "0.07")

    c_unadj = compile_term_sheet(unadj_payload).contract
    s_unadj = compile_schedule(c_unadj, weekend_cal)
    l_unadj = generate_cash_flows(c_unadj, s_unadj)
    v_unadj = price_bond_from_yield(c_unadj, s_unadj, l_unadj, "0.07")

    # 2026-08-15 is a Saturday -> payment_date=2026-08-17 vs unadjusted accrual_end=2026-08-15
    assert v_adj.cash_flow_traces[0].discount_target_date == date(2026, 8, 17)
    assert v_unadj.cash_flow_traces[0].discount_target_date == date(2026, 8, 15)
    assert v_adj.rounded_clean_price_per_100 == Decimal("95.8121")
    assert v_unadj.rounded_clean_price_per_100 == Decimal("95.8412")
    assert v_unadj.clean_price_per_100 > v_adj.clean_price_per_100

    # ACT_ACT_ICMA forbids ADJUSTED_PAYMENT_DATE because ICMA periods are strictly nominal
    icma_bad = clone_payload(base)
    icma_bad["accrual_day_count"] = "ACT_ACT_ICMA"
    icma_bad["yield_convention"] = {
        "method": "NOMINAL_PERIODIC",
        "compounding_frequency_per_year": 2,
        "time_basis": "ACT_ACT_ICMA",
        "discount_date_basis": "ADJUSTED_PAYMENT_DATE",
    }
    with pytest.raises(IndentureError) as exc_info:
        compile_term_sheet(icma_bad)
    assert exc_info.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION
