"""Unit tests for Decimal numerical policy, tick rounding, and cash-flow generation."""

from __future__ import annotations

from copy import deepcopy as clone_payload
from dataclasses import replace
from datetime import date
from decimal import Context, Decimal, localcontext
from fractions import Fraction
from typing import Any

import pytest

from indenture.cashflows import CashFlowType, generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions.calendars import DEFAULT_CALENDAR_REGISTRY
from indenture.domain.enums import RoundingMode
from indenture.domain.errors import ErrorCode, IndentureError
from indenture.numerics import (
    DEFAULT_DECIMAL_POLICY,
    DecimalPolicy,
    build_decimal_context,
    extract_arithmetic_flags,
    fraction_to_policy_decimal,
    reject_float_value,
    round_to_tick,
)
from indenture.schedule import compile_schedule


@pytest.mark.unit
def test_decimal_policy_validation_flag_capture_and_getcontext_isolation() -> None:
    """DecimalPolicy validates config, captures flags, and stays isolated from getcontext()."""
    ctx = build_decimal_context(DEFAULT_DECIMAL_POLICY)
    res = ctx.divide(Decimal("1"), Decimal("3"))
    assert res == Decimal("0." + ("3" * 50))
    flags = extract_arithmetic_flags(ctx)
    assert "Inexact" in flags
    assert "Rounded" in flags

    # Hostile thread-local getcontext must not corrupt fraction_to_policy_decimal or policy ops
    with localcontext(Context(prec=5, traps=[])):
        from decimal import Inexact

        with localcontext(Context(prec=5, traps=[Inexact])):
            isolated_ctx = build_decimal_context(DEFAULT_DECIMAL_POLICY)
            isolated_res = fraction_to_policy_decimal(Fraction(1, 7), isolated_ctx)
            assert str(isolated_res).startswith("0.14285714285714285714")
            assert len(isolated_res.as_tuple().digits) == 50

    with pytest.raises(IndentureError) as exc_float:
        reject_float_value(0.05, "yield")
    assert exc_float.value.details[0].code == ErrorCode.FLOAT_INPUT_FORBIDDEN

    for bad_kwargs in (
        {"prec": 0},
        {"prec": 1001},
        {"prec": True},
        {"emin": 0, "emax": 10},
        {"emin": 10, "emax": 5},
        {"emin": -10, "emax": 0},
        {"clamp": True},
        {"clamp": 2},
        {"traps": ("NotASignal",)},
        {"traps": ("Inexact",)},
        {"traps": ("Rounded",)},
    ):
        with pytest.raises(IndentureError) as exc_bad:
            DecimalPolicy(**bad_kwargs)
        assert exc_bad.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE


