"""Typed HTTP response schemas documenting OpenAPI contracts."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ApiResponseModel(BaseModel):
    """Base response model supporting clean OpenAPI documentation."""

    model_config = ConfigDict(extra="allow")


class ErrorDetailModel(ApiResponseModel):
    """Canonical structured error entry matching domain ErrorDetail."""

    code: str
    field_path: str
    message: str
    remediation: str
    value_preview: str | None = None


class ApiErrorResponse(ApiResponseModel):
    """Standardized error envelope separating input, validation, and calculation failures."""

    status: Literal["ERROR"]
    error_category: Literal["INPUT_ERROR", "VALIDATION_ERROR", "CALCULATION_ERROR"]
    errors: list[ErrorDetailModel]


class HealthResponse(ApiResponseModel):
    """Service health and engine version response."""

    status: Literal["OK"]
    product: str
    package: str
    version: str
    project_status: str
    api_schema_version: str
    python_version: str


class CapabilitiesResponse(ApiResponseModel):
    """Authoritative capability matrix exposing Release 1 financial scope & limits."""

    engine_version: str
    receipt_schema_version: str
    instrument_types: list[str]
    day_count_conventions: list[str]
    calendars: list[str]
    business_day_conventions: list[str]
    stub_rules: list[str]
    generation_directions: list[str]
    yield_compounding_methods: list[str]
    discount_date_bases: list[str] = Field(default_factory=list)
    quote_bases: list[str]
    rounding_modes: list[str]
    market_data_types: list[str]
    market_quote_units: list[str]
    demand_estimation_modes: list[str]
    data_provenance_values: list[str]
    arsc_precision_ladder: list[int]
    default_parallel_threshold: int
    max_http_request_bytes: int
    max_http_batch_items: int
    unsupported_scope_notice: list[str]


class FixtureSummaryModel(ApiResponseModel):
    """Metadata summary for one allow-listed sample fixture."""

    fixture_id: str
    category: str
    title: str
    description: str
    provenance_note: str


class FixtureListResponse(ApiResponseModel):
    """Allow-listed sample fixture catalog response."""

    fixtures: list[FixtureSummaryModel]


class FixtureDetailResponse(ApiResponseModel):
    """Single sample fixture payload response."""

    fixture_id: str
    category: str
    title: str
    description: str
    provenance_note: str
    payload: dict[str, Any]


class ValidateTermSheetResponse(ApiResponseModel):
    """Canonical contract compilation result."""

    status: Literal["VALID", "INVALID"]
    instrument_id: str | None = None
    convention_fingerprint: str | None = None
    canonical_contract: dict[str, Any] | None = None
    provenance: dict[str, Any] | None = None
    warnings: list[str] = Field(default_factory=list)
    errors: list[ErrorDetailModel]
