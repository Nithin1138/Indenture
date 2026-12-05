"""Digest verification and deterministic receipt replay services."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from indenture.domain.canonical import DEFAULT_ENGINE_VERSION, sha256_canonical_json
from indenture.domain.enums import ReplayOutcome
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.receipts import (
    INTEGRITY_LIMITATION_NOTICE,
    RECEIPT_SCHEMA_VERSION,
    ReceiptAlgorithmVersions,
    compute_receipt_calculation_hash,
)
from indenture.replay import verify_and_replay_receipt

_SHA256_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_EXPECTED_VERSIONS = ReceiptAlgorithmVersions().to_canonical_dict()
_STAGE_MAP: tuple[tuple[str, str], ...] = (
    ("contract_hash", "canonical_contract"),
    ("market_snapshot_hash", "market_snapshot"),
    ("schedule_hash", "schedule_trace"),
    ("cashflow_hash", "cashflow_trace"),
    ("valuation_hash", "valuation_result"),
    ("arsc_hash", "arsc_certificate"),
    ("verification_hash", "verification_result"),
)


def parse_optional_trusted_digest(raw_digest: object) -> str | None:
    """Validate optional external trusted SHA-256 digest anchor."""
    if raw_digest is None:
        return None
    if not isinstance(raw_digest, str) or not _SHA256_DIGEST_RE.match(raw_digest):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="trusted_digest",
                    message="trusted_digest must be a sha256:<64 lowercase hex> string or null.",
                    remediation="Provide a valid sha256:... calculation_hash or null.",
                )
            ]
        )
    return raw_digest


def verify_receipt_digest_only(
    raw_receipt: Mapping[str, Any],
    *,
    trusted_digest: str | None = None,
) -> dict[str, Any]:
    """Verify receipt envelope versions, stage digests, and calculation_hash without replay."""
    schema_ver = raw_receipt.get("receipt_schema_version")
    engine_ver = raw_receipt.get("engine_version")
    alg_vers = raw_receipt.get("algorithm_versions")
    stored_hash = raw_receipt.get("calculation_hash")
    payload = raw_receipt.get("calculation_payload")
    meta = raw_receipt.get("non_deterministic_metadata")
    meta_hash = raw_receipt.get("non_deterministic_metadata_hash")

    if not isinstance(schema_ver, str) or not isinstance(engine_ver, str):
        return {
            "verification_mode": "DIGEST_INTEGRITY_ONLY",
            "outcome": ReplayOutcome.MISMATCH.value,
            "receipt_schema_version": schema_ver if isinstance(schema_ver, str) else None,
            "engine_version": engine_ver if isinstance(engine_ver, str) else None,
            "version_compatible": False,
            "self_hash_matches": False,
            "metadata_hash_matches": False,
            "trusted_digest": trusted_digest,
            "trusted_digest_matches": None,
            "stored_calculation_hash": stored_hash if isinstance(stored_hash, str) else None,
            "recomputed_payload_hash": None,
            "stage_comparisons": [],
            "mismatches": ["Receipt header missing receipt_schema_version or engine_version."],
            "integrity_notice": INTEGRITY_LIMITATION_NOTICE,
            "reason": "Malformed receipt envelope.",
        }

    if (
        schema_ver != RECEIPT_SCHEMA_VERSION
        or engine_ver != DEFAULT_ENGINE_VERSION
        or alg_vers != _EXPECTED_VERSIONS
    ):
        return {
            "verification_mode": "DIGEST_INTEGRITY_ONLY",
            "outcome": ReplayOutcome.UNSUPPORTED_VERSION.value,
            "receipt_schema_version": schema_ver,
            "engine_version": engine_ver,
            "version_compatible": False,
            "self_hash_matches": False,
            "metadata_hash_matches": False,
            "trusted_digest": trusted_digest,
            "trusted_digest_matches": None,
            "stored_calculation_hash": stored_hash if isinstance(stored_hash, str) else None,
            "recomputed_payload_hash": None,
            "stage_comparisons": [],
            "mismatches": [
                (
                    "Receipt version metadata does not match active Indenture "
                    "engine/algorithm versions."
                )
            ],
            "integrity_notice": INTEGRITY_LIMITATION_NOTICE,
            "reason": (f"Unsupported version metadata (schema={schema_ver}, engine={engine_ver})."),
        }

    if not isinstance(payload, dict) or not isinstance(alg_vers, dict):
        return {
            "verification_mode": "DIGEST_INTEGRITY_ONLY",
            "outcome": ReplayOutcome.MISMATCH.value,
            "receipt_schema_version": schema_ver,
            "engine_version": engine_ver,
            "version_compatible": True,
            "self_hash_matches": False,
            "metadata_hash_matches": False,
            "trusted_digest": trusted_digest,
            "trusted_digest_matches": None,
            "stored_calculation_hash": stored_hash if isinstance(stored_hash, str) else None,
            "recomputed_payload_hash": None,
            "stage_comparisons": [],
            "mismatches": ["calculation_payload must be a canonical JSON object."],
            "integrity_notice": INTEGRITY_LIMITATION_NOTICE,
            "reason": "Missing or invalid calculation_payload.",
        }

    mismatches: list[str] = []
    expected_envelope_keys = {
        "receipt_schema_version",
        "engine_version",
        "algorithm_versions",
        "calculation_payload",
        "calculation_hash",
        "non_deterministic_metadata",
        "non_deterministic_metadata_hash",
        "integrity_notice",
    }
    missing_env = sorted(expected_envelope_keys - set(raw_receipt.keys()))
    extra_env = sorted(set(raw_receipt.keys()) - expected_envelope_keys)
    if missing_env:
        mismatches.append(f"Missing receipt envelope keys: {missing_env}.")
    if extra_env:
        mismatches.append(f"Unexpected receipt envelope keys: {extra_env}.")
    if raw_receipt.get("integrity_notice") != INTEGRITY_LIMITATION_NOTICE:
        mismatches.append(
            "Receipt 'integrity_notice' does not match required canonical integrity disclosure."
        )

    required_payload_keys = {
        "canonical_contract",
        "contract_provenance",
        "convention_fingerprint",
        "calendars",
        "numerical_policy",
        "market_quality_policy",
        "market_snapshot",
        "market_snapshot_hash",
        "schedule_trace",
        "cashflow_trace",
        "valuation_result",
        "arsc_certificate",
        "verification_result",
        "stage_hashes",
    }
    missing_payload = sorted(required_payload_keys - set(payload.keys()))
    extra_payload = sorted(set(payload.keys()) - required_payload_keys)
    if missing_payload:
        mismatches.append(f"Missing calculation_payload sections: {missing_payload}.")
    if extra_payload:
        mismatches.append(f"Unexpected calculation_payload sections: {extra_payload}.")

    try:
        recomputed_hash = compute_receipt_calculation_hash(
            receipt_schema_version=schema_ver,
            engine_version=engine_ver,
            algorithm_versions=alg_vers,
            calculation_payload=payload,
        )
        recomputed_meta_hash = sha256_canonical_json(meta) if isinstance(meta, dict) else None
    except (TypeError, ValueError, RecursionError) as exc:
        mismatches.append(f"Non-canonical receipt encoding: {exc}")
        return {
            "verification_mode": "DIGEST_INTEGRITY_ONLY",
            "outcome": ReplayOutcome.MISMATCH.value,
            "receipt_schema_version": schema_ver,
            "engine_version": engine_ver,
            "version_compatible": True,
            "self_hash_matches": False,
            "metadata_hash_matches": False,
            "trusted_digest": trusted_digest,
            "trusted_digest_matches": False if trusted_digest is not None else None,
            "stored_calculation_hash": stored_hash if isinstance(stored_hash, str) else None,
            "recomputed_payload_hash": None,
            "stage_comparisons": [],
            "mismatches": mismatches,
            "integrity_notice": INTEGRITY_LIMITATION_NOTICE,
            "reason": "; ".join(mismatches),
        }

    self_matches = isinstance(stored_hash, str) and recomputed_hash == stored_hash
    meta_matches = (
        recomputed_meta_hash is not None
        and isinstance(meta_hash, str)
        and recomputed_meta_hash == meta_hash
    )
    trusted_matches = (
        recomputed_hash == trusted_digest and self_matches if trusted_digest is not None else None
    )

    if not self_matches:
        mismatches.append(
            "Stored calculation_hash disagrees with recomputed canonical payload digest."
        )
    if not meta_matches:
        mismatches.append(
            "non_deterministic_metadata_hash disagrees with non_deterministic_metadata."
        )
    if trusted_digest is not None and not trusted_matches:
        mismatches.append(
            f"Receipt calculation_hash disagrees with trusted_digest {trusted_digest!r}."
        )

    stored_stages = payload.get("stage_hashes")
    stage_map = stored_stages if isinstance(stored_stages, Mapping) else {}
    stage_rows: list[dict[str, object]] = []
    for stage_key, section_key in _STAGE_MAP:
        stored_stage_val = stage_map.get(stage_key)
        section_obj = payload.get(section_key)
        try:
            actual_stage_val = (
                sha256_canonical_json(section_obj)
                if (section_obj is not None or stage_key != "arsc_hash")
                else None
            )
        except (TypeError, ValueError, RecursionError):
            actual_stage_val = None
        ok = (stage_key in stage_map) and (stored_stage_val == actual_stage_val)
        if not ok:
            mismatches.append(
                f"Stage digest mismatch on '{stage_key}': stored={stored_stage_val!r}, "
                f"actual_section_digest={actual_stage_val!r}."
            )
        stage_rows.append(
            {
                "stage": stage_key,
                "expected_hash": stored_stage_val if isinstance(stored_stage_val, str) else None,
                "replayed_hash": actual_stage_val,
                "matches": ok,
                "detail": "digest_matched" if ok else "digest_mismatch",
            }
        )

    ver_res = payload.get("verification_result")
    ver_status = ver_res.get("status") if isinstance(ver_res, Mapping) else None
    if ver_status != "VERIFIED":
        mismatches.append(f"INV-12: Stored verification_result.status is {ver_status!r}.")

    outcome = ReplayOutcome.VERIFIED if not mismatches else ReplayOutcome.MISMATCH
    reason = (
        "Receipt envelope hashes and per-stage digests match canonical JSON contents "
        "(run full replay to verify calculation outputs)."
        if not mismatches
        else "; ".join(mismatches)
    )
    return {
        "verification_mode": "DIGEST_INTEGRITY_ONLY",
        "outcome": outcome.value,
        "receipt_schema_version": schema_ver,
        "engine_version": engine_ver,
        "version_compatible": True,
        "verification_status": ver_status if isinstance(ver_status, str) else None,
        "self_hash_matches": self_matches,
        "metadata_hash_matches": meta_matches,
        "trusted_digest": trusted_digest,
        "trusted_digest_matches": trusted_matches,
        "stored_calculation_hash": stored_hash if isinstance(stored_hash, str) else None,
        "recomputed_payload_hash": recomputed_hash,
        "stage_comparisons": stage_rows,
        "mismatches": mismatches,
        "integrity_notice": INTEGRITY_LIMITATION_NOTICE,
        "reason": reason,
    }


def replay_receipt_full(
    raw_receipt: dict[str, Any],
    *,
    trusted_digest: str | None = None,
) -> dict[str, Any]:
    """Execute full deterministic pipeline replay via verify_and_replay_receipt."""
    result = verify_and_replay_receipt(raw_receipt, trusted_digest=trusted_digest)
    out = dict(result.to_canonical_dict())
    out["verification_mode"] = "FULL_DETERMINISTIC_REPLAY"
    out["integrity_notice"] = INTEGRITY_LIMITATION_NOTICE
    out["replayed_receipt"] = (
        result.replayed_receipt.to_canonical_dict() if result.replayed_receipt is not None else None
    )
    return out
