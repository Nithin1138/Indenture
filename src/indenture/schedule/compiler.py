"""Schedule compiler for regular, EOM, forward/backward, and stub bond structures."""

from __future__ import annotations

import calendar as std_calendar
from datetime import date

from indenture.conventions.calendars import (
    BusinessCalendar,
    adjust_date,
    resolve_settlement_date,
)
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.enums import (
    GenerationDirection,
    InstrumentType,
    StubRule,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.schedule.models import BondSchedule, CouponPeriod

MAX_SCHEDULE_PERIODS = 2_400


def _add_months_roll(
    anchor: date,
    delta_months: int,
    roll_day: int | None,
    eom: bool,
) -> date:
    total_months = (anchor.year * 12 + (anchor.month - 1)) + delta_months
    target_year, target_month_zero = divmod(total_months, 12)
    target_month = target_month_zero + 1
    if target_year < 1 or target_year > 9999:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="maturity_date",
                    message=(
                        f"Schedule period generation crossed ISO calendar bounds "
                        f"(year={target_year})."
                    ),
                    remediation=(
                        "Ensure bond accrual_start_date and maturity_date remain bounded."
                    ),
                )
            ]
        )
    max_day = std_calendar.monthrange(target_year, target_month)[1]
    target_day = max_day if eom or roll_day is None else min(roll_day, max_day)
    return date(target_year, target_month, target_day)


def _validate_calendar_binding(
    contract: CanonicalBondContract,
    schedule_calendar: BusinessCalendar,
) -> None:
    if schedule_calendar.calendar_id != contract.schedule.calendar_id:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                    field_path="schedule.calendar_id",
                    message=(
                        f"Provided calendar {schedule_calendar.calendar_id!r} does not match "
                        f"contract schedule.calendar_id {contract.schedule.calendar_id!r}."
                    ),
                    remediation="Pass the exact BusinessCalendar matching the contract.",
                )
            ]
        )
    if schedule_calendar.version != contract.schedule.calendar_version:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                    field_path="schedule.calendar_version",
                    message=(
                        f"Provided calendar version {schedule_calendar.version!r} does not match "
                        f"contract schedule.calendar_version "
                        f"{contract.schedule.calendar_version!r}."
                    ),
                    remediation="Pass the exact calendar version pinned in the contract.",
                )
            ]
        )


