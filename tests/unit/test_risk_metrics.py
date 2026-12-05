"""Unit tests for analytical duration, convexity, and central-bump DV01."""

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
from indenture.pricing import price_bond_from_yield
from indenture.risk import calculate_risk_metrics
from indenture.schedule import compile_schedule


@pytest.mark.unit
def test_risk_metrics_bullet_zcb_identities_and_sign_conventions(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Duration, convexity, and DV01 match exact identities across precisions and bounds."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    inr_cal = DEFAULT_CALENDAR_REGISTRY.get("EXAMPLE_INR_CALENDAR", "2026.1")

    # 1. Zero-coupon bond: D_Mac == tau exact (50 digits), positive convexity, positive DV01
    zcb = clone_payload(valid_zero_coupon_termsheet_dict)
    zcb["issue_date"] = "2025-03-01"
    zcb["accrual_start_date"] = "2025-03-01"
    zcb["maturity_date"] = "2027-03-01"  # 730 days on ACT_365F -> tau = 2
    zcb["schedule"]["business_day_convention"] = "UNADJUSTED"
    zcb["settlement"]["trade_date"] = None
    zcb["settlement"]["settlement_lag_business_days"] = None
    zcb["settlement"]["settlement_calendar_id"] = None
    zcb["settlement"]["settlement_date"] = "2025-03-01"

    c_zcb = compile_term_sheet(zcb).contract
    s_zcb = compile_schedule(c_zcb, weekend_cal)
    l_zcb = generate_cash_flows(c_zcb, s_zcb)

    with localcontext(Context(prec=5, traps=[Inexact])):
        r_zcb = calculate_risk_metrics(c_zcb, s_zcb, l_zcb, "0.06")

    ctx50 = build_decimal_context(r_zcb.decimal_policy)
    assert r_zcb.macaulay_duration_years == Decimal("2")
    expected_mod = ctx50.divide(Decimal("2"), Decimal("1.03"))
    assert ctx50.abs(ctx50.subtract(r_zcb.modified_duration_years, expected_mod)) < Decimal("1e-47")
    expected_conv = ctx50.divide(Decimal("5"), Decimal("1.0609"))
    assert ctx50.abs(ctx50.subtract(r_zcb.convexity, expected_conv)) < Decimal("1e-47")
    assert r_zcb.dv01_per_100 > Decimal("0")
    assert r_zcb.dv01_down_per_100 > Decimal("0")
    assert r_zcb.dv01_price_basis == PriceBasis.DIRTY_PRICE
    assert r_zcb.bump_method == "CENTRAL_FINITE_DIFFERENCE"
    assert r_zcb.dv01_sign_convention == "POSITIVE_FOR_PRICE_GAIN_ON_YIELD_DECREASE"

    # 2. Tight emin=-6 policy with default bump=0.0001 must not crash from bump**2 underflow
    r_tight = calculate_risk_metrics(
        c_zcb, s_zcb, l_zcb, "0.06", policy=DecimalPolicy(prec=50, emin=-6, emax=6)
    )
    assert ctx50.abs(ctx50.subtract(r_tight.fd_convexity, expected_conv)) < Decimal("1e-4")

    # 3. Contractual scaling on F = 10000 preserves durations while scaling DV01 linearly
    b_payload = clone_payload(valid_bullet_termsheet_dict)
    b_payload["face_value_per_unit"] = "10000"
    c_b = compile_term_sheet(b_payload).contract
    s_b = compile_schedule(c_b, inr_cal)
    l_b = generate_cash_flows(c_b, s_b)
    r_b = calculate_risk_metrics(c_b, s_b, l_b, "0.0725")
    v_b = price_bond_from_yield(c_b, s_b, l_b, "0.0725")

    assert r_b.dirty_price_per_100 == v_b.dirty_price_per_100
    assert r_b.clean_price_per_100 == v_b.clean_price_per_100
    assert r_b.dv01_contractual == ctx50.multiply(r_b.dv01_per_100, Decimal("100"))
    assert ctx50.abs(
        ctx50.subtract(r_b.modified_duration_years, r_b.fd_modified_duration_years)
    ) < Decimal("1e-6")
    assert ctx50.abs(ctx50.subtract(r_b.convexity, r_b.fd_convexity)) < Decimal("1e-5")


@pytest.mark.unit
def test_risk_metrics_validation_guards(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Rejects floats, non-positive/sub-ULP bumps, underflowed price, and y - h <= -m_y."""
    inr_cal = DEFAULT_CALENDAR_REGISTRY.get("EXAMPLE_INR_CALENDAR", "2026.1")
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    bullet = compile_term_sheet(clone_payload(valid_bullet_termsheet_dict)).contract
    sched = compile_schedule(bullet, inr_cal)
    ledger = generate_cash_flows(bullet, sched)

    with pytest.raises(IndentureError) as exc_float:
        calculate_risk_metrics(bullet, sched, ledger, 0.07)  # type: ignore[arg-type]
    assert exc_float.value.details[0].code == ErrorCode.FLOAT_INPUT_FORBIDDEN

    with pytest.raises(IndentureError) as exc_bump:
        calculate_risk_metrics(bullet, sched, ledger, "0.07", bump_size="0")
    assert exc_bump.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_ulp:
        calculate_risk_metrics(bullet, sched, ledger, "0.0725", bump_size=Decimal("1e-55"))
    assert exc_ulp.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_dom:
        calculate_risk_metrics(bullet, sched, ledger, "-1.99995", bump_size="0.0001")
    assert exc_dom.value.details[0].code == ErrorCode.INVALID_COMPOUNDING_DOMAIN

    # Huge yield on long ZCB underflowed to dirty_p == 0 raises INVALID_PRICE_TARGET cleanly
    zcb = clone_payload(valid_zero_coupon_termsheet_dict)
    zcb["maturity_date"] = "2075-03-01"
    c_zcb = compile_term_sheet(zcb).contract
    s_zcb = compile_schedule(c_zcb, weekend_cal, weekend_cal)
    l_zcb = generate_cash_flows(c_zcb, s_zcb)
    with pytest.raises(IndentureError) as exc_zero_p:
        calculate_risk_metrics(
            c_zcb, s_zcb, l_zcb, "100", policy=DecimalPolicy(prec=10, emin=-2, emax=4)
        )
    assert exc_zero_p.value.details[0].code == ErrorCode.INVALID_PRICE_TARGET

    # Custom bump_size normalizes dv01_per_100, dv01_down_per_100, and dv01_contractual to 1 bp
    r_1bp = calculate_risk_metrics(bullet, sched, ledger, "0.0725", bump_size="0.0001")
    r_2bp = calculate_risk_metrics(bullet, sched, ledger, "0.0725", bump_size="0.0002")
    r_half_bp = calculate_risk_metrics(bullet, sched, ledger, "0.0725", bump_size="0.00005")
    ctx50 = build_decimal_context()
    assert ctx50.abs(ctx50.subtract(r_2bp.dv01_per_100, r_1bp.dv01_per_100)) < Decimal("1e-5")
    assert ctx50.abs(ctx50.subtract(r_half_bp.dv01_per_100, r_1bp.dv01_per_100)) < Decimal("1e-5")
    assert ctx50.abs(ctx50.subtract(r_2bp.dv01_contractual, r_1bp.dv01_contractual)) < Decimal(
        "1e-4"
    )
    assert ctx50.abs(ctx50.subtract(r_2bp.dv01_down_per_100, r_1bp.dv01_down_per_100)) < Decimal(
        "1e-3"
    )
