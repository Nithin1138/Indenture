"""Property-based tests for cash-flow completeness, pricing identities, and invariance."""

from __future__ import annotations

from copy import deepcopy as clone_payload
from datetime import date, timedelta
from decimal import Decimal, localcontext
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions.calendars import DEFAULT_CALENDAR_REGISTRY
from indenture.numerics import build_decimal_context
from indenture.pricing import price_bond_from_yield
from indenture.schedule import compile_schedule


@pytest.mark.property
@given(
    coupon_bp=st.integers(min_value=50, max_value=1400),
    y1_bp=st.integers(min_value=-150, max_value=1500),
    dy_bp=st.integers(min_value=1, max_value=500),
    freq=st.sampled_from([1, 2, 4, 12]),
    settle_offset_days=st.integers(min_value=0, max_value=300),
    day_count=st.sampled_from(
        ["30_360_US_NASD", "30E_360_EURO", "ACT_360", "ACT_365F", "ACT_ACT_ISDA"]
    ),
    face_scale=st.sampled_from(["1000", "25000.50"]),
)
def test_pricing_invariants_clean_dirty_determinism_monotone_and_notional(
    valid_bullet_termsheet_dict: dict[str, Any],
    coupon_bp: int,
    y1_bp: int,
    dy_bp: int,
    freq: int,
    settle_offset_days: int,
    day_count: str,
    face_scale: str,
) -> None:
    """INV-01, INV-04, INV-05 (when sum tau > 0), and cross-run per-100 invariance hold."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    with localcontext(build_decimal_context()):
        y1 = format(Decimal(y1_bp) / Decimal("10000"), "f")
        y2 = format(Decimal(y1_bp + dy_bp) / Decimal("10000"), "f")
        c_str = format(Decimal(coupon_bp) / Decimal("10000"), "f")

    payload = clone_payload(valid_bullet_termsheet_dict)
    payload["face_value_per_unit"] = face_scale
    payload["coupon_rate"] = c_str
    payload["coupon_frequency_per_year"] = freq
    payload["issue_date"] = "2025-01-15"
    payload["accrual_start_date"] = "2025-01-15"
    payload["first_coupon_date"] = None
    payload["last_coupon_date"] = None
    payload["maturity_date"] = "2028-01-15"
    payload_start = date(2025, 1, 15) + timedelta(days=settle_offset_days)
    payload["settlement"]["settlement_date"] = payload_start.isoformat()
    payload["schedule"]["end_of_month"] = False
    payload["schedule"]["roll_convention"] = "DAY_15"
    payload["schedule"]["stub_rule"] = "NONE"
    payload["schedule"]["business_day_convention"] = "UNADJUSTED"
    payload["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    payload["accrual_day_count"] = day_count
    payload["yield_convention"]["compounding_frequency_per_year"] = freq
    payload["yield_convention"]["time_basis"] = day_count

    contract = compile_term_sheet(payload).contract
    sched = compile_schedule(contract, weekend_cal)
    ledger = generate_cash_flows(contract, sched)

    v1_a = price_bond_from_yield(contract, sched, ledger, y1)
    v1_b = price_bond_from_yield(contract, sched, ledger, y1)
    v2 = price_bond_from_yield(contract, sched, ledger, y2)

    # 1. Determinism (INV-01)
    assert v1_a == v1_b

    # 2. Clean/dirty reconciliation & AI sign (INV-04) under 50-digit Decimal policy
    with localcontext(build_decimal_context(v1_a.decimal_policy)):
        assert (
            v1_a.dirty_price_per_100 - v1_a.accrued_interest.accrued_interest_per_100
            == v1_a.clean_price_per_100
        )
        expected_scaled_dirty = v1_a.dirty_price_per_100 * Decimal(face_scale) / Decimal("100")
        assert abs(v1_a.dirty_consideration - expected_scaled_dirty) < Decimal("1e-42")
        weighted_tau = sum(
            (t.total_per_100 * t.discount_time_years for t in v1_a.cash_flow_traces),
            Decimal("0"),
        )
    assert v1_a.accrued_interest.accrued_interest_per_100 >= Decimal("0")
    assert v1_a.settlement_date == payload_start

    # 3. Yield monotonicity where positive cash flows have strictly positive weighted time (INV-05)
    if weighted_tau > Decimal("0"):
        assert v1_a.dirty_price_per_100 > v2.dirty_price_per_100
        assert v1_a.clean_price_per_100 > v2.clean_price_per_100

    # 4. Cross-run per-100 notional invariance: F=scale vs F=100 produce identical per-100 prices
    base_payload = clone_payload(payload)
    base_payload["face_value_per_unit"] = "100"
    c_base = compile_term_sheet(base_payload).contract
    l_base = generate_cash_flows(c_base, sched)
    v_base = price_bond_from_yield(c_base, sched, l_base, y1)
    assert v_base.dirty_price_per_100 == v1_a.dirty_price_per_100
    assert v_base.clean_price_per_100 == v1_a.clean_price_per_100
    assert v_base.accrued_interest.accrued_interest_per_100 == (
        v1_a.accrued_interest.accrued_interest_per_100
    )


@pytest.mark.property
@given(
    y1_bp=st.integers(min_value=-150, max_value=1500),
    dy_bp=st.integers(min_value=1, max_value=500),
    settle_offset_days=st.integers(min_value=0, max_value=300),
)
def test_zero_coupon_pricing_invariants(
    valid_zero_coupon_termsheet_dict: dict[str, Any],
    y1_bp: int,
    dy_bp: int,
    settle_offset_days: int,
) -> None:
    """Zero-coupon bonds satisfy AI==0, clean==dirty, and strict yield monotonicity."""
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    with localcontext(build_decimal_context()):
        y1 = format(Decimal(y1_bp) / Decimal("10000"), "f")
        y2 = format(Decimal(y1_bp + dy_bp) / Decimal("10000"), "f")

    payload = clone_payload(valid_zero_coupon_termsheet_dict)
    payload["settlement"]["trade_date"] = None
    payload["settlement"]["settlement_lag_business_days"] = None
    payload["settlement"]["settlement_calendar_id"] = None
    payload["settlement"]["settlement_date"] = (
        date(2025, 3, 1) + timedelta(days=settle_offset_days)
    ).isoformat()

    contract = compile_term_sheet(payload).contract
    sched = compile_schedule(contract, weekend_cal)
    ledger = generate_cash_flows(contract, sched)
    v1 = price_bond_from_yield(contract, sched, ledger, y1)
    v2 = price_bond_from_yield(contract, sched, ledger, y2)

    assert v1.accrued_interest.accrued_interest_per_100 == Decimal("0")
    assert v1.clean_price_per_100 == v1.dirty_price_per_100
    assert v1.dirty_price_per_100 > v2.dirty_price_per_100
