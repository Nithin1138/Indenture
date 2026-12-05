"""Strict UTF-8 JSON boundary decoding preserving exact base-10 numeric tokens."""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from typing import Any

from indenture.domain.decimals import canonical_decimal_str
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

_MAX_DECIMAL_TOKEN_LEN = 128
_MAX_SIGNIFICANT_DIGITS = 64
_MAX_ABS_ADJUSTED_EXP = 64
MAX_JSON_NESTING_DEPTH = 64


def _reject_nonfinite_json_constant(token: str) -> object:
    raise ValueError(f"Non-standard JSON constant {token!r} is forbidden.")


def _reject_duplicate_json_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, val in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON object key {key!r} is forbidden.")
        result[key] = val
    return result


def parse_json_decimal_token(token: str) -> Decimal:
    """Parse a raw JSON floating-point literal directly into Decimal without binary floats."""
    if len(token) > _MAX_DECIMAL_TOKEN_LEN:
        raise ValueError(
            f"JSON numeric literal exceeds {_MAX_DECIMAL_TOKEN_LEN} character length limit."
        )
    try:
        dec = Decimal(token)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal JSON literal {token!r}.") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite JSON literal {token!r} is forbidden.")
    return dec


def normalize_json_decimals_for_wire(value: object, *, _depth: int = 0) -> Any:
    """Convert parsed Decimal leaves to ASCII decimal strings for Pydantic JSON re-validation."""
    if _depth > MAX_JSON_NESTING_DEPTH:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="<body_json>",
                    message=f"JSON nesting exceeds {MAX_JSON_NESTING_DEPTH} depth limit.",
                    remediation="Flatten nested JSON arrays/objects within depth limits.",
                )
            ]
        )
    if isinstance(value, Decimal):
        tup = value.as_tuple()
        if (
            len(tup.digits) <= _MAX_SIGNIFICANT_DIGITS
            and abs(value.adjusted()) <= _MAX_ABS_ADJUSTED_EXP
        ):
            return canonical_decimal_str(value)
        return str(value)
    if isinstance(value, dict):
        return {k: normalize_json_decimals_for_wire(v, _depth=_depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        return [normalize_json_decimals_for_wire(item, _depth=_depth + 1) for item in value]
    return value


def decode_strict_json_object_bytes(
    raw_bytes: bytes,
    *,
    max_bytes: int,
    field_path: str = "<body_json>",
) -> dict[str, object]:
    """Validate UTF-8, finite constants, unique keys, and lossless JSON number parsing."""
    if len(raw_bytes) > max_bytes:
        raise ValueError(f"PAYLOAD_TOO_LARGE:{len(raw_bytes)}")
    try:
        raw_text = raw_bytes.decode("utf-8")
        parsed = json.loads(
            raw_text,
            parse_float=parse_json_decimal_token,
            parse_constant=_reject_nonfinite_json_constant,
            object_pairs_hook=_reject_duplicate_json_keys,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path=field_path,
                    message=f"Invalid strict JSON input: {exc}.",
                    remediation=(
                        "Supply strict UTF-8 JSON with unique object keys and no NaN/Infinity."
                    ),
                )
            ]
        ) from exc

    if not isinstance(parsed, dict):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="<root>",
                    message="JSON root must be an object.",
                    remediation="Wrap input fields in a JSON object {...}.",
                )
            ]
        )
    return parsed
