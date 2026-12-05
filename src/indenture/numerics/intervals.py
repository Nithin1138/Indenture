"""Outward-rounded Decimal interval arithmetic and quote-tick stability checks."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import (
    MAX_EMAX,
    MIN_EMIN,
    ROUND_CEILING,
    ROUND_FLOOR,
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
)
from fractions import Fraction

from indenture.domain.decimals import safe_value_preview
from indenture.domain.enums import RoundingMode
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.numerics.context import extract_arithmetic_flags, round_to_tick

_MAX_INTERVAL_PREC = 1000


def _validate_finite_interval_endpoint(value: object, field_path: str) -> Decimal:
    if isinstance(value, float):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.FLOAT_INPUT_FORBIDDEN,
                    field_path=field_path,
                    message="Binary float endpoints are forbidden in DecimalInterval.",
                    remediation="Provide a finite Decimal instance.",
                    value_preview=safe_value_preview(value),
                )
            ]
        )
    if not isinstance(value, Decimal):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=field_path,
                    message=f"Expected Decimal endpoint, got {type(value).__name__}.",
                    remediation="Provide a finite Decimal instance.",
                    value_preview=safe_value_preview(value),
                )
            ]
        )
    if not value.is_finite():
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.NON_FINITE_DECIMAL,
                    field_path=field_path,
                    message="Interval endpoints must be finite Decimals.",
                    remediation="Eliminate NaN and Infinity operands.",
                    value_preview=safe_value_preview(value),
                )
            ]
        )
    return value


def _validate_prec_and_bounds(prec: int, emin: int, emax: int) -> None:
    if (
        not isinstance(prec, int)
        or isinstance(prec, bool)
        or prec <= 0
        or prec > _MAX_INTERVAL_PREC
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="arsc.precision",
                    message=f"Interval precision must be an integer in [1, {_MAX_INTERVAL_PREC}].",
                    remediation="Provide a positive integer precision.",
                    value_preview=str(prec),
                )
            ]
        )
    if (
        not isinstance(emin, int)
        or not isinstance(emax, int)
        or isinstance(emin, bool)
        or isinstance(emax, bool)
        or emin < MIN_EMIN
        or emax > MAX_EMAX
        or emin >= 0
        or emax <= 0
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="arsc.exponent_bounds",
                    message=(
                        f"Interval exponent bounds must satisfy {MIN_EMIN} <= emin < 0 < emax <= "
                        f"{MAX_EMAX}."
                    ),
                    remediation="Use bounded exponent range such as (-999999, 999999).",
                )
            ]
        )


def _outward_contexts(
    prec: int,
    *,
    emin: int = -999999,
    emax: int = 999999,
) -> tuple[Context, Context, Context]:
    _validate_prec_and_bounds(prec, emin, emax)
    traps = [InvalidOperation, DivisionByZero, Overflow]
    lower_ctx = Context(prec=prec, rounding=ROUND_FLOOR, Emin=emin, Emax=emax, clamp=0, traps=traps)
    upper_ctx = Context(
        prec=prec, rounding=ROUND_CEILING, Emin=emin, Emax=emax, clamp=0, traps=traps
    )
    trans_ctx = Context(
        prec=prec, rounding=ROUND_HALF_EVEN, Emin=emin, Emax=emax, clamp=0, traps=traps
    )
    return lower_ctx, upper_ctx, trans_ctx


@dataclass(frozen=True, slots=True)
class DecimalInterval:
    """Closed outward-rounded Decimal interval ``[lower, upper]``."""

    lower: Decimal
    upper: Decimal

    def __post_init__(self) -> None:
        lo = _validate_finite_interval_endpoint(self.lower, "interval.lower")
        hi = _validate_finite_interval_endpoint(self.upper, "interval.upper")
        if lo > hi:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="interval",
                        message=f"Interval invariant lower <= upper violated ({lo} > {hi}).",
                        remediation="Ensure interval.lower <= interval.upper.",
                    )
                ]
            )

    @property
    def width(self) -> Decimal:
        """Outward-rounded upper difference ``upper - lower`` safely sized for span."""
        span = abs(self.upper.adjusted() - self.lower.adjusted())
        digit_span = max(
            len(self.upper.as_tuple().digits),
            len(self.lower.as_tuple().digits),
        )
        w_prec = min(4096, digit_span + min(span, 2048) + 16)
        wide = Context(
            prec=w_prec,
            rounding=ROUND_CEILING,
            Emin=MIN_EMIN,
            Emax=MAX_EMAX,
            clamp=0,
            traps=[InvalidOperation, DivisionByZero, Overflow],
        )
        return wide.subtract(self.upper, self.lower)

    def contains(self, value: Decimal) -> bool:
        """Return True iff finite ``value`` satisfies ``lower <= value <= upper``."""
        checked = _validate_finite_interval_endpoint(value, "interval.probe")
        return self.lower <= checked <= self.upper


@dataclass(frozen=True, slots=True)
class TickStabilityCheck:
    """Quote-tick rounding comparison between interval lower and upper endpoints."""

    lower_tick: Decimal
    upper_tick: Decimal
    is_stable: bool


def _record_flags(flag_sink: set[str] | None, *contexts: Context) -> None:
    if flag_sink is not None:
        for ctx in contexts:
            flag_sink.update(extract_arithmetic_flags(ctx))


def interval_from_decimal(
    value: Decimal,
    prec: int,
    *,
    emin: int = -999999,
    emax: int = 999999,
    flag_sink: set[str] | None = None,
) -> DecimalInterval:
    """Outward-enclose exact finite ``value`` at precision ``prec``."""
    checked = _validate_finite_interval_endpoint(value, "interval.value")
    lo_ctx, hi_ctx, _ = _outward_contexts(prec, emin=emin, emax=emax)
    try:
        res = DecimalInterval(lo_ctx.plus(checked), hi_ctx.plus(checked))
    except Overflow as exc:
        if flag_sink is not None:
            flag_sink.add("Overflow")
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.ROUNDING_UNRESOLVED,
                    field_path="interval.value",
                    message="Decimal enclosure overflowed interval exponent bounds.",
                    remediation="Increase exponent bounds or supply scaled operands.",
                )
            ]
        ) from exc
    _record_flags(flag_sink, lo_ctx, hi_ctx)
    return res


def interval_from_fraction(
    exact: Fraction,
    prec: int,
    *,
    emin: int = -999999,
    emax: int = 999999,
    flag_sink: set[str] | None = None,
) -> DecimalInterval:
    """Outward-enclose an exact rational ``Fraction`` at precision ``prec``."""
    lo_ctx, hi_ctx, _ = _outward_contexts(prec, emin=emin, emax=emax)
    num = Decimal(exact.numerator)
    den = Decimal(exact.denominator)
    try:
        res = DecimalInterval(lo_ctx.divide(num, den), hi_ctx.divide(num, den))
    except (Overflow, DivisionByZero) as exc:
        if flag_sink is not None:
            flag_sink.add(type(exc).__name__)
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.ROUNDING_UNRESOLVED,
                    field_path="interval.fraction",
                    message="Rational interval conversion overflowed or divided by zero.",
                    remediation="Inspect fraction denominator and exponent bounds.",
                )
            ]
        ) from exc
    _record_flags(flag_sink, lo_ctx, hi_ctx)
    return res


def interval_add(
    lhs: DecimalInterval,
    rhs: DecimalInterval,
    prec: int,
    *,
    emin: int = -999999,
    emax: int = 999999,
    flag_sink: set[str] | None = None,
) -> DecimalInterval:
    """Outward-rounded interval addition ``[a_L, a_U] + [b_L, b_U]``."""
    lo_ctx, hi_ctx, _ = _outward_contexts(prec, emin=emin, emax=emax)
    try:
        res = DecimalInterval(
            lo_ctx.add(lhs.lower, rhs.lower),
            hi_ctx.add(lhs.upper, rhs.upper),
        )
    except Overflow as exc:
        if flag_sink is not None:
            flag_sink.add("Overflow")
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.ROUNDING_UNRESOLVED,
                    field_path="interval.add",
                    message="Interval addition overflowed Decimal exponent bounds.",
                    remediation="Reduce input magnitude or increase exponent bounds.",
                )
            ]
        ) from exc
    _record_flags(flag_sink, lo_ctx, hi_ctx)
    return res


def interval_sub(
    lhs: DecimalInterval,
    rhs: DecimalInterval,
    prec: int,
    *,
    emin: int = -999999,
    emax: int = 999999,
    flag_sink: set[str] | None = None,
) -> DecimalInterval:
    """Outward-rounded interval subtraction ``[a_L, a_U] - [b_L, b_U]``."""
    lo_ctx, hi_ctx, _ = _outward_contexts(prec, emin=emin, emax=emax)
    try:
        res = DecimalInterval(
            lo_ctx.subtract(lhs.lower, rhs.upper),
            hi_ctx.subtract(lhs.upper, rhs.lower),
        )
    except Overflow as exc:
        if flag_sink is not None:
            flag_sink.add("Overflow")
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.ROUNDING_UNRESOLVED,
                    field_path="interval.sub",
                    message="Interval subtraction overflowed Decimal exponent bounds.",
                    remediation="Reduce input magnitude or increase exponent bounds.",
                )
            ]
        ) from exc
    _record_flags(flag_sink, lo_ctx, hi_ctx)
    return res


def interval_mul(
    lhs: DecimalInterval,
    rhs: DecimalInterval,
    prec: int,
    *,
    emin: int = -999999,
    emax: int = 999999,
    flag_sink: set[str] | None = None,
) -> DecimalInterval:
    """Outward-rounded interval multiplication over all endpoint products."""
    lo_ctx, hi_ctx, _ = _outward_contexts(prec, emin=emin, emax=emax)
    pairs = (
        (lhs.lower, rhs.lower),
        (lhs.lower, rhs.upper),
        (lhs.upper, rhs.lower),
        (lhs.upper, rhs.upper),
    )
    try:
        lowers = [lo_ctx.multiply(a, b) for a, b in pairs]
        uppers = [hi_ctx.multiply(a, b) for a, b in pairs]
    except Overflow as exc:
        if flag_sink is not None:
            flag_sink.add("Overflow")
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.ROUNDING_UNRESOLVED,
                    field_path="interval.mul",
                    message="Interval multiplication overflowed Decimal exponent bounds.",
                    remediation="Reduce input magnitude or increase exponent bounds.",
                )
            ]
        ) from exc
    _record_flags(flag_sink, lo_ctx, hi_ctx)
    return DecimalInterval(min(lowers), max(uppers))


def interval_div(
    lhs: DecimalInterval,
    rhs: DecimalInterval,
    prec: int,
    *,
    emin: int = -999999,
    emax: int = 999999,
    flag_sink: set[str] | None = None,
) -> DecimalInterval:
    """Outward-rounded interval division allowed only when ``0 not in [b_L, b_U]``."""
    if rhs.lower <= Decimal("0") <= rhs.upper:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_COMPOUNDING_DOMAIN,
                    field_path="interval.divisor",
                    message=(
                        f"Interval division forbidden when denominator interval [{rhs.lower}, "
                        f"{rhs.upper}] contains zero."
                    ),
                    remediation="Ensure denominator interval strictly excludes zero.",
                )
            ]
        )
    lo_ctx, hi_ctx, _ = _outward_contexts(prec, emin=emin, emax=emax)
    pairs = (
        (lhs.lower, rhs.lower),
        (lhs.lower, rhs.upper),
        (lhs.upper, rhs.lower),
        (lhs.upper, rhs.upper),
    )
    try:
        lowers = [lo_ctx.divide(a, b) for a, b in pairs]
        uppers = [hi_ctx.divide(a, b) for a, b in pairs]
    except (Overflow, DivisionByZero) as exc:
        if flag_sink is not None:
            flag_sink.add(type(exc).__name__)
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.ROUNDING_UNRESOLVED,
                    field_path="interval.div",
                    message="Interval division overflowed Decimal exponent bounds.",
                    remediation="Ensure operands remain within representable bounds.",
                )
            ]
        ) from exc
    _record_flags(flag_sink, lo_ctx, hi_ctx)
    return DecimalInterval(min(lowers), max(uppers))


def interval_ln(
    arg: DecimalInterval,
    prec: int,
    *,
    emin: int = -999999,
    emax: int = 999999,
    flag_sink: set[str] | None = None,
) -> DecimalInterval:
    """Monotone outward enclosure of ``ln([a_L, a_U])`` requiring ``a_L > 0``."""
    if arg.lower <= Decimal("0"):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_COMPOUNDING_DOMAIN,
                    field_path="interval.ln",
                    message=(f"Logarithm domain requires lower endpoint > 0, got {arg.lower}."),
                    remediation="Ensure interval argument is strictly positive.",
                )
            ]
        )
    guard_prec = prec + 16
    lo_ctx, hi_ctx, _ = _outward_contexts(prec, emin=emin, emax=emax)
    guard_ctx = Context(
        prec=guard_prec,
        rounding=ROUND_HALF_EVEN,
        Emin=emin,
        Emax=emax,
        clamp=0,
        traps=[InvalidOperation, DivisionByZero, Overflow],
    )
    try:
        a_lo = lo_ctx.plus(arg.lower)
        a_hi = hi_ctx.plus(arg.upper)
        if a_lo <= Decimal("0"):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.ROUNDING_UNRESOLVED,
                        field_path="interval.ln",
                        message="Outward rounding truncated positive lower bound to zero.",
                        remediation="Escalate precision or widen exponent bounds.",
                    )
                ]
            )
        raw_lo = guard_ctx.ln(a_lo)
        raw_hi = guard_ctx.ln(a_hi)
        min_guard_exp = emin - guard_prec + 1
        pad_lo = Decimal((0, (2,), max(raw_lo.adjusted() - guard_prec + 1, min_guard_exp)))
        pad_hi = Decimal((0, (2,), max(raw_hi.adjusted() - guard_prec + 1, min_guard_exp)))
        ln_lo = lo_ctx.plus(guard_ctx.subtract(raw_lo, pad_lo))
        ln_hi = hi_ctx.plus(guard_ctx.add(raw_hi, pad_hi))
    except (Overflow, InvalidOperation) as exc:
        if flag_sink is not None:
            flag_sink.add(type(exc).__name__)
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.ROUNDING_UNRESOLVED,
                    field_path="interval.ln",
                    message="Logarithm interval evaluation overflowed Decimal bounds.",
                    remediation="Adjust interval domain or precision.",
                )
            ]
        ) from exc
    _record_flags(flag_sink, lo_ctx, hi_ctx, guard_ctx)
    return DecimalInterval(ln_lo, ln_hi)


def interval_exp(
    arg: DecimalInterval,
    prec: int,
    *,
    emin: int = -999999,
    emax: int = 999999,
    flag_sink: set[str] | None = None,
) -> DecimalInterval:
    """Monotone outward enclosure of ``exp([a_L, a_U])`` bounded below by ``0``."""
    guard_prec = prec + 16
    lo_ctx, hi_ctx, _ = _outward_contexts(prec, emin=emin, emax=emax)
    guard_ctx = Context(
        prec=guard_prec,
        rounding=ROUND_HALF_EVEN,
        Emin=emin,
        Emax=emax,
        clamp=0,
        traps=[InvalidOperation, DivisionByZero, Overflow],
    )
    try:
        a_lo = lo_ctx.plus(arg.lower)
        a_hi = hi_ctx.plus(arg.upper)
        raw_lo = guard_ctx.exp(a_lo)
        raw_hi = guard_ctx.exp(a_hi)
        min_guard_exp = emin - guard_prec + 1
        if raw_lo <= Decimal("0"):
            exp_lo = Decimal("0")
        else:
            pad_lo = Decimal((0, (2,), max(raw_lo.adjusted() - guard_prec + 1, min_guard_exp)))
            lo_candidate = lo_ctx.plus(guard_ctx.subtract(raw_lo, pad_lo))
            exp_lo = Decimal("0") if lo_candidate < Decimal("0") else lo_candidate
        if raw_hi <= Decimal("0"):
            # Mathematically exp(x) > 0 for all finite x; enclose subnormal underflow strictly > 0.
            exp_hi = hi_ctx.next_plus(Decimal("0"))
        else:
            pad_hi = Decimal((0, (2,), max(raw_hi.adjusted() - guard_prec + 1, min_guard_exp)))
            exp_hi = hi_ctx.plus(guard_ctx.add(raw_hi, pad_hi))
            if exp_hi <= Decimal("0"):
                exp_hi = hi_ctx.next_plus(Decimal("0"))
    except (Overflow, InvalidOperation) as exc:
        if flag_sink is not None:
            flag_sink.add(type(exc).__name__)
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.ROUNDING_UNRESOLVED,
                    field_path="interval.exp",
                    message="Exponential interval evaluation overflowed Decimal bounds.",
                    remediation="Yield-exponent combination exceeds Decimal limits (UNRESOLVED).",
                )
            ]
        ) from exc
    _record_flags(flag_sink, lo_ctx, hi_ctx, guard_ctx)
    return DecimalInterval(exp_lo, exp_hi)


def certify_interval_tick_stability(
    interval: DecimalInterval,
    tick: Decimal,
    rounding_mode: RoundingMode,
) -> TickStabilityCheck:
    """Check whether both endpoints of ``interval`` round identically at ``tick``."""
    q_lo = round_to_tick(interval.lower, tick, rounding_mode)
    q_hi = round_to_tick(interval.upper, tick, rounding_mode)
    return TickStabilityCheck(
        lower_tick=q_lo,
        upper_tick=q_hi,
        is_stable=(q_lo == q_hi),
    )
