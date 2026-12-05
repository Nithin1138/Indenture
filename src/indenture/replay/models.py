"""Immutable models for deterministic receipt verification and replay."""

from __future__ import annotations

from dataclasses import dataclass

from indenture.domain.enums import ReplayOutcome
from indenture.receipts.models import ValuationEvidenceReceipt


@dataclass(frozen=True, slots=True)
class StageComparison:
    """Comparison outcome for a single deterministic pipeline stage digest."""

    stage: str
    expected_hash: str | None
    replayed_hash: str | None
    matches: bool
    detail: str

    def to_canonical_dict(self) -> dict[str, object]:
        """Return canonical dictionary representation of this stage comparison."""
        return {
            "detail": self.detail,
            "expected_hash": self.expected_hash,
            "matches": self.matches,
            "replayed_hash": self.replayed_hash,
            "stage": self.stage,
        }


@dataclass(frozen=True, slots=True)
class ReplayVerificationResult:
    """Complete result of deterministic receipt verification and pipeline replay."""

    outcome: ReplayOutcome
    receipt_schema_version: str | None
    engine_version: str | None
    stored_calculation_hash: str | None
    recomputed_payload_hash: str | None
    replayed_calculation_hash: str | None
    trusted_digest: str | None
    self_hash_matches: bool
    trusted_digest_matches: bool | None
    version_compatible: bool
    verification_status: str | None
    stage_comparisons: tuple[StageComparison, ...]
    mismatches: tuple[str, ...]
    reason: str
    replayed_receipt: ValuationEvidenceReceipt | None

    def to_canonical_dict(self) -> dict[str, object]:
        """Return canonical JSON-compatible dictionary of the replay verification report."""
        return {
            "engine_version": self.engine_version,
            "mismatches": list(self.mismatches),
            "outcome": self.outcome.value,
            "reason": self.reason,
            "receipt_schema_version": self.receipt_schema_version,
            "recomputed_payload_hash": self.recomputed_payload_hash,
            "replayed_calculation_hash": self.replayed_calculation_hash,
            "self_hash_matches": self.self_hash_matches,
            "stage_comparisons": [s.to_canonical_dict() for s in self.stage_comparisons],
            "stored_calculation_hash": self.stored_calculation_hash,
            "trusted_digest": self.trusted_digest,
            "trusted_digest_matches": self.trusted_digest_matches,
            "verification_status": self.verification_status,
            "version_compatible": self.version_compatible,
        }
