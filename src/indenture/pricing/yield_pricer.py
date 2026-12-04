"""Deterministic nominal periodic-compounding Decimal yield pricer."""

from __future__ import annotations

from decimal import Decimal

from indenture.cashflows.models import CashFlowLedger
from indenture.conventions.day_count import DEFAULT_DAY_COUNT_REGISTRY, DayCountRegistry
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.numerics.context import (
    DEFAULT_DECIMAL_POLICY,
    DecimalPolicy,
    build_decimal_context,
    extract_arithmetic_flags,
    reject_float_value,
    round_to_tick,
)
from indenture.pricing.kernel import (
    compute_accrued_interest_with_ctx,
    evaluate_price_and_derivatives,
    prepare_valuation_context,
)
from indenture.pricing.models import (
    AccruedInterestResult,
    CashFlowPVTrace,
    ValuationResult,
)
from indenture.schedule.models import BondSchedule


def calculate_accrued_interest(
    contract: CanonicalBondContract,
    schedule: BondSchedule,
    *,
    day_count_registry: DayCountRegistry = DEFAULT_DAY_COUNT_REGISTRY,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> AccruedInterestResult:
    """Calculate cum-coupon accrued interest per 100 and on contractual face value."""
    if contract.instrument_id != schedule.instrument_id:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="schedule.instrument_id",
                    message="Schedule instrument_id does not match contract instrument_id.",
                    remediation="Pass matching contract and schedule objects.",
                )
            ]
        )
    ctx = build_decimal_context(policy)
    accrual_dc = day_count_registry.get(contract.accrual_day_count)
    return compute_accrued_interest_with_ctx(contract, schedule, ctx, accrual_dc, policy)


def price_bond_from_yield(
    contract: CanonicalBondContract,
    schedule: BondSchedule,
    ledger: CashFlowLedger,
    yield_annual: Decimal | str | int,
    *,
    day_count_registry: DayCountRegistry = DEFAULT_DAY_COUNT_REGISTRY,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> ValuationResult:
    """Price a bond cleanly and dirtily under explicit nominal periodic compounding."""
    y_dec = reject_float_value(yield_annual, "yield_annual", policy=policy)
    prepared = prepare_valuation_context(
        contract,
        schedule,
        ledger,
        day_count_registry=day_count_registry,
        policy=policy,
    )
    eval_res = evaluate_price_and_derivatives(
        prepared,
        y_dec,
        compute_first_derivative=False,
        compute_second_derivative=False,
        compute_contractual=True,
    )

    ctx = prepared.ctx
    accrued = prepared.accrued_interest
    dirty_per_100 = eval_res.dirty_price_per_100
    dirty_amount = eval_res.dirty_consideration
    clean_per_100 = ctx.subtract(dirty_per_100, accrued.accrued_interest_per_100)
    clean_amount = ctx.subtract(dirty_amount, accrued.accrued_interest_amount)

    traces = tuple(
        CashFlowPVTrace(
            event_index=pf.event.event_index,
            period_index=pf.event.period_index,
            flow_type=pf.event.flow_type,
            accrual_start=pf.event.accrual_start,
            accrual_end=pf.event.accrual_end,
            payment_date=pf.event.payment_date,
            discount_target_date=pf.target_date,
            accrual_fraction=pf.event.accrual_fraction,
            coupon_per_100=pf.event.coupon_per_100,
            principal_per_100=pf.event.principal_per_100,
            total_per_100=pf.event.total_per_100,
            coupon_amount=pf.event.coupon_amount,
            principal_amount=pf.event.principal_amount,
            total_amount=pf.event.total_amount,
            discount_time_years=pf.tau_dec,
            discount_time_numerator=pf.tau_numerator,
            discount_time_denominator=pf.tau_denominator,
            discount_exponent=pf.exp_dec,
            discount_factor=df,
            pv_per_100=pv_100,
            pv_amount=pv_amt,
        )
        for pf, df, pv_100, pv_amt in zip(
            prepared.flows,
            eval_res.discount_factors,
            eval_res.pvs_per_100,
            eval_res.pvs_amount,
            strict=True,
        )
    )

    tick = contract.quote.tick
    rmode = contract.quote.rounding_mode
    rounded_dirty = round_to_tick(dirty_per_100, tick, rmode, policy=policy)
    rounded_clean = round_to_tick(clean_per_100, tick, rmode, policy=policy)
    rounded_ai = round_to_tick(accrued.accrued_interest_per_100, tick, rmode, policy=policy)

    return ValuationResult(
        instrument_id=contract.instrument_id,
        currency=contract.currency,
        face_value_per_unit=contract.face_value_per_unit,
        settlement_date=schedule.settlement_date,
        yield_annual=y_dec,
        compounding_method=contract.yield_convention.method,
        compounding_frequency_per_year=prepared.compounding_frequency,
        yield_time_basis=contract.yield_convention.time_basis,
        accrued_interest=accrued,
        dirty_price_per_100=dirty_per_100,
        clean_price_per_100=clean_per_100,
        quote_tick=tick,
        quote_rounding_mode=rmode,
        rounded_dirty_price_per_100=rounded_dirty,
        rounded_clean_price_per_100=rounded_clean,
        rounded_accrued_interest_per_100=rounded_ai,
        dirty_consideration=dirty_amount,
        clean_consideration=clean_amount,
        cash_flow_traces=traces,
        decimal_policy=policy,
        arithmetic_flags=extract_arithmetic_flags(ctx),
    )
