"""Analytic duration, convexity, and central-bump DV01 calculation."""

from __future__ import annotations

from decimal import Decimal, DivisionByZero, InvalidOperation, Overflow

from indenture.cashflows.models import CashFlowLedger
from indenture.conventions.day_count import DEFAULT_DAY_COUNT_REGISTRY, DayCountRegistry
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.decimals import safe_value_preview
from indenture.domain.enums import PriceBasis
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.numerics.context import (
    DEFAULT_DECIMAL_POLICY,
    DecimalPolicy,
    extract_arithmetic_flags,
    reject_float_value,
)
from indenture.pricing.kernel import evaluate_price_and_derivatives, prepare_valuation_context
from indenture.risk.models import RiskMetricsResult
from indenture.schedule.models import BondSchedule

_DEFAULT_YIELD_BUMP = Decimal("0.0001")  # 1 basis point


def calculate_risk_metrics(
    contract: CanonicalBondContract,
    schedule: BondSchedule,
    ledger: CashFlowLedger,
    yield_annual: Decimal | str | int,
    *,
    bump_size: Decimal | str | int = _DEFAULT_YIELD_BUMP,
    day_count_registry: DayCountRegistry = DEFAULT_DAY_COUNT_REGISTRY,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> RiskMetricsResult:
    """Compute Macaulay/modified duration, convexity, DV01, and FD repricing checks."""
    y_dec = reject_float_value(yield_annual, "yield_annual", policy=policy)
    bump_dec = reject_float_value(bump_size, "bump_size", policy=policy)
    if bump_dec <= Decimal("0"):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="bump_size",
                    message="bump_size must be strictly positive (> 0).",
                    remediation="Supply a positive yield bump (e.g. Decimal('0.0001')).",
                    value_preview=safe_value_preview(bump_dec),
                )
            ]
        )

    prepared = prepare_valuation_context(
        contract,
        schedule,
        ledger,
        day_count_registry=day_count_registry,
        policy=policy,
    )
    ctx = prepared.ctx
    m_y = prepared.compounding_frequency

    try:
        y_minus = ctx.subtract(y_dec, bump_dec)
        y_plus = ctx.add(y_dec, bump_dec)
    except Overflow as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_COMPOUNDING_DOMAIN,
                    field_path="bump_size",
                    message="Yield bump arithmetic overflowed configured Decimal exponent bounds.",
                    remediation="Supply yield and bump_size within DecimalPolicy bounds.",
                    value_preview=safe_value_preview(bump_dec),
                )
            ]
        ) from exc

    if y_minus >= y_dec or y_plus <= y_dec:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="bump_size",
                    message=(
                        f"bump_size={safe_value_preview(bump_dec)} is below representable ULP "
                        f"near yield_annual={safe_value_preview(y_dec)} at prec={policy.prec}."
                    ),
                    remediation="Increase bump_size or policy.prec so y - h < y < y + h holds.",
                    value_preview=safe_value_preview(bump_dec),
                )
            ]
        )

    ev_center = evaluate_price_and_derivatives(
        prepared,
        y_dec,
        compute_first_derivative=True,
        compute_second_derivative=True,
        compute_contractual=False,
    )
    dirty_p = ev_center.dirty_price_per_100
    if dirty_p <= Decimal("0"):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_PRICE_TARGET,
                    field_path="dirty_price_per_100",
                    message=(
                        "Dirty price must be positive (> 0) to normalize duration and convexity."
                    ),
                    remediation="Check yield and contractual cash flows.",
                    value_preview=safe_value_preview(dirty_p),
                )
            ]
        )

    ev_down = evaluate_price_and_derivatives(
        prepared,
        y_minus,
        compute_first_derivative=False,
        compute_second_derivative=False,
        compute_contractual=False,
    )
    ev_up = evaluate_price_and_derivatives(
        prepared,
        y_plus,
        compute_first_derivative=False,
        compute_second_derivative=False,
        compute_contractual=False,
    )

    try:
        clean_p = ctx.subtract(dirty_p, prepared.accrued_interest.accrued_interest_per_100)
        d_mac = ctx.divide(ev_center.weighted_pv_sum_per_100, dirty_p)
        d_mod = ctx.divide(ctx.minus(ev_center.first_derivative_per_100), dirty_p)
        conv = ctx.divide(ev_center.second_derivative_per_100, dirty_p)

        p_down = ev_down.dirty_price_per_100
        p_up = ev_up.dirty_price_per_100
        diff_down_up = ctx.subtract(p_down, p_up)

        scale_1bp = ctx.divide(Decimal("0.0001"), bump_dec)
        dv01_per_100 = ctx.multiply(ctx.divide(diff_down_up, Decimal("2")), scale_1bp)
        dv01_down_per_100 = ctx.multiply(ctx.subtract(p_down, dirty_p), scale_1bp)
        dv01_contractual = ctx.multiply(
            dv01_per_100,
            ctx.divide(contract.face_value_per_unit, Decimal("100")),
        )

        fd_d_mod = ctx.divide(
            diff_down_up,
            ctx.multiply(ctx.multiply(Decimal("2"), bump_dec), dirty_p),
        )
        second_diff = ctx.add(ctx.subtract(p_down, ctx.multiply(Decimal("2"), dirty_p)), p_up)
        # Sequential division by bump_dec avoids bump_dec**2 underflow under small policy emin
        fd_conv = ctx.divide(
            ctx.divide(second_diff, bump_dec),
            ctx.multiply(bump_dec, dirty_p),
        )
    except (Overflow, DivisionByZero, InvalidOperation) as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="bump_size",
                    message=(
                        "Risk or finite-difference scaling hit Decimal arithmetic bounds "
                        f"({type(exc).__name__})."
                    ),
                    remediation="Inspect bump_size, face_value_per_unit, and DecimalPolicy bounds.",
                    value_preview=safe_value_preview(bump_dec),
                )
            ]
        ) from exc

    return RiskMetricsResult(
        instrument_id=contract.instrument_id,
        currency=contract.currency,
        face_value_per_unit=contract.face_value_per_unit,
        settlement_date=schedule.settlement_date,
        yield_annual=y_dec,
        compounding_method=contract.yield_convention.method,
        compounding_frequency_per_year=m_y,
        yield_time_basis=contract.yield_convention.time_basis,
        dirty_price_per_100=dirty_p,
        clean_price_per_100=clean_p,
        macaulay_duration_years=d_mac,
        modified_duration_years=d_mod,
        convexity=conv,
        bump_size=bump_dec,
        bump_method="CENTRAL_FINITE_DIFFERENCE",
        dv01_price_basis=PriceBasis.DIRTY_PRICE,
        dv01_sign_convention="POSITIVE_FOR_PRICE_GAIN_ON_YIELD_DECREASE",
        dv01_per_100=dv01_per_100,
        dv01_down_per_100=dv01_down_per_100,
        dv01_contractual=dv01_contractual,
        fd_modified_duration_years=fd_d_mod,
        fd_convexity=fd_conv,
        decimal_policy=policy,
        arithmetic_flags=extract_arithmetic_flags(ctx),
    )
