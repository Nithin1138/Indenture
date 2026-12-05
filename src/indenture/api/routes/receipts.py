"""Receipt digest integrity verification and deterministic pipeline replay endpoints."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import APIRouter, Request

from indenture.api.errors import require_strict_json_dict
from indenture.api.schemas.requests import ReceiptVerifyRequest
from indenture.api.schemas.responses import ApiErrorResponse
from indenture.api.services.replay_service import (
    parse_optional_trusted_digest,
    replay_receipt_full,
    verify_receipt_digest_only,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

router = APIRouter(prefix="/api/v1", tags=["verification"])


@router.post(
    "/receipts/verify",
    responses={400: {"model": ApiErrorResponse}, 422: {"model": ApiErrorResponse}},
    summary="Verify SHA-256 payload/stage digests and version compatibility without full replay",
)
def verify_receipt(
    body: ReceiptVerifyRequest,
    request: Request,
) -> dict[str, Any]:
    """Check canonical SHA-256 digests and version envelope on an uploaded valuation receipt."""
    _ = body
    raw_dict = require_strict_json_dict(getattr(request.state, "strict_json_dict", None))
    raw_receipt = raw_dict.get("receipt")
    if not isinstance(raw_receipt, Mapping):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="receipt",
                    message="receipt must be a JSON object.",
                    remediation="Wrap receipt JSON under {'receipt': {...}}.",
                )
            ]
        )
    trusted = parse_optional_trusted_digest(raw_dict.get("trusted_digest"))
    return verify_receipt_digest_only(raw_receipt, trusted_digest=trusted)


@router.post(
    "/receipts/replay",
    responses={400: {"model": ApiErrorResponse}, 422: {"model": ApiErrorResponse}},
    summary="Re-execute the deterministic calculation pipeline and verify stage hashes",
)
def replay_receipt(
    body: ReceiptVerifyRequest,
    request: Request,
) -> dict[str, Any]:
    """Perform end-to-end deterministic receipt replay and mismatch diagnosis."""
    _ = body
    raw_dict = require_strict_json_dict(getattr(request.state, "strict_json_dict", None))
    raw_receipt = raw_dict.get("receipt")
    if not isinstance(raw_receipt, dict):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="receipt",
                    message="receipt must be a JSON object.",
                    remediation="Wrap receipt JSON under {'receipt': {...}}.",
                )
            ]
        )
    trusted = parse_optional_trusted_digest(raw_dict.get("trusted_digest"))
    return replay_receipt_full(raw_receipt, trusted_digest=trusted)
