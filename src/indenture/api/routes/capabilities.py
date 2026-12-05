"""Engine scope & capability matrix endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from indenture import __version__
from indenture.api.dependencies import MAX_HTTP_BATCH_ITEMS, MAX_HTTP_REQUEST_BYTES
from indenture.api.schemas.responses import CapabilitiesResponse
from indenture.batch.models import DEFAULT_PARALLEL_THRESHOLD
from indenture.conventions import DEFAULT_CALENDAR_REGISTRY
from indenture.domain.enums import (
    BusinessDayConvention,
    DataProvenance,
    DayCountConvention,
    DemandEstimationMode,
    DiscountDateBasis,
    GenerationDirection,
    InstrumentType,
    MarketDataType,
    MarketQuoteUnit,
    QuoteBasis,
    RoundingMode,
    StubRule,
    YieldCompoundingMethod,
)
from indenture.pricing import DEFAULT_ARSC_PRECISION_LADDER
from indenture.receipts import RECEIPT_SCHEMA_VERSION

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get(
    "/capabilities",
    response_model=CapabilitiesResponse,
    summary="Release 1 supported conventions, instruments, and API limits",
)
def get_capabilities() -> CapabilitiesResponse:
    """Expose explicit supported conventions and document unsupported scope honestly."""
    calendar_ids = sorted({key[0] for key in DEFAULT_CALENDAR_REGISTRY.list_calendars()})
    return CapabilitiesResponse(
        engine_version=__version__,
        receipt_schema_version=RECEIPT_SCHEMA_VERSION,
        instrument_types=[item.value for item in InstrumentType],
        day_count_conventions=[item.value for item in DayCountConvention],
        calendars=calendar_ids,
        business_day_conventions=[item.value for item in BusinessDayConvention],
        stub_rules=[item.value for item in StubRule],
        generation_directions=[item.value for item in GenerationDirection],
        yield_compounding_methods=[item.value for item in YieldCompoundingMethod],
        discount_date_bases=[item.value for item in DiscountDateBasis],
        quote_bases=[item.value for item in QuoteBasis],
        rounding_modes=[item.value for item in RoundingMode],
        market_data_types=[item.value for item in MarketDataType],
        market_quote_units=[item.value for item in MarketQuoteUnit],
        demand_estimation_modes=[item.value for item in DemandEstimationMode],
        data_provenance_values=[item.value for item in DataProvenance],
        arsc_precision_ladder=list(DEFAULT_ARSC_PRECISION_LADDER),
        default_parallel_threshold=DEFAULT_PARALLEL_THRESHOLD,
        max_http_request_bytes=MAX_HTTP_REQUEST_BYTES,
        max_http_batch_items=MAX_HTTP_BATCH_ITEMS,
        unsupported_scope_notice=[
            (
                "Floating-rate notes, callable/putable bonds, and embedded options are not "
                "supported in Release 1."
            ),
            (
                "Ex-coupon windows, inflation-linked bonds, multi-currency FX curves, and live "
                "market feeds are out of scope."
            ),
            (
                "ARSC stability certification applies strictly to forward periodic "
                "yield-to-price valuation."
            ),
        ],
    )
