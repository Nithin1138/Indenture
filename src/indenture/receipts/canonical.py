"""Canonical serialization helpers, algorithm versions, and digest specs for receipts."""

from __future__ import annotations

from dataclasses import dataclass

from indenture.domain.canonical import sha256_canonical_json

RECEIPT_SCHEMA_VERSION = "1.0"
INTEGRITY_LIMITATION_NOTICE = (
    "Hash verification detects accidental or unauthorized modification only relative to an "
    "independently stored trusted calculation_hash. A self-contained JSON digest does not "
    "authenticate the issuer or prevent forgery by an actor able to rewrite both "
    "calculation_payload and calculation_hash; cryptographic signing or external anchoring "
    "is future scope."
)


@dataclass(frozen=True, slots=True)
class ReceiptAlgorithmVersions:
    """Explicit version identifiers for every deterministic calculation subsystem."""

    schedule: str = "1.0"
    day_count: str = "1.0"
    cashflows: str = "1.0"
    pricing: str = "1.0"
    solver: str = "1.0"
    risk: str = "1.0"
    arsc: str = "1.0"
    trust_gate: str = "1.0"
    receipt: str = "1.0"

    def to_canonical_dict(self) -> dict[str, str]:
        """Return canonical sorted dict for deterministic hashing."""
        return {
            "arsc": self.arsc,
            "cashflows": self.cashflows,
            "day_count": self.day_count,
            "pricing": self.pricing,
            "receipt": self.receipt,
            "risk": self.risk,
            "schedule": self.schedule,
            "solver": self.solver,
            "trust_gate": self.trust_gate,
        }


@dataclass(frozen=True, slots=True)
class StageDigests:
    """Per-stage SHA-256 digests enabling forensic replay mismatch diagnosis."""

    contract_hash: str
    market_snapshot_hash: str
    schedule_hash: str
    cashflow_hash: str
    valuation_hash: str
    arsc_hash: str | None
    verification_hash: str

    def to_canonical_dict(self) -> dict[str, object]:
        """Return sorted dict of stage digests."""
        return {
            "arsc_hash": self.arsc_hash,
            "cashflow_hash": self.cashflow_hash,
            "contract_hash": self.contract_hash,
            "market_snapshot_hash": self.market_snapshot_hash,
            "schedule_hash": self.schedule_hash,
            "valuation_hash": self.valuation_hash,
            "verification_hash": self.verification_hash,
        }


def compute_receipt_calculation_hash(
    *,
    receipt_schema_version: str,
    engine_version: str,
    algorithm_versions: dict[str, object],
    calculation_payload: dict[str, object],
) -> str:
    """Compute SHA-256 calculation_hash strictly excluding non-deterministic metadata."""
    envelope = {
        "algorithm_versions": algorithm_versions,
        "calculation_payload": calculation_payload,
        "engine_version": engine_version,
        "receipt_schema_version": receipt_schema_version,
    }
    return sha256_canonical_json(envelope)
