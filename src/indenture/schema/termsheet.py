"""Strict Pydantic input schemas for bond term sheets."""

from __future__ import annotations

from indenture.domain.enums import (
    BusinessDayConvention,
    DayCountConvention,
    DiscountDateBasis,
    GenerationDirection,
    InstrumentType,
    QuoteBasis,
    RoundingMode,
    StubRule,
    YieldCompoundingMethod,
)
from indenture.schema.common import (
    CurrencyCode,
    ExactBool,
    NonEmptyStr,
    NonNegativeInt,
    PositiveInt,
    StrictFinancialDecimal,
    StrictISODate,
    StrictSchemaModel,
)


class ScheduleConfigSchema(StrictSchemaModel):
    """Input schema for contractual schedule configuration."""

    generation_direction: GenerationDirection
    roll_convention: NonEmptyStr
    end_of_month: ExactBool
    stub_rule: StubRule
    business_day_convention: BusinessDayConvention
    calendar_id: NonEmptyStr
    calendar_version: NonEmptyStr
    holidays: tuple[StrictISODate, ...] | None = None


class SettlementConfigSchema(StrictSchemaModel):
    """Input schema for settlement date or settlement lag configuration."""

    trade_date: StrictISODate | None = None
    settlement_date: StrictISODate | None = None
    settlement_lag_business_days: NonNegativeInt | None = None
    settlement_calendar_id: NonEmptyStr | None = None


class YieldConventionSchema(StrictSchemaModel):
    """Input schema for yield compounding convention."""

    method: YieldCompoundingMethod
    compounding_frequency_per_year: PositiveInt
    time_basis: DayCountConvention
    discount_date_basis: DiscountDateBasis | None = None


class QuoteConfigSchema(StrictSchemaModel):
    """Input schema for price quote basis and rounding policy."""

    basis: QuoteBasis
    tick: StrictFinancialDecimal
    rounding_mode: RoundingMode


class TermSheetProvenanceSchema(StrictSchemaModel):
    """Input schema for term-sheet provenance metadata."""

    term_sheet_source: NonEmptyStr
    source_reference: NonEmptyStr


class TermSheetInput(StrictSchemaModel):
    """Top-level untrusted term-sheet input boundary schema."""

    schema_version: NonEmptyStr | None = None
    instrument_id: NonEmptyStr
    instrument_type: InstrumentType
    currency: CurrencyCode
    face_value_per_unit: StrictFinancialDecimal
    coupon_rate: StrictFinancialDecimal
    coupon_frequency_per_year: PositiveInt | None = None
    issue_date: StrictISODate
    accrual_start_date: StrictISODate
    first_coupon_date: StrictISODate | None = None
    last_coupon_date: StrictISODate | None = None
    maturity_date: StrictISODate
    schedule: ScheduleConfigSchema
    accrual_day_count: DayCountConvention
    settlement: SettlementConfigSchema
    yield_convention: YieldConventionSchema
    quote: QuoteConfigSchema
    provenance: TermSheetProvenanceSchema | None = None
