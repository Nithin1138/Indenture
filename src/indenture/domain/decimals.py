"""Decimal construction, finite/bound checks, and canonical string normalization."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

_MAX_DECIMAL_STR_LEN = 128
_MAX_SIGNIFICANT_DIGITS = 64
_MAX_ABS_ADJUSTED_EXP = 64
_STRICT_ASCII_DECIMAL_RE = re.compile(r"^[+-]?[0-9]+(?:\.[0-9]+)?$", re.ASCII)


def safe_value_preview(value: object, max_len: int = 120) -> str:
    """Safely render a bounded preview string without triggering huge-int DoS."""
    try:
        rendered = repr(value)
    except ValueError:
        return f"<{type(value).__name__} exceeding digit display limit>"
    if len(rendered) > max_len:
        return rendered[: max_len - 3] + "..."
    return rendered


def _validate_decimal_bounds(
    dec: Decimal,
    field_path: str,
    preview: str,
    *,
    max_digits: int = _MAX_SIGNIFICANT_DIGITS,
) -> Decimal:
    if not dec.is_finite():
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

    tup = dec.as_tuple()
    if len(tup.digits) > max_digits or abs(dec.adjusted()) > _MAX_ABS_ADJUSTED_EXP:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=field_path,
                    message=(
                        f"Decimal exceeds bounded range (max {max_digits} digits, "
                        f"|exponent| <= {_MAX_ABS_ADJUSTED_EXP})."
                    ),
                    remediation="Provide a financial decimal within supported precision bounds.",
                    value_preview=preview,
                )
            ]
        )
    return dec


def parse_strict_decimal(
    value: object,
    field_path: str,
    *,
    max_digits: int = _MAX_SIGNIFICANT_DIGITS,
    max_str_len: int | None = None,
) -> Decimal:
    """Construct a bounded finite Decimal from strict ASCII ``str`` or ``int``."""
    if isinstance(value, bool):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=field_path,
                    message="Boolean is not a valid financial decimal.",
                    remediation="Supply a decimal string (e.g., '0.0725') or integer.",
                    value_preview=safe_value_preview(value),
                )
            ]
        )
    if isinstance(value, float):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.FLOAT_INPUT_FORBIDDEN,
                    field_path=field_path,
                    message="Binary float inputs are forbidden for financial quantities.",
                    remediation="Pass an exact string representation such as '100.00' or an int.",
                    value_preview=safe_value_preview(value),
                )
            ]
        )

    if isinstance(value, Decimal):
        return _validate_decimal_bounds(
            value, field_path, safe_value_preview(value), max_digits=max_digits
        )

    if isinstance(value, int):
        try:
            dec = Decimal(value)
        except (InvalidOperation, ValueError) as exc:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=field_path,
                        message="Integer exceeds supported decimal conversion bounds.",
                        remediation="Supply a bounded integer or ASCII decimal string.",
                        value_preview=safe_value_preview(value),
                    )
                ]
            ) from exc
        return _validate_decimal_bounds(
            dec, field_path, safe_value_preview(value), max_digits=max_digits
        )

    if not isinstance(value, str):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=field_path,
                    message=f"Expected str or int for decimal field, got {type(value).__name__}.",
                    remediation="Pass an exact ASCII decimal string or integer.",
                    value_preview=safe_value_preview(value),
                )
            ]
        )

    raw = value.strip()
    preview = safe_value_preview(raw)
    effective_max_len = _MAX_DECIMAL_STR_LEN if max_str_len is None else max_str_len
    if len(raw) > effective_max_len:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=field_path,
                    message=f"Decimal string exceeds {effective_max_len} character limit.",
                    remediation="Provide a bounded decimal string.",
                    value_preview=preview,
                )
            ]
        )

    lowered = raw.lower()
    if lowered in {
        "nan",
        "+nan",
        "-nan",
        "snan",
        "+snan",
        "-snan",
        "inf",
        "+inf",
        "-inf",
        "infinity",
        "+infinity",
        "-infinity",
    }:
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

    if not _STRICT_ASCII_DECIMAL_RE.fullmatch(raw):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=field_path,
                    message=(
                        "Malformed decimal literal; only strict ASCII base-10 decimals "
                        "(no underscores, scientific notation, or non-ASCII digits) are allowed."
                    ),
                    remediation="Provide a plain ASCII base-10 literal (e.g., '0.0725').",
                    value_preview=preview,
                )
            ]
        )

    try:
        dec = Decimal(raw)
    except InvalidOperation as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=field_path,
                    message="Malformed decimal literal.",
                    remediation="Provide a valid base-10 numeric string (e.g., '0.0725').",
                    value_preview=preview,
                )
            ]
        ) from exc

    return _validate_decimal_bounds(dec, field_path, preview, max_digits=max_digits)


def canonical_decimal_str(value: Decimal) -> str:
    """Format a bounded finite Decimal canonically without scientific notation or trailing zeros."""
    _validate_decimal_bounds(value, "decimal", safe_value_preview(value))
    if value == Decimal("0"):
        return "0"

    plain = format(value, "f")
    if "." in plain:
        plain = plain.rstrip("0").rstrip(".")
    if plain in {"", "-0"}:
        return "0"
    return plain


def canonical_output_decimal_str(value: Decimal) -> str:
    """Canonicalize any finite Decimal (including >64-digit ARSC or extreme exponents)."""
    raw_val: object = value
    if isinstance(raw_val, float):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.FLOAT_INPUT_FORBIDDEN,
                    field_path="decimal",
                    message="Binary float values cannot be serialized canonically.",
                    remediation="Pass a finite Decimal instance.",
                    value_preview=safe_value_preview(raw_val),
                )
            ]
        )
    if not isinstance(raw_val, Decimal):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="decimal",
                    message=f"Expected Decimal, got {type(raw_val).__name__}.",
                    remediation="Supply a finite Decimal instance.",
                    value_preview=safe_value_preview(value),
                )
            ]
        )
    if not value.is_finite():
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.NON_FINITE_DECIMAL,
                    field_path="decimal",
                    message="Non-finite Decimal (NaN, Infinity) cannot be serialized canonically.",
                    remediation="Eliminate NaN and Infinity outputs.",
                    value_preview=safe_value_preview(value),
                )
            ]
        )
    if value == Decimal("0"):
        return "0"

    tup = value.as_tuple()
    digits = list(tup.digits)
    exp = tup.exponent
    if not isinstance(exp, int):
        return "0"

    while len(digits) > 1 and digits[-1] == 0:
        digits.pop()
        exp += 1
    while digits and digits[0] == 0:
        digits.pop(0)
    if not digits:
        return "0"

    sign_prefix = "-" if tup.sign else ""
    digits_str = "".join(str(d) for d in digits)

    if 0 <= exp <= 64 and len(digits) + exp <= 320:
        return sign_prefix + digits_str + ("0" * exp)
    if -300 <= exp < 0 and max(len(digits), -exp) <= 320:
        frac_len = -exp
        if len(digits) > frac_len:
            split = len(digits) - frac_len
            return f"{sign_prefix}{digits_str[:split]}.{digits_str[split:]}"
        zeros = "0" * (frac_len - len(digits))
        return f"{sign_prefix}0.{zeros}{digits_str}"

    adj = exp + len(digits) - 1
    coeff = digits_str[0] if len(digits) == 1 else f"{digits_str[0]}.{digits_str[1:]}"
    return f"{sign_prefix}{coeff}E{adj:+d}"
