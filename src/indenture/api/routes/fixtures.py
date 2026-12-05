"""Allow-listed read-only sample fixture endpoints (no arbitrary server paths)."""

from __future__ import annotations

from fastapi import APIRouter

from indenture.api.dependencies import FIXTURE_CATALOG, load_allowlisted_fixture
from indenture.api.schemas.responses import (
    ApiErrorResponse,
    FixtureDetailResponse,
    FixtureListResponse,
    FixtureSummaryModel,
)

router = APIRouter(prefix="/api/v1", tags=["fixtures"])


@router.get(
    "/fixtures",
    response_model=FixtureListResponse,
    summary="List allow-listed synthetic sample fixtures",
)
def list_fixtures() -> FixtureListResponse:
    """Return metadata for bundled read-only sample JSON fixtures."""
    return FixtureListResponse(
        fixtures=[
            FixtureSummaryModel(
                fixture_id=entry.fixture_id,
                category=entry.category,
                title=entry.title,
                description=entry.description,
                provenance_note=entry.provenance_note,
            )
            for entry in FIXTURE_CATALOG
        ]
    )


@router.get(
    "/fixtures/{fixture_id}",
    response_model=FixtureDetailResponse,
    responses={404: {"model": ApiErrorResponse}},
    summary="Load one allow-listed synthetic sample fixture payload",
)
def get_fixture(fixture_id: str) -> FixtureDetailResponse:
    """Return exact JSON content for an allow-listed sample fixture."""
    entry, payload = load_allowlisted_fixture(fixture_id)
    return FixtureDetailResponse(
        fixture_id=entry.fixture_id,
        category=entry.category,
        title=entry.title,
        description=entry.description,
        provenance_note=entry.provenance_note,
        payload=payload,
    )
