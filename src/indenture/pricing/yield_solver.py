"""Safeguarded Newton-bisection price-to-yield solver."""

from __future__ import annotations

from decimal import Decimal, Overflow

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
from indenture.pricing.kernel import (
    PreparedValuationContext,
    evaluate_price_and_derivatives,
    prepare_valuation_context,
)
from indenture.pricing.models import YieldSolveResult
from indenture.pricing.yield_pricer import price_bond_from_yield
from indenture.schedule.models import BondSchedule

_DEFAULT_PRICE_TOLERANCE = Decimal("1e-12")
_DEFAULT_YIELD_TOLERANCE = Decimal("1e-12")
_DEFAULT_Y_CAP = Decimal("10000")
_MAX_BRACKET_STEPS = 80
_NEWTON_IMPROVEMENT_FACTOR = Decimal("0.99")


def _validate_positive_tolerance(value: object, field_path: str) -> Decimal:
    dec = reject_float_value(value, field_path)
    if dec <= Decimal("0"):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=field_path,
                    message=f"{field_path} must be strictly positive (> 0).",
                    remediation="Supply a strictly positive Decimal tolerance.",
                    value_preview=safe_value_preview(dec),
                )
            ]
        )
    return dec


def _eval_residual(
    prepared: PreparedValuationContext,
    y_val: Decimal,
    target_dirty_per_100: Decimal,
) -> tuple[Decimal, Decimal]:
    ev = evaluate_price_and_derivatives(
        prepared,
        y_val,
        compute_first_derivative=True,
        compute_second_derivative=False,
        compute_contractual=False,
    )
    try:
        residual = prepared.ctx.subtract(ev.dirty_price_per_100, target_dirty_per_100)
    except Overflow as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_COMPOUNDING_DOMAIN,
                    field_path="target_price",
                    message="Price residual exceeded configured Decimal exponent bounds.",
                    remediation="Supply a target price and policy emax within numeric bounds.",
                    value_preview=safe_value_preview(target_dirty_per_100),
                )
            ]
        ) from exc
    return residual, ev.first_derivative_per_100


def _build_converged_result(
    prepared: PreparedValuationContext,
    y_solved: Decimal,
    target_dec: Decimal,
    price_basis: PriceBasis,
    target_dirty: Decimal,
    iterations: int,
    final_bracket: tuple[Decimal, Decimal],
    final_residual: Decimal,
    step_delta: Decimal,
    price_tol: Decimal,
    yield_tol: Decimal,
    path: list[str],
    day_count_registry: DayCountRegistry,
    policy: DecimalPolicy,
) -> YieldSolveResult:
    valuation = price_bond_from_yield(
        prepared.contract,
        prepared.schedule,
        prepared.ledger,
        y_solved,
        day_count_registry=day_count_registry,
        policy=policy,
    )
    return YieldSolveResult(
        status="CONVERGED",
        yield_annual=y_solved,
        target_price=target_dec,
        target_price_basis=price_basis,
        target_dirty_price_per_100=target_dirty,
        iterations=iterations,
        final_bracket=final_bracket,
        final_price_residual=final_residual,
        yield_step_delta=step_delta,
        price_tolerance=price_tol,
        yield_tolerance=yield_tol,
        solver_path=tuple(path),
        valuation=valuation,
        decimal_policy=policy,
        arithmetic_flags=extract_arithmetic_flags(prepared.ctx),
    )