def _generate_backward_unadjusted(
    contract: CanonicalBondContract,
    step_months: int,
    roll_day: int | None,
    eom: bool,
) -> tuple[list[date], list[date], bool]:
    anchor = contract.maturity_date
    d_start = contract.accrual_start_date
    reg_desc: list[date] = [anchor]
    step = 1
    while reg_desc[-1] > d_start:
        if len(reg_desc) > MAX_SCHEDULE_PERIODS + 2:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_SCHEDULE_STUB,
                        field_path="maturity_date",
                        message=(
                            f"Schedule exceeds maximum supported {MAX_SCHEDULE_PERIODS} periods."
                        ),
                        remediation="Reduce bond tenor or coupon frequency to <= 2400 periods.",
                    )
                ]
            )
        reg_desc.append(_add_months_roll(anchor, -step * step_months, roll_day, eom))
        step += 1

    reg_dates = list(reversed(reg_desc))
    stub_rule = contract.schedule.stub_rule

    if reg_dates[0] == d_start:
        if stub_rule == StubRule.LONG_INITIAL:
            if len(reg_dates) < 3:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_SCHEDULE_STUB,
                            field_path="schedule.stub_rule",
                            message=("LONG_INITIAL requires total tenor > 1 full regular period."),
                            remediation="Use NONE/SHORT_INITIAL or extend maturity_date.",
                        )
                    ]
                )
            unadjusted = [d_start, *reg_dates[2:]]
            has_initial_stub = True
        else:
            unadjusted = list(reg_dates)
            has_initial_stub = False
    else:
        if stub_rule == StubRule.NONE:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_SCHEDULE_STUB,
                        field_path="schedule.stub_rule",
                        message=(
                            f"Schedule dates do not divide evenly into {step_months}-month "
                            "periods under stub_rule='NONE'."
                        ),
                        remediation="Use SHORT_INITIAL/LONG_INITIAL or align dates.",
                        value_preview=d_start.isoformat(),
                    )
                ]
            )
        if stub_rule == StubRule.SHORT_INITIAL:
            unadjusted = [d_start, *reg_dates[1:]]
            has_initial_stub = True
        elif stub_rule == StubRule.LONG_INITIAL:
            if len(reg_dates) < 3:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_SCHEDULE_STUB,
                            field_path="schedule.stub_rule",
                            message=("LONG_INITIAL requires total tenor >= 1 full regular period."),
                            remediation="Use SHORT_INITIAL or extend maturity_date.",
                        )
                    ]
                )
            unadjusted = [d_start, *reg_dates[2:]]
            has_initial_stub = True
        else:  # pragma: no cover - compiler rejects non-backward stub rules earlier
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_SCHEDULE_STUB,
                        field_path="schedule.stub_rule",
                        message=f"Unsupported stub_rule {stub_rule.value} for BACKWARD.",
                        remediation="Use NONE, SHORT_INITIAL, or LONG_INITIAL.",
                    )
                ]
            )

    if contract.first_coupon_date is not None and contract.first_coupon_date != unadjusted[1]:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="first_coupon_date",
                    message=(
                        f"first_coupon_date {contract.first_coupon_date.isoformat()} does not "
                        f"match generated boundary {unadjusted[1].isoformat()}."
                    ),
                    remediation="Align first_coupon_date with the schedule stub/roll rule.",
                )
            ]
        )
    if contract.last_coupon_date is not None and (
        len(unadjusted) < 3 or contract.last_coupon_date != unadjusted[-2]
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="last_coupon_date",
                    message=(
                        "last_coupon_date does not match penultimate generated schedule boundary."
                    ),
                    remediation="Align last_coupon_date with the schedule stub/roll rule.",
                )
            ]
        )

    return unadjusted, reg_dates, has_initial_stub


def _generate_forward_unadjusted(
    contract: CanonicalBondContract,
    step_months: int,
    roll_day: int | None,
    eom: bool,
) -> tuple[list[date], list[date], bool]:
    anchor = contract.accrual_start_date
    d_end = contract.maturity_date
    reg_dates: list[date] = [anchor]
    step = 1
    while reg_dates[-1] < d_end:
        if len(reg_dates) > MAX_SCHEDULE_PERIODS + 2:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_SCHEDULE_STUB,
                        field_path="maturity_date",
                        message=(
                            f"Schedule exceeds maximum supported {MAX_SCHEDULE_PERIODS} periods."
                        ),
                        remediation="Reduce bond tenor or coupon frequency to <= 2400 periods.",
                    )
                ]
            )
        reg_dates.append(_add_months_roll(anchor, step * step_months, roll_day, eom))
        step += 1

    stub_rule = contract.schedule.stub_rule
    if reg_dates[-1] == d_end:
        if stub_rule == StubRule.LONG_FINAL:
            if len(reg_dates) < 3:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_SCHEDULE_STUB,
                            field_path="schedule.stub_rule",
                            message="LONG_FINAL requires total tenor > 1 full regular period.",
                            remediation="Use NONE/SHORT_FINAL or extend maturity_date.",
                        )
                    ]
                )
            unadjusted = [*reg_dates[:-2], d_end]
            has_final_stub = True
        else:
            unadjusted = list(reg_dates)
            has_final_stub = False
    else:
        if stub_rule == StubRule.NONE:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_SCHEDULE_STUB,
                        field_path="schedule.stub_rule",
                        message=(
                            f"Schedule dates do not divide evenly into {step_months}-month "
                            "periods under stub_rule='NONE'."
                        ),
                        remediation="Use SHORT_FINAL/LONG_FINAL or align dates.",
                        value_preview=d_end.isoformat(),
                    )
                ]
            )
        if stub_rule == StubRule.SHORT_FINAL:
            unadjusted = [*reg_dates[:-1], d_end]
            has_final_stub = True
        elif stub_rule == StubRule.LONG_FINAL:
            if len(reg_dates) < 3:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_SCHEDULE_STUB,
                            field_path="schedule.stub_rule",
                            message="LONG_FINAL requires total tenor >= 1 full regular period.",
                            remediation="Use SHORT_FINAL or extend maturity_date.",
                        )
                    ]
                )
            unadjusted = [*reg_dates[:-2], d_end]
            has_final_stub = True
        else:  # pragma: no cover - compiler rejects non-forward stub rules earlier
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_SCHEDULE_STUB,
                        field_path="schedule.stub_rule",
                        message=f"Unsupported stub_rule {stub_rule.value} for FORWARD.",
                        remediation="Use NONE, SHORT_FINAL, or LONG_FINAL.",
                    )
                ]
            )

    if contract.last_coupon_date is not None and contract.last_coupon_date != unadjusted[-2]:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="last_coupon_date",
                    message=(
                        f"last_coupon_date {contract.last_coupon_date.isoformat()} does not "
                        f"match generated boundary {unadjusted[-2].isoformat()}."
                    ),
                    remediation="Align last_coupon_date with the schedule stub/roll rule.",
                )
            ]
        )
    if contract.first_coupon_date is not None and contract.first_coupon_date != unadjusted[1]:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="first_coupon_date",
                    message="first_coupon_date does not match first generated schedule boundary.",
                    remediation="Align first_coupon_date with the schedule stub/roll rule.",
                )
            ]
        )

    return unadjusted, reg_dates, has_final_stub


