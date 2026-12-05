"""Unit tests for safeguarded price-to-yield solver, bracketing, and domain guards."""

from __future__ import annotations

from copy import deepcopy as clone_payload
from decimal import Context, Decimal, Inexact, localcontext
from typing import Any

import pytest

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions.calendars import DEFAULT_CALENDAR_REGISTRY
from indenture.domain.enums import PriceBasis
from indenture.domain.errors import ErrorCode, IndentureError
from indenture.numerics import DecimalPolicy, build_decimal_context
from indenture.pricing import price_bond_from_yield, solve_yield_from_price
from indenture.schedule import compile_schedule


@pytest.mark.unit
def test_solver_distressed_expansion_negative_yield_bisection_and_endpoints(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Covers >5.0 expansion, negative yields, bisection fallback, endpoints, and clean<=0."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    inr_cal = DEFAULT_CALENDAR_REGISTRY.get("EXAMPLE_INR_CALENDAR", "2026.1")
    ctx50 = build_decimal_context()

    # 1. Distressed 30-day ZCB at P = 80 forces geometric bracket expansion past y_max = 5.0
    short_zcb = clone_payload(valid_zero_coupon_termsheet_dict)
    short_zcb["issue_date"] = "2025-01-01"
    short_zcb["accrual_start_date"] = "2025-01-01"
    short_zcb["maturity_date"] = "2025-01-31"
    short_zcb["schedule"]["roll_convention"] = "DAY_31"
    short_zcb["schedule"]["business_day_convention"] = "UNADJUSTED"
    short_zcb["settlement"]["trade_date"] = None
    short_zcb["settlement"]["settlement_lag_business_days"] = None
    short_zcb["settlement"]["settlement_calendar_id"] = None
    short_zcb["settlement"]["settlement_date"] = "2025-01-01"

    c_zcb = compile_term_sheet(short_zcb).contract
    s_zcb = compile_schedule(c_zcb, weekend_cal)
    l_zcb = generate_cash_flows(c_zcb, s_zcb)

    with localcontext(Context(prec=5, traps=[Inexact])):
        res_distressed = solve_yield_from_price(c_zcb, s_zcb, l_zcb, "80", PriceBasis.DIRTY_PRICE)
    assert res_distressed.status == "CONVERGED"
    assert res_distressed.yield_annual > Decimal("5.0")
    assert ctx50.abs(
        ctx50.subtract(res_distressed.valuation.dirty_price_per_100, Decimal("80"))
    ) <= Decimal("1e-12")
    assert "NEWTON" in res_distressed.solver_path

    # 2. 30-year ZCB with tight emax=6 forces Newton f/fp overflow -> BISECTION fallback!
    long_zcb = clone_payload(short_zcb)
    long_zcb["maturity_date"] = "2055-01-01"
    long_zcb["schedule"]["roll_convention"] = "DAY_01"
    c_lzcb = compile_term_sheet(long_zcb).contract
    s_lzcb = compile_schedule(c_lzcb, weekend_cal)
    l_lzcb = generate_cash_flows(c_lzcb, s_lzcb)
    tight_emax = DecimalPolicy(prec=50, emin=-6, emax=6)
    res_bisect = solve_yield_from_price(
        c_lzcb, s_lzcb, l_lzcb, "10", PriceBasis.DIRTY_PRICE, policy=tight_emax
    )
    assert res_bisect.status == "CONVERGED"
    assert "BISECTION" in res_bisect.solver_path
    assert ctx50.abs(
        ctx50.subtract(res_bisect.valuation.dirty_price_per_100, Decimal("10"))
    ) <= Decimal("1e-12")

    # 3. Genuine negative-bracketing overflow recovery: 20Y bullet under emax=6 overflows at y=-1
    long_bullet = clone_payload(valid_bullet_termsheet_dict)
    long_bullet["maturity_date"] = "2045-01-15"
    c_lb = compile_term_sheet(long_bullet).contract
    s_lb = compile_schedule(c_lb, inr_cal)
    l_lb = generate_cash_flows(c_lb, s_lb)
    sol_neg_ovf = solve_yield_from_price(
        c_lb, s_lb, l_lb, "5000", PriceBasis.DIRTY_PRICE, policy=tight_emax
    )
    assert sol_neg_ovf.status == "CONVERGED"
    assert sol_neg_ovf.yield_annual < Decimal("0")
    assert ctx50.abs(
        ctx50.subtract(sol_neg_ovf.valuation.dirty_price_per_100, Decimal("5000"))
    ) <= Decimal("1e-12")

    # 4. Negative yield solve: 1Y ZCB at P = P(-0.015) -> -0.015 & monthly m_y=12 with emax=6
    one_y_zcb = clone_payload(short_zcb)
    one_y_zcb["accrual_start_date"] = "2025-03-01"
    one_y_zcb["issue_date"] = "2025-03-01"
    one_y_zcb["maturity_date"] = "2026-03-01"
    one_y_zcb["schedule"]["roll_convention"] = "DAY_01"
    one_y_zcb["settlement"]["settlement_date"] = "2025-03-01"
    c_1y = compile_term_sheet(one_y_zcb).contract
    s_1y = compile_schedule(c_1y, weekend_cal)
    l_1y = generate_cash_flows(c_1y, s_1y)

    neg_target = price_bond_from_yield(c_1y, s_1y, l_1y, "-0.015").dirty_price_per_100
    neg_solve = solve_yield_from_price(c_1y, s_1y, l_1y, neg_target, PriceBasis.DIRTY_PRICE)
    assert ctx50.abs(ctx50.subtract(neg_solve.yield_annual, Decimal("-0.015"))) < Decimal("1e-12")

    monthly_b = clone_payload(valid_bullet_termsheet_dict)
    monthly_b["coupon_frequency_per_year"] = 12
    monthly_b["first_coupon_date"] = None
    monthly_b["maturity_date"] = "2035-01-15"
    monthly_b["yield_convention"]["compounding_frequency_per_year"] = 12
    c_m12 = compile_term_sheet(monthly_b).contract
    s_m12 = compile_schedule(c_m12, inr_cal)
    l_m12 = generate_cash_flows(c_m12, s_m12)
    sol_m12 = solve_yield_from_price(
        c_m12, s_m12, l_m12, "100", PriceBasis.CLEAN_PRICE, policy=tight_emax
    )
    assert sol_m12.status == "CONVERGED"
    assert sol_m12.yield_annual > Decimal("0")

    # 5. Exact bracket endpoint hits at y_lo=0 and y_hi=5 and negative y_cap=-0.5
    p_at_0 = price_bond_from_yield(c_1y, s_1y, l_1y, "0").dirty_price_per_100
    sol_0 = solve_yield_from_price(c_1y, s_1y, l_1y, p_at_0, PriceBasis.DIRTY_PRICE)
    assert sol_0.iterations == 0
    assert sol_0.solver_path == ("BRACKET_ENDPOINT",)

    p_at_5 = price_bond_from_yield(c_1y, s_1y, l_1y, "5").dirty_price_per_100
    sol_5 = solve_yield_from_price(c_1y, s_1y, l_1y, p_at_5, PriceBasis.DIRTY_PRICE)
    assert sol_5.iterations == 0
    assert sol_5.solver_path == ("BRACKET_ENDPOINT",)

    p_neg_half = price_bond_from_yield(c_1y, s_1y, l_1y, "-0.5").dirty_price_per_100
    sol_cap_neg = solve_yield_from_price(
        c_1y, s_1y, l_1y, p_neg_half, PriceBasis.DIRTY_PRICE, y_cap=Decimal("-0.5")
    )
    assert sol_cap_neg.iterations == 0

    # 6. High-yield clean target <= 0 succeeds when implied dirty target > 0
    mid_bullet = clone_payload(valid_bullet_termsheet_dict)
    mid_bullet["coupon_rate"] = "0.08"
    mid_bullet["issue_date"] = "2025-01-15"
    mid_bullet["accrual_start_date"] = "2025-01-15"
    mid_bullet["first_coupon_date"] = "2025-07-15"
    mid_bullet["last_coupon_date"] = None
    mid_bullet["maturity_date"] = "2026-01-15"
    mid_bullet["settlement"]["settlement_date"] = "2025-07-01"
    mid_bullet["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    c_mb = compile_term_sheet(mid_bullet).contract
    s_mb = compile_schedule(c_mb, weekend_cal)
    l_mb = generate_cash_flows(c_mb, s_mb)

    clean_neg = price_bond_from_yield(c_mb, s_mb, l_mb, "250").clean_price_per_100
    assert clean_neg < Decimal("0")
    res_neg_clean = solve_yield_from_price(c_mb, s_mb, l_mb, clean_neg, PriceBasis.CLEAN_PRICE)
    assert res_neg_clean.target_dirty_price_per_100 > Decimal("0")
    assert ctx50.abs(ctx50.subtract(res_neg_clean.yield_annual, Decimal("250"))) < Decimal("1e-10")

    # Regular coupon bond solve converges via Newton-Raphson (not pure bisection)
    reg_target = price_bond_from_yield(c_mb, s_mb, l_mb, "0.065").clean_price_per_100
    reg_solve = solve_yield_from_price(c_mb, s_mb, l_mb, reg_target, PriceBasis.CLEAN_PRICE)
    assert reg_solve.status == "CONVERGED"
    assert "NEWTON" in reg_solve.solver_path
    assert ctx50.abs(ctx50.subtract(reg_solve.yield_annual, Decimal("0.065"))) < Decimal("1e-12")


@pytest.mark.unit
def test_solver_error_modes_degeneracy_bracket_and_non_convergence(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Covers DEGENERATE_ZERO_DISCOUNT_TIME, INVALID_PRICE_TARGET, BRACKET, NON_CONVERGENCE."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    inr_cal = DEFAULT_CALENDAR_REGISTRY.get("EXAMPLE_INR_CALENDAR", "2026.1")

    bullet = compile_term_sheet(clone_payload(valid_bullet_termsheet_dict)).contract
    sched = compile_schedule(bullet, inr_cal)
    ledger = generate_cash_flows(bullet, sched)

    with pytest.raises(IndentureError) as exc_float:
        solve_yield_from_price(bullet, sched, ledger, 100.0, PriceBasis.CLEAN_PRICE)  # type: ignore[arg-type]
    assert exc_float.value.details[0].code == ErrorCode.FLOAT_INPUT_FORBIDDEN

    with pytest.raises(IndentureError) as exc_bad_target:
        solve_yield_from_price(bullet, sched, ledger, "0", PriceBasis.DIRTY_PRICE)
    assert exc_bad_target.value.details[0].code == ErrorCode.INVALID_PRICE_TARGET

    with pytest.raises(IndentureError) as exc_clean_too_low:
        solve_yield_from_price(bullet, sched, ledger, "-1", PriceBasis.CLEAN_PRICE)
    assert exc_clean_too_low.value.details[0].code == ErrorCode.INVALID_PRICE_TARGET

    with pytest.raises(IndentureError) as exc_tol:
        solve_yield_from_price(
            bullet, sched, ledger, "100", PriceBasis.CLEAN_PRICE, price_tolerance=Decimal("0")
        )
    assert exc_tol.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_iter:
        solve_yield_from_price(
            bullet, sched, ledger, "100", PriceBasis.CLEAN_PRICE, max_iterations=0
        )
    assert exc_iter.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_ycap:
        solve_yield_from_price(
            bullet, sched, ledger, "100", PriceBasis.CLEAN_PRICE, y_cap=Decimal("-2")
        )
    assert exc_ycap.value.details[0].code == ErrorCode.INVALID_COMPOUNDING_DOMAIN

    # Near-m_y y_cap under prec=5 cleanly avoids raw INVALID_COMPOUNDING_DOMAIN crash
    with pytest.raises(IndentureError) as exc_tight_cap:
        solve_yield_from_price(
            bullet,
            sched,
            ledger,
            "1",
            PriceBasis.DIRTY_PRICE,
            y_cap=Decimal("-1.999999"),
            policy=DecimalPolicy(prec=5),
        )
    assert exc_tight_cap.value.details[0].code in {
        ErrorCode.SOLVER_BRACKET_FAILED,
        ErrorCode.INVALID_COMPOUNDING_DOMAIN,
    }

    # 30/360 zero-discount-time degeneracy (day 30 -> day 31 -> weighted tau == 0)
    tz_payload = clone_payload(valid_bullet_termsheet_dict)
    tz_payload["issue_date"] = "2024-07-31"
    tz_payload["accrual_start_date"] = "2024-07-31"
    tz_payload["first_coupon_date"] = None
    tz_payload["last_coupon_date"] = None
    tz_payload["maturity_date"] = "2025-01-31"
    tz_payload["settlement"]["settlement_date"] = "2025-01-30"
    tz_payload["schedule"]["end_of_month"] = False
    tz_payload["schedule"]["roll_convention"] = "DAY_31"
    tz_payload["schedule"]["business_day_convention"] = "UNADJUSTED"
    tz_payload["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    tz_payload["accrual_day_count"] = "30E_360_EURO"
    tz_payload["yield_convention"]["time_basis"] = "30E_360_EURO"

    c_tz = compile_term_sheet(tz_payload).contract
    s_tz = compile_schedule(c_tz, weekend_cal)
    l_tz = generate_cash_flows(c_tz, s_tz)
    with pytest.raises(IndentureError) as exc_degen:
        solve_yield_from_price(c_tz, s_tz, l_tz, "100", PriceBasis.DIRTY_PRICE)
    assert exc_degen.value.details[0].code == ErrorCode.DEGENERATE_ZERO_DISCOUNT_TIME

    # Upper bracket failure under tight y_cap or huge y_cap under tight emax
    with pytest.raises(IndentureError) as exc_br_hi:
        solve_yield_from_price(
            bullet, sched, ledger, "20", PriceBasis.DIRTY_PRICE, y_cap=Decimal("0.20")
        )
    assert exc_br_hi.value.details[0].code == ErrorCode.SOLVER_BRACKET_FAILED

    with pytest.raises(IndentureError) as exc_br_ovf:
        solve_yield_from_price(
            bullet,
            sched,
            ledger,
            "0.000001",
            PriceBasis.DIRTY_PRICE,
            y_cap=Decimal("10000000000"),
            policy=DecimalPolicy(prec=50, emin=-6, emax=6),
        )
    assert exc_br_ovf.value.details[0].code == ErrorCode.SOLVER_BRACKET_FAILED

    # Lower-bound bracket failure on 6-month bond hitting prec=50 ULP limit near -m_y
    short_br = clone_payload(tz_payload)
    short_br["accrual_start_date"] = "2025-01-01"
    short_br["issue_date"] = "2025-01-01"
    short_br["maturity_date"] = "2025-07-01"
    short_br["schedule"]["roll_convention"] = "DAY_01"
    short_br["settlement"]["settlement_date"] = "2025-01-01"
    c_sb = compile_term_sheet(short_br).contract
    s_sb = compile_schedule(c_sb, weekend_cal)
    l_sb = generate_cash_flows(c_sb, s_sb)
    with pytest.raises(IndentureError) as exc_br_lo:
        solve_yield_from_price(c_sb, s_sb, l_sb, "1" + ("0" * 55), PriceBasis.DIRTY_PRICE)
    assert exc_br_lo.value.details[0].code == ErrorCode.SOLVER_BRACKET_FAILED

    # Target exceeding emax raises structured INVALID_PRICE_TARGET instead of Overflow
    with pytest.raises(IndentureError) as exc_ovf_target:
        solve_yield_from_price(
            bullet,
            sched,
            ledger,
            "1000000000000000",
            PriceBasis.CLEAN_PRICE,
            policy=DecimalPolicy(prec=50, emin=-6, emax=6),
        )
    assert exc_ovf_target.value.details[0].code == ErrorCode.INVALID_PRICE_TARGET

    # Non-convergence when budget=1 or prec=10 cannot reach 1e-12 price tolerance
    with pytest.raises(IndentureError) as exc_nc:
        solve_yield_from_price(
            bullet,
            sched,
            ledger,
            "85",
            PriceBasis.CLEAN_PRICE,
            max_iterations=1,
            price_tolerance=Decimal("1e-20"),
            yield_tolerance=Decimal("1e-20"),
        )
    assert exc_nc.value.details[0].code == ErrorCode.SOLVER_NON_CONVERGENCE

    with pytest.raises(IndentureError) as exc_prec_nc:
        solve_yield_from_price(
            bullet, sched, ledger, "95", PriceBasis.DIRTY_PRICE, policy=DecimalPolicy(prec=10)
        )
    assert exc_prec_nc.value.details[0].code == ErrorCode.SOLVER_NON_CONVERGENCE
    assert "prec=10" in exc_prec_nc.value.details[0].message
