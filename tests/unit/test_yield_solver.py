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
from indenture.numerics import DecimalPolicy
from indenture.pricing import price_bond_from_yield, solve_yield_from_price
from indenture.schedule import compile_schedule


@pytest.mark.unit
def test_solver_distressed_expansion_negative_yield_and_negative_clean_target(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Covers >5.0 yield expansion, negative yields, negative clean target, and ZCBs."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")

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
    assert res_distressed.valuation.dirty_price_per_100 - Decimal("80") < Decimal("1e-12")
    assert "NEWTON" in res_distressed.solver_path

    # 2. Negative yield solve: 1Y ZCB at P = 101.517045 -> ~ -0.015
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
    assert abs(neg_solve.yield_annual - Decimal("-0.015")) < Decimal("1e-12")

    # 3. High-yield clean target <= 0 succeeds when implied dirty target > 0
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
    assert abs(res_neg_clean.yield_annual - Decimal("250")) < Decimal("1e-10")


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

    # 1. Float target & non-positive dirty target
    with pytest.raises(IndentureError) as exc_float:
        solve_yield_from_price(bullet, sched, ledger, 100.0, PriceBasis.CLEAN_PRICE)  # type: ignore[arg-type]
    assert exc_float.value.details[0].code == ErrorCode.FLOAT_INPUT_FORBIDDEN

    with pytest.raises(IndentureError) as exc_bad_target:
        solve_yield_from_price(bullet, sched, ledger, "0", PriceBasis.DIRTY_PRICE)
    assert exc_bad_target.value.details[0].code == ErrorCode.INVALID_PRICE_TARGET

    with pytest.raises(IndentureError) as exc_clean_too_low:
        solve_yield_from_price(bullet, sched, ledger, "-1", PriceBasis.CLEAN_PRICE)
    assert exc_clean_too_low.value.details[0].code == ErrorCode.INVALID_PRICE_TARGET

    # 2. Invalid tolerance / max_iterations / y_cap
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

    # 3. 30/360 zero-discount-time degeneracy (day 30 -> day 31 -> weighted tau == 0)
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

    # 4. Bracket failure under tight y_cap or tight exponent bounds
    with pytest.raises(IndentureError) as exc_br_hi:
        solve_yield_from_price(
            bullet, sched, ledger, "20", PriceBasis.DIRTY_PRICE, y_cap=Decimal("0.20")
        )
    assert exc_br_hi.value.details[0].code == ErrorCode.SOLVER_BRACKET_FAILED

    # Lower-bound bracket failure on short 30-day bond requiring (1 + y/2) < 2^-80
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
        solve_yield_from_price(
            c_sb,
            s_sb,
            l_sb,
            "1" + ("0" * 30),
            PriceBasis.DIRTY_PRICE,
        )
    assert exc_br_lo.value.details[0].code == ErrorCode.SOLVER_BRACKET_FAILED

    # Overflow recovery in negative bracketing + safe Overflow->INVALID_PRICE_TARGET mapping
    sol_tight = solve_yield_from_price(
        bullet,
        sched,
        ledger,
        "5000",
        PriceBasis.DIRTY_PRICE,
        policy=DecimalPolicy(prec=50, emin=-6, emax=6),
    )
    assert sol_tight.status == "CONVERGED"
    assert sol_tight.yield_annual < Decimal("0")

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

    # 5. Non-convergence when iteration budget is exhausted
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
