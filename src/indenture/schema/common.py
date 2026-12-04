"""Common strict Pydantic base types and error translation helpers."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, StrictBool, ValidationError

from indenture.domain.decimals import parse_strict_decimal, safe_value_preview
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

CUSTOM_ERR_PREFIX = "INDENTURE_ERR::"


def custom_validation_error(code: ErrorCode, message: str, remediation: str) -> ValueError:
    """Encode a typed ErrorCode payload for Pydantic validator translation."""
    return ValueError(f"{CUSTOM_ERR_PREFIX}{code.value}::{message}::{remediation}")


class StrictSchemaModel(BaseModel):
    """Base Pydantic model forbidding unknown fields and implicit scalar coercion."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )


def _validate_strict_decimal(value: object) -> Decimal:
    try:
        return parse_strict_decimal(value, field_path="value")
    except IndentureError as exc:
        detail = exc.details[0]
        raise custom_validation_error(detail.code, detail.message, detail.remediation) from exc


def _validate_strict_iso_date(value: object) -> date:
    if isinstance(value, datetime):
        raise custom_validation_error(
            ErrorCode.INVALID_INPUT_TYPE,
            "Expected ISO-8601 date (YYYY-MM-DD), got datetime.",
            "Supply a date string formatted as YYYY-MM-DD.",
        )
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise custom_validation_error(
            ErrorCode.INVALID_INPUT_TYPE,
            f"Expected ISO-8601 date string, got {type(value).__name__}.",
            "Supply a date string formatted as YYYY-MM-DD.",
        )
    raw = value.strip()
    if len(raw) != 10 or raw[4] != "-" or raw[7] != "-":
        raise custom_validation_error(
            ErrorCode.INVALID_INPUT_TYPE,
            "Date string must match strict ISO-8601 format YYYY-MM-DD.",
            "Use YYYY-MM-DD (e.g., '2026-02-10').",
        )
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise custom_validation_error(
            ErrorCode.INVALID_INPUT_TYPE,
            "Invalid calendar date.",
            "Verify year, month, and day values.",
        ) from exc


def _validate_aware_datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        raw = value.strip()
        try:
            dt = datetime.fromisoformat(raw)
        except ValueError as exc:
            raise custom_validation_error(
                ErrorCode.INVALID_INPUT_TYPE,
                "Invalid ISO-8601 timestamp.",
                "Use ISO-8601 timestamp with explicit timezone offset.",
            ) from exc
    else:
        raise custom_validation_error(
            ErrorCode.INVALID_INPUT_TYPE,
            f"Expected ISO-8601 datetime string, got {type(value).__name__}.",
            "Use an ISO-8601 datetime string with timezone offset.",
        )

    if dt.tzinfo is None or dt.utcoffset() is None:
        raise custom_validation_error(
            ErrorCode.INVALID_INPUT_TYPE,
            "Naive timestamps without timezone offset are forbidden.",
            "Include explicit timezone offset (e.g., '+05:30' or 'Z').",
        )
    return dt


def _validate_non_empty_str(value: object) -> str:
    if not isinstance(value, str):
        raise custom_validation_error(
            ErrorCode.INVALID_INPUT_TYPE,
            f"Expected non-empty string, got {type(value).__name__}.",
            "Supply a non-empty text string.",
        )
    stripped = value.strip()
    if not stripped:
        raise custom_validation_error(
            ErrorCode.MISSING_REQUIRED_TERM,
            "Blank string is not allowed for required identifier/field.",
            "Provide a non-empty value.",
        )
    return stripped


def _validate_currency_code(value: object) -> str:
    text = _validate_non_empty_str(value)
    upper = text.upper()
    if len(upper) != 3 or not upper.isalpha() or not upper.isascii():
        raise custom_validation_error(
            ErrorCode.INVALID_INPUT_TYPE,
            f"Invalid currency code {text!r}.",
            "Use a 3-letter ASCII ISO currency code (e.g., 'INR', 'USD').",
        )
    return upper


def _validate_positive_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise custom_validation_error(
            ErrorCode.INVALID_INPUT_TYPE,
            f"Expected integer, got {type(value).__name__}.",
            "Provide an integer value.",
        )
    if value <= 0:
        raise custom_validation_error(
            ErrorCode.INVALID_INPUT_TYPE,
            "Expected strictly positive integer (> 0).",
            "Provide a positive integer.",
        )
    return value


def _validate_non_negative_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise custom_validation_error(
            ErrorCode.INVALID_INPUT_TYPE,
            f"Expected integer, got {type(value).__name__}.",
            "Provide a non-negative integer.",
        )
    if value < 0:
        raise custom_validation_error(
            ErrorCode.INVALID_INPUT_TYPE,
            "Expected non-negative integer (>= 0).",
            "Provide an integer >= 0.",
        )
    return value


StrictFinancialDecimal = Annotated[Decimal, BeforeValidator(_validate_strict_decimal)]
StrictISODate = Annotated[date, BeforeValidator(_validate_strict_iso_date)]
AwareISODatetime = Annotated[datetime, BeforeValidator(_validate_aware_datetime)]
NonEmptyStr = Annotated[str, BeforeValidator(_validate_non_empty_str)]
CurrencyCode = Annotated[str, BeforeValidator(_validate_currency_code)]
PositiveInt = Annotated[int, BeforeValidator(_validate_positive_int)]
NonNegativeInt = Annotated[int, BeforeValidator(_validate_non_negative_int)]
ExactBool = StrictBool


def translate_pydantic_error(exc: ValidationError) -> IndentureError:
    """Convert a Pydantic ValidationError into a structured IndentureError."""
    details: list[ErrorDetail] = []
    for err in exc.errors(include_url=False):
        loc = ".".join(str(part) for part in err.get("loc", ())) or "<root>"
        err_type = str(err.get("type", ""))
        raw_msg = str(err.get("msg", "Validation failed."))
        preview = safe_value_preview(err.get("input")) if err_type != "missing" else None

        if CUSTOM_ERR_PREFIX in raw_msg:
            payload = raw_msg.split(CUSTOM_ERR_PREFIX, 1)[1]
            parts = payload.split("::", 2)
            if len(parts) == 3:
                code_str, message, remediation = parts
                details.append(
                    ErrorDetail(
                        code=ErrorCode(code_str),
                        field_path=loc,
                        message=message,
                        remediation=remediation,
                        value_preview=preview,
                    )
                )
                continue

        if err_type == "missing":
            code = ErrorCode.MISSING_REQUIRED_TERM
            remediation = f"Provide required field '{loc}'; hidden defaults are not allowed."
        elif err_type == "extra_forbidden":
            code = ErrorCode.UNKNOWN_FIELD_FORBIDDEN
            remediation = f"Remove unrecognized field '{loc}' or use a supported schema version."
        elif err_type in {"enum", "literal_error"}:
            code = ErrorCode.UNSUPPORTED_CONVENTION
            remediation = f"Supply a supported enumeration value for '{loc}'."
        else:
            code = ErrorCode.INVALID_INPUT_TYPE
            remediation = f"Verify the value and type supplied for '{loc}'."

        details.append(
            ErrorDetail(
                code=code,
                field_path=loc,
                message=raw_msg,
                remediation=remediation,
                value_preview=preview,
            )
        )

    return IndentureError(details)
