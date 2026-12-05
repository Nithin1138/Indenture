"""Term-sheet validation endpoint."""

from __future__ import annotations

from collections.abc import Mapping

from fastapi import APIRouter, Request

from indenture.api.errors import require_strict_json_dict
from indenture.api.schemas.requests import ValidateTermSheetRequest
from indenture.api.schemas.responses import (
    ApiErrorResponse,
    ErrorDetailModel,
    ValidateTermSheetResponse,
)
from indenture.api.services.valuation_service import validate_termsheet_dict
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

router = APIRouter(prefix="/api/v1", tags=["valuation"])


@router.post(
    "/termsheets/validate",
    response_model=ValidateTermSheetResponse,
    responses={400: {"model": ApiErrorResponse}, 422: {"model": ApiErrorResponse}},
    summary="Validate and compile a bond term sheet",
)
def validate_termsheet(
    body: ValidateTermSheetRequest,
    request: Request,
) -> ValidateTermSheetResponse:
    """Compile untrusted JSON into canonical contract or return structured validation errors."""
    _ = body
    raw_dict = require_strict_json_dict(getattr(request.state, "strict_json_dict", None))
    raw_ts = raw_dict.get("termsheet")
    if not isinstance(raw_ts, Mapping):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="termsheet",
                    message="termsheet must be a JSON object.",
                    remediation="Wrap contract fields in a termsheet JSON object.",
                )
            ]
        )
    result = validate_termsheet_dict(raw_ts)
    return ValidateTermSheetResponse(
        status=result["status"],
        instrument_id=result["instrument_id"],
        convention_fingerprint=result["convention_fingerprint"],
        canonical_contract=result["canonical_contract"],
        provenance=result["provenance"],
        warnings=result.get("warnings", []),
        errors=[ErrorDetailModel(**err) for err in result["errors"]],
    )
