"""Shared validated pricing kernel for valuation, yield solving, and risk sensitivities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Context, Decimal, Overflow
from fractions import Fraction

from indenture.cashflows.models import CashFlowEvent, CashFlowLedger
from indenture.conventions.day_count import (
    DayCountContext,
    DayCountRegistry,
    DayCountSpec,
)
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.enums import (
    DayCountConvention,
    DiscountDateBasis,
    InstrumentType,
    YieldCompoundingMethod,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.numerics.context import (
    DecimalPolicy,
    build_decimal_context,
    fraction_to_policy_decimal,
)
from indenture.pricing.models import AccruedInterestResult
from indenture.schedule.models import BondSchedule

SUPPORTED_COMPOUNDING_FREQUENCIES = frozenset({1, 2, 4, 12})


@dataclass(frozen=True, slots=True)
class PreparedFlow:
    """Remaining contractual cash flow paired with precomputed exact discount times."""

    event: CashFlowEvent
    target_date: date
    tau_exact: Fraction
    tau_dec: Decimal
    tau_numerator: int
    tau_denominator: int
    exp_dec: Decimal


@dataclass(frozen=True, slots=True)
class PreparedValuationContext:
    """Validated immutable inputs and precomputed time grid shared across pricing and risk."""

    contract: CanonicalBondContract
    schedule: BondSchedule
    ledger: CashFlowLedger
    compounding_frequency: int
    accrued_interest: AccruedInterestResult
    flows: tuple[PreparedFlow, ...]
    weighted_discount_time_exact: Fraction
    ctx: Context
    policy: DecimalPolicy


@dataclass(frozen=True, slots=True)
class DiscountEvaluation:
    """Dirty price per 100 and yield derivatives together with per-flow DF/PV tuples."""

    dirty_price_per_100: Decimal
    dirty_consideration: Decimal
    first_derivative_per_100: Decimal
    second_derivative_per_100: Decimal
    weighted_pv_sum_per_100: Decimal
    discount_factors: tuple[Decimal, ...]
    pvs_per_100: tuple[Decimal, ...]
    pvs_amount: tuple[Decimal, ...]


def compute_accrued_interest_with_ctx(
    contract: CanonicalBondContract,
    schedule: BondSchedule,
    ctx: Context,
    accrual_dc: DayCountSpec,
    policy: DecimalPolicy,
) -> AccruedInterestResult:
    """Compute cum-coupon accrued interest on contractual face and per-100 face."""
    if contract.instrument_type == InstrumentType.ZERO_COUPON:
        return AccruedInterestResult(
            accrued_period_index=None,
            accrual_start_date=contract.accrual_start_date,
            accrual_end_date=contract.maturity_date,
            settlement_date=schedule.settlement_date,
            accrual_fraction=Decimal("0"),
            accrual_fraction_numerator=0,
            accrual_fraction_denominator=1,
            accrued_interest_per_100=Decimal("0"),
            accrued_interest_amount=Decimal("0"),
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
    if schedule.settlement_date < schedule.periods[0].accrual_start:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_DATE_ORDER,
                    field_path="settlement.settlement_date",
                    message="settlement_date precedes schedule first accrual_start date.",
                    remediation="Supply a settlement_date on or after accrual_start_date.",
                    value_preview=schedule.settlement_date.isoformat(),
                )
            ]
        )
    if schedule.settlement_date >= min(
        schedule.periods[-1].accrual_end,
        schedule.periods[-1].payment_date,
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MATURED_INSTRUMENT,
                    field_path="settlement.settlement_date",
                    message=(
                        f"Settlement date {schedule.settlement_date.isoformat()} is on or after "
                        "final accrual_end / maturity date."
                    ),
                    remediation="Supply a settlement date strictly within [u_0, u_N).",
                    value_preview=schedule.settlement_date.isoformat(),
                )
            ]
        )

    matching = [
        p for p in schedule.periods if p.accrual_start <= schedule.settlement_date < p.accrual_end
    ]
    if len(matching) != 1:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="schedule.periods",
                    message="Schedule periods fail to partition [u_0, u_N) uniquely.",
                    remediation="Compile schedule directly via compile_schedule.",
                )
            ]
        )

    period = matching[0]
    ai_ctx = DayCountContext(
        end_of_month=contract.schedule.end_of_month,
        frequency=contract.coupon_frequency_per_year,
        reference_grid=period.nominal_reference_grid,
    )
    ai_res = accrual_dc.fraction(
        period.accrual_start,
        schedule.settlement_date,
        ai_ctx,
        decimal_prec=policy.prec,
    )
    ai_exact = Fraction(ai_res.exact_numerator, ai_res.exact_denominator)
    alpha_dec = fraction_to_policy_decimal(ai_exact, ctx)

    c_ratio = Fraction(contract.coupon_rate)
    f_ratio = Fraction(contract.face_value_per_unit)
    ai_per_100 = fraction_to_policy_decimal(Fraction(100, 1) * c_ratio * ai_exact, ctx)
    ai_amount = fraction_to_policy_decimal(f_ratio * c_ratio * ai_exact, ctx)

    return AccruedInterestResult(
        accrued_period_index=period.period_index,
        accrual_start_date=period.accrual_start,
        accrual_end_date=period.accrual_end,
        settlement_date=schedule.settlement_date,
        accrual_fraction=alpha_dec,
        accrual_fraction_numerator=ai_res.exact_numerator,
        accrual_fraction_denominator=ai_res.exact_denominator,
        accrued_interest_per_100=ai_per_100,
        accrued_interest_amount=ai_amount,
    )


def prepare_valuation_context(
    contract: CanonicalBondContract,
    schedule: BondSchedule,
    ledger: CashFlowLedger,
    *,
    day_count_registry: DayCountRegistry,
    policy: DecimalPolicy,
) -> PreparedValuationContext:
    """Validate cross-artifact alignment and precompute per-flow discount times."""
    if (
        contract.instrument_id != schedule.instrument_id
        or contract.instrument_id != ledger.instrument_id
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="instrument_id",
                    message="Contract, schedule, and cash-flow ledger instrument IDs must match.",
                    remediation="Compile all artifacts from the same CanonicalBondContract.",
                )
            ]
        )
    if ledger.settlement_date != schedule.settlement_date:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_DATE_ORDER,
                    field_path="settlement_date",
                    message="Cash-flow ledger settlement_date disagrees with schedule.",
                    remediation="Regenerate CashFlowLedger from the current BondSchedule.",
                )
            ]
        )
    if (
        ledger.instrument_type != contract.instrument_type
        or ledger.currency != contract.currency
        or ledger.face_value_per_unit != contract.face_value_per_unit
        or ledger.coupon_rate != contract.coupon_rate
        or ledger.accrual_day_count != contract.accrual_day_count
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="ledger",
                    message="Cash-flow ledger contractual terms disagree with contract.",
                    remediation="Regenerate CashFlowLedger from the current CanonicalBondContract.",
                )
            ]
        )

    yc = contract.yield_convention
    if yc.method != YieldCompoundingMethod.NOMINAL_PERIODIC:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION,
                    field_path="yield_convention.method",
                    message=f"Unsupported yield compounding method {yc.method.value}.",
                    remediation="Use NOMINAL_PERIODIC.",
                    value_preview=yc.method.value,
                )
            ]
        )
    m_y = yc.compounding_frequency_per_year
    if m_y not in SUPPORTED_COMPOUNDING_FREQUENCIES:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                    field_path="yield_convention.compounding_frequency_per_year",
                    message=f"Unsupported compounding frequency {m_y}.",
                    remediation="Supply compounding_frequency_per_year in {1, 2, 4, 12}.",
                    value_preview=str(m_y),
                )
            ]
        )

    if yc.time_basis == DayCountConvention.ACT_ACT_ICMA:
        if contract.instrument_type == InstrumentType.ZERO_COUPON:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                        field_path="yield_convention.time_basis",
                        message=(
                            "ACT_ACT_ICMA yield discounting is unsupported for zero-coupon bonds "
                            "without a contractual coupon reference schedule."
                        ),
                        remediation="Use a period-independent time_basis (e.g., ACT_365F).",
                    )
                ]
            )
        if m_y != contract.coupon_frequency_per_year:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                        field_path="yield_convention.compounding_frequency_per_year",
                        message=(
                            f"ACT_ACT_ICMA yield discounting requires compounding frequency "
                            f"({m_y}) to match coupon frequency "
                            f"({contract.coupon_frequency_per_year})."
                        ),
                        remediation="Align yield compounding frequency with coupon frequency.",
                    )
                ]
            )
        if len(schedule.full_reference_grid) < 2:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                        field_path="schedule.full_reference_grid",
                        message="ACT_ACT_ICMA yield discounting requires nominal reference grid.",
                        remediation="Compile schedule from the coupon bond contract.",
                    )
                ]
            )

    if not ledger.remaining_events:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MATURED_INSTRUMENT,
                    field_path="settlement",
                    message="No remaining future cash flows exist after settlement_date.",
                    remediation="Supply a settlement_date strictly before maturity.",
                )
            ]
        )

    ctx = build_decimal_context(policy)
    accrual_dc = day_count_registry.get(contract.accrual_day_count)
    yield_dc = day_count_registry.get(yc.time_basis)
    accrued = compute_accrued_interest_with_ctx(contract, schedule, ctx, accrual_dc, policy)

    icma_ctx = DayCountContext(frequency=m_y, reference_grid=schedule.full_reference_grid)
    non_icma_ctx = DayCountContext(end_of_month=contract.schedule.end_of_month)

    prepared_flows: list[PreparedFlow] = []
    weighted_tau = Fraction(0, 1)

    for ev in ledger.remaining_events:
        u_end = ev.accrual_end
        p_date = ev.payment_date
        if (u_end <= schedule.settlement_date < p_date) or (
            p_date <= schedule.settlement_date < u_end
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.AMBIGUOUS_SETTLEMENT_ON_PAYMENT_BOUNDARY,
                        field_path="settlement",
                        message=(
                            "Settlement date falls between unadjusted accrual_end and "
                            "adjusted payment_date on a remaining event."
                        ),
                        remediation="Compile schedule via compile_schedule before pricing.",
                    )
                ]
            )
        target_date: date
        explicit_basis = yc.discount_date_basis
        if yc.time_basis == DayCountConvention.ACT_ACT_ICMA:
            if explicit_basis == DiscountDateBasis.ADJUSTED_PAYMENT_DATE:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.UNSUPPORTED_CONVENTION,
                            field_path="yield_convention.discount_date_basis",
                            message=(
                                "ACT_ACT_ICMA yield discounting requires UNADJUSTED_ACCRUAL_DATE "
                                "and cannot be paired with ADJUSTED_PAYMENT_DATE."
                            ),
                            remediation="Omit discount_date_basis or set UNADJUSTED_ACCRUAL_DATE.",
                        )
                    ]
                )
            if u_end <= schedule.settlement_date:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.AMBIGUOUS_SETTLEMENT_ON_PAYMENT_BOUNDARY,
                            field_path="settlement",
                            message=(
                                "Remaining cash flow accrual_end precedes or equals "
                                "settlement_date under ACT_ACT_ICMA."
                            ),
                            remediation="Compile schedule via compile_schedule before pricing.",
                        )
                    ]
                )
            target_date = u_end
            tau_ctx = icma_ctx
        elif explicit_basis == DiscountDateBasis.UNADJUSTED_ACCRUAL_DATE:
            if u_end <= schedule.settlement_date:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.AMBIGUOUS_SETTLEMENT_ON_PAYMENT_BOUNDARY,
                            field_path="settlement",
                            message=(
                                "Remaining cash flow accrual_end precedes or equals "
                                "settlement_date under UNADJUSTED_ACCRUAL_DATE discounting."
                            ),
                            remediation="Compile schedule via compile_schedule before pricing.",
                        )
                    ]
                )
            target_date = u_end
            tau_ctx = non_icma_ctx
        else:
            target_date = p_date
            tau_ctx = non_icma_ctx

        tau_res = yield_dc.fraction(
            schedule.settlement_date,
            target_date,
            tau_ctx,
            decimal_prec=policy.prec,
        )
        tau_exact = Fraction(tau_res.exact_numerator, tau_res.exact_denominator)
        tau_dec = fraction_to_policy_decimal(tau_exact, ctx)
        exp_dec = fraction_to_policy_decimal(-Fraction(m_y, 1) * tau_exact, ctx)
        weighted_tau += Fraction(ev.total_per_100) * tau_exact

        prepared_flows.append(
            PreparedFlow(
                event=ev,
                target_date=target_date,
                tau_exact=tau_exact,
                tau_dec=tau_dec,
                tau_numerator=tau_res.exact_numerator,
                tau_denominator=tau_res.exact_denominator,
                exp_dec=exp_dec,
            )
        )

    return PreparedValuationContext(
        contract=contract,
        schedule=schedule,
        ledger=ledger,
        compounding_frequency=m_y,
        accrued_interest=accrued,
        flows=tuple(prepared_flows),
        weighted_discount_time_exact=weighted_tau,
        ctx=ctx,
        policy=policy,
    )


def evaluate_price_and_derivatives(
    prepared: PreparedValuationContext,
    y_dec: Decimal,
    *,
    compute_first_derivative: bool = False,
    compute_second_derivative: bool = False,
    compute_contractual: bool = False,
) -> DiscountEvaluation:
    """Evaluate dirty price per 100 and requested yield derivatives at ``y_dec``."""
    ctx = prepared.ctx
    m_y = prepared.compounding_frequency
    exact_base = Fraction(1, 1) + Fraction(y_dec) / Fraction(m_y, 1)
    if exact_base <= 0:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_COMPOUNDING_DOMAIN,
                    field_path="yield_annual",
                    message=(
                        f"Yield {y_dec} violates 1 + y/m_y > 0 for compounding frequency {m_y}."
                    ),
                    remediation=f"Supply annual yield y > -{m_y}.",
                    value_preview=str(y_dec),
                )
            ]
        )

    try:
        base = ctx.add(Decimal("1"), ctx.divide(y_dec, Decimal(m_y)))
        if base <= Decimal("0"):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_COMPOUNDING_DOMAIN,
                        field_path="yield_annual",
                        message=(
                            f"Yield {y_dec} violates 1 + y/m_y > 0 for compounding frequency {m_y}."
                        ),
                        remediation=f"Supply annual yield y > -{m_y}.",
                        value_preview=str(y_dec),
                    )
                ]
            )
        ln_base = ctx.ln(base)
        dirty_per_100 = Decimal("0")
        dirty_amount = Decimal("0")
        first_deriv_sum = Decimal("0")
        second_deriv_sum = Decimal("0")
        inv_m = (
            ctx.divide(Decimal("1"), Decimal(m_y)) if compute_second_derivative else Decimal("0")
        )

        dfs: list[Decimal] = []
        pvs_100: list[Decimal] = []
        pvs_amt: list[Decimal] = []

        for pf in prepared.flows:
            df = (
                Decimal("1")
                if pf.exp_dec == Decimal("0")
                else ctx.exp(ctx.multiply(pf.exp_dec, ln_base))
            )
            pv_per_100 = ctx.multiply(pf.event.total_per_100, df)
            dirty_per_100 = ctx.add(dirty_per_100, pv_per_100)
            dfs.append(df)
            pvs_100.append(pv_per_100)

            if compute_contractual:
                pv_amount = ctx.multiply(pf.event.total_amount, df)
                dirty_amount = ctx.add(dirty_amount, pv_amount)
                pvs_amt.append(pv_amount)

            if compute_first_derivative and pf.tau_dec != Decimal("0"):
                first_deriv_sum = ctx.add(first_deriv_sum, ctx.multiply(pf.tau_dec, pv_per_100))

            if compute_second_derivative and pf.tau_dec != Decimal("0"):
                weight = ctx.multiply(pf.tau_dec, ctx.add(pf.tau_dec, inv_m))
                second_deriv_sum = ctx.add(second_deriv_sum, ctx.multiply(weight, pv_per_100))

        first_deriv = (
            ctx.minus(ctx.divide(first_deriv_sum, base))
            if compute_first_derivative
            else Decimal("0")
        )
        second_deriv = (
            ctx.divide(second_deriv_sum, ctx.multiply(base, base))
            if compute_second_derivative
            else Decimal("0")
        )
    except Overflow as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_COMPOUNDING_DOMAIN,
                    field_path="yield_annual",
                    message="Yield discounting overflowed configured Decimal exponent bounds.",
                    remediation="Supply a yield and policy precision within numeric bounds.",
                    value_preview=str(y_dec),
                )
            ]
        ) from exc

    return DiscountEvaluation(
        dirty_price_per_100=dirty_per_100,
        dirty_consideration=dirty_amount,
        first_derivative_per_100=first_deriv,
        second_derivative_per_100=second_deriv,
        weighted_pv_sum_per_100=first_deriv_sum,
        discount_factors=tuple(dfs),
        pvs_per_100=tuple(pvs_100),
        pvs_amount=tuple(pvs_amt),
    )
