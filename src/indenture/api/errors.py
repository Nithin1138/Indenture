"""Strict HTTP error categorization and JSON boundary validation helpers."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Literal

from pydantic import ValidationError

from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.schema.common import translate_pydantic_error

ErrorCategory = Literal["INPUT_ERROR", "VALIDATION_ERROR", "CALCULATION_ERROR"]

_INPUT_ERROR_CODES: frozenset[ErrorCode] = frozenset({ErrorCode.INPUT_FILE_ERROR})

_CALCULATION_ERROR_CODES: frozenset[ErrorCode] = frozenset(
    {
        ErrorCode.SOLVER_NON_CONVERGENCE,
        ErrorCode.SOLVER_BRACKET_FAILED,
        ErrorCode.DEGENERATE_ZERO_DISCOUNT_TIME,
        ErrorCode.INVALID_COMPOUNDING_DOMAIN,
        ErrorCode.INVALID_PRICE_TARGET,
        ErrorCode.ROUNDING_UNRESOLVED,
        ErrorCode.RECEIPT_INTEGRITY_MISMATCH,
        ErrorCode.REPLAY_STAGE_MISMATCH,
    }
)


def classify_error_category(details: tuple[ErrorDetail, ...]) -> ErrorCategory:
    """Separate input framing errors, schema/convention validation, and math/calculation errors."""
    codes = {detail.code for detail in details}
    if codes & _INPUT_ERROR_CODES:
        return "INPUT_ERROR"
    if codes & _CALCULATION_ERROR_CODES:
        return "CALCULATION_ERROR"
    return "VALIDATION_ERROR"


def format_error_response_payload(
    details: tuple[ErrorDetail, ...] | list[ErrorDetail],
    *,
    category: ErrorCategory | None = None,
) -> dict[str, object]:
    """Format Indenture error details into a canonical API error response."""
    detail_tuple = tuple(details)
    resolved_cat = category if category is not None else classify_error_category(detail_tuple)
    return {
        "error_category": resolved_cat,
        "errors": [detail.to_dict() for detail in detail_tuple],
        "status": "ERROR",
    }


def translate_request_validation_error(exc: ValidationError) -> list[dict[str, str | None]]:
    """Convert Pydantic validation errors into canonical ErrorDetail dictionaries."""
    translated = translate_pydantic_error(exc)
    return [detail.to_dict() for detail in translated.details]


def _reject_nonfinite_json_constant(token: str) -> object:
    raise ValueError(f"Non-standard JSON constant {token!r} is forbidden.")


def _reject_duplicate_json_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, val in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON object key {key!r} is forbidden.")
        result[key] = val
    return result


def validate_strict_json_object_bytes(raw_bytes: bytes, *, max_bytes: int) -> dict[str, object]:
    """Validate UTF-8, finite JSON constants, unique object keys, and byte-size cap."""
    if len(raw_bytes) > max_bytes:
        raise ValueError(f"PAYLOAD_TOO_LARGE:{len(raw_bytes)}")
    try:
        raw_text = raw_bytes.decode("utf-8")
        parsed = json.loads(
            raw_text,
            parse_constant=_reject_nonfinite_json_constant,
            object_pairs_hook=_reject_duplicate_json_keys,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="<body_json>",
                    message=f"Invalid strict JSON request body: {exc}",
                    remediation="Supply UTF-8 JSON with unique object keys and no NaN/Infinity.",
                )
            ]
        ) from exc

    if not isinstance(parsed, dict):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="<root>",
                    message="HTTP JSON request root must be an object.",
                    remediation="Wrap request fields in a JSON object {...}.",
                )
            ]
        )
    return parsed


def require_strict_json_dict(raw_obj: object) -> Mapping[str, Any]:
    """Ensure StrictJsonGuardMiddleware populated a validated JSON object mapping."""
    if not isinstance(raw_obj, Mapping):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="<body_json>",
                    message="Expected strict JSON request object.",
                    remediation="Supply a valid UTF-8 JSON object payload.",
                )
            ]
        )
    return raw_obj
