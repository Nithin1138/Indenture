"""Metamorphic tests for solver round trips, par rules, scaling, and FD convergence."""

from __future__ import annotations

from copy import deepcopy as clone_payload
from decimal import Context, Decimal, localcontext
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions.calendars import DEFAULT_CALENDAR_REGISTRY
from indenture.domain.enums import PriceBasis
from indenture.numerics import DecimalPolicy, build_decimal_context
from indenture.pricing import price_bond_from_yield, solve_yield_from_price
from indenture.risk import calculate_risk_metrics
from indenture.schedule import compile_schedule


@pytest.mark.metamorphic
@given(
    coupon_bp=st.integers(min_value=100, max_value=1200),
    y_bp=st.integers(min_value=-120, max_value=2000),
    freq=st.sampled_from([1, 2, 4]),
    basis=st.sampled_from([PriceBasis.CLEAN_PRICE, PriceBasis.DIRTY_PRICE]),
    day_count=st.sampled_from(["30_360_US_NASD", "ACT_365F", "ACT_ACT_ICMA"]),
)
def test_price_yield_price_round_trip_and_stub_metamorphic(
    valid_bullet_termsheet_dict: dict[str, Any],
    coupon_bp: int,
    y_bp: int,
    freq: int,
    basis: PriceBasis,
    day_count: str,
) -> None:
    """P5-T3.1: solve(price(y)) recovers y and price(solve(P)) == P across stubs/ICMA."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    with localcontext(build_decimal_context()):
        y_true = Decimal(y_bp) / Decimal("10000")
        c_str = format(Decimal(coupon_bp) / Decimal("10000"), "f")

    payload = clone_payload(valid_bullet_termsheet_dict)
    payload["coupon_rate"] = c_str
    payload["coupon_frequency_per_year"] = freq
    payload["issue_date"] = "2025-02-01"
    payload["accrual_start_date"] = "2025-02-01"
    payload["first_coupon_date"] = "2025-07-15" if freq <= 2 else None
    payload["last_coupon_date"] = None
    payload["maturity_date"] = "2027-07-15"
    payload["settlement"]["settlement_date"] = "2025-05-10"
    payload["schedule"]["stub_rule"] = "SHORT_INITIAL"
    payload["schedule"]["business_day_convention"] = "MODIFIED_FOLLOWING"
    payload["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    payload["accrual_day_count"] = day_count
    payload["yield_convention"]["compounding_frequency_per_year"] = freq
    payload["yield_convention"]["time_basis"] = day_count

    contract = compile_term_sheet(payload).contract
    sched = compile_schedule(contract, weekend_cal)
    ledger = generate_cash_flows(contract, sched)

    priced = price_bond_from_yield(contract, sched, ledger, y_true)
    target = (
        priced.clean_price_per_100
        if basis == PriceBasis.CLEAN_PRICE
        else priced.dirty_price_per_100
    )
    solved = solve_yield_from_price(contract, sched, ledger, target, basis)

    with localcontext(Context(prec=50)):
        assert abs(solved.yield_annual - y_true) < Decimal("1e-10")
        re_p = (
            solved.valuation.clean_price_per_100
            if basis == PriceBasis.CLEAN_PRICE
            else (solved.valuation.dirty_price_per_100)
        )
        assert abs(re_p - target) <= Decimal("1e-12")


@pytest.mark.metamorphic
def test_yield_monotonicity_par_condition_scaling_and_precision_convergence(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """P5-T3.2..5: strict monotonicity, par condition, F invariance, precision & FD checks."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")

    # Regular bond on coupon date (AI=0, alpha_i = 1/m, UNADJUSTED)
    base = clone_payload(valid_bullet_termsheet_dict)
    base["face_value_per_unit"] = "100"
    base["coupon_rate"] = "0.0725"
    base["coupon_frequency_per_year"] = 2
    base["issue_date"] = "2025-01-15"
    base["accrual_start_date"] = "2025-01-15"
    base["first_coupon_date"] = "2025-07-15"
    base["last_coupon_date"] = None
    base["maturity_date"] = "2030-01-15"
    base["settlement"]["settlement_date"] = "2026-01-15"
    base["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    base["schedule"]["business_day_convention"] = "UNADJUSTED"
    base["accrual_day_count"] = "ACT_ACT_ICMA"
    base["yield_convention"]["time_basis"] = "ACT_ACT_ICMA"

    c100 = compile_term_sheet(base).contract
    s100 = compile_schedule(c100, weekend_cal)
    l100 = generate_cash_flows(c100, s100)

    # P5-T3.3: Par condition -> P_clean = 100 resolves to y == coupon_rate
    par_sol = solve_yield_from_price(c100, s100, l100, "100", PriceBasis.CLEAN_PRICE)
    ctx50 = build_decimal_context()
    assert ctx50.abs(ctx50.subtract(par_sol.yield_annual, Decimal("0.0725"))) < Decimal("1e-12")

    # P5-T3.2: Yield monotonicity across CLEAN prices P1 > P2 => y1 < y2
    s_hi_p = solve_yield_from_price(c100, s100, l100, "108.50", PriceBasis.CLEAN_PRICE)
    s_lo_p = solve_yield_from_price(c100, s100, l100, "92.25", PriceBasis.CLEAN_PRICE)
    assert s_hi_p.yield_annual < par_sol.yield_annual < s_lo_p.yield_annual

    # P5-T3.4: Notional scaling F=50000 vs F=100 preserves yield, duration, convexity, dv01/100
    scaled = clone_payload(base)
    scaled["face_value_per_unit"] = "50000"
    c_scaled = compile_term_sheet(scaled).contract
    s_scaled = compile_schedule(c_scaled, weekend_cal)
    l_scaled = generate_cash_flows(c_scaled, s_scaled)

    sol_scaled = solve_yield_from_price(
        c_scaled, s_scaled, l_scaled, "92.25", PriceBasis.CLEAN_PRICE
    )
    assert sol_scaled.yield_annual == s_lo_p.yield_annual

    risk_100 = calculate_risk_metrics(c100, s100, l100, "0.065")
    risk_50k = calculate_risk_metrics(c_scaled, s_scaled, l_scaled, "0.065")
    assert risk_50k.macaulay_duration_years == risk_100.macaulay_duration_years
    assert risk_50k.modified_duration_years == risk_100.modified_duration_years
    assert risk_50k.convexity == risk_100.convexity
    assert risk_50k.dv01_per_100 == risk_100.dv01_per_100
    assert ctx50.abs(
        ctx50.subtract(
            risk_50k.dv01_contractual,
            ctx50.multiply(risk_100.dv01_per_100, Decimal("500")),
        )
    ) < Decimal("1e-44")

    # P5-T3.5: Precision convergence across prec=28 -> 50 -> 80 and FD repricing O(h^2) convergence
    y_28 = solve_yield_from_price(
        c100, s100, l100, "103.50", PriceBasis.DIRTY_PRICE, policy=DecimalPolicy(prec=28)
    ).yield_annual
    y_50 = solve_yield_from_price(
        c100, s100, l100, "103.50", PriceBasis.DIRTY_PRICE, policy=DecimalPolicy(prec=50)
    ).yield_annual
    y_80 = solve_yield_from_price(
        c100, s100, l100, "103.50", PriceBasis.DIRTY_PRICE, policy=DecimalPolicy(prec=80)
    ).yield_annual
    assert ctx50.abs(ctx50.subtract(y_28, y_80)) < Decimal("1e-12")
    assert ctx50.abs(ctx50.subtract(y_50, y_80)) < Decimal("1e-12")

    err_mod_prev = Decimal("1")
    err_conv_prev = Decimal("1")
    for h in ("0.0001", "0.00001", "0.000001"):
        r_fd = calculate_risk_metrics(c100, s100, l100, "0.065", bump_size=h)
        err_mod = ctx50.abs(
            ctx50.subtract(r_fd.fd_modified_duration_years, r_fd.modified_duration_years)
        )
        err_conv = ctx50.abs(ctx50.subtract(r_fd.fd_convexity, r_fd.convexity))
        assert err_mod < err_mod_prev
        assert err_conv < err_conv_prev
        err_mod_prev = err_mod
        err_conv_prev = err_conv
    assert err_mod_prev < Decimal("1e-10")
    assert err_conv_prev < Decimal("1e-9")
