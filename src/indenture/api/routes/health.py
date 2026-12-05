"""Health endpoint."""

from __future__ import annotations

import sys

from fastapi import APIRouter

from indenture import PROJECT_STATUS, __version__
from indenture.api.dependencies import API_SCHEMA_VERSION
from indenture.api.schemas.responses import HealthResponse

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get("/health", response_model=HealthResponse, summary="Service health and engine version")
def get_health() -> HealthResponse:
    """Return engine, API schema, and runtime version status."""
    return HealthResponse(
        status="OK",
        product="Indenture",
        package="indenture",
        version=__version__,
        project_status=PROJECT_STATUS,
        api_schema_version=API_SCHEMA_VERSION,
        python_version=(
            f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        ),
    )
