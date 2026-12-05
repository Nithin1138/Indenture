"""Immutable evidence receipt domain model."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from indenture.domain.canonical import canonical_json_encode
from indenture.receipts.canonical import ReceiptAlgorithmVersions


def _freeze_mapping(raw: Mapping[str, object]) -> MappingProxyType[str, object]:
    if isinstance(raw, MappingProxyType):
        return raw
    return MappingProxyType(dict(raw))


@dataclass(frozen=True, slots=True)
class ValuationEvidenceReceipt:
    """Deterministic, self-describing valuation evidence receipt (FR-REC-01..05)."""

    receipt_schema_version: str
    engine_version: str
    algorithm_versions: ReceiptAlgorithmVersions
    integrity_notice: str
    calculation_payload: Mapping[str, object] = field(default_factory=dict)
    calculation_hash: str = ""
    non_deterministic_metadata: Mapping[str, object] = field(default_factory=dict)
    non_deterministic_metadata_hash: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "calculation_payload", _freeze_mapping(self.calculation_payload))
        object.__setattr__(
            self,
            "non_deterministic_metadata",
            _freeze_mapping(self.non_deterministic_metadata),
        )

    def to_canonical_dict(self) -> dict[str, object]:
        """Serialize receipt cleanly into deterministic JSON-compatible structure."""
        return {
            "algorithm_versions": self.algorithm_versions.to_canonical_dict(),
            "calculation_hash": self.calculation_hash,
            "calculation_payload": dict(self.calculation_payload),
            "engine_version": self.engine_version,
            "integrity_notice": self.integrity_notice,
            "non_deterministic_metadata": dict(self.non_deterministic_metadata),
            "non_deterministic_metadata_hash": self.non_deterministic_metadata_hash,
            "receipt_schema_version": self.receipt_schema_version,
        }

    def to_canonical_json(self) -> str:
        """Encode complete receipt via Indenture's deterministic pure JSON serializer."""
        return canonical_json_encode(self.to_canonical_dict())