@pytest.mark.unit
def test_round_to_tick_modes_repeating_quotients_bounds_and_signed_zero() -> None:
    """Tick rounding handles repeating quotients, huge exponents, -0 normalization, and floats."""
    mid = Decimal("100.00005")
    tick = Decimal("0.0001")
    assert round_to_tick(mid, tick, RoundingMode.ROUND_HALF_UP) == Decimal("100.0001")
    assert round_to_tick(mid, tick, RoundingMode.ROUND_HALF_EVEN) == Decimal("100.0000")
    assert round_to_tick(Decimal("-0.00015"), tick, RoundingMode.ROUND_HALF_UP) == Decimal(
        "-0.0002"
    )
    assert round_to_tick(Decimal("-0.00015"), tick, RoundingMode.ROUND_HALF_EVEN) == Decimal(
        "-0.0002"
    )
    assert round_to_tick(Decimal("100.00009"), tick, RoundingMode.ROUND_FLOOR) == Decimal(
        "100.0000"
    )
    assert round_to_tick(Decimal("100.00001"), tick, RoundingMode.ROUND_CEILING) == Decimal(
        "100.0001"
    )
    assert round_to_tick(Decimal("-100.00009"), tick, RoundingMode.ROUND_DOWN) == Decimal(
        "-100.0000"
    )
    assert round_to_tick(Decimal("-100.00001"), tick, RoundingMode.ROUND_UP) == Decimal("-100.0001")

    # Signed zero normalization (never "-0.0000")
    zero_rounded = round_to_tick(Decimal("-0.00001"), tick, RoundingMode.ROUND_HALF_EVEN)
    assert str(zero_rounded) == "0.0000"
    assert zero_rounded.as_tuple().sign == 0

    # Non-power-of-10 Treasury 1/32nd tick ("0.03125")
    half_tick_mid = Decimal("100.046875")  # 100 + 1.5 * 0.03125
    assert round_to_tick(half_tick_mid, Decimal("0.03125"), RoundingMode.ROUND_HALF_UP) == Decimal(
        "100.06250"
    )
    assert round_to_tick(
        half_tick_mid, Decimal("0.03125"), RoundingMode.ROUND_HALF_EVEN
    ) == Decimal("100.06250")

    # Anti-double-rounding counterexample: (4.5 - 1e-81) / 3 < 1.5 strictly -> must round to 3
    with localcontext(Context(prec=100)):
        below_half = Decimal("4.5") - Decimal("1e-81")
    assert round_to_tick(below_half, Decimal("3"), RoundingMode.ROUND_HALF_UP) == Decimal("3")
    assert round_to_tick(below_half, Decimal("3"), RoundingMode.ROUND_HALF_EVEN) == Decimal("3")

    # Wide dynamic exponent ratio (> 80 digits): must never raise InvalidOperation
    assert round_to_tick(Decimal("1e60"), Decimal("1e-60"), RoundingMode.ROUND_HALF_EVEN) == (
        Decimal("1e60")
    )

    # Rejects floats, non-Decimals, non-finite values, and non-positive ticks cleanly
    with pytest.raises(IndentureError) as exc_float:
        round_to_tick(100.0, tick, RoundingMode.ROUND_HALF_EVEN)  # type: ignore[arg-type]
    assert exc_float.value.details[0].code == ErrorCode.FLOAT_INPUT_FORBIDDEN

    with pytest.raises(IndentureError) as exc_type:
        round_to_tick("100.0", tick, RoundingMode.ROUND_HALF_EVEN)  # type: ignore[arg-type]
    assert exc_type.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    for bad_val in (Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")):
        with pytest.raises(IndentureError) as exc_nf:
            round_to_tick(bad_val, tick, RoundingMode.ROUND_HALF_EVEN)
        assert exc_nf.value.details[0].code == ErrorCode.NON_FINITE_DECIMAL

    for bad_tick in (Decimal("0"), Decimal("-0.01")):
        with pytest.raises(IndentureError) as exc_tick:
            round_to_tick(mid, bad_tick, RoundingMode.ROUND_HALF_EVEN)
        assert exc_tick.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE


@pytest.mark.unit
def test_cash_flow_ledger_bullet_zcb_collision_and_isolation(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Cash-flow ledger reconciles all fields, same-date short stub collisions, and ZCBs."""
    inr_cal = DEFAULT_CALENDAR_REGISTRY.get("EXAMPLE_INR_CALENDAR", "2026.1")
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")

    # 1. Bullet with F=1000 and long initial stub under ACT_ACT_ICMA (even under hostile getcontext)
    payload = clone_payload(valid_bullet_termsheet_dict)
    payload["face_value_per_unit"] = "1000"
    payload["coupon_rate"] = "0.0725"
    payload["issue_date"] = "2024-11-01"
    payload["accrual_start_date"] = "2024-11-01"
    payload["first_coupon_date"] = "2025-07-15"
    payload["maturity_date"] = "2026-07-15"
    payload["accrual_day_count"] = "ACT_ACT_ICMA"
    payload["schedule"]["stub_rule"] = "LONG_INITIAL"
    payload["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    payload["settlement"]["settlement_date"] = "2025-08-01"

    contract = compile_term_sheet(payload).contract
    sched = compile_schedule(contract, weekend_cal)

    from decimal import Inexact

    with localcontext(Context(prec=5, traps=[Inexact])):
        ledger = generate_cash_flows(contract, sched)

    assert len(ledger.events) == 3
    assert len(ledger.remaining_events) == 2
    assert ledger.events[0].flow_type == CashFlowType.COUPON
    assert ledger.events[0].payment_date == date(2025, 7, 15)
    assert ledger.events[-1].flow_type == CashFlowType.COUPON_AND_PRINCIPAL
    assert ledger.total_principal_per_100 == Decimal("100")
    assert ledger.total_principal_amount == Decimal("1000")

    ctx50 = build_decimal_context(DEFAULT_DECIMAL_POLICY)
    expected_c1_per100 = ctx50.divide(
        Decimal(100 * 725 * 259),
        Decimal(10000 * 368),
    )
    assert ledger.events[0].accrual_fraction_numerator == 259
    assert ledger.events[0].accrual_fraction_denominator == 368
    assert ledger.events[0].coupon_per_100 == expected_c1_per100
    assert ledger.events[0].total_per_100 == expected_c1_per100
    assert ctx50.abs(
        ctx50.subtract(
            ledger.events[0].coupon_amount,
            ctx50.multiply(expected_c1_per100, Decimal("10")),
        )
    ) < Decimal("1e-46")
    assert ledger.events[-1].principal_amount == Decimal("1000")
    assert ledger.total_coupon_per_100 == ctx50.add(
        ctx50.add(ledger.events[0].coupon_per_100, ledger.events[1].coupon_per_100),
        ledger.events[2].coupon_per_100,
    )

    # 2. Same-date payment collision on short monthly final stub over weekend
    collide = clone_payload(valid_bullet_termsheet_dict)
    collide["coupon_frequency_per_year"] = 12
    collide["issue_date"] = "2026-01-31"
    collide["accrual_start_date"] = "2026-01-31"
    collide["first_coupon_date"] = None
    collide["last_coupon_date"] = None
    collide["maturity_date"] = "2026-03-01"  # Sunday
    collide["schedule"]["generation_direction"] = "FORWARD"
    collide["schedule"]["stub_rule"] = "SHORT_FINAL"
    collide["schedule"]["end_of_month"] = False
    collide["schedule"]["roll_convention"] = "DAY_31"
    collide["schedule"]["business_day_convention"] = "FOLLOWING"
    collide["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    collide["settlement"]["settlement_date"] = "2026-02-05"
    collide["yield_convention"] = {
        "method": "NOMINAL_PERIODIC",
        "compounding_frequency_per_year": 12,
        "time_basis": "ACT_365F",
    }

    c_col = compile_term_sheet(collide).contract
    s_col = compile_schedule(c_col, weekend_cal)
    l_col = generate_cash_flows(c_col, s_col)
    assert len(l_col.events) == 2
    assert l_col.events[0].payment_date == date(2026, 3, 2)
    assert l_col.events[1].payment_date == date(2026, 3, 2)
    assert l_col.events[0].period_index == 1
    assert l_col.events[1].period_index == 2
    assert l_col.events[1].flow_type == CashFlowType.COUPON_AND_PRINCIPAL

    # 3. Zero-coupon bond has 0 coupons and 1 redemption flow
    zcb_contract = compile_term_sheet(clone_payload(valid_zero_coupon_termsheet_dict)).contract
    zcb_sched = compile_schedule(zcb_contract, weekend_cal, weekend_cal)
    zcb_ledger = generate_cash_flows(zcb_contract, zcb_sched)
    assert len(zcb_ledger.events) == 1
    assert len(zcb_ledger.remaining_events) == 1
    assert zcb_ledger.events[0].flow_type == CashFlowType.PRINCIPAL
    assert zcb_ledger.events[0].principal_per_100 == Decimal("100")
    assert zcb_ledger.total_coupon_per_100 == Decimal("0")
    assert zcb_ledger.total_principal_per_100 == Decimal("100")

    # 4. Structural mismatches & contract sanity guards fail loudly
    with pytest.raises(IndentureError) as exc_id:
        generate_cash_flows(contract, zcb_sched)
    assert exc_id.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    bullet_default = compile_term_sheet(clone_payload(valid_bullet_termsheet_dict)).contract
    sched_default = compile_schedule(bullet_default, inr_cal)

    with pytest.raises(IndentureError) as exc_face:
        generate_cash_flows(
            replace(bullet_default, face_value_per_unit=Decimal("0")), sched_default
        )
    assert exc_face.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_neg_c:
        generate_cash_flows(replace(bullet_default, coupon_rate=Decimal("-0.01")), sched_default)
    assert exc_neg_c.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_empty:
        generate_cash_flows(bullet_default, replace(sched_default, periods=()))
    assert exc_empty.value.details[0].code == ErrorCode.INVALID_SCHEDULE_STUB

    gapped_sched = replace(
        sched_default,
        periods=(replace(sched_default.periods[0], period_index=9), *sched_default.periods[1:]),
    )
    with pytest.raises(IndentureError) as exc_gap:
        generate_cash_flows(bullet_default, gapped_sched)
    assert exc_gap.value.details[0].code == ErrorCode.INVALID_SCHEDULE_STUB

    swapped_sched = replace(
        sched_default,
        periods=(sched_default.periods[1], sched_default.periods[0], *sched_default.periods[2:]),
    )
    with pytest.raises(IndentureError) as exc_swap:
        generate_cash_flows(bullet_default, swapped_sched)
    assert exc_swap.value.details[0].code == ErrorCode.INVALID_SCHEDULE_STUB

    bad_zcb_sched = replace(zcb_sched, periods=(sched_default.periods[0],))
    with pytest.raises(IndentureError) as exc_zcb:
        generate_cash_flows(zcb_contract, bad_zcb_sched)
    assert exc_zcb.value.details[0].code == ErrorCode.INVALID_SCHEDULE_STUB