def _validate_direct_contract_schedule(contract: CanonicalBondContract) -> int | None:
    if contract.accrual_start_date >= contract.maturity_date:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_DATE_ORDER,
                    field_path="accrual_start_date",
                    message="accrual_start_date must be strictly before maturity_date.",
                    remediation="Ensure accrual_start_date < maturity_date.",
                )
            ]
        )

    if contract.schedule.generation_direction == GenerationDirection.BACKWARD and (
        contract.schedule.stub_rule in {StubRule.SHORT_FINAL, StubRule.LONG_FINAL}
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="schedule.stub_rule",
                    message=(
                        f"stub_rule={contract.schedule.stub_rule.value} requires FORWARD "
                        "generation."
                    ),
                    remediation="Use NONE/SHORT_INITIAL/LONG_INITIAL with BACKWARD.",
                )
            ]
        )
    if contract.schedule.generation_direction == GenerationDirection.FORWARD and (
        contract.schedule.stub_rule in {StubRule.SHORT_INITIAL, StubRule.LONG_INITIAL}
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="schedule.stub_rule",
                    message=(
                        f"stub_rule={contract.schedule.stub_rule.value} requires BACKWARD "
                        "generation."
                    ),
                    remediation="Use NONE/SHORT_FINAL/LONG_FINAL with FORWARD.",
                )
            ]
        )

    anchor = (
        contract.maturity_date
        if contract.schedule.generation_direction == GenerationDirection.BACKWARD
        else contract.accrual_start_date
    )
    eom = contract.schedule.end_of_month
    roll_norm = contract.schedule.roll_convention.strip().upper()
    if eom:
        anchor_last = std_calendar.monthrange(anchor.year, anchor.month)[1]
        if anchor.day != anchor_last:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_EOM_ANCHOR,
                        field_path="schedule.end_of_month",
                        message=(
                            f"end_of_month=true requires schedule anchor {anchor.isoformat()} "
                            "to be the last day of its month."
                        ),
                        remediation="Set end_of_month=false or align anchor date to month-end.",
                        value_preview=anchor.isoformat(),
                    )
                ]
            )
        if roll_norm not in {"EOM", "DAY_31"}:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION,
                        field_path="schedule.roll_convention",
                        message=(
                            f"roll_convention={roll_norm!r} conflicts with end_of_month=true."
                        ),
                        remediation="Use roll_convention='EOM' when end_of_month=true.",
                        value_preview=roll_norm,
                    )
                ]
            )
        return None

    if not (
        roll_norm.startswith("DAY_")
        and len(roll_norm) == 6
        and roll_norm[4:].isascii()
        and roll_norm[4:].isdigit()
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION,
                    field_path="schedule.roll_convention",
                    message=(
                        f"Unsupported roll_convention {contract.schedule.roll_convention!r} "
                        "for end_of_month=false."
                    ),
                    remediation="Supply roll_convention='DAY_DD' in DAY_01..DAY_31.",
                    value_preview=contract.schedule.roll_convention,
                )
            ]
        )
    roll_day = int(roll_norm[4:])
    if roll_day < 1 or roll_day > 31:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION,
                    field_path="schedule.roll_convention",
                    message=f"Out-of-range day in roll_convention {roll_norm!r}.",
                    remediation="Supply roll_convention in DAY_01..DAY_31.",
                    value_preview=roll_norm,
                )
            ]
        )
    expected_day = min(roll_day, std_calendar.monthrange(anchor.year, anchor.month)[1])
    if expected_day != anchor.day:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="schedule.roll_convention",
                    message=(
                        f"roll_convention={roll_norm!r} does not match schedule anchor "
                        f"{anchor.isoformat()}."
                    ),
                    remediation="Align roll_convention with the schedule anchor day.",
                    value_preview=roll_norm,
                )
            ]
        )
    return roll_day


