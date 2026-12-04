"""Unit tests for periodic-compounding yield pricer validation, bounds, and PV traces."""

from __future__ import annotations

from copy import deepcopy as clone_payload
from dataclasses import replace
from datetime import date
from decimal import Context, Decimal, Inexact, localcontext
from typing import Any

import pytest

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions.calendars import DEFAULT_CALENDAR_REGISTRY
from indenture.domain.contract import YieldConventionSpec
from indenture.domain.enums import DayCountConvention, YieldCompoundingMethod
from indenture.domain.errors import ErrorCode, IndentureError
from indenture.numerics import DecimalPolicy, build_decimal_context
from indenture.pricing import calculate_accrued_interest, price_bond_from_yield
from indenture.schedule import compile_schedule


@pytest.mark.unit
def test_pricer_domain_convention_overflow_and_mismatch_guards(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Rejects floats, out-of-domain yields, overflows, ICMA mismatches, and tampered artifacts."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    inr_cal = DEFAULT_CALENDAR_REGISTRY.get("EXAMPLE_INR_CALENDAR", "2026.1")

    bullet = compile_term_sheet(clone_payload(valid_bullet_termsheet_dict)).contract
    sched = compile_schedule(bullet, inr_cal)
    ledger = generate_cash_flows(bullet, sched)

    # 1. Float yield rejected
    with pytest.raises(IndentureError) as exc_float:
        price_bond_from_yield(bullet, sched, ledger, 0.07)  # type: ignore[arg-type]
    assert exc_float.value.details[0].code == ErrorCode.FLOAT_INPUT_FORBIDDEN

    # 2. Domain boundary 1 + y/m_y <= 0 (for m_y = 2, y <= -2)
    for bad_y in ("-2", "-2.00", "-2.5"):
        with pytest.raises(IndentureError) as exc_dom:
            price_bond_from_yield(bullet, sched, ledger, bad_y)
        assert exc_dom.value.details[0].code == ErrorCode.INVALID_COMPOUNDING_DOMAIN

    # 3. Valid base 1 + y/m_y > 0 whose exp(-m*tau*ln(base)) overflows configured emax
    tight_policy = DecimalPolicy(prec=50, emin=-5, emax=5)
    with pytest.raises(IndentureError) as exc_ovf:
        price_bond_from_yield(bullet, sched, ledger, "-1.999", policy=tight_policy)
    assert exc_ovf.value.details[0].code == ErrorCode.INVALID_COMPOUNDING_DOMAIN

    # 4. Unsupported compounding frequency or missing ICMA grid fails cleanly
    bad_freq = replace(
        bullet,
        yield_convention=YieldConventionSpec(
            method=YieldCompoundingMethod.NOMINAL_PERIODIC,
            compounding_frequency_per_year=3,
            time_basis=DayCountConvention.ACT_365F,
        ),
    )
    with pytest.raises(IndentureError) as exc_freq:
        price_bond_from_yield(bad_freq, sched, ledger, "0.07")
    assert exc_freq.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    # 5. ACT_ACT_ICMA yield discounting requires m_y == coupon_frequency_per_year & non-empty grid
    mismatch_freq = replace(
        bullet,
        yield_convention=YieldConventionSpec(
            method=YieldCompoundingMethod.NOMINAL_PERIODIC,
            compounding_frequency_per_year=4,
            time_basis=DayCountConvention.ACT_ACT_ICMA,
        ),
    )
    with pytest.raises(IndentureError) as exc_icma_freq:
        price_bond_from_yield(mismatch_freq, sched, ledger, "0.07")
    assert exc_icma_freq.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    bullet_icma = replace(
        bullet,
        yield_convention=YieldConventionSpec(
            method=YieldCompoundingMethod.NOMINAL_PERIODIC,
            compounding_frequency_per_year=2,
            time_basis=DayCountConvention.ACT_ACT_ICMA,
        ),
    )
    with pytest.raises(IndentureError) as exc_no_grid:
        price_bond_from_yield(bullet_icma, replace(sched, full_reference_grid=()), ledger, "0.07")
    assert exc_no_grid.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    # 6. ACT_ACT_ICMA yield discounting rejected on ZERO_COUPON without coupon schedule
    zcb = compile_term_sheet(clone_payload(valid_zero_coupon_termsheet_dict)).contract
    zcb_sched = compile_schedule(zcb, weekend_cal, weekend_cal)
    zcb_ledger = generate_cash_flows(zcb, zcb_sched)
    zcb_icma = replace(
        zcb,
        yield_convention=YieldConventionSpec(
            method=YieldCompoundingMethod.NOMINAL_PERIODIC,
            compounding_frequency_per_year=2,
            time_basis=DayCountConvention.ACT_ACT_ICMA,
        ),
    )
    with pytest.raises(IndentureError) as exc_zcb_icma:
        price_bond_from_yield(zcb_icma, zcb_sched, zcb_ledger, "0.05")
    assert exc_zcb_icma.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    # 7. Cross-artifact ID, settlement, coupon_rate, and boundary mismatches fail cleanly
    with pytest.raises(IndentureError) as exc_ai_id:
        calculate_accrued_interest(bullet, zcb_sched)
    assert exc_ai_id.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_pre:
        calculate_accrued_interest(bullet, replace(sched, settlement_date=date(2025, 1, 1)))
    assert exc_pre.value.details[0].code == ErrorCode.INVALID_DATE_ORDER

    with pytest.raises(IndentureError) as exc_post:
        calculate_accrued_interest(bullet, replace(sched, settlement_date=date(2030, 1, 15)))
    assert exc_post.value.details[0].code == ErrorCode.MATURED_INSTRUMENT

    with pytest.raises(IndentureError) as exc_id:
        price_bond_from_yield(bullet, zcb_sched, ledger, "0.07")
    assert exc_id.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_rate:
        price_bond_from_yield(bullet, sched, replace(ledger, coupon_rate=Decimal("0.09")), "0.07")
    assert exc_rate.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_empty:
        price_bond_from_yield(bullet, sched, replace(ledger, remaining_events=()), "0.07")
    assert exc_empty.value.details[0].code == ErrorCode.MATURED_INSTRUMENT

    shifted_ledger = replace(ledger, settlement_date=date(2026, 2, 11))
    with pytest.raises(IndentureError) as exc_settle_mismatch:
        price_bond_from_yield(bullet, sched, shifted_ledger, "0.07")
    assert exc_settle_mismatch.value.details[0].code == ErrorCode.INVALID_DATE_ORDER

    # Manual schedule violating intermediate boundary [u_i, p_i) caught in pricer
    bad_ev = replace(ledger.remaining_events[0], accrual_end=date(2026, 2, 10))
    bad_rem_ledger = replace(ledger, remaining_events=(bad_ev, *ledger.remaining_events[1:]))
    with pytest.raises(IndentureError) as exc_boundary:
        price_bond_from_yield(bullet, sched, bad_rem_ledger, "0.07")
    assert exc_boundary.value.details[0].code == ErrorCode.AMBIGUOUS_SETTLEMENT_ON_PAYMENT_BOUNDARY


@pytest.mark.unit
def test_pv_trace_getcontext_isolation_and_consideration_fields(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Valuation traces reconcile per-100 and F-scaled amounts cleanly under getcontext()."""
    inr_cal = DEFAULT_CALENDAR_REGISTRY.get("EXAMPLE_INR_CALENDAR", "2026.1")
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")

    payload = clone_payload(valid_bullet_termsheet_dict)
    payload["face_value_per_unit"] = "1000"
    bullet = compile_term_sheet(payload).contract
    sched = compile_schedule(bullet, inr_cal)
    ledger = generate_cash_flows(bullet, sched)

    with localcontext(Context(prec=5, traps=[Inexact])):
        ai_only = calculate_accrued_interest(bullet, sched)
        val = price_bond_from_yield(bullet, sched, ledger, "0.0725")

    assert val.accrued_interest == ai_only
    assert len(val.cash_flow_traces) == len(ledger.remaining_events)
    assert val.accrued_interest.accrued_interest_amount > Decimal("0")
    assert val.rounded_dirty_price_per_100 == Decimal("100.4928")
    assert val.rounded_accrued_interest_per_100 == Decimal("0.5035")
    assert val.rounded_clean_price_per_100 == Decimal("99.9893")

    with localcontext(build_decimal_context(val.decimal_policy)):
        assert (
            val.clean_price_per_100
            == val.dirty_price_per_100 - val.accrued_interest.accrued_interest_per_100
        )
        assert (
            val.clean_consideration
            == val.dirty_consideration - val.accrued_interest.accrued_interest_amount
        )
        assert val.dirty_price_per_100 == sum(
            (t.pv_per_100 for t in val.cash_flow_traces),
            Decimal("0"),
        )
        assert val.dirty_consideration == sum(
            (t.pv_amount for t in val.cash_flow_traces),
            Decimal("0"),
        )
        assert abs(val.dirty_consideration - (val.dirty_price_per_100 * Decimal("10"))) < Decimal(
            "1e-44"
        )
    assert "Inexact" in val.arithmetic_flags

    # Zero-coupon accrued interest standalone helper returns 0
    zcb = compile_term_sheet(clone_payload(valid_zero_coupon_termsheet_dict)).contract
    zcb_sched = compile_schedule(zcb, weekend_cal, weekend_cal)
    zcb_ai = calculate_accrued_interest(zcb, zcb_sched)
    assert zcb_ai.accrued_period_index is None
    assert zcb_ai.accrued_interest_per_100 == Decimal("0")
    assert zcb_ai.accrued_interest_amount == Decimal("0")
