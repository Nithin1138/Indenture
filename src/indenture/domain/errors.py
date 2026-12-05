"""Typed domain errors and stable error codes for Indenture."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class ErrorCode(StrEnum):
    """Stable machine-readable error codes across Indenture."""

    MISSING_REQUIRED_TERM = "MISSING_REQUIRED_TERM"
    FLOAT_INPUT_FORBIDDEN = "FLOAT_INPUT_FORBIDDEN"
    NON_FINITE_DECIMAL = "NON_FINITE_DECIMAL"
    INVALID_INPUT_TYPE = "INVALID_INPUT_TYPE"
    UNKNOWN_FIELD_FORBIDDEN = "UNKNOWN_FIELD_FORBIDDEN"
    UNSUPPORTED_CONVENTION = "UNSUPPORTED_CONVENTION"
    MISSING_CONVENTION_CONTEXT = "MISSING_CONVENTION_CONTEXT"
    UNSUPPORTED_CONVENTION_CONTEXT = "UNSUPPORTED_CONVENTION_CONTEXT"
    INVALID_DATE_ORDER = "INVALID_DATE_ORDER"
    INVALID_EOM_ANCHOR = "INVALID_EOM_ANCHOR"
    INVALID_SCHEDULE_STUB = "INVALID_SCHEDULE_STUB"
    AMBIGUOUS_SETTLEMENT = "AMBIGUOUS_SETTLEMENT"
    AMBIGUOUS_SETTLEMENT_ON_PAYMENT_BOUNDARY = "AMBIGUOUS_SETTLEMENT_ON_PAYMENT_BOUNDARY"
    MATURED_INSTRUMENT = "MATURED_INSTRUMENT"
    INVALID_COMPOUNDING_DOMAIN = "INVALID_COMPOUNDING_DOMAIN"
    INVALID_PRICE_TARGET = "INVALID_PRICE_TARGET"
    DEGENERATE_ZERO_DISCOUNT_TIME = "DEGENERATE_ZERO_DISCOUNT_TIME"
    SOLVER_BRACKET_FAILED = "SOLVER_BRACKET_FAILED"
    SOLVER_NON_CONVERGENCE = "SOLVER_NON_CONVERGENCE"
    STALE_MARKET_DATA = "STALE_MARKET_DATA"
    CONFLICTING_MARKET_DATA = "CONFLICTING_MARKET_DATA"
    MARKET_DATA_REJECTED = "MARKET_DATA_REJECTED"
    SNAPSHOT_BINDING_ERROR = "SNAPSHOT_BINDING_ERROR"
    ROUNDING_UNRESOLVED = "ROUNDING_UNRESOLVED"
    RECEIPT_INTEGRITY_MISMATCH = "RECEIPT_INTEGRITY_MISMATCH"
    UNSUPPORTED_REPLAY_VERSION = "UNSUPPORTED_REPLAY_VERSION"
    REPLAY_STAGE_MISMATCH = "REPLAY_STAGE_MISMATCH"
    INSUFFICIENT_DEMAND_DATA = "INSUFFICIENT_DEMAND_DATA"
    INPUT_FILE_ERROR = "INPUT_FILE_ERROR"


@dataclass(frozen=True, slots=True)
class ErrorDetail:
    """Structured error entry identifying field path, reason, and remediation."""

    code: ErrorCode
    field_path: str
    message: str
    remediation: str
    value_preview: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        """Serialize error detail into a JSON-safe dictionary."""
        return {
            "code": self.code.value,
            "field_path": self.field_path,
            "message": self.message,
            "remediation": self.remediation,
            "value_preview": self.value_preview,
        }


class IndentureError(Exception):
    """Base exception carrying structured validation or calculation errors."""

    def __init__(self, details: Sequence[ErrorDetail]) -> None:
        if not details:
            raise ValueError("IndentureError requires at least one ErrorDetail.")
        self.details: tuple[ErrorDetail, ...] = tuple(details)
        summary = "; ".join(f"[{d.code.value}] {d.field_path}: {d.message}" for d in self.details)
        super().__init__(summary)