def compile_schedule(
    contract: CanonicalBondContract,
    schedule_calendar: BusinessCalendar,
    settlement_calendar: BusinessCalendar | None = None,
) -> BondSchedule:
    """Compile unadjusted accrual periods, adjusted payment dates, and settlement date."""
    roll_day = _validate_direct_contract_schedule(contract)
    _validate_calendar_binding(contract, schedule_calendar)
    settlement_date = resolve_settlement_date(contract.settlement, settlement_calendar)

    if settlement_date < contract.accrual_start_date:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_DATE_ORDER,
                    field_path="settlement",
                    message=(
                        f"Resolved settlement_date {settlement_date.isoformat()} precedes "
                        f"accrual_start_date {contract.accrual_start_date.isoformat()}."
                    ),
                    remediation="Ensure settlement_date >= accrual_start_date.",
                    value_preview=settlement_date.isoformat(),
                )
            ]
        )
    if (
        contract.settlement.trade_date is not None
        and settlement_date < contract.settlement.trade_date
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_DATE_ORDER,
                    field_path="settlement",
                    message="Resolved settlement_date precedes trade_date.",
                    remediation="Ensure trade_date <= settlement_date.",
                    value_preview=settlement_date.isoformat(),
                )
            ]
        )

    bdc = contract.schedule.business_day_convention

    if contract.instrument_type == InstrumentType.ZERO_COUPON:
        p_mat = adjust_date(contract.maturity_date, bdc, schedule_calendar)
        if settlement_date >= min(contract.maturity_date, p_mat):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.MATURED_INSTRUMENT,
                        field_path="settlement",
                        message=(
                            f"Settlement date {settlement_date.isoformat()} is on or after "
                            "contractual maturity/payment date."
                        ),
                        remediation="Supply a settlement_date strictly before maturity.",
                        value_preview=settlement_date.isoformat(),
                    )
                ]
            )
        return BondSchedule(
            instrument_id=contract.instrument_id,
            periods=(),
            unadjusted_dates=(contract.accrual_start_date, contract.maturity_date),
            adjusted_payment_dates=(p_mat,),
            full_reference_grid=(),
            settlement_date=settlement_date,
            calendar_id=schedule_calendar.calendar_id,
            calendar_version=schedule_calendar.version,
            is_weekend_only_calendar=schedule_calendar.is_weekend_only,
        )

    freq = contract.coupon_frequency_per_year
    if freq is None or freq not in {1, 2, 4, 12}:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM,
                    field_path="coupon_frequency_per_year",
                    message=(
                        "Coupon frequency in {1, 2, 4, 12} is required for coupon bond schedules."
                    ),
                    remediation="Provide coupon_frequency_per_year in {1, 2, 4, 12}.",
                    value_preview=str(freq),
                )
            ]
        )

    step_months = 12 // freq
    eom = contract.schedule.end_of_month
    span_months = (contract.maturity_date.year * 12 + contract.maturity_date.month) - (
        contract.accrual_start_date.year * 12 + contract.accrual_start_date.month
    )
    if span_months > (MAX_SCHEDULE_PERIODS + 3) * step_months:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="maturity_date",
                    message=(f"Schedule exceeds maximum supported {MAX_SCHEDULE_PERIODS} periods."),
                    remediation="Reduce bond tenor or coupon frequency to <= 2400 periods.",
                )
            ]
        )

    if contract.schedule.generation_direction == GenerationDirection.BACKWARD:
        unadjusted, reg_dates, has_initial_stub = _generate_backward_unadjusted(
            contract, step_months, roll_day, eom
        )
        has_final_stub = False
    else:
        unadjusted, reg_dates, has_final_stub = _generate_forward_unadjusted(
            contract, step_months, roll_day, eom
        )
        has_initial_stub = False

    # Check strict ascending uniqueness of unadjusted dates
    if len(unadjusted) < 2 or any(
        unadjusted[i] >= unadjusted[i + 1] for i in range(len(unadjusted) - 1)
    ):
        raise IndentureError(  # pragma: no cover - defensive schedule invariant
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="schedule",
                    message="Generated schedule contains non-increasing or duplicate dates.",
                    remediation="Verify contract dates and roll parameters.",
                )
            ]
        )

    periods: list[CouponPeriod] = []
    adjusted_payments: list[date] = []
    num_periods = len(unadjusted) - 1
    if num_periods > MAX_SCHEDULE_PERIODS:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="maturity_date",
                    message=(f"Schedule exceeds maximum supported {MAX_SCHEDULE_PERIODS} periods."),
                    remediation="Reduce bond tenor or coupon frequency to <= 2400 periods.",
                )
            ]
        )

    for idx in range(num_periods):
        u_start = unadjusted[idx]
        u_end = unadjusted[idx + 1]
        p_date = adjust_date(u_end, bdc, schedule_calendar)
        is_stub = (idx == 0 and has_initial_stub) or (idx == num_periods - 1 and has_final_stub)

        if idx == 0 and has_initial_stub:
            ref_grid = tuple(d for d in reg_dates if d <= u_end)
        elif idx == num_periods - 1 and has_final_stub:
            ref_grid = tuple(d for d in reg_dates if d >= u_start)
        else:
            ref_grid = (u_start, u_end)

        periods.append(
            CouponPeriod(
                period_index=idx + 1,
                accrual_start=u_start,
                accrual_end=u_end,
                payment_date=p_date,
                is_stub=is_stub,
                nominal_reference_grid=ref_grid,
            )
        )
        adjusted_payments.append(p_date)

    # Maturity precedence check (highest boundary precedence)
    last_period = periods[-1]
    if settlement_date >= min(last_period.accrual_end, last_period.payment_date):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MATURED_INSTRUMENT,
                    field_path="settlement",
                    message=(
                        f"Settlement date {settlement_date.isoformat()} is on or after "
                        "final maturity/payment boundary."
                    ),
                    remediation="Supply a settlement_date strictly before maturity.",
                    value_preview=settlement_date.isoformat(),
                )
            ]
        )

    # Symmetric intermediate coupon payment-boundary check
    for period in periods[:-1]:
        u_end = period.accrual_end
        p_date = period.payment_date
        if (u_end <= settlement_date < p_date) or (p_date <= settlement_date < u_end):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.AMBIGUOUS_SETTLEMENT_ON_PAYMENT_BOUNDARY,
                        field_path="settlement",
                        message=(
                            f"Settlement date {settlement_date.isoformat()} falls between "
                            f"unadjusted coupon date {u_end.isoformat()} and adjusted payment "
                            f"date {p_date.isoformat()} on period {period.period_index}."
                        ),
                        remediation=(
                            "Select a settlement date outside the [accrual_end, payment_date) "
                            "or [payment_date, accrual_end) boundary."
                        ),
                        value_preview=settlement_date.isoformat(),
                    )
                ]
            )

    return BondSchedule(
        instrument_id=contract.instrument_id,
        periods=tuple(periods),
        unadjusted_dates=tuple(unadjusted),
        adjusted_payment_dates=tuple(adjusted_payments),
        full_reference_grid=tuple(reg_dates),
        settlement_date=settlement_date,
        calendar_id=schedule_calendar.calendar_id,
        calendar_version=schedule_calendar.version,
        is_weekend_only_calendar=schedule_calendar.is_weekend_only,
    )
