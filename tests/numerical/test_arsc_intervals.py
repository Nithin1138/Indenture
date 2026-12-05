"""Numerical, boundary, and property enclosure tests for ARSC intervals (INV-08, INV-12)."""

from __future__ import annotations

from copy import deepcopy
from decimal import ROUND_HALF_EVEN, Context, Decimal
from fractions import Fraction
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions.calendars import DEFAULT_CALENDAR_REGISTRY
from indenture.domain import (
    ArscStatus,
    DayCountConvention,
    ErrorCode,
    IndentureError,
    InstrumentType,
    RoundingMode,
    StubRule,
)
from indenture.numerics import (
    DecimalInterval,
    DecimalPolicy,
    certify_interval_tick_stability,
    interval_add,
    interval_div,
    interval_exp,
    interval_from_decimal,
    interval_from_fraction,
    interval_ln,
    interval_mul,
    interval_sub,
    round_to_tick,
)
from indenture.pricing import (
    ARSC_PATH_SCOPE,
    ARSC_SCOPE_DISCLAIMER,
    certify_forward_price_stability,
    compare_arsc_against_references,
    price_bond_from_yield,
)
from indenture.schedule import compile_schedule

_HIGH_PREC_CTX = Context(prec=600, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999)


def _reference_dirty_price_high_prec(
    raw_payload: dict[str, Any],
    yield_str: str,
) -> tuple[Decimal, Decimal, Decimal]:
    """Evaluate exact dirty, AI, clean at prec=600 as an independent oracle."""
    contract = compile_term_sheet(raw_payload).contract
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get(
        contract.schedule.calendar_id, contract.schedule.calendar_version
    )
    sched = compile_schedule(contract, weekend_cal)
    ledger = generate_cash_flows(contract, sched)
    hi_policy = DecimalPolicy(prec=600)
    val = price_bond_from_yield(contract, sched, ledger, yield_str, policy=hi_policy)
    return (
        val.dirty_price_per_100,
        val.accrued_interest.accrued_interest_per_100,
        val.clean_price_per_100,
    )


@pytest.mark.numerical
def test_decimal_interval_primitives_and_tick_rounding() -> None:
    """Outward interval ops enclose exact values, guard domains, and round cleanly."""
    with pytest.raises(IndentureError) as exc_inv:
        DecimalInterval(Decimal("2"), Decimal("1"))
    assert exc_inv.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_flt:
        DecimalInterval(1.0, Decimal("2"))  # type: ignore[arg-type]
    assert exc_flt.value.details[0].code == ErrorCode.FLOAT_INPUT_FORBIDDEN

    a = interval_from_fraction(Fraction(1, 3), prec=50)
    b = interval_from_fraction(Fraction(1, 7), prec=50)
    assert a.lower < Fraction(1, 3) < a.upper or (a.lower <= Decimal(1) / Decimal(3))
    assert a.width > Decimal("0")

    s = interval_add(a, b, prec=50)
    exact_sum = Fraction(1, 3) + Fraction(1, 7)
    assert Fraction(s.lower) <= exact_sum <= Fraction(s.upper)

    d = interval_sub(a, b, prec=50)
    exact_diff = Fraction(1, 3) - Fraction(1, 7)
    assert Fraction(d.lower) <= exact_diff <= Fraction(d.upper)

    p = interval_mul(a, b, prec=50)
    exact_prod = Fraction(1, 21)
    assert Fraction(p.lower) <= exact_prod <= Fraction(p.upper)

    q = interval_div(a, b, prec=50)
    exact_quot = Fraction(7, 3)
    assert Fraction(q.lower) <= exact_quot <= Fraction(q.upper)

    # Zero inside divisor interval forbidden
    zero_div = DecimalInterval(Decimal("-0.01"), Decimal("0.01"))
    with pytest.raises(IndentureError) as exc_zero_div:
        interval_div(a, zero_div, prec=50)
    assert exc_zero_div.value.details[0].code == ErrorCode.INVALID_COMPOUNDING_DOMAIN

    # Logarithm domain lower <= 0 forbidden
    with pytest.raises(IndentureError) as exc_ln:
        interval_ln(DecimalInterval(Decimal("0"), Decimal("1")), prec=50)
    assert exc_ln.value.details[0].code == ErrorCode.INVALID_COMPOUNDING_DOMAIN

    # Transcendental ln/exp handle > prec input endpoints and enclose prec=600 oracle
    hi_x = Decimal("1.0" + ("0" * 58) + "7")
    ln_hi = interval_ln(DecimalInterval(hi_x, hi_x), prec=50)
    ref_ln = _HIGH_PREC_CTX.ln(hi_x)
    assert ln_hi.lower <= ref_ln <= ln_hi.upper

    exp_res = interval_exp(interval_from_decimal(Decimal("-1.5"), prec=50), prec=50)
    ref_exp = _HIGH_PREC_CTX.exp(Decimal("-1.5"))
    assert Decimal("0") <= exp_res.lower <= ref_exp <= exp_res.upper

    # Exponential overflow triggers ROUNDING_UNRESOLVED
    with pytest.raises(IndentureError) as exc_exp_ovf:
        interval_exp(interval_from_decimal(Decimal("500"), prec=50), prec=50, emax=100)
    assert exc_exp_ovf.value.details[0].code == ErrorCode.ROUNDING_UNRESOLVED

    # Worked Example 5 + non-power-of-10 tick ("0.03125" = 1/32)
    straddle = DecimalInterval(Decimal("100.00004999"), Decimal("100.00005001"))
    chk_straddle = certify_interval_tick_stability(
        straddle, Decimal("0.0001"), RoundingMode.ROUND_HALF_UP
    )
    assert chk_straddle.lower_tick == Decimal("100.0000")
    assert chk_straddle.upper_tick == Decimal("100.0001")
    assert not chk_straddle.is_stable

    frac32_lo = Decimal("100.01562500001")
    frac32_hi = Decimal("100.04687499999")
    chk_32 = certify_interval_tick_stability(
        DecimalInterval(frac32_lo, frac32_hi),
        Decimal("0.03125"),
        RoundingMode.ROUND_HALF_EVEN,
    )
    assert chk_32.is_stable
    assert chk_32.lower_tick == Decimal("100.03125")


