"""Metamorphic tests for solver round trips, par rules, scaling, and FD convergence."""

from __future__ import annotations

from copy import deepcopy as clone_payload
from datetime import date
from decimal import Decimal, localcontext
from typing import Any

import pytest
from hypothesis import given, settings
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
@settings(derandomize=True, max_examples=25)
@given(
    coupon_bp=st.integers(min_value=100, max_value=1200),
    y_bp=st.integers(min_value=-8000, max_value=2000),
    freq=st.sampled_from([1, 2, 4, 12]),
    basis=st.sampled_from([PriceBasis.CLEAN_PRICE, PriceBasis.DIRTY_PRICE]),
    stub_kind=st.sampled_from(["SHORT_INITIAL", "LONG_INITIAL", "SHORT_FINAL", "LONG_FINAL"]),
    day_count=st.sampled_from(
        [
            "30_360_US_NASD",
            "30E_360_EURO",
            "ACT_360",
            "ACT_365F",
            "ACT_ACT_ISDA",
            "ACT_ACT_ICMA",
        ]
    ),
)
def test_price_yield_price_round_trip_and_stub_metamorphic(
    valid_bullet_termsheet_dict: dict[str, Any],
    coupon_bp: int,
    y_bp: int,
    freq: int,
    basis: PriceBasis,
    stub_kind: str,
    day_count: str,
) -> None:
    """INV-01, INV-04, INV-05: solve(price(y)) recovers y across stubs, ICMA, and y < 0."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    ctx50 = build_decimal_context()
    effective_y_bp = max(y_bp, -(freq * 10000) + 1500)
    with localcontext(ctx50):
        y_true = Decimal(effective_y_bp) / Decimal("10000")
        c_str = format(Decimal(coupon_bp) / Decimal("10000"), "f")

    payload = clone_payload(valid_bullet_termsheet_dict)
    payload["coupon_rate"] = c_str
    payload["coupon_frequency_per_year"] = freq
    payload["first_coupon_date"] = None
    payload["last_coupon_date"] = None
    payload["schedule"]["stub_rule"] = stub_kind
    payload["schedule"]["business_day_convention"] = "MODIFIED_FOLLOWING"
    payload["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    payload["accrual_day_count"] = day_count
    payload["yield_convention"]["compounding_frequency_per_year"] = freq
    payload["yield_convention"]["time_basis"] = day_count

    if stub_kind in {"SHORT_INITIAL", "LONG_INITIAL"}:
        payload["schedule"]["generation_direction"] = "BACKWARD"
        payload["issue_date"] = "2025-02-01"
        payload["accrual_start_date"] = "2025-02-01"
        payload["maturity_date"] = "2027-07-15"
        payload["settlement"]["settlement_date"] = "2025-05-10"
    else:
        payload["schedule"]["generation_direction"] = "FORWARD"
        payload["issue_date"] = "2025-01-15"
        payload["accrual_start_date"] = "2025-01-15"
        payload["maturity_date"] = "2027-06-01"
        payload["settlement"]["settlement_date"] = "2025-05-10"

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

    assert ctx50.abs(ctx50.subtract(solved.yield_annual, y_true)) < Decimal("1e-10")
    re_p = (
        solved.valuation.clean_price_per_100
        if basis == PriceBasis.CLEAN_PRICE
        else solved.valuation.dirty_price_per_100
    )
    assert ctx50.abs(ctx50.subtract(re_p, target)) <= Decimal("1e-12")


@pytest.mark.metamorphic
@settings(derandomize=True, max_examples=20)
@given(
    y_bp=st.integers(min_value=-9000, max_value=3000),
    freq=st.sampled_from([1, 2, 4, 12]),
    scale=st.sampled_from(["100", "25000"]),
)
def test_zero_coupon_metamorphic_round_trip_and_duration(
    valid_zero_coupon_termsheet_dict: dict[str, Any],
    y_bp: int,
    freq: int,
    scale: str,
) -> None:
    """Zero-coupon round-trip, D_Mac == tau, and scaling invariance hold across m_y."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    ctx50 = build_decimal_context()
    effective_y_bp = max(y_bp, -(freq * 10000) + 1500)
    with localcontext(ctx50):
        y_true = Decimal(effective_y_bp) / Decimal("10000")

    payload = clone_payload(valid_zero_coupon_termsheet_dict)
    payload["face_value_per_unit"] = scale
    payload["settlement"]["trade_date"] = None
    payload["settlement"]["settlement_lag_business_days"] = None
    payload["settlement"]["settlement_calendar_id"] = None
    payload["settlement"]["settlement_date"] = date(2025, 3, 1).isoformat()
    payload["yield_convention"]["compounding_frequency_per_year"] = freq

    contract = compile_term_sheet(payload).contract
    sched = compile_schedule(contract, weekend_cal)
    ledger = generate_cash_flows(contract, sched)

    priced = price_bond_from_yield(contract, sched, ledger, y_true)
    solved = solve_yield_from_price(
        contract, sched, ledger, priced.dirty_price_per_100, PriceBasis.DIRTY_PRICE
    )
    assert ctx50.abs(ctx50.subtract(solved.yield_annual, y_true)) < Decimal("1e-10")

    risk = calculate_risk_metrics(contract, sched, ledger, y_true)
    tau = priced.cash_flow_traces[0].discount_time_years
    assert ctx50.abs(ctx50.subtract(risk.macaulay_duration_years, tau)) < Decimal("1e-45")


@pytest.mark.metamorphic
def test_yield_monotonicity_par_condition_scaling_and_precision_convergence(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """INV-05 & scaling/FD checks: monotonicity, par condition, F invariance, FD O(h^2)."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    ctx50 = build_decimal_context()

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

    # Par condition: P_clean = 100 resolves to y == coupon_rate
    par_sol = solve_yield_from_price(c100, s100, l100, "100", PriceBasis.CLEAN_PRICE)
    assert ctx50.abs(ctx50.subtract(par_sol.yield_annual, Decimal("0.0725"))) < Decimal("1e-12")

    # Strict yield monotonicity: P1 > P2 => y1 < y2
    s_hi_p = solve_yield_from_price(c100, s100, l100, "108.50", PriceBasis.CLEAN_PRICE)
    s_lo_p = solve_yield_from_price(c100, s100, l100, "92.25", PriceBasis.CLEAN_PRICE)
    assert s_hi_p.yield_annual < par_sol.yield_annual < s_lo_p.yield_annual

    # Notional scaling invariance: F=50000 vs F=100 keeps per-100 metrics equal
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

    # Precision convergence (prec=28 -> 50 -> 80) and FD O(h^2) convergence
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
    r_ref = calculate_risk_metrics(c100, s100, l100, "0.065", bump_size="0.0001")
    for h in ("0.0001", "0.00001", "0.000001"):
        r_fd = calculate_risk_metrics(c100, s100, l100, "0.065", bump_size=h)
        assert ctx50.abs(ctx50.subtract(r_fd.dv01_per_100, r_ref.dv01_per_100)) < Decimal("1e-5")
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
