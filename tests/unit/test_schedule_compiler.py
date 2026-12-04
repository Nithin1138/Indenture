"""Unit tests for the schedule compiler, EOM, stubs, calendars, and settlement rules."""

from __future__ import annotations

from copy import deepcopy as clone_payload
from datetime import date
from typing import Any

import pytest

from indenture.compiler import compile_term_sheet
from indenture.conventions.calendars import (
    DEFAULT_CALENDAR_REGISTRY,
    BusinessCalendar,
)
from indenture.conventions.day_count import (
    Actual365Fixed,
    DayCountRegistry,
)
from indenture.domain.contract import CanonicalBondContract, ScheduleSpec
from indenture.domain.enums import (
    BusinessDayConvention,
    DayCountConvention,
    GenerationDirection,
    StubRule,
)
from indenture.domain.errors import ErrorCode, IndentureError
from indenture.schedule import compile_schedule


@pytest.mark.unit
def test_regular_backward_schedule_preserves_unadjusted_and_adjusted_dates(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """INV-02 & INV-06: No duplicate/missing periods; payment adjusts without mutating accrual."""
    payload = clone_payload(valid_bullet_termsheet_dict)
    # 2028-01-15 is Saturday -> adjusts to Monday 2028-01-17 while accrual_end stays unadjusted
    compiled = compile_term_sheet(payload)
    cal = DEFAULT_CALENDAR_REGISTRY.get("EXAMPLE_INR_CALENDAR", "2026.1")

    sched = compile_schedule(compiled.contract, cal)
    assert len(sched.periods) == 10  # 5 years semiannual
    assert sched.unadjusted_dates[0] == date(2025, 1, 15)
    assert sched.unadjusted_dates[-1] == date(2030, 1, 15)

    # Check strictly ordered unique periods covering full tenor
    for idx, period in enumerate(sched.periods, start=1):
        assert period.period_index == idx
        assert period.accrual_start < period.accrual_end
        if idx > 1:
            assert period.accrual_start == sched.periods[idx - 2].accrual_end
        assert period.is_stub is False

    # 2028-01-15 is Saturday -> adjusts to Monday 2028-01-17 while accrual_end stays 2028-01-15!
    jan_2028 = next(p for p in sched.periods if p.accrual_end == date(2028, 1, 15))
    assert jan_2028.accrual_end == date(2028, 1, 15)
    assert jan_2028.payment_date == date(2028, 1, 17)


@pytest.mark.unit
def test_eom_february_and_leap_year_schedule_generation(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Month-end roll handles Feb 29 (2024) -> Aug 31 -> Feb 28 (2025) -> Aug 31 without drift."""
    payload = clone_payload(valid_bullet_termsheet_dict)
    payload["issue_date"] = "2024-02-29"
    payload["accrual_start_date"] = "2024-02-29"
    payload["first_coupon_date"] = "2024-08-31"
    payload["maturity_date"] = "2026-02-28"
    payload["schedule"]["end_of_month"] = True
    payload["schedule"]["roll_convention"] = "EOM"
    payload["settlement"]["settlement_date"] = "2024-04-01"

    compiled = compile_term_sheet(payload)
    cal = DEFAULT_CALENDAR_REGISTRY.get("EXAMPLE_INR_CALENDAR", "2026.1")
    sched = compile_schedule(compiled.contract, cal)

    assert sched.unadjusted_dates == (
        date(2024, 2, 29),
        date(2024, 8, 31),
        date(2025, 2, 28),
        date(2025, 8, 31),
        date(2026, 2, 28),
    )


@pytest.mark.unit
def test_short_and_long_initial_and_final_stubs(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Short/long initial and final stubs generate exact periods and ICMA reference grids."""
    cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")

    # 1. Short initial stub: 2025-03-01 to 2026-07-15 (m=2, backward from Jul 15)
    short_init = clone_payload(valid_bullet_termsheet_dict)
    short_init["issue_date"] = "2025-03-01"
    short_init["accrual_start_date"] = "2025-03-01"
    short_init["first_coupon_date"] = "2025-07-15"
    short_init["maturity_date"] = "2026-07-15"
    short_init["schedule"]["stub_rule"] = "SHORT_INITIAL"
    short_init["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    short_init["settlement"]["settlement_date"] = "2025-04-01"

    s_short = compile_schedule(compile_term_sheet(short_init).contract, cal)
    assert s_short.unadjusted_dates == (
        date(2025, 3, 1),
        date(2025, 7, 15),
        date(2026, 1, 15),
        date(2026, 7, 15),
    )
    assert s_short.periods[0].is_stub is True
    assert s_short.periods[0].nominal_reference_grid == (date(2025, 1, 15), date(2025, 7, 15))
    assert s_short.periods[1].is_stub is False

    # 2. Long initial stub: 2024-11-01 to 2026-07-15 -> first coupon 2025-07-15 (2 quasi periods)
    long_init = clone_payload(short_init)
    long_init["issue_date"] = "2024-11-01"
    long_init["accrual_start_date"] = "2024-11-01"
    long_init["first_coupon_date"] = "2025-07-15"
    long_init["schedule"]["stub_rule"] = "LONG_INITIAL"

    s_long = compile_schedule(compile_term_sheet(long_init).contract, cal)
    assert s_long.unadjusted_dates == (
        date(2024, 11, 1),
        date(2025, 7, 15),
        date(2026, 1, 15),
        date(2026, 7, 15),
    )
    assert s_long.periods[0].is_stub is True
    assert s_long.periods[0].nominal_reference_grid == (
        date(2024, 7, 15),
        date(2025, 1, 15),
        date(2025, 7, 15),
    )

    # 3. Short final stub: FORWARD from 2025-01-15 to 2026-04-01
    short_fin = clone_payload(valid_bullet_termsheet_dict)
    short_fin["first_coupon_date"] = None
    short_fin["last_coupon_date"] = "2026-01-15"
    short_fin["maturity_date"] = "2026-04-01"
    short_fin["schedule"]["generation_direction"] = "FORWARD"
    short_fin["schedule"]["stub_rule"] = "SHORT_FINAL"
    short_fin["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    short_fin["settlement"]["settlement_date"] = "2025-02-10"

    s_fin = compile_schedule(compile_term_sheet(short_fin).contract, cal)
    assert s_fin.unadjusted_dates == (
        date(2025, 1, 15),
        date(2025, 7, 15),
        date(2026, 1, 15),
        date(2026, 4, 1),
    )
    assert s_fin.periods[-1].is_stub is True
    assert s_fin.periods[-1].nominal_reference_grid == (date(2026, 1, 15), date(2026, 7, 15))

    # 4. Long final stub: FORWARD from 2025-01-15 to 2026-04-01 with last coupon 2025-07-15
    long_fin = clone_payload(short_fin)
    long_fin["last_coupon_date"] = "2025-07-15"
    long_fin["schedule"]["stub_rule"] = "LONG_FINAL"
    s_long_fin = compile_schedule(compile_term_sheet(long_fin).contract, cal)
    assert s_long_fin.unadjusted_dates == (
        date(2025, 1, 15),
        date(2025, 7, 15),
        date(2026, 4, 1),
    )
    assert s_long_fin.periods[-1].nominal_reference_grid == (
        date(2025, 7, 15),
        date(2026, 1, 15),
        date(2026, 7, 15),
    )


@pytest.mark.unit
def test_schedule_rejects_indivisible_none_and_short_tenor_long_stub(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """NONE fails on stub dates; LONG_* fails when total tenor is under 1 regular period."""
    cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")

    indivisible = clone_payload(valid_bullet_termsheet_dict)
    indivisible["issue_date"] = "2025-03-01"
    indivisible["accrual_start_date"] = "2025-03-01"
    indivisible["first_coupon_date"] = "2025-07-15"
    indivisible["maturity_date"] = "2026-07-15"
    indivisible["schedule"]["stub_rule"] = "NONE"
    indivisible["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    indivisible["settlement"]["settlement_date"] = "2025-04-01"

    with pytest.raises(IndentureError) as exc_none:
        compile_schedule(compile_term_sheet(indivisible).contract, cal)
    assert exc_none.value.details[0].code == ErrorCode.INVALID_SCHEDULE_STUB

    too_short_long = clone_payload(indivisible)
    too_short_long["accrual_start_date"] = "2026-03-01"
    too_short_long["issue_date"] = "2026-03-01"
    too_short_long["first_coupon_date"] = "2026-07-15"
    too_short_long["settlement"]["settlement_date"] = "2026-04-01"
    too_short_long["schedule"]["stub_rule"] = "LONG_INITIAL"

    with pytest.raises(IndentureError) as exc_long:
        compile_schedule(compile_term_sheet(too_short_long).contract, cal)
    assert exc_long.value.details[0].code == ErrorCode.INVALID_SCHEDULE_STUB


@pytest.mark.unit
def test_symmetric_settlement_boundary_and_weekend_trade_lag(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Backward-adjusted payment boundaries, maturity precedence, and T+0/T+1 lags work."""
    cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")

    # Intermediate coupon 2026-10-31 (Sat) -> MODIFIED_FOLLOWING shifts payment to Fri 2026-10-30.
    # Settling on Fri 2026-10-30 lands in [p_i, u_i) and MUST be rejected symmetrically.
    back_shift = clone_payload(valid_bullet_termsheet_dict)
    back_shift["issue_date"] = "2025-10-31"
    back_shift["accrual_start_date"] = "2025-10-31"
    back_shift["first_coupon_date"] = "2026-04-30"
    back_shift["maturity_date"] = "2027-10-31"
    back_shift["schedule"]["end_of_month"] = True
    back_shift["schedule"]["roll_convention"] = "EOM"
    back_shift["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    back_shift["settlement"]["settlement_date"] = "2026-10-30"

    with pytest.raises(IndentureError) as exc_ambig:
        compile_schedule(compile_term_sheet(back_shift).contract, cal)
    assert exc_ambig.value.details[0].code == ErrorCode.AMBIGUOUS_SETTLEMENT_ON_PAYMENT_BOUNDARY

    # Maturity 2026-10-31 (Sat) -> p_N = 2026-10-30 (Fri); settle 2026-10-30 -> MATURED
    mat_shift = clone_payload(back_shift)
    mat_shift["maturity_date"] = "2026-10-31"
    with pytest.raises(IndentureError) as exc_mat:
        compile_schedule(compile_term_sheet(mat_shift).contract, cal)
    assert exc_mat.value.details[0].code == ErrorCode.MATURED_INSTRUMENT

    # Weekend trade_date Saturday 2026-02-07: T+0 -> Mon 2026-02-09, T+1 -> Tue 2026-02-10
    zcb_t0 = clone_payload(valid_zero_coupon_termsheet_dict)
    zcb_t0["settlement"]["trade_date"] = "2026-02-07"
    zcb_t0["settlement"]["settlement_lag_business_days"] = 0
    s_t0 = compile_schedule(compile_term_sheet(zcb_t0).contract, cal, cal)
    assert s_t0.settlement_date == date(2026, 2, 9)

    zcb_t1 = clone_payload(zcb_t0)
    zcb_t1["settlement"]["settlement_lag_business_days"] = 1
    s_t1 = compile_schedule(compile_term_sheet(zcb_t1).contract, cal, cal)
    assert s_t1.settlement_date == date(2026, 2, 10)
    assert s_t1.periods == ()
    assert s_t1.unadjusted_dates == (date(2025, 3, 1), date(2027, 3, 1))
    assert s_t1.adjusted_payment_dates == (date(2027, 3, 1),)


@pytest.mark.unit
def test_forward_long_final_too_short_and_day_dd_clamped_roll(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Short < 1-period LONG_FINAL fails loudly and DAY_DD preserves day 31 across Feb."""
    cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")

    short_final = clone_payload(valid_bullet_termsheet_dict)
    short_final["issue_date"] = "2025-01-15"
    short_final["accrual_start_date"] = "2025-01-15"
    short_final["maturity_date"] = "2025-05-15"
    short_final["first_coupon_date"] = None
    short_final["last_coupon_date"] = None
    short_final["settlement"]["settlement_date"] = "2025-02-01"
    short_final["schedule"]["generation_direction"] = "FORWARD"
    short_final["schedule"]["stub_rule"] = "LONG_FINAL"
    short_final["schedule"]["calendar_id"] = "WEEKEND_ONLY"

    with pytest.raises(IndentureError) as exc_lf:
        compile_schedule(compile_term_sheet(short_final).contract, cal)
    assert exc_lf.value.details[0].code == ErrorCode.INVALID_SCHEDULE_STUB

    # Anchor 2026-08-31 with DAY_31 and end_of_month=False: Feb clamps to 28, Aug stays 31.
    clamped = clone_payload(valid_bullet_termsheet_dict)
    clamped["issue_date"] = "2024-08-31"
    clamped["accrual_start_date"] = "2024-08-31"
    clamped["maturity_date"] = "2026-08-31"
    clamped["first_coupon_date"] = None
    clamped["last_coupon_date"] = None
    clamped["settlement"]["settlement_date"] = "2024-09-10"
    clamped["schedule"]["end_of_month"] = False
    clamped["schedule"]["roll_convention"] = "DAY_31"
    clamped["schedule"]["calendar_id"] = "WEEKEND_ONLY"

    sched = compile_schedule(compile_term_sheet(clamped).contract, cal)
    assert [p.accrual_end for p in sched.periods] == [
        date(2025, 2, 28),
        date(2025, 8, 31),
        date(2026, 2, 28),
        date(2026, 8, 31),
    ]


@pytest.mark.unit
def test_registry_and_calendar_binding_validation_failures(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Registries and schedule compiler fail loudly on unknown IDs, mismatches, or gaps."""
    with pytest.raises(IndentureError) as exc_cal:
        DEFAULT_CALENDAR_REGISTRY.get("UNKNOWN_CAL", "2026.1")
    assert exc_cal.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION

    with pytest.raises(IndentureError) as exc_dc:
        DayCountRegistry().get(DayCountConvention.ACT_365F)
    assert exc_dc.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION

    with pytest.raises(IndentureError) as exc_unverified:
        DayCountRegistry().register(Actual365Fixed(has_conformance_vectors=False))
    assert exc_unverified.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION

    wrong_cal = BusinessCalendar(
        calendar_id="WEEKEND_ONLY",
        version="2026.1",
        weekend_days=frozenset({5, 6}),
        holidays=frozenset(),
        is_weekend_only=True,
        description="Synthetic mismatch calendar",
    )
    contract = compile_term_sheet(clone_payload(valid_bullet_termsheet_dict)).contract
    with pytest.raises(IndentureError) as exc_bind:
        compile_schedule(contract, wrong_cal)
    assert exc_bind.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    wrong_version_cal = BusinessCalendar(
        calendar_id="EXAMPLE_INR_CALENDAR",
        version="2099.1",
        weekend_days=frozenset({5, 6}),
        holidays=frozenset(),
        is_weekend_only=False,
        description="Wrong calendar version",
    )
    with pytest.raises(IndentureError) as exc_ver:
        compile_schedule(contract, wrong_version_cal)
    assert exc_ver.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT


@pytest.mark.unit
def test_exact_multiple_long_stubs_and_coupon_date_mismatch_guards(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Exact-multiple LONG_* stubs merge 2 nominal periods; mismatched stub dates fail."""
    cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")

    # 1. Exact-multiple 12-month LONG_INITIAL stub on semiannual bond
    long_init = clone_payload(valid_bullet_termsheet_dict)
    long_init["issue_date"] = "2025-01-15"
    long_init["accrual_start_date"] = "2025-01-15"
    long_init["first_coupon_date"] = "2026-01-15"
    long_init["maturity_date"] = "2027-01-15"
    long_init["schedule"]["stub_rule"] = "LONG_INITIAL"
    long_init["schedule"]["calendar_id"] = "WEEKEND_ONLY"

    s_init = compile_schedule(compile_term_sheet(long_init).contract, cal)
    assert [p.accrual_end for p in s_init.periods] == [
        date(2026, 1, 15),
        date(2026, 7, 15),
        date(2027, 1, 15),
    ]
    assert s_init.periods[0].is_stub is True
    assert s_init.periods[0].nominal_reference_grid == (
        date(2025, 1, 15),
        date(2025, 7, 15),
        date(2026, 1, 15),
    )

    # 2. Exact 1-period bond cannot use LONG_INITIAL
    one_per = clone_payload(long_init)
    one_per["accrual_start_date"] = "2026-07-15"
    one_per["issue_date"] = "2026-07-15"
    one_per["first_coupon_date"] = None
    one_per["settlement"]["settlement_date"] = "2026-08-01"
    with pytest.raises(IndentureError) as exc_1p_li:
        compile_schedule(compile_term_sheet(one_per).contract, cal)
    assert exc_1p_li.value.details[0].code == ErrorCode.INVALID_SCHEDULE_STUB

    # 3. Exact-multiple 12-month LONG_FINAL stub on semiannual FORWARD bond
    long_fin = clone_payload(long_init)
    long_fin["first_coupon_date"] = None
    long_fin["last_coupon_date"] = "2026-01-15"
    long_fin["schedule"]["generation_direction"] = "FORWARD"
    long_fin["schedule"]["stub_rule"] = "LONG_FINAL"

    s_fin = compile_schedule(compile_term_sheet(long_fin).contract, cal)
    assert [p.accrual_start for p in s_fin.periods] == [
        date(2025, 1, 15),
        date(2025, 7, 15),
        date(2026, 1, 15),
    ]
    assert s_fin.periods[-1].is_stub is True
    assert s_fin.periods[-1].nominal_reference_grid == (
        date(2026, 1, 15),
        date(2026, 7, 15),
        date(2027, 1, 15),
    )

    # 4. BACKWARD + SHORT_INITIAL rejects invalid last_coupon_date; FORWARD rejects invalid first
    bad_last_on_stub = clone_payload(valid_bullet_termsheet_dict)
    bad_last_on_stub["accrual_start_date"] = "2025-03-01"
    bad_last_on_stub["issue_date"] = "2025-03-01"
    bad_last_on_stub["last_coupon_date"] = "2029-05-01"
    bad_last_on_stub["schedule"]["stub_rule"] = "SHORT_INITIAL"
    bad_last_on_stub["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    with pytest.raises(IndentureError) as exc_bad_last:
        compile_schedule(compile_term_sheet(bad_last_on_stub).contract, cal)
    assert exc_bad_last.value.details[0].code == ErrorCode.INVALID_SCHEDULE_STUB

    bad_first_on_fwd = clone_payload(valid_bullet_termsheet_dict)
    bad_first_on_fwd["maturity_date"] = "2029-10-15"
    bad_first_on_fwd["first_coupon_date"] = "2025-05-01"
    bad_first_on_fwd["schedule"]["generation_direction"] = "FORWARD"
    bad_first_on_fwd["schedule"]["stub_rule"] = "SHORT_FINAL"
    bad_first_on_fwd["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    with pytest.raises(IndentureError) as exc_bad_first:
        compile_schedule(compile_term_sheet(bad_first_on_fwd).contract, cal)
    assert exc_bad_first.value.details[0].code == ErrorCode.INVALID_SCHEDULE_STUB


@pytest.mark.unit
def test_forward_settlement_boundaries_eom_day_conflict_and_direct_contract_guards(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Cover forward [u_i, p_i) rejection, FOLLOWING maturity, DAY_28+EOM, and direct guards."""
    cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    inr_cal = DEFAULT_CALENDAR_REGISTRY.get("EXAMPLE_INR_CALENDAR", "2026.1")

    # 1. Intermediate FOLLOWING shift: 2028-01-15 (Sat) -> Mon 2028-01-17; settle 2028-01-16 fails
    fwd_shift = clone_payload(valid_bullet_termsheet_dict)
    fwd_shift["settlement"]["settlement_date"] = "2028-01-16"
    with pytest.raises(IndentureError) as exc_fwd_ambig:
        compile_schedule(compile_term_sheet(fwd_shift).contract, inr_cal)
    assert exc_fwd_ambig.value.details[0].code == ErrorCode.AMBIGUOUS_SETTLEMENT_ON_PAYMENT_BOUNDARY

    # 2. Maturity FOLLOWING shift: 2027-01-16 (Sat) -> Mon 2027-01-18; settle 2027-01-16 -> MATURED
    fwd_mat = clone_payload(fwd_shift)
    fwd_mat["maturity_date"] = "2027-01-16"
    fwd_mat["schedule"]["roll_convention"] = "DAY_16"
    fwd_mat["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    fwd_mat["settlement"]["settlement_date"] = "2027-01-16"
    with pytest.raises(IndentureError) as exc_fwd_mat:
        compile_schedule(compile_term_sheet(fwd_mat).contract, cal)
    assert exc_fwd_mat.value.details[0].code == ErrorCode.MATURED_INSTRUMENT

    # 3. DAY_28 conflicts with end_of_month=True on Feb 28 anchor
    feb_conflict = clone_payload(valid_bullet_termsheet_dict)
    feb_conflict["issue_date"] = "2025-02-28"
    feb_conflict["accrual_start_date"] = "2025-02-28"
    feb_conflict["maturity_date"] = "2027-02-28"
    feb_conflict["first_coupon_date"] = None
    feb_conflict["last_coupon_date"] = None
    feb_conflict["settlement"]["settlement_date"] = "2025-03-10"
    feb_conflict["schedule"]["end_of_month"] = True
    feb_conflict["schedule"]["roll_convention"] = "DAY_28"
    with pytest.raises(IndentureError) as exc_feb:
        compile_term_sheet(feb_conflict)
    assert exc_feb.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION

    # 4. Zero-coupon matured raises MATURED_INSTRUMENT
    zcb_mat = clone_payload(valid_zero_coupon_termsheet_dict)
    zcb_mat["settlement"]["trade_date"] = None
    zcb_mat["settlement"]["settlement_lag_business_days"] = None
    zcb_mat["settlement"]["settlement_calendar_id"] = None
    zcb_mat["settlement"]["settlement_date"] = "2027-03-01"
    with pytest.raises(IndentureError) as exc_zcb_mat:
        compile_schedule(compile_term_sheet(zcb_mat).contract, cal)
    assert exc_zcb_mat.value.details[0].code == ErrorCode.MATURED_INSTRUMENT

    # 5. Direct CanonicalBondContract bypassing term-sheet compiler still rejects invalid configs
    base_contract = compile_term_sheet(clone_payload(valid_bullet_termsheet_dict)).contract
    bad_direct = CanonicalBondContract(
        schema_version=base_contract.schema_version,
        instrument_id=base_contract.instrument_id,
        instrument_type=base_contract.instrument_type,
        currency=base_contract.currency,
        face_value_per_unit=base_contract.face_value_per_unit,
        coupon_rate=base_contract.coupon_rate,
        coupon_frequency_per_year=base_contract.coupon_frequency_per_year,
        issue_date=base_contract.issue_date,
        accrual_start_date=base_contract.accrual_start_date,
        first_coupon_date=base_contract.first_coupon_date,
        last_coupon_date=base_contract.last_coupon_date,
        maturity_date=date(2030, 1, 20),
        schedule=ScheduleSpec(
            generation_direction=GenerationDirection.BACKWARD,
            roll_convention="DAY_15",
            end_of_month=False,
            stub_rule=StubRule.NONE,
            business_day_convention=BusinessDayConvention.MODIFIED_FOLLOWING,
            calendar_id="WEEKEND_ONLY",
            calendar_version="2026.1",
        ),
        accrual_day_count=DayCountConvention.ACT_ACT_ICMA,
        settlement=base_contract.settlement,
        yield_convention=base_contract.yield_convention,
        quote=base_contract.quote,
    )
    with pytest.raises(IndentureError) as exc_direct_anchor:
        compile_schedule(bad_direct, cal)
    assert exc_direct_anchor.value.details[0].code == ErrorCode.INVALID_SCHEDULE_STUB