@pytest.mark.numerical
def test_arsc_bond_certification_early_exit_escalation_and_unresolved(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """INV-08 & INV-12: ARSC resolves interior, escalates boundary, refuses unresolved."""
    base = deepcopy(valid_bullet_termsheet_dict)
    base["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    base["accrual_day_count"] = DayCountConvention.ACT_365F.value
    base["yield_convention"]["time_basis"] = DayCountConvention.ACT_365F.value
    base["yield_convention"]["compounding_frequency_per_year"] = 12
    contract = compile_term_sheet(base).contract
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get(
        contract.schedule.calendar_id, contract.schedule.calendar_version
    )
    sched = compile_schedule(contract, weekend_cal)
    ledger = generate_cash_flows(contract, sched)

    # 1. Interior non-terminating rational case certifies STABLE at base precision 50
    cert_ok = certify_forward_price_stability(contract, sched, ledger, "0.0725")
    assert cert_ok.status == ArscStatus.STABLE
    assert cert_ok.resolved_precision == 50
    assert len(cert_ok.steps) == 1
    assert cert_ok.path_scope == ARSC_PATH_SCOPE
    assert cert_ok.scope_disclaimer == ARSC_SCOPE_DISCLAIMER

    ref_dirty, ref_ai, ref_clean = _reference_dirty_price_high_prec(base, "0.0725")
    assert cert_ok.dirty_interval is not None and cert_ok.dirty_interval.contains(ref_dirty)
    assert cert_ok.accrued_interval is not None and cert_ok.accrued_interval.contains(ref_ai)
    assert cert_ok.clean_interval is not None and cert_ok.clean_interval.contains(ref_clean)
    assert cert_ok.certified_dirty_price_per_100 == round_to_tick(
        ref_dirty, contract.quote.tick, contract.quote.rounding_mode
    )

    # 2. Construct bond whose exact y=0 price lies exactly on tick midpoint 100.00005
    mid_raw = deepcopy(valid_bullet_termsheet_dict)
    mid_raw["coupon_rate"] = "0.000001"
    mid_raw["accrual_start_date"] = "2025-01-01"
    mid_raw["issue_date"] = "2025-01-01"
    mid_raw["first_coupon_date"] = "2025-07-01"
    mid_raw["maturity_date"] = "2025-07-01"
    mid_raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    mid_raw["schedule"]["roll_convention"] = "DAY_01"
    mid_raw["settlement"]["settlement_date"] = "2025-01-01"
    mid_raw["accrual_day_count"] = DayCountConvention.THIRTY_360_US_NASD.value
    mid_raw["yield_convention"]["time_basis"] = DayCountConvention.THIRTY_360_US_NASD.value
    mid_raw["quote"]["tick"] = "0.0001"
    mid_raw["quote"]["rounding_mode"] = RoundingMode.ROUND_HALF_UP.value

    mid_contract = compile_term_sheet(mid_raw).contract
    mid_sched = compile_schedule(mid_contract, weekend_cal)
    mid_ledger = generate_cash_flows(mid_contract, mid_sched)

    cert_mid = certify_forward_price_stability(mid_contract, mid_sched, mid_ledger, "0")
    assert cert_mid.status == ArscStatus.ROUNDING_UNRESOLVED
    assert cert_mid.resolved_precision is None
    assert cert_mid.certified_dirty_price_per_100 is None
    assert cert_mid.certified_clean_price_per_100 is None
    assert [s.precision for s in cert_mid.steps] == [50, 80, 120, 180, 256]
    assert cert_mid.dirty_interval is not None
    assert cert_mid.dirty_interval.contains(Decimal("100.00005"))
    assert cert_mid.unresolved_reason is not None
    assert "100.0000" in cert_mid.unresolved_reason
    assert "100.0001" in cert_mid.unresolved_reason

    # 3. Near-midpoint perturbation (-10^-60) straddles at prec=50 then resolves STABLE at prec=80
    cert_esc = certify_forward_price_stability(
        mid_contract, mid_sched, mid_ledger, "-0." + ("0" * 59) + "1"
    )
    assert cert_esc.status == ArscStatus.STABLE
    assert cert_esc.resolved_precision == 80
    assert [s.precision for s in cert_esc.steps] == [50, 80]
    assert not cert_esc.steps[0].step_stable
    assert cert_esc.steps[1].step_stable
    assert cert_esc.certified_dirty_price_per_100 == Decimal("100.0001")


@pytest.mark.numerical
@given(
    yield_bps=st.integers(min_value=-180, max_value=1200),
    day_count=st.sampled_from(list(DayCountConvention)),
)
@settings(derandomize=True, max_examples=18)
def test_arsc_zero_under_enclosures_against_600_digit_reference(
    valid_bullet_termsheet_dict: dict[str, Any],
    yield_bps: int,
    day_count: DayCountConvention,
) -> None:
    """Every ARSC interval strictly encloses prec=600 oracle (0 under-enclosures)."""
    raw = deepcopy(valid_bullet_termsheet_dict)
    raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    raw["accrual_day_count"] = day_count.value
    raw["yield_convention"]["time_basis"] = day_count.value

    contract = compile_term_sheet(raw).contract
    weekend_cal = DEFAULT_CALENDAR_REGISTRY.get(
        contract.schedule.calendar_id, contract.schedule.calendar_version
    )
    sched = compile_schedule(contract, weekend_cal)
    ledger = generate_cash_flows(contract, sched)
    y_dec = Decimal(yield_bps) / Decimal(10000)

    cert = certify_forward_price_stability(contract, sched, ledger, y_dec)
    hi_val = price_bond_from_yield(contract, sched, ledger, y_dec, policy=DecimalPolicy(prec=600))

    assert cert.dirty_interval is not None
    assert cert.clean_interval is not None
    assert cert.accrued_interval is not None
    assert cert.dirty_interval.contains(hi_val.dirty_price_per_100)
    assert cert.clean_interval.contains(hi_val.clean_price_per_100)
    assert cert.accrued_interval.contains(hi_val.accrued_interest.accrued_interest_per_100)


@pytest.mark.numerical
def test_arsc_extreme_tick_scaling_zcb_stubs_and_error_guards(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Verify O(1)/large-unit tick rounding, ZCB/stub enclosures, and ARSC error boundaries."""
    # 1. round_to_tick handles >4300-digit units and tiny 1E-1000048 underflows without crash/DoS
    huge_rounded = round_to_tick(Decimal("1E4873"), Decimal("0.0001"), RoundingMode.ROUND_HALF_UP)
    assert huge_rounded == Decimal("1E4873")
    tiny_half_up = round_to_tick(
        Decimal("1E-1000048"), Decimal("0.0001"), RoundingMode.ROUND_HALF_UP
    )
    assert tiny_half_up == Decimal("0.0000")
    tiny_ceil = round_to_tick(Decimal("1E-1000048"), Decimal("0.0001"), RoundingMode.ROUND_CEILING)
    assert tiny_ceil == Decimal("0.0001")

    # 2. Negative & mixed-sign interval arithmetic + exact 10^k transcendental guard
    neg_a = DecimalInterval(Decimal("-3.5"), Decimal("-1.25"))
    mix_b = DecimalInterval(Decimal("-2.0"), Decimal("4.0"))
    prod_nm = interval_mul(neg_a, mix_b, prec=50)
    assert prod_nm.contains(Decimal("-3.5") * Decimal("4.0"))
    assert prod_nm.contains(Decimal("-3.5") * Decimal("-2.0"))

    div_neg = interval_div(mix_b, neg_a, prec=50)
    assert div_neg.contains(Decimal("4.0") / Decimal("-1.25"))
    assert div_neg.contains(Decimal("-2.0") / Decimal("-1.25"))

    exact_one = interval_from_decimal(Decimal("1"), prec=50)
    ln_one = interval_ln(exact_one, prec=50)
    assert ln_one.contains(Decimal("0"))
    exp_zero = interval_exp(DecimalInterval(Decimal("0"), Decimal("0")), prec=50)
    assert exp_zero.contains(Decimal("1"))

    # 3. ZERO_COUPON ARSC certification & zero-under-enclosure check
    zcb_raw = deepcopy(valid_zero_coupon_termsheet_dict)
    zcb = compile_term_sheet(zcb_raw).contract
    zcb_cal = DEFAULT_CALENDAR_REGISTRY.get(zcb.schedule.calendar_id, zcb.schedule.calendar_version)
    zcb_sched = compile_schedule(zcb, zcb_cal, settlement_calendar=zcb_cal)
    zcb_ledger = generate_cash_flows(zcb, zcb_sched)
    assert zcb.instrument_type == InstrumentType.ZERO_COUPON
    zcb_cert = certify_forward_price_stability(zcb, zcb_sched, zcb_ledger, "-0.015")
    assert zcb_cert.status == ArscStatus.STABLE
    assert zcb_cert.accrued_interval == DecimalInterval(Decimal("0"), Decimal("0"))
    zcb_ref = price_bond_from_yield(
        zcb, zcb_sched, zcb_ledger, "-0.015", policy=DecimalPolicy(prec=600)
    )
    assert zcb_cert.dirty_interval is not None
    assert zcb_cert.dirty_interval.contains(zcb_ref.dirty_price_per_100)

    # 4. Irregular stub schedules under ACT_ACT_ISDA & ACT_ACT_ICMA + deep negative yield
    stub_raw = deepcopy(valid_bullet_termsheet_dict)
    stub_raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    stub_raw["accrual_start_date"] = "2024-03-01"
    stub_raw["issue_date"] = "2024-03-01"
    stub_raw["first_coupon_date"] = "2024-07-15"
    stub_raw["maturity_date"] = "2027-01-15"
    stub_raw["schedule"]["stub_rule"] = StubRule.SHORT_INITIAL.value
    stub_raw["accrual_day_count"] = DayCountConvention.ACT_ACT_ISDA.value
    stub_raw["yield_convention"]["time_basis"] = DayCountConvention.ACT_ACT_ICMA.value
    stub_contract = compile_term_sheet(stub_raw).contract
    w_cal = DEFAULT_CALENDAR_REGISTRY.get(
        stub_contract.schedule.calendar_id, stub_contract.schedule.calendar_version
    )
    stub_sched = compile_schedule(stub_contract, w_cal)
    stub_ledger = generate_cash_flows(stub_contract, stub_sched)
    for y_str in ("-0.50", "0.0725", "0.185"):
        c_stub = certify_forward_price_stability(stub_contract, stub_sched, stub_ledger, y_str)
        ref_stub = price_bond_from_yield(
            stub_contract, stub_sched, stub_ledger, y_str, policy=DecimalPolicy(prec=600)
        )
        assert c_stub.dirty_interval is not None
        assert c_stub.dirty_interval.contains(ref_stub.dirty_price_per_100)
        assert c_stub.clean_interval is not None
        assert c_stub.clean_interval.contains(ref_stub.clean_price_per_100)

    # 5. Error paths: empty/non-increasing precision ladder, domain violation, overflow unresolved
    with pytest.raises(IndentureError) as exc_emp:
        certify_forward_price_stability(
            stub_contract, stub_sched, stub_ledger, "0.07", precision_ladder=()
        )
    assert exc_emp.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_dec:
        certify_forward_price_stability(
            stub_contract, stub_sched, stub_ledger, "0.07", precision_ladder=(80, 50)
        )
    assert exc_dec.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_dom:
        certify_forward_price_stability(stub_contract, stub_sched, stub_ledger, "-2.0")
    assert exc_dom.value.details[0].code == ErrorCode.INVALID_COMPOUNDING_DOMAIN

    # Escalation triggered by b_int.lower <= 0 at coarse initial prec=4 before resolving
    near_sing_cert = certify_forward_price_stability(
        zcb,
        zcb_sched,
        zcb_ledger,
        "-1.99999",
        precision_ladder=(4, 50, 80),
    )
    assert near_sing_cert.steps[0].escalation_reason is not None
    assert "DOMAIN_BASE_NONPOSITIVE_AT_PREC" in near_sing_cert.steps[0].arithmetic_flags
    assert near_sing_cert.status == ArscStatus.STABLE

    # Overflow under tight base_policy emax returns ROUNDING_UNRESOLVED cleanly (never crashes)
    tight_ovf_cert = certify_forward_price_stability(
        zcb,
        zcb_sched,
        zcb_ledger,
        "-1.999999",
        base_policy=DecimalPolicy(prec=50, emin=-3, emax=3),
    )
    assert tight_ovf_cert.status == ArscStatus.ROUNDING_UNRESOLVED
    assert "INTERVAL_OVERFLOW_OR_LIMIT" in tight_ovf_cert.steps[-1].arithmetic_flags


@pytest.mark.numerical
def test_arsc_fixed_vs_high_precision_reference_comparison(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """FR-NUM-06: compare_arsc_against_references verifies zero under-enclosures vs prec=600."""
    raw = deepcopy(valid_bullet_termsheet_dict)
    raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    raw["accrual_day_count"] = DayCountConvention.ACT_365F.value
    raw["yield_convention"]["time_basis"] = DayCountConvention.ACT_365F.value
    raw["yield_convention"]["compounding_frequency_per_year"] = 12
    contract = compile_term_sheet(raw).contract
    cal = DEFAULT_CALENDAR_REGISTRY.get(
        contract.schedule.calendar_id, contract.schedule.calendar_version
    )
    sched = compile_schedule(contract, cal)
    ledger = generate_cash_flows(contract, sched)

    comp = compare_arsc_against_references(
        contract,
        sched,
        ledger,
        "0.0725",
        fixed_precisions=(12, 50, 120),
        reference_precision=600,
    )
    assert comp.reference_precision == 600
    assert comp.arsc_certificate.status == ArscStatus.STABLE
    assert comp.encloses_dirty_reference is True
    assert comp.encloses_clean_reference is True
    assert comp.encloses_accrued_reference is True
    assert comp.zero_under_enclosures is True
    assert [run.precision for run in comp.fixed_runs] == [12, 50, 120]
    assert comp.fixed_runs[-1].matches_reference_rounded_dirty is True
    assert comp.fixed_runs[-1].matches_reference_rounded_clean is True

    # Reject non-high reference precision (< 512) cleanly
    with pytest.raises(IndentureError) as exc_ref:
        compare_arsc_against_references(contract, sched, ledger, "0.0725", reference_precision=256)
    assert exc_ref.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE
