"""Immutable models, quality policies, and evidence structures for market snapshots."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from types import MappingProxyType
from typing import Protocol, runtime_checkable

from indenture.domain.canonical import canonical_json_encode, sha256_canonical_json
from indenture.domain.decimals import canonical_decimal_str, safe_value_preview
from indenture.domain.enums import (
    MarketDataType,
    MarketQuoteUnit,
    TrustOutcome,
    TrustReasonCode,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.numerics.context import reject_float_value


@runtime_checkable
class MarketQualityMetadataLike(Protocol):
    """Structural protocol satisfied by both schema and domain quality metadata."""

    @property
    def is_synthetic(self) -> bool: ...

    @property
    def quality_policy_id(self) -> str: ...

    @property
    def quality_policy_version(self) -> str: ...


@runtime_checkable
class MarketObservationLike(Protocol):
    """Structural protocol satisfied by schema and domain market observations."""

    @property
    def snapshot_schema_version(self) -> str: ...

    @property
    def snapshot_id(self) -> str: ...

    @property
    def instrument_id(self) -> str: ...

    @property
    def observed_at(self) -> datetime: ...

    @property
    def received_at(self) -> datetime: ...

    @property
    def data_type(self) -> MarketDataType: ...

    @property
    def value(self) -> Decimal: ...

    @property
    def unit(self) -> str: ...

    @property
    def currency(self) -> str: ...

    @property
    def source(self) -> str: ...

    @property
    def quality_metadata(self) -> MarketQualityMetadataLike: ...


def _require_non_empty_text(value: object, field_path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM,
                    field_path=field_path,
                    message=f"Required string field '{field_path}' must be non-empty.",
                    remediation=f"Provide a valid non-empty string for {field_path}.",
                    value_preview=safe_value_preview(value),
                )
            ]
        )
    return value.strip()


def _require_aware_datetime(value: object, field_path: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=field_path,
                    message=f"Timestamp '{field_path}' must be a timezone-aware datetime.",
                    remediation="Supply a timezone-aware ISO-8601 timestamp.",
                    value_preview=safe_value_preview(value),
                )
            ]
        )
    return value


@dataclass(frozen=True, slots=True)
class MarketQualityMetadata:
    """Domain provenance and quality policy tag for a market observation."""

    is_synthetic: bool
    quality_policy_id: str
    quality_policy_version: str

    def __post_init__(self) -> None:
        if not isinstance(self.is_synthetic, bool):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="quality_metadata.is_synthetic",
                        message="is_synthetic must be a strict boolean.",
                        remediation="Supply True or False.",
                    )
                ]
            )
        object.__setattr__(
            self,
            "quality_policy_id",
            _require_non_empty_text(self.quality_policy_id, "quality_metadata.quality_policy_id"),
        )
        object.__setattr__(
            self,
            "quality_policy_version",
            _require_non_empty_text(
                self.quality_policy_version, "quality_metadata.quality_policy_version"
            ),
        )

    def to_canonical_dict(self) -> dict[str, object]:
        """Return canonical deterministic representation."""
        return {
            "is_synthetic": self.is_synthetic,
            "quality_policy_id": self.quality_policy_id,
            "quality_policy_version": self.quality_policy_version,
        }


@dataclass(frozen=True, slots=True)
class MarketObservation:
    """Pure validated market-data observation entering the trust gate."""

    snapshot_schema_version: str
    snapshot_id: str
    instrument_id: str
    observed_at: datetime
    received_at: datetime
    data_type: MarketDataType
    value: Decimal
    unit: str
    currency: str
    source: str
    quality_metadata: MarketQualityMetadata

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "snapshot_schema_version",
            _require_non_empty_text(self.snapshot_schema_version, "snapshot_schema_version"),
        )
        object.__setattr__(
            self, "snapshot_id", _require_non_empty_text(self.snapshot_id, "snapshot_id")
        )
        object.__setattr__(
            self, "instrument_id", _require_non_empty_text(self.instrument_id, "instrument_id")
        )
        _require_aware_datetime(self.observed_at, "observed_at")
        _require_aware_datetime(self.received_at, "received_at")
        if not isinstance(self.data_type, MarketDataType):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="data_type",
                        message=f"Expected MarketDataType, got {type(self.data_type).__name__}.",
                        remediation="Supply a supported MarketDataType enum.",
                    )
                ]
            )
        checked_val = reject_float_value(self.value, "value")
        object.__setattr__(self, "value", checked_val)
        object.__setattr__(self, "unit", _require_non_empty_text(self.unit, "unit"))
        currency_clean = _require_non_empty_text(self.currency, "currency").upper()
        if len(currency_clean) != 3 or not currency_clean.isalpha() or not currency_clean.isascii():
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="currency",
                        message="Currency must be a 3-letter uppercase ASCII ISO-4217 code.",
                        remediation="Use ISO-4217 currency codes such as 'INR' or 'USD'.",
                        value_preview=safe_value_preview(self.currency),
                    )
                ]
            )
        object.__setattr__(self, "currency", currency_clean)
        if not isinstance(self.quality_metadata, MarketQualityMetadata):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="quality_metadata",
                        message="Expected MarketQualityMetadata instance.",
                        remediation="Supply a MarketQualityMetadata domain object.",
                    )
                ]
            )
        object.__setattr__(self, "source", _require_non_empty_text(self.source, "source"))

    def to_canonical_dict(self) -> dict[str, object]:
        """Return canonical deterministic representation."""
        return {
            "currency": self.currency,
            "data_type": self.data_type.value,
            "instrument_id": self.instrument_id,
            "observed_at": self.observed_at.isoformat(),
            "quality_metadata": self.quality_metadata.to_canonical_dict(),
            "received_at": self.received_at.isoformat(),
            "snapshot_id": self.snapshot_id,
            "snapshot_schema_version": self.snapshot_schema_version,
            "source": self.source,
            "unit": self.unit,
            "value": canonical_decimal_str(self.value),
        }


@dataclass(frozen=True, slots=True)
class DataTypeRulePolicy:
    """Explicit staleness, unit, and outlier thresholds for one MarketDataType."""

    allowed_units: frozenset[str]
    warn_max_age_seconds: int
    reject_max_age_seconds: int
    warn_min_value: Decimal | None = None
    warn_max_value: Decimal | None = None
    reject_min_value: Decimal | None = None
    reject_max_value: Decimal | None = None
    max_abs_deviation_from_peer_median: Decimal | None = None

    def __post_init__(self) -> None:
        if isinstance(self.warn_max_age_seconds, bool) or not isinstance(
            self.warn_max_age_seconds, int
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="policy.warn_max_age_seconds",
                        message="warn_max_age_seconds must be an integer.",
                        remediation="Supply a non-negative integer age limit in seconds.",
                    )
                ]
            )
        if isinstance(self.reject_max_age_seconds, bool) or not isinstance(
            self.reject_max_age_seconds, int
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="policy.reject_max_age_seconds",
                        message="reject_max_age_seconds must be an integer.",
                        remediation="Supply a non-negative integer age limit in seconds.",
                    )
                ]
            )
        if self.warn_max_age_seconds < 0 or self.reject_max_age_seconds < self.warn_max_age_seconds:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="policy.staleness_thresholds",
                        message=("Require 0 <= warn_max_age_seconds <= reject_max_age_seconds."),
                        remediation="Set warn threshold <= reject threshold (>= 0).",
                    )
                ]
            )
        if not self.allowed_units:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.MISSING_REQUIRED_TERM,
                        field_path="policy.allowed_units",
                        message="allowed_units cannot be empty.",
                        remediation="Specify at least one allowed unit string.",
                    )
                ]
            )
        norm_units = frozenset(
            u.value if isinstance(u, MarketQuoteUnit) else _require_non_empty_text(u, "unit")
            for u in self.allowed_units
        )
        object.__setattr__(self, "allowed_units", norm_units)

        for fname in (
            "warn_min_value",
            "warn_max_value",
            "reject_min_value",
            "reject_max_value",
            "max_abs_deviation_from_peer_median",
        ):
            raw = getattr(self, fname)
            if raw is not None:
                object.__setattr__(self, fname, reject_float_value(raw, f"policy.{fname}"))

        if (
            self.warn_min_value is not None
            and self.warn_max_value is not None
            and self.warn_min_value > self.warn_max_value
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="policy.warn_bounds",
                        message="warn_min_value cannot exceed warn_max_value.",
                        remediation="Ensure warn_min_value <= warn_max_value.",
                    )
                ]
            )
        if (
            self.reject_min_value is not None
            and self.reject_max_value is not None
            and self.reject_min_value > self.reject_max_value
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="policy.reject_bounds",
                        message="reject_min_value cannot exceed reject_max_value.",
                        remediation="Ensure reject_min_value <= reject_max_value.",
                    )
                ]
            )
        if (
            self.reject_min_value is not None
            and self.warn_min_value is not None
            and self.reject_min_value > self.warn_min_value
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="policy.min_thresholds",
                        message="reject_min_value cannot exceed warn_min_value.",
                        remediation="Ensure reject_min_value <= warn_min_value.",
                    )
                ]
            )
        if (
            self.warn_max_value is not None
            and self.reject_max_value is not None
            and self.warn_max_value > self.reject_max_value
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="policy.max_thresholds",
                        message="warn_max_value cannot exceed reject_max_value.",
                        remediation="Ensure warn_max_value <= reject_max_value.",
                    )
                ]
            )
        if (
            self.max_abs_deviation_from_peer_median is not None
            and self.max_abs_deviation_from_peer_median < Decimal("0")
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="policy.max_abs_deviation_from_peer_median",
                        message="max_abs_deviation_from_peer_median must be >= 0.",
                        remediation="Supply a non-negative Decimal deviation threshold.",
                    )
                ]
            )


@dataclass(frozen=True, slots=True)
class MarketQualityPolicy:
    """Explicit named market-data quality policy governing trust-gate rules."""

    policy_id: str
    policy_version: str
    instrument_profile: str
    rules_by_type: Mapping[MarketDataType, DataTypeRulePolicy] = field(default_factory=dict)
    max_clock_skew_seconds: int = 0
    require_policy_metadata_match: bool = True
    allow_exact_duplicate_dedup: bool = True
    allow_warn_outcomes: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "policy_id", _require_non_empty_text(self.policy_id, "policy.policy_id")
        )
        object.__setattr__(
            self,
            "policy_version",
            _require_non_empty_text(self.policy_version, "policy.policy_version"),
        )
        object.__setattr__(
            self,
            "instrument_profile",
            _require_non_empty_text(self.instrument_profile, "policy.instrument_profile"),
        )
        if (
            isinstance(self.max_clock_skew_seconds, bool)
            or not isinstance(self.max_clock_skew_seconds, int)
            or self.max_clock_skew_seconds < 0
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="policy.max_clock_skew_seconds",
                        message="max_clock_skew_seconds must be a non-negative integer.",
                        remediation="Use 0 or a small positive integer skew tolerance.",
                    )
                ]
            )
        if not self.rules_by_type:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.MISSING_REQUIRED_TERM,
                        field_path="policy.rules_by_type",
                        message="MarketQualityPolicy requires at least one MarketDataType rule.",
                        remediation="Declare explicit staleness/unit rules per MarketDataType.",
                    )
                ]
            )
        if not isinstance(self.rules_by_type, MappingProxyType):
            object.__setattr__(self, "rules_by_type", MappingProxyType(dict(self.rules_by_type)))


@dataclass(frozen=True, slots=True)
class ObservationTrustDecision:
    """Immutable per-observation audit outcome emitted by the trust gate."""

    observation_index: int
    snapshot_id: str
    instrument_id: str
    data_type: MarketDataType
    observed_at: datetime
    received_at: datetime
    value: Decimal
    unit: str
    currency: str
    source: str
    outcome: TrustOutcome
    reason_codes: tuple[TrustReasonCode, ...]
    explanation: str
    observation_hash: str

    def to_canonical_dict(self) -> dict[str, object]:
        """Return canonical dictionary for evidence serialization and digests."""
        return {
            "currency": self.currency,
            "data_type": self.data_type.value,
            "explanation": self.explanation,
            "instrument_id": self.instrument_id,
            "observation_hash": self.observation_hash,
            "observation_index": self.observation_index,
            "observed_at": self.observed_at.isoformat(),
            "outcome": self.outcome.value,
            "reason_codes": [code.value for code in self.reason_codes],
            "received_at": self.received_at.isoformat(),
            "snapshot_id": self.snapshot_id,
            "source": self.source,
            "unit": self.unit,
            "value": canonical_decimal_str(self.value),
        }


@dataclass(frozen=True, slots=True)
class TrustGateReport:
    """Complete trust-gate evaluation report across all submitted observations."""

    snapshot_id: str | None
    snapshot_schema_version: str | None
    instrument_id: str
    currency: str
    as_of: datetime
    policy_id: str
    policy_version: str
    decisions: tuple[ObservationTrustDecision, ...]
    accepted_observations: tuple[MarketObservation, ...]
    warned_observations: tuple[MarketObservation, ...]
    rejected_decisions: tuple[ObservationTrustDecision, ...]
    usable_observations: tuple[MarketObservation, ...]
    has_required_observation: bool
    required_data_type: MarketDataType | None
    trust_gate_status: TrustOutcome
    snapshot_hash: str

    def to_canonical_evidence_dict(self) -> dict[str, object]:
        """Serialize trust-gate evidence suitable for receipts."""
        return {
            "accepted_count": len(self.accepted_observations),
            "as_of": self.as_of.isoformat(),
            "currency": self.currency,
            "decisions": [d.to_canonical_dict() for d in self.decisions],
            "has_required_observation": self.has_required_observation,
            "instrument_id": self.instrument_id,
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "rejected_count": len(self.rejected_decisions),
            "required_data_type": (
                self.required_data_type.value if self.required_data_type is not None else None
            ),
            "snapshot_hash": self.snapshot_hash,
            "snapshot_id": self.snapshot_id,
            "snapshot_schema_version": self.snapshot_schema_version,
            "trust_gate_status": self.trust_gate_status.value,
            "warned_count": len(self.warned_observations),
        }


@dataclass(frozen=True, slots=True)
class ValidatedMarketSnapshot:
    """Immutable validated market snapshot bound to one instrument evaluation."""

    snapshot_id: str
    snapshot_schema_version: str
    instrument_id: str
    currency: str
    as_of: datetime
    policy_id: str
    policy_version: str
    observations: tuple[MarketObservation, ...]
    decisions: tuple[ObservationTrustDecision, ...]
    trust_status: TrustOutcome
    snapshot_hash: str

    def __post_init__(self) -> None:
        if self.trust_status == TrustOutcome.REJECT or not self.observations:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.MARKET_DATA_REJECTED,
                        field_path="market_snapshot",
                        message=(
                            "ValidatedMarketSnapshot cannot hold REJECT status or zero quotes."
                        ),
                        remediation=(
                            "Construct ValidatedMarketSnapshot via build_validated_snapshot."
                        ),
                    )
                ]
            )
        distinct_ids = {obs.snapshot_id for obs in self.observations}
        if distinct_ids != {self.snapshot_id}:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.SNAPSHOT_BINDING_ERROR,
                        field_path="market_snapshot.snapshot_id",
                        message=(
                            "All observations in ValidatedMarketSnapshot must share one "
                            "snapshot_id."
                        ),
                        remediation="Do not mix observations across incompatible snapshots.",
                    )
                ]
            )
        if any(
            obs.instrument_id != self.instrument_id or obs.currency != self.currency
            for obs in self.observations
        ):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.SNAPSHOT_BINDING_ERROR,
                        field_path="market_snapshot.observations",
                        message=(
                            "All observations in ValidatedMarketSnapshot must match snapshot "
                            "instrument_id and currency."
                        ),
                        remediation="Bind observations for a single instrument and currency only.",
                    )
                ]
            )
        expected_hash = sha256_canonical_json(self.to_canonical_dict())
        if self.snapshot_hash != expected_hash:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.SNAPSHOT_BINDING_ERROR,
                        field_path="market_snapshot.snapshot_hash",
                        message="Snapshot hash does not match canonical snapshot payload.",
                        remediation=(
                            "Construct ValidatedMarketSnapshot via build_validated_snapshot."
                        ),
                    )
                ]
            )

    def select_observation(
        self,
        data_type: MarketDataType | None = None,
    ) -> MarketObservation:
        """Select the unique usable observation (optionally filtered by ``data_type``)."""
        candidates = (
            [obs for obs in self.observations if obs.data_type == data_type]
            if data_type is not None
            else list(self.observations)
        )
        if not candidates:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.STALE_MARKET_DATA,
                        field_path="market_snapshot.observations",
                        message=(
                            f"Snapshot '{self.snapshot_id}' contains no usable "
                            f"{data_type.value if data_type else 'market'} observation."
                        ),
                        remediation=(
                            "Supply a fresh, accepted observation matching the required quote type."
                        ),
                    )
                ]
            )
        if len(candidates) > 1:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.SNAPSHOT_BINDING_ERROR,
                        field_path="market_snapshot.observations",
                        message=(
                            f"Snapshot '{self.snapshot_id}' contains {len(candidates)} candidate "
                            "observations; disambiguate data_type or supply a single quote."
                        ),
                        remediation="Specify data_type or deduplicate snapshot observations.",
                    )
                ]
            )
        return candidates[0]

    def to_canonical_dict(self) -> dict[str, object]:
        """Return canonical deterministic snapshot payload matching ``snapshot_hash``."""
        return {
            "as_of": self.as_of.isoformat(),
            "currency": self.currency,
            "decisions": [d.to_canonical_dict() for d in self.decisions],
            "instrument_id": self.instrument_id,
            "observations": [obs.to_canonical_dict() for obs in self.observations],
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "snapshot_id": self.snapshot_id,
            "snapshot_schema_version": self.snapshot_schema_version,
            "trust_status": self.trust_status.value,
        }

    def canonical_json(self) -> str:
        """Return canonical JSON representation without stdlib ``json`` I/O."""
        return canonical_json_encode(self.to_canonical_dict())
