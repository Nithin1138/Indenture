"""Explicit Decimal context policy, rounding helpers, and flag tracking."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import (
    MAX_EMAX,
    MIN_EMIN,
    ROUND_CEILING,
    ROUND_DOWN,
    ROUND_FLOOR,
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
    ROUND_UP,
    Clamped,
    Context,
    Decimal,
    DivisionByZero,
    FloatOperation,
    Inexact,
    InvalidOperation,
    Overflow,
    Rounded,
    Subnormal,
    Underflow,
)
from fractions import Fraction
from typing import Any

from indenture.domain.decimals import parse_strict_decimal, safe_value_preview
from indenture.domain.enums import RoundingMode
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

_MAX_POLICY_PRECISION = 1000
_NON_TRAPPABLE_SIGNALS = frozenset({"Inexact", "Rounded"})

_ROUNDING_MAP: dict[RoundingMode, str] = {
    RoundingMode.ROUND_HALF_UP: ROUND_HALF_UP,
    RoundingMode.ROUND_HALF_EVEN: ROUND_HALF_EVEN,
    RoundingMode.ROUND_FLOOR: ROUND_FLOOR,
    RoundingMode.ROUND_CEILING: ROUND_CEILING,
    RoundingMode.ROUND_DOWN: ROUND_DOWN,
    RoundingMode.ROUND_UP: ROUND_UP,
}

_SIGNAL_MAP: dict[str, Any] = {
    "Clamped": Clamped,
    "DivisionByZero": DivisionByZero,
    "FloatOperation": FloatOperation,
    "Inexact": Inexact,
    "InvalidOperation": InvalidOperation,
    "Overflow": Overflow,
    "Rounded": Rounded,
    "Subnormal": Subnormal,
    "Underflow": Underflow,
}


@dataclass(frozen=True, slots=True)
class DecimalPolicy:
    """Explicit Decimal numerical configuration enforced on calculations."""

    policy_version: str = "1.0"
    prec: int = 50
    rounding_mode: RoundingMode = RoundingMode.ROUND_HALF_EVEN
    emin: int = -999999
    emax: int = 999999
    clamp: int = 0
    traps: tuple[str, ...] = ("InvalidOperation", "DivisionByZero", "Overflow")

    def __post_init__(self) -> None:
        if (
            not isinstance(self.prec, int)
            or isinstance(self.prec, bool)
            or self.prec <= 0
            or self.prec > _MAX_POLICY_PRECISION
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="decimal_policy.prec",
                        message=f"prec must be an integer in [1, {_MAX_POLICY_PRECISION}].",
                        remediation="Use a positive integer precision (e.g., 50).",
                        value_preview=str(self.prec),
                    )
                ]
            )
        if (
            not isinstance(self.emin, int)
            or not isinstance(self.emax, int)
            or isinstance(self.emin, bool)
            or isinstance(self.emax, bool)
            or self.emin < MIN_EMIN
            or self.emax > MAX_EMAX
            or self.emin >= 0
            or self.emax <= 0
            or self.emin >= self.emax
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="decimal_policy.exponent_bounds",
                        message=(
                            f"Exponent bounds must satisfy {MIN_EMIN} <= emin < 0 < "
                            f"emax <= {MAX_EMAX}."
                        ),
                        remediation="Use standard bounds such as emin=-999999, emax=999999.",
                    )
                ]
            )
        if (
            not isinstance(self.clamp, int)
            or isinstance(self.clamp, bool)
            or self.clamp
            not in {
                0,
                1,
            }
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="decimal_policy.clamp",
                        message="clamp must be 0 or 1.",
                        remediation="Use clamp=0 for unbounded financial exponent alignment.",
                    )
                ]
            )
        unknown_traps = [t for t in self.traps if t not in _SIGNAL_MAP]
        if unknown_traps:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="decimal_policy.traps",
                        message=f"Unsupported Decimal signal trap(s): {unknown_traps}.",
                        remediation="Use standard Decimal signal names.",
                    )
                ]
            )
        forbidden_traps = [t for t in self.traps if t in _NON_TRAPPABLE_SIGNALS]
        if forbidden_traps:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="decimal_policy.traps",
                        message=(
                            f"Cannot trap normal rounding signals {forbidden_traps} in policy."
                        ),
                        remediation="Inspect flags via extract_arithmetic_flags instead.",
                    )
                ]
            )


DEFAULT_DECIMAL_POLICY = DecimalPolicy()


def build_decimal_context(policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY) -> Context:
    """Construct a fresh isolated Decimal Context adhering to ``policy``."""
    return Context(
        prec=policy.prec,
        rounding=_ROUNDING_MAP[policy.rounding_mode],
        Emin=policy.emin,
        Emax=policy.emax,
        clamp=policy.clamp,
        traps=[_SIGNAL_MAP[name] for name in policy.traps],
    )


def extract_arithmetic_flags(ctx: Context) -> tuple[str, ...]:
    """Return sorted signal names flagged during calculations on ``ctx``."""
    return tuple(sorted(name for name, signal in _SIGNAL_MAP.items() if ctx.flags.get(signal)))


def reject_float_value(
    value: object,
    field_path: str,
    *,
    policy: DecimalPolicy | None = None,
) -> Decimal:
    """Validate and construct a bounded finite Decimal from ASCII str/int/Decimal only."""
    if policy is not None and isinstance(value, Decimal):
        preview = safe_value_preview(value)
        if not value.is_finite():
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.NON_FINITE_DECIMAL,
                        field_path=field_path,
                        message="Non-finite decimal values (NaN, Infinity) are forbidden.",
                        remediation="Provide a finite numeric value.",
                        value_preview=preview,
                    )
                ]
            )
        max_digits = max(64, policy.prec)
        tup = value.as_tuple()
        if len(tup.digits) > max_digits or abs(value.adjusted()) > 64:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=field_path,
                        message=(
                            f"Decimal exceeds bounded range (max {max_digits} digits, "
                            "|exponent| <= 64)."
                        ),
                        remediation=(
                            "Provide a financial decimal within supported precision bounds."
                        ),
                        value_preview=preview,
                    )
                ]
            )
        return value
    if policy is not None:
        max_digits = max(64, policy.prec)
        return parse_strict_decimal(
            value,
            field_path,
            max_digits=max_digits,
            max_str_len=max(128, max_digits + 16),
        )
    return parse_strict_decimal(value, field_path)


def fraction_to_policy_decimal(exact: Fraction, ctx: Context) -> Decimal:
    """Convert an exact rational Fraction to Decimal under explicit Context ``ctx``."""
    return ctx.divide(Decimal(exact.numerator), Decimal(exact.denominator))


def _validate_finite_decimal_operand(operand: object, field_path: str) -> Decimal:
    if isinstance(operand, float):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.FLOAT_INPUT_FORBIDDEN,
                    field_path=field_path,
                    message="Binary float operands are forbidden in Decimal tick rounding.",
                    remediation="Pass an exact Decimal instance.",
                    value_preview=safe_value_preview(operand),
                )
            ]
        )
    if not isinstance(operand, Decimal):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=field_path,
                    message=f"Expected Decimal, got {type(operand).__name__}.",
                    remediation="Supply a finite Decimal instance.",
                    value_preview=safe_value_preview(operand),
                )
            ]
        )
    if not operand.is_finite():
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.NON_FINITE_DECIMAL,
                    field_path=field_path,
                    message="Cannot round non-finite Decimal value to quote tick.",
                    remediation="Ensure value and tick are finite Decimals.",
                    value_preview=safe_value_preview(operand),
                )
            ]
        )
    return operand


def _round_fraction_to_int(q: Fraction, rounding_mode: RoundingMode) -> int:
    num = q.numerator
    den = q.denominator
    n, r = divmod(num, den)
    if r == 0:
        return n
    if rounding_mode == RoundingMode.ROUND_FLOOR:
        return n
    if rounding_mode == RoundingMode.ROUND_CEILING:
        return n + 1
    if rounding_mode == RoundingMode.ROUND_DOWN:
        return n if num >= 0 else n + 1
    if rounding_mode == RoundingMode.ROUND_UP:
        return n + 1 if num >= 0 else n

    cmp = 2 * r - den
    if cmp < 0:
        return n
    if cmp > 0:
        return n + 1
    if rounding_mode == RoundingMode.ROUND_HALF_UP:
        return n + 1 if num >= 0 else n
    return n if n % 2 == 0 else n + 1


def round_to_tick(
    value: Decimal,
    tick: Decimal,
    rounding_mode: RoundingMode,
    *,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> Decimal:
    """Round ``value`` to the exact nearest quote ``tick`` without intermediate rounding."""
    del policy
    val_dec = _validate_finite_decimal_operand(value, "quote.value")
    tick_dec = _validate_finite_decimal_operand(tick, "quote.tick")
    if tick_dec <= Decimal("0"):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="quote.tick",
                    message="Quote tick must be strictly positive (> 0).",
                    remediation="Supply quote.tick > 0.",
                    value_preview=safe_value_preview(tick_dec),
                )
            ]
        )

    if val_dec == Decimal("0"):
        units = 0
    elif val_dec.adjusted() < tick_dec.adjusted() - 2:
        if val_dec > Decimal("0"):
            units = 1 if rounding_mode in {RoundingMode.ROUND_CEILING, RoundingMode.ROUND_UP} else 0
        else:
            units = -1 if rounding_mode in {RoundingMode.ROUND_FLOOR, RoundingMode.ROUND_UP} else 0
    else:
        if abs(val_dec.adjusted() - tick_dec.adjusted()) > 10_000:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="quote.value",
                        message=("Value-to-tick magnitude ratio exceeds 10^10000 rounding bound."),
                        remediation="Supply values within bounded quote-rounding range.",
                    )
                ]
            )
        quotient = Fraction(val_dec) / Fraction(tick_dec)
        units = _round_fraction_to_int(quotient, rounding_mode)

    tick_tuple = tick_dec.as_tuple()
    tick_exp = tick_tuple.exponent
    if units == 0:
        if isinstance(tick_exp, int) and tick_exp < 0:
            return Decimal((0, (0,), tick_exp))
        return Decimal("0")

    # Estimate base-10 digit count via bit_length() to avoid Python's 4300-digit int->str cap.
    unit_digits = (abs(units).bit_length() * 30103) // 100000 + 2
    exact_prec = unit_digits + len(tick_tuple.digits) + 8
    exact_ctx = Context(
        prec=exact_prec,
        rounding=ROUND_HALF_EVEN,
        Emin=MIN_EMIN,
        Emax=MAX_EMAX,
        clamp=0,
        traps=[InvalidOperation, DivisionByZero, Overflow],
    )
    try:
        return exact_ctx.multiply(Decimal(units), tick_dec)
    except Overflow as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="quote.value",
                    message="Rounded tick multiple exceeds Python Decimal exponent limits.",
                    remediation="Supply values within Decimal bounds.",
                )
            ]
        ) from exc
