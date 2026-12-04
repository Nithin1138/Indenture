"""Contractual coupon and principal cash-flow generation engine."""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction

from indenture.cashflows.models import CashFlowEvent, CashFlowLedger, CashFlowType
from indenture.conventions.day_count import (
    DEFAULT_DAY_COUNT_REGISTRY,
    DayCountContext,
    DayCountRegistry,
)
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.enums import InstrumentType
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.numerics.context import (
    DEFAULT_DECIMAL_POLICY,
    DecimalPolicy,
    build_decimal_context,
    extract_arithmetic_flags,
    fraction_to_policy_decimal,
)
from indenture.schedule.models import BondSchedule


def generate_cash_flows(
    contract: CanonicalBondContract,
    schedule: BondSchedule,
    *,
    day_count_registry: DayCountRegistry = DEFAULT_DAY_COUNT_REGISTRY,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> CashFlowLedger:
    """Generate deterministic contractual coupon and principal events from ``schedule``."""
    if contract.instrument_id != schedule.instrument_id:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="schedule.instrument_id",
                    message=(
                        f"Schedule instrument_id {schedule.instrument_id!r} does not match "
                        f"contract instrument_id {contract.instrument_id!r}."
                    ),
                    remediation="Pass the BondSchedule compiled for the same contract.",
                )
            ]
        )

    ctx = build_decimal_context(policy)
    face = contract.face_value_per_unit
    rate = contract.coupon_rate
    if not face.is_finite() or face <= Decimal("0"):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="face_value_per_unit",
                    message="face_value_per_unit must be finite and strictly positive (> 0).",
                    remediation="Supply positive contractual face value.",
                )
            ]
        )
    if not rate.is_finite() or rate < Decimal("0"):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="coupon_rate",
                    message="coupon_rate must be finite and non-negative (>= 0).",
                    remediation="Supply non-negative coupon rate.",
                )
            ]
        )
    hundred = Decimal("100")

    if contract.instrument_type == InstrumentType.ZERO_COUPON:
        if rate != Decimal("0"):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="coupon_rate",
                        message="ZERO_COUPON instrument requires coupon_rate == 0.",
                        remediation="Set coupon_rate='0' for zero-coupon bonds.",
                    )
                ]
            )
        if (
            schedule.periods
            or len(schedule.adjusted_payment_dates) != 1
            or schedule.unadjusted_dates != (contract.accrual_start_date, contract.maturity_date)
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_SCHEDULE_STUB,
                        field_path="schedule",
                        message=(
                            "ZERO_COUPON schedule must align with accrual_start_date/maturity_date "
                            "and have one maturity payment date."
                        ),
                        remediation="Compile schedule directly from the ZERO_COUPON contract.",
                    )
                ]
            )
        p_mat = schedule.adjusted_payment_dates[0]
        event = CashFlowEvent(
            event_index=1,
            period_index=1,
            flow_type=CashFlowType.PRINCIPAL,
            accrual_start=contract.accrual_start_date,
            accrual_end=contract.maturity_date,
            payment_date=p_mat,
            accrual_fraction=Decimal("0"),
            accrual_fraction_numerator=0,
            accrual_fraction_denominator=1,
            nominal_reference_grid=(),
            coupon_per_100=Decimal("0"),
            principal_per_100=hundred,
            total_per_100=hundred,
            coupon_amount=Decimal("0"),
            principal_amount=face,
            total_amount=face,
        )
        events: tuple[CashFlowEvent, ...] = (event,)
        remaining: tuple[CashFlowEvent, ...] = (
            (event,) if event.payment_date > schedule.settlement_date else ()
        )
        return CashFlowLedger(
            instrument_id=contract.instrument_id,
            instrument_type=contract.instrument_type,
            currency=contract.currency,
            face_value_per_unit=face,
            coupon_rate=rate,
            settlement_date=schedule.settlement_date,
            accrual_day_count=contract.accrual_day_count,
            events=events,
            remaining_events=remaining,
            total_coupon_per_100=Decimal("0"),
            total_principal_per_100=hundred,
            total_coupon_amount=Decimal("0"),
            total_principal_amount=face,
            decimal_policy=policy,
            arithmetic_flags=extract_arithmetic_flags(ctx),
        )

    if not schedule.periods:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="schedule.periods",
                    message="FIXED_RATE_BULLET schedule requires at least one coupon period.",
                    remediation="Compile schedule from a valid coupon bond contract.",
                )
            ]
        )

    if contract.coupon_frequency_per_year not in {1, 2, 4, 12}:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM,
                    field_path="coupon_frequency_per_year",
                    message="Coupon bond requires coupon_frequency_per_year in {1, 2, 4, 12}.",
                    remediation="Supply supported coupon frequency.",
                )
            ]
        )

    dc_impl = day_count_registry.get(contract.accrual_day_count)
    f_ratio = Fraction(face)
    c_ratio = Fraction(rate)
    hundred_ratio = Fraction(100, 1)

    raw_events: list[CashFlowEvent] = []
    num_periods = len(schedule.periods)
    actual_indices = [p.period_index for p in schedule.periods]
    if actual_indices != list(range(1, num_periods + 1)):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="schedule.periods",
                    message="Schedule periods must be strictly ordered and indexed 1..N.",
                    remediation="Supply a contiguous ordered BondSchedule.",
                )
            ]
        )
    if (
        schedule.periods[0].accrual_start != contract.accrual_start_date
        or schedule.periods[-1].accrual_end != contract.maturity_date
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="schedule.periods",
                    message="Schedule accrual boundaries do not align with contract dates.",
                    remediation="Compile schedule directly from the canonical contract.",
                )
            ]
        )
    for idx in range(num_periods):
        curr = schedule.periods[idx]
        if curr.accrual_start >= curr.accrual_end or (
            idx + 1 < num_periods and curr.accrual_end != schedule.periods[idx + 1].accrual_start
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_SCHEDULE_STUB,
                        field_path="schedule.periods",
                        message=(
                            "Schedule periods must be contiguous with accrual_start < accrual_end."
                        ),
                        remediation="Compile schedule directly via compile_schedule.",
                    )
                ]
            )

    for period in schedule.periods:
        dc_ctx = DayCountContext(
            end_of_month=contract.schedule.end_of_month,
            frequency=contract.coupon_frequency_per_year,
            reference_grid=period.nominal_reference_grid,
        )
        dc_res = dc_impl.fraction(
            period.accrual_start,
            period.accrual_end,
            dc_ctx,
            decimal_prec=policy.prec,
        )
        alpha_exact = Fraction(dc_res.exact_numerator, dc_res.exact_denominator)
        alpha_dec = fraction_to_policy_decimal(alpha_exact, ctx)

        coupon_per_100 = fraction_to_policy_decimal(hundred_ratio * c_ratio * alpha_exact, ctx)
        coupon_amt = fraction_to_policy_decimal(f_ratio * c_ratio * alpha_exact, ctx)

        is_final = period.period_index == num_periods
        if is_final:
            flow_type = CashFlowType.COUPON_AND_PRINCIPAL
            principal_per_100 = hundred
            principal_amt = face
        else:
            flow_type = CashFlowType.COUPON
            principal_per_100 = Decimal("0")
            principal_amt = Decimal("0")

        total_per_100 = ctx.add(coupon_per_100, principal_per_100)
        total_amt = ctx.add(coupon_amt, principal_amt)

        raw_events.append(
            CashFlowEvent(
                event_index=0,
                period_index=period.period_index,
                flow_type=flow_type,
                accrual_start=period.accrual_start,
                accrual_end=period.accrual_end,
                payment_date=period.payment_date,
                accrual_fraction=alpha_dec,
                accrual_fraction_numerator=dc_res.exact_numerator,
                accrual_fraction_denominator=dc_res.exact_denominator,
                nominal_reference_grid=period.nominal_reference_grid,
                coupon_per_100=coupon_per_100,
                principal_per_100=principal_per_100,
                total_per_100=total_per_100,
                coupon_amount=coupon_amt,
                principal_amount=principal_amt,
                total_amount=total_amt,
            )
        )

    sorted_raw = sorted(
        raw_events,
        key=lambda e: (e.payment_date, e.period_index, e.flow_type.value),
    )
    events = tuple(
        CashFlowEvent(
            event_index=idx,
            period_index=e.period_index,
            flow_type=e.flow_type,
            accrual_start=e.accrual_start,
            accrual_end=e.accrual_end,
            payment_date=e.payment_date,
            accrual_fraction=e.accrual_fraction,
            accrual_fraction_numerator=e.accrual_fraction_numerator,
            accrual_fraction_denominator=e.accrual_fraction_denominator,
            nominal_reference_grid=e.nominal_reference_grid,
            coupon_per_100=e.coupon_per_100,
            principal_per_100=e.principal_per_100,
            total_per_100=e.total_per_100,
            coupon_amount=e.coupon_amount,
            principal_amount=e.principal_amount,
            total_amount=e.total_amount,
        )
        for idx, e in enumerate(sorted_raw, start=1)
    )
    remaining = tuple(e for e in events if e.payment_date > schedule.settlement_date)

    total_coupon_per_100 = Decimal("0")
    total_principal_per_100 = Decimal("0")
    total_coupon_amount = Decimal("0")
    total_principal_amount = Decimal("0")
    for e in events:
        total_coupon_per_100 = ctx.add(total_coupon_per_100, e.coupon_per_100)
        total_principal_per_100 = ctx.add(total_principal_per_100, e.principal_per_100)
        total_coupon_amount = ctx.add(total_coupon_amount, e.coupon_amount)
        total_principal_amount = ctx.add(total_principal_amount, e.principal_amount)

    return CashFlowLedger(
        instrument_id=contract.instrument_id,
        instrument_type=contract.instrument_type,
        currency=contract.currency,
        face_value_per_unit=face,
        coupon_rate=rate,
        settlement_date=schedule.settlement_date,
        accrual_day_count=contract.accrual_day_count,
        events=events,
        remaining_events=remaining,
        total_coupon_per_100=total_coupon_per_100,
        total_principal_per_100=total_principal_per_100,
        total_coupon_amount=total_coupon_amount,
        total_principal_amount=total_principal_amount,
        decimal_policy=policy,
        arithmetic_flags=extract_arithmetic_flags(ctx),
    )
