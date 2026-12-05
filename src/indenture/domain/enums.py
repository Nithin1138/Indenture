"""Explicit enumerations for Indenture financial contracts and analytics."""

from __future__ import annotations

from enum import StrEnum


class InstrumentType(StrEnum):
    """Supported Release 1 bond structures."""

    FIXED_RATE_BULLET = "FIXED_RATE_BULLET"
    ZERO_COUPON = "ZERO_COUPON"


class DayCountConvention(StrEnum):
    """Explicitly named Release 1 day-count conventions."""

    THIRTY_360_US_NASD = "30_360_US_NASD"
    THIRTY_E_360_EURO = "30E_360_EURO"
    ACT_360 = "ACT_360"
    ACT_365F = "ACT_365F"
    ACT_ACT_ISDA = "ACT_ACT_ISDA"
    ACT_ACT_ICMA = "ACT_ACT_ICMA"


class GenerationDirection(StrEnum):
    """Schedule date generation direction."""

    BACKWARD = "BACKWARD"
    FORWARD = "FORWARD"


class StubRule(StrEnum):
    """Explicit schedule stub rule."""

    NONE = "NONE"
    SHORT_INITIAL = "SHORT_INITIAL"
    LONG_INITIAL = "LONG_INITIAL"
    SHORT_FINAL = "SHORT_FINAL"
    LONG_FINAL = "LONG_FINAL"


class BusinessDayConvention(StrEnum):
    """Business-day payment-date adjustment algorithms."""

    UNADJUSTED = "UNADJUSTED"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"


class YieldCompoundingMethod(StrEnum):
    """Supported yield compounding models."""

    NOMINAL_PERIODIC = "NOMINAL_PERIODIC"


class DiscountDateBasis(StrEnum):
    """Explicit target date used for periodic yield-to-price discounting."""

    ADJUSTED_PAYMENT_DATE = "ADJUSTED_PAYMENT_DATE"
    UNADJUSTED_ACCRUAL_DATE = "UNADJUSTED_ACCRUAL_DATE"


class QuoteBasis(StrEnum):
    """Supported bond price quotation bases."""

    PER_100_FACE = "PER_100_FACE"


class RoundingMode(StrEnum):
    """Explicit Decimal output rounding modes."""

    ROUND_HALF_UP = "ROUND_HALF_UP"
    ROUND_HALF_EVEN = "ROUND_HALF_EVEN"
    ROUND_FLOOR = "ROUND_FLOOR"
    ROUND_CEILING = "ROUND_CEILING"
    ROUND_DOWN = "ROUND_DOWN"
    ROUND_UP = "ROUND_UP"


class MarketDataType(StrEnum):
    """Supported market-data quote types."""

    YIELD = "YIELD"
    CLEAN_PRICE = "CLEAN_PRICE"
    DIRTY_PRICE = "DIRTY_PRICE"
    DISCOUNT_FACTOR = "DISCOUNT_FACTOR"


class MarketQuoteUnit(StrEnum):
    """Canonical units paired explicitly with MarketDataType."""

    DECIMAL_ANNUAL_YIELD = "DECIMAL_ANNUAL_YIELD"
    PER_100_FACE = "PER_100_FACE"
    CURRENCY_AMOUNT = "CURRENCY_AMOUNT"
    UNITLESS_FACTOR = "UNITLESS_FACTOR"


class TrustOutcome(StrEnum):
    """Explicit market-data trust gate outcome classifications."""

    ACCEPT = "ACCEPT"
    WARN = "WARN"
    REJECT = "REJECT"


class TrustReasonCode(StrEnum):
    """Machine-readable reason codes emitted by the market-data trust gate."""

    VALID_OBSERVATION = "VALID_OBSERVATION"
    EXACT_DUPLICATE_DEDUPLICATED = "EXACT_DUPLICATE_DEDUPLICATED"
    CONFLICTING_DUPLICATE_OBSERVATION = "CONFLICTING_DUPLICATE_OBSERVATION"
    MISSING_REQUIRED_OBSERVATION = "MISSING_REQUIRED_OBSERVATION"
    INSTRUMENT_MISMATCH = "INSTRUMENT_MISMATCH"
    CURRENCY_MISMATCH = "CURRENCY_MISMATCH"
    INCOMPATIBLE_UNIT = "INCOMPATIBLE_UNIT"
    FUTURE_OBSERVATION_TIMESTAMP = "FUTURE_OBSERVATION_TIMESTAMP"
    BORDER_STALE_OBSERVATION = "BORDER_STALE_OBSERVATION"
    STALE_OBSERVATION = "STALE_OBSERVATION"
    OUTLIER_WARN = "OUTLIER_WARN"
    OUTLIER_REJECT = "OUTLIER_REJECT"
    POLICY_METADATA_MISMATCH = "POLICY_METADATA_MISMATCH"
    UNSUPPORTED_DATA_TYPE = "UNSUPPORTED_DATA_TYPE"
    SNAPSHOT_CONFLICT = "SNAPSHOT_CONFLICT"


class ArscStatus(StrEnum):
    """Adaptive Rounding Stability Certificate quote stability outcome."""

    STABLE = "STABLE"
    ROUNDING_UNRESOLVED = "ROUNDING_UNRESOLVED"


class ReplayOutcome(StrEnum):
    """Deterministic receipt verification and replay outcome."""

    VERIFIED = "VERIFIED"
    MISMATCH = "MISMATCH"
    UNSUPPORTED_VERSION = "UNSUPPORTED_VERSION"


class PriceBasis(StrEnum):
    """Price basis for demand observations, order books, and targets."""

    CLEAN_PRICE = "CLEAN_PRICE"
    DIRTY_PRICE = "DIRTY_PRICE"


class DemandEstimationMode(StrEnum):
    """Separated demand estimation methodologies (ADR-003)."""

    OBSERVED_PRICE_QUANTITY = "OBSERVED_PRICE_QUANTITY"
    ORDERBOOK_IMPLIED = "ORDERBOOK_IMPLIED"


class DataProvenance(StrEnum):
    """Orthogonal provenance classification for demand inputs/outputs."""

    EMPIRICAL = "EMPIRICAL"
    SYNTHETIC_EXPERIMENT = "SYNTHETIC_EXPERIMENT"


class ObservationType(StrEnum):
    """Granular empirical/synthetic quantity meaning (FR-DEM-10)."""

    INDICATION = "INDICATION"
    SUBMITTED_ORDER = "SUBMITTED_ORDER"
    ACCEPTED_BID = "ACCEPTED_BID"
    EXECUTED_TRADE_PROXY = "EXECUTED_TRADE_PROXY"


class OrderLimitType(StrEnum):
    """Investor order limit specification."""

    MINIMUM_YIELD = "MINIMUM_YIELD"
    MAXIMUM_PRICE = "MAXIMUM_PRICE"


class AuctionMethod(StrEnum):
    """Explicit auction clearing pricing mechanisms."""

    MULTIPLE_PRICE = "MULTIPLE_PRICE"
    UNIFORM_PRICE = "UNIFORM_PRICE"


class TieBreakingRule(StrEnum):
    """Tie-breaking rules at marginal auction clearing levels."""

    PRO_RATA = "PRO_RATA"
    FIFO_ORDER_ID = "FIFO_ORDER_ID"


class NonCompetitiveAllocationMode(StrEnum):
    """Explicit auction non-competitive bid handling modes."""

    NONE = "NONE"
    CAPPED_PRO_RATA = "CAPPED_PRO_RATA"