def solve_yield_from_price(
    contract: CanonicalBondContract,
    schedule: BondSchedule,
    ledger: CashFlowLedger,
    target_price: Decimal | str | int,
    price_basis: PriceBasis,
    *,
    price_tolerance: Decimal = _DEFAULT_PRICE_TOLERANCE,
    yield_tolerance: Decimal = _DEFAULT_YIELD_TOLERANCE,
    max_iterations: int = 100,
    y_cap: Decimal = _DEFAULT_Y_CAP,
    day_count_registry: DayCountRegistry = DEFAULT_DAY_COUNT_REGISTRY,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> YieldSolveResult:
    """Solve nominal annual yield via safeguarded Newton-bisection inside 1 + y/m_y > 0."""
    target_dec = reject_float_value(target_price, "target_price", policy=policy)
    if not isinstance(price_basis, PriceBasis):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION,
                    field_path="price_basis",
                    message=f"Unsupported price_basis {price_basis!r}.",
                    remediation="Supply PriceBasis.CLEAN_PRICE or PriceBasis.DIRTY_PRICE.",
                )
            ]
        )
    price_tol = _validate_positive_tolerance(price_tolerance, "price_tolerance")
    yield_tol = _validate_positive_tolerance(yield_tolerance, "yield_tolerance")
    if (
        not isinstance(max_iterations, int)
        or isinstance(max_iterations, bool)
        or max_iterations < 1
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="max_iterations",
                    message="max_iterations must be a positive integer (>= 1).",
                    remediation="Supply max_iterations >= 1 (default 100).",
                    value_preview=str(max_iterations),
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
    minus_m = Decimal(-m_y)

    y_cap_dec = reject_float_value(y_cap, "y_cap")
    if y_cap_dec <= minus_m:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_COMPOUNDING_DOMAIN,
                    field_path="y_cap",
                    message=(
                        f"y_cap {y_cap_dec} must satisfy 1 + y_cap/m_y > 0 (y_cap > {minus_m})."
                    ),
                    remediation=f"Supply y_cap > {minus_m}.",
                    value_preview=str(y_cap_dec),
                )
            ]
        )

    try:
        target_dirty = (
            target_dec
            if price_basis == PriceBasis.DIRTY_PRICE
            else ctx.add(target_dec, prepared.accrued_interest.accrued_interest_per_100)
        )
    except Overflow as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_PRICE_TARGET,
                    field_path="target_price",
                    message="Target price adjustment exceeded configured Decimal exponent bounds.",
                    remediation="Supply a target price within DecimalPolicy bounds.",
                    value_preview=safe_value_preview(target_dec),
                )
            ]
        ) from exc
    if target_dirty <= Decimal("0"):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_PRICE_TARGET,
                    field_path="target_price",
                    message=(
                        f"Implied dirty price target {target_dirty} per 100 must be strictly "
                        "positive (> 0)."
                    ),
                    remediation="Supply a price target corresponding to dirty price > 0.",
                    value_preview=str(target_dirty),
                )
            ]
        )

    if prepared.weighted_discount_time_exact <= 0:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.DEGENERATE_ZERO_DISCOUNT_TIME,
                    field_path="settlement",
                    message=(
                        "Sum of weighted discount times (CF_i * tau_i) equals 0; "
                        "price is invariant to yield."
                    ),
                    remediation="Use a settlement_date and time_basis with positive discount time.",
                )
            ]
        )

    # Establish strictly bracketing interval [y_lo, y_hi] with f(y_lo) > 0 > f(y_hi)
    y_hi = min(Decimal("5"), y_cap_dec)
    y_lo = min(Decimal("0"), ctx.divide(ctx.add(y_hi, minus_m), Decimal("2")))
    f_lo, _ = _eval_residual(prepared, y_lo, target_dirty)
    if f_lo == Decimal("0"):
        return _build_converged_result(
            prepared,
            y_lo,
            target_dec,
            price_basis,
            target_dirty,
            0,
            (y_lo, y_lo),
            f_lo,
            Decimal("0"),
            price_tol,
            yield_tol,
            ["BRACKET_ENDPOINT"],
            day_count_registry,
            policy,
        )

    f_hi: Decimal | None = None
    if f_lo < Decimal("0"):
        y_prev_neg = y_lo
        found_lo = False
        y_overflow: Decimal | None = None
        for _ in range(_MAX_BRACKET_STEPS):
            y_trial = ctx.divide(ctx.add(minus_m, y_lo), Decimal("2"))
            if y_trial <= minus_m or y_trial >= y_lo:
                break
            try:
                f_trial, _ = _eval_residual(prepared, y_trial, target_dirty)
            except IndentureError as exc:
                if exc.details[0].code != ErrorCode.INVALID_COMPOUNDING_DOMAIN:
                    raise
                y_overflow = y_trial
                break
            if f_trial == Decimal("0"):
                return _build_converged_result(
                    prepared,
                    y_trial,
                    target_dec,
                    price_basis,
                    target_dirty,
                    0,
                    (y_trial, y_trial),
                    f_trial,
                    Decimal("0"),
                    price_tol,
                    yield_tol,
                    ["BRACKET_ENDPOINT"],
                    day_count_registry,
                    policy,
                )
            if f_trial > Decimal("0"):
                y_hi = y_prev_neg
                f_hi = _eval_residual(prepared, y_hi, target_dirty)[0]
                y_lo = y_trial
                f_lo = f_trial
                found_lo = True
                break
            y_prev_neg = y_trial
            y_lo = y_trial

        if not found_lo and y_overflow is not None:
            left_ovf = y_overflow
            right_fin = y_prev_neg
            for _ in range(_MAX_BRACKET_STEPS):
                mid_ovf = ctx.divide(ctx.add(left_ovf, right_fin), Decimal("2"))
                if mid_ovf <= left_ovf or mid_ovf >= right_fin:
                    break
                try:
                    f_mid_ovf, _ = _eval_residual(prepared, mid_ovf, target_dirty)
                except IndentureError as exc:
                    if exc.details[0].code != ErrorCode.INVALID_COMPOUNDING_DOMAIN:
                        raise
                    left_ovf = mid_ovf
                    continue
                if f_mid_ovf == Decimal("0"):
                    return _build_converged_result(
                        prepared,
                        mid_ovf,
                        target_dec,
                        price_basis,
                        target_dirty,
                        0,
                        (mid_ovf, mid_ovf),
                        f_mid_ovf,
                        Decimal("0"),
                        price_tol,
                        yield_tol,
                        ["BRACKET_ENDPOINT"],
                        day_count_registry,
                        policy,
                    )
                if f_mid_ovf > Decimal("0"):
                    y_hi = right_fin
                    f_hi = _eval_residual(prepared, y_hi, target_dirty)[0]
                    y_lo = mid_ovf
                    f_lo = f_mid_ovf
                    found_lo = True
                    break
                right_fin = mid_ovf

        if not found_lo:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.SOLVER_BRACKET_FAILED,
                        field_path="target_price",
                        message=(
                            f"Failed to bracket implied yield within ({minus_m}, {y_cap_dec}] "
                            f"for dirty target {target_dirty}."
                        ),
                        remediation="Verify price target or policy exponent bounds.",
                        value_preview=str(target_dirty),
                    )
                ]
            )

    if f_hi is None:
        f_hi, _ = _eval_residual(prepared, y_hi, target_dirty)
        if f_hi == Decimal("0"):
            return _build_converged_result(
                prepared,
                y_hi,
                target_dec,
                price_basis,
                target_dirty,
                0,
                (y_hi, y_hi),
                f_hi,
                Decimal("0"),
                price_tol,
                yield_tol,
                ["BRACKET_ENDPOINT"],
                day_count_registry,
                policy,
            )
        while f_hi > Decimal("0") and y_hi < y_cap_dec:
            y_lo = y_hi
            f_lo = f_hi
            next_hi = ctx.multiply(y_hi, Decimal("2")) if y_hi > Decimal("0") else Decimal("1")
            y_hi = min(next_hi, y_cap_dec)
            f_hi, _ = _eval_residual(prepared, y_hi, target_dirty)
            if f_hi == Decimal("0"):
                return _build_converged_result(
                    prepared,
                    y_hi,
                    target_dec,
                    price_basis,
                    target_dirty,
                    0,
                    (y_hi, y_hi),
                    f_hi,
                    Decimal("0"),
                    price_tol,
                    yield_tol,
                    ["BRACKET_ENDPOINT"],
                    day_count_registry,
                    policy,
                )
        if f_hi > Decimal("0"):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.SOLVER_BRACKET_FAILED,
                        field_path="target_price",
                        message=(
                            f"Implied yield exceeds y_cap={y_cap_dec} for dirty target "
                            f"{target_dirty} (P(y_cap) > target)."
                        ),
                        remediation="Verify price target or raise y_cap.",
                        value_preview=str(target_dirty),
                    )
                ]
            )

    # Safeguarded Newton-bisection loop preserving f(y_lo) > 0 > f(y_hi)
    c_guess = contract.coupon_rate
    y = (
        c_guess
        if c_guess > Decimal("0") and y_lo < c_guess < y_hi
        else ctx.divide(ctx.add(y_lo, y_hi), Decimal("2"))
    )
    f_val, fp_val = _eval_residual(prepared, y, target_dirty)
    path: list[str] = []

    if f_val == Decimal("0"):
        return _build_converged_result(
            prepared,
            y,
            target_dec,
            price_basis,
            target_dirty,
            1,
            (y, y),
            f_val,
            Decimal("0"),
            price_tol,
            yield_tol,
            ["INITIAL_EXACT"],
            day_count_registry,
            policy,
        )
    if f_val > Decimal("0"):
        y_lo = y
    else:
        y_hi = y

    for iteration in range(1, max_iterations + 1):
        accepted_newton = False
        y_next = y
        f_next = f_val
        fp_next = fp_val

        if fp_val != Decimal("0"):
            y_nt = ctx.subtract(y, ctx.divide(f_val, fp_val))
            if y_lo < y_nt < y_hi:
                f_nt, fp_nt = _eval_residual(prepared, y_nt, target_dirty)
                if ctx.abs(f_nt) <= ctx.multiply(_NEWTON_IMPROVEMENT_FACTOR, ctx.abs(f_val)):
                    accepted_newton = True
                    y_next = y_nt
                    f_next = f_nt
                    fp_next = fp_nt
                    path.append("NEWTON")

        if not accepted_newton:
            y_mid = ctx.divide(ctx.add(y_lo, y_hi), Decimal("2"))
            if y_mid <= y_lo or y_mid >= y_hi:
                break
            f_mid, fp_mid = _eval_residual(prepared, y_mid, target_dirty)
            y_next = y_mid
            f_next = f_mid
            fp_next = fp_mid
            path.append("BISECTION")

        if f_next > Decimal("0"):
            y_lo = y_next
        elif f_next < Decimal("0"):
            y_hi = y_next
        else:
            y_lo = y_hi = y_next

        step_delta = ctx.abs(ctx.subtract(y_next, y))
        bracket_width = ctx.subtract(y_hi, y_lo)
        y = y_next
        f_val = f_next
        fp_val = fp_next

        if ctx.abs(f_val) <= price_tol and (
            f_val == Decimal("0") or step_delta <= yield_tol or bracket_width <= yield_tol
        ):
            return _build_converged_result(
                prepared,
                y,
                target_dec,
                price_basis,
                target_dirty,
                iteration,
                (y_lo, y_hi),
                f_val,
                step_delta,
                price_tol,
                yield_tol,
                path,
                day_count_registry,
                policy,
            )

    raise IndentureError(
        [
            ErrorDetail(
                code=ErrorCode.SOLVER_NON_CONVERGENCE,
                field_path="target_price",
                message=(
                    f"Yield solver did not converge within {max_iterations} iterations "
                    f"(final_bracket=[{y_lo}, {y_hi}], residual={f_val})."
                ),
                remediation=(
                    "Inspect price_tolerance, yield_tolerance, policy.prec, or target_price."
                ),
                value_preview=str(f_val),
            )
        ]
    )
