"""Market-data trust gate engine and immutable snapshot builder."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType

from indenture.domain.canonical import sha256_canonical_json
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.decimals import canonical_decimal_str, safe_value_preview
from indenture.domain.enums import (
    MarketDataType,
    MarketQuoteUnit,
    TrustOutcome,
    TrustReasonCode,
    YieldCompoundingMethod,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.marketdata.models import (
    MarketObservation,
    MarketObservationLike,
    MarketQualityMetadata,
    MarketQualityPolicy,
    ObservationTrustDecision,
    TrustGateReport,
    ValidatedMarketSnapshot,
)

DEFAULT_QUOTE_UNIT_COMPATIBILITY: MappingProxyType[MarketDataType, frozenset[str]] = (
    MappingProxyType(
        {
            MarketDataType.YIELD: frozenset({MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value}),
            MarketDataType.CLEAN_PRICE: frozenset(
                {MarketQuoteUnit.PER_100_FACE.value, MarketQuoteUnit.CURRENCY_AMOUNT.value}
            ),
            MarketDataType.DIRTY_PRICE: frozenset(
                {MarketQuoteUnit.PER_100_FACE.value, MarketQuoteUnit.CURRENCY_AMOUNT.value}
            ),
            MarketDataType.DISCOUNT_FACTOR: frozenset({MarketQuoteUnit.UNITLESS_FACTOR.value}),
        }
    )
)


def observation_from_input(raw_obs: MarketObservationLike) -> MarketObservation:
    """Convert any MarketObservationLike (including Pydantic schemas) to a domain observation."""
    if isinstance(raw_obs, MarketObservation):
        return raw_obs
    qm = MarketQualityMetadata(
        is_synthetic=raw_obs.quality_metadata.is_synthetic,
        quality_policy_id=raw_obs.quality_metadata.quality_policy_id,
        quality_policy_version=raw_obs.quality_metadata.quality_policy_version,
    )
    return MarketObservation(
        snapshot_schema_version=raw_obs.snapshot_schema_version,
        snapshot_id=raw_obs.snapshot_id,
        instrument_id=raw_obs.instrument_id,
        observed_at=raw_obs.observed_at,
        received_at=raw_obs.received_at,
        data_type=raw_obs.data_type,
        value=raw_obs.value,
        unit=raw_obs.unit,
        currency=raw_obs.currency,
        source=raw_obs.source,
        quality_metadata=qm,
    )


def _median_fraction(values: list[Fraction]) -> Fraction:
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def _normalized_peer_value(
    obs: MarketObservation,
    contract: CanonicalBondContract,
) -> Fraction:
    exact_val = Fraction(obs.value)
    if (
        obs.data_type in {MarketDataType.CLEAN_PRICE, MarketDataType.DIRTY_PRICE}
        and obs.unit == MarketQuoteUnit.CURRENCY_AMOUNT.value
    ):
        return (exact_val * Fraction(100, 1)) / Fraction(contract.face_value_per_unit)
    return exact_val


def _require_aware_as_of(as_of: object) -> datetime:
    if not isinstance(as_of, datetime) or as_of.tzinfo is None or as_of.utcoffset() is None:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="as_of",
                    message="Trust-gate evaluation timestamp 'as_of' must be timezone-aware.",
                    remediation="Supply a timezone-aware datetime for as_of.",
                    value_preview=safe_value_preview(as_of),
                )
            ]
        )
    return as_of


def evaluate_market_trust_gate(
    contract: CanonicalBondContract,
    observations: Sequence[MarketObservationLike],
    *,
    policy: MarketQualityPolicy,
    as_of: datetime,
    required_data_type: MarketDataType | None = None,
    snapshot_id: str | None = None,
) -> TrustGateReport:
    """Evaluate all observations under ``policy`` without silent imputation or clipping."""
    checked_as_of = _require_aware_as_of(as_of)
    normalized = [observation_from_input(obs) for obs in observations]

    expected_snapshot_id = snapshot_id
    if expected_snapshot_id is None and normalized:
        distinct_snapshot_ids = sorted({obs.snapshot_id for obs in normalized})
        if len(distinct_snapshot_ids) == 1:
            expected_snapshot_id = distinct_snapshot_ids[0]
    snapshot_schema_versions = sorted({obs.snapshot_schema_version for obs in normalized})
    snapshot_schema_version = (
        snapshot_schema_versions[0] if len(snapshot_schema_versions) == 1 else None
    )

    per_obs_reasons: list[list[TrustReasonCode]] = [[] for _ in normalized]
    per_obs_rejected: list[bool] = [False for _ in normalized]
    per_obs_warned: list[bool] = [False for _ in normalized]
    per_obs_notes: list[list[str]] = [[] for _ in normalized]

    def _add_reject(idx: int, reason: TrustReasonCode, note: str) -> None:
        per_obs_rejected[idx] = True
        if reason not in per_obs_reasons[idx]:
            per_obs_reasons[idx].append(reason)
        per_obs_notes[idx].append(note)

    def _add_warn(idx: int, reason: TrustReasonCode, note: str) -> None:
        per_obs_warned[idx] = True
        if reason not in per_obs_reasons[idx]:
            per_obs_reasons[idx].append(reason)
        per_obs_notes[idx].append(note)

    # 1. Detect mixed snapshot IDs when compiling a single immutable snapshot
    distinct_snaps = {obs.snapshot_id for obs in normalized}
    if len(snapshot_schema_versions) > 1:
        for idx, obs in enumerate(normalized):
            _add_reject(
                idx,
                TrustReasonCode.SNAPSHOT_CONFLICT,
                (
                    f"Observation snapshot_schema_version '{obs.snapshot_schema_version}' "
                    "conflicts with sibling observations in the snapshot."
                ),
            )
    if expected_snapshot_id is None and len(distinct_snaps) > 1:
        for idx, obs in enumerate(normalized):
            _add_reject(
                idx,
                TrustReasonCode.SNAPSHOT_CONFLICT,
                (
                    f"Observation carries snapshot_id '{obs.snapshot_id}' "
                    "among incompatible snapshots."
                ),
            )
    elif expected_snapshot_id is not None:
        for idx, obs in enumerate(normalized):
            if obs.snapshot_id != expected_snapshot_id:
                _add_reject(
                    idx,
                    TrustReasonCode.SNAPSHOT_CONFLICT,
                    (
                        f"Observation snapshot_id '{obs.snapshot_id}' disagrees with bound "
                        f"snapshot_id '{expected_snapshot_id}'."
                    ),
                )

    # 2. Per-observation domain, metadata, compatibility, timestamp, and outlier validation
    skew_delta = timedelta(seconds=policy.max_clock_skew_seconds)
    for idx, obs in enumerate(normalized):
        if obs.instrument_id != contract.instrument_id:
            _add_reject(
                idx,
                TrustReasonCode.INSTRUMENT_MISMATCH,
                (
                    f"Observation instrument '{obs.instrument_id}' does not match contract "
                    f"'{contract.instrument_id}'."
                ),
            )
        if obs.currency != contract.currency:
            _add_reject(
                idx,
                TrustReasonCode.CURRENCY_MISMATCH,
                f"Observation currency '{obs.currency}' does not match '{contract.currency}'.",
            )
        if policy.require_policy_metadata_match and (
            obs.quality_metadata.quality_policy_id != policy.policy_id
            or obs.quality_metadata.quality_policy_version != policy.policy_version
        ):
            _add_reject(
                idx,
                TrustReasonCode.POLICY_METADATA_MISMATCH,
                (
                    f"Observation policy ({obs.quality_metadata.quality_policy_id} v"
                    f"{obs.quality_metadata.quality_policy_version}) disagrees with active "
                    f"({policy.policy_id} v{policy.policy_version})."
                ),
            )

        rule = policy.rules_by_type.get(obs.data_type)
        if rule is None:
            _add_reject(
                idx,
                TrustReasonCode.UNSUPPORTED_DATA_TYPE,
                f"No policy rule declared for data_type {obs.data_type.value}.",
            )
            continue

        allowed_units = rule.allowed_units
        canonical_units = DEFAULT_QUOTE_UNIT_COMPATIBILITY.get(obs.data_type, frozenset())
        if obs.unit not in allowed_units or (canonical_units and obs.unit not in canonical_units):
            _add_reject(
                idx,
                TrustReasonCode.INCOMPATIBLE_UNIT,
                f"Unit '{obs.unit}' is incompatible with quote type {obs.data_type.value}.",
            )

        if obs.observed_at > checked_as_of + skew_delta:
            _add_reject(
                idx,
                TrustReasonCode.FUTURE_OBSERVATION_TIMESTAMP,
                (
                    f"observed_at {obs.observed_at.isoformat()} exceeds "
                    f"as_of {checked_as_of.isoformat()}."
                ),
            )
        if obs.received_at > checked_as_of + skew_delta:
            _add_reject(
                idx,
                TrustReasonCode.FUTURE_OBSERVATION_TIMESTAMP,
                (
                    f"received_at {obs.received_at.isoformat()} exceeds "
                    f"as_of {checked_as_of.isoformat()}."
                ),
            )
        if obs.received_at + skew_delta < obs.observed_at:
            _add_reject(
                idx,
                TrustReasonCode.FUTURE_OBSERVATION_TIMESTAMP,
                (
                    f"received_at {obs.received_at.isoformat()} precedes observed_at "
                    f"{obs.observed_at.isoformat()}."
                ),
            )
        if obs.observed_at <= checked_as_of + skew_delta:
            age_delta = checked_as_of - obs.observed_at
            if age_delta > timedelta(seconds=rule.reject_max_age_seconds):
                _add_reject(
                    idx,
                    TrustReasonCode.STALE_OBSERVATION,
                    (
                        f"Observation age {age_delta} exceeds reject threshold "
                        f"{rule.reject_max_age_seconds}s."
                    ),
                )
            elif age_delta > timedelta(seconds=rule.warn_max_age_seconds):
                _add_warn(
                    idx,
                    TrustReasonCode.BORDER_STALE_OBSERVATION,
                    (
                        f"Observation age {age_delta} exceeds warn threshold "
                        f"{rule.warn_max_age_seconds}s."
                    ),
                )

        # Hard economic positivity / compounding-domain limits
        if (
            obs.data_type in {MarketDataType.DIRTY_PRICE, MarketDataType.DISCOUNT_FACTOR}
            and obs.value <= Decimal("0")
        ) or (
            obs.data_type == MarketDataType.CLEAN_PRICE
            and rule.reject_min_value is None
            and obs.value <= Decimal("0")
        ):
            _add_reject(
                idx,
                TrustReasonCode.OUTLIER_REJECT,
                f"{obs.data_type.value} value must be > 0 (got {obs.value}).",
            )
        elif (
            obs.data_type == MarketDataType.YIELD
            and contract.yield_convention.method == YieldCompoundingMethod.NOMINAL_PERIODIC
            and (
                Fraction(1, 1)
                + Fraction(obs.value)
                / Fraction(contract.yield_convention.compounding_frequency_per_year, 1)
                <= 0
            )
        ):
            _add_reject(
                idx,
                TrustReasonCode.OUTLIER_REJECT,
                (
                    f"Yield {obs.value} violates nominal periodic domain 1 + y/m > 0 "
                    f"(m={contract.yield_convention.compounding_frequency_per_year})."
                ),
            )

        # Explicit policy outlier bands normalized to per-100 for prices (never silent clipping)
        comparable_val = _normalized_peer_value(obs, contract)
        if (
            rule.reject_min_value is not None and comparable_val < Fraction(rule.reject_min_value)
        ) or (
            rule.reject_max_value is not None and comparable_val > Fraction(rule.reject_max_value)
        ):
            _add_reject(
                idx,
                TrustReasonCode.OUTLIER_REJECT,
                f"Observation value {obs.value} ({obs.unit}) falls outside hard reject bounds.",
            )
        elif (
            rule.warn_min_value is not None and comparable_val < Fraction(rule.warn_min_value)
        ) or (rule.warn_max_value is not None and comparable_val > Fraction(rule.warn_max_value)):
            _add_warn(
                idx,
                TrustReasonCode.OUTLIER_WARN,
                f"Observation value {obs.value} ({obs.unit}) falls within outlier warning band.",
            )

    # 3. Duplicate and conflicting observation detection per (instrument, type, time, source)
    conflict_groups: dict[tuple[str, str, str, str], list[int]] = defaultdict(list)
    for idx, obs in enumerate(normalized):
        key = (
            obs.instrument_id,
            obs.data_type.value,
            obs.observed_at.astimezone(UTC).isoformat(),
            obs.source,
        )
        conflict_groups[key].append(idx)

    for key in sorted(conflict_groups):
        indices = conflict_groups[key]
        if len(indices) <= 1:
            continue
        distinct_payloads = {
            (
                canonical_decimal_str(normalized[i].value),
                normalized[i].unit,
                normalized[i].currency,
            )
            for i in indices
        }
        if len(distinct_payloads) > 1:
            for i in indices:
                _add_reject(
                    i,
                    TrustReasonCode.CONFLICTING_DUPLICATE_OBSERVATION,
                    "Conflicting observation values share same instrument/type/timestamp/source.",
                )
        else:
            valid_indices = [i for i in indices if not per_obs_rejected[i]]
            for dup_pos, i in enumerate(valid_indices):
                if dup_pos > 0:
                    if policy.allow_exact_duplicate_dedup:
                        _add_warn(
                            i,
                            TrustReasonCode.EXACT_DUPLICATE_DEDUPLICATED,
                            "Exact duplicate observation deduplicated against prior entry.",
                        )
                    else:
                        _add_reject(
                            i,
                            TrustReasonCode.EXACT_DUPLICATE_DEDUPLICATED,
                            "Duplicate observation rejected under strict no-dedup policy.",
                        )

    # 4. Cross-sectional peer median outlier check (excluding rejected and dedup copies)
    peer_groups: dict[tuple[str, MarketDataType], list[int]] = defaultdict(list)
    for idx, obs in enumerate(normalized):
        if (
            not per_obs_rejected[idx]
            and TrustReasonCode.EXACT_DUPLICATE_DEDUPLICATED not in per_obs_reasons[idx]
        ):
            peer_groups[(obs.instrument_id, obs.data_type)].append(idx)

    for (_, dtype), indices in sorted(
        peer_groups.items(), key=lambda item: (item[0][0], item[0][1].value)
    ):
        rule = policy.rules_by_type.get(dtype)
        if rule is None or rule.max_abs_deviation_from_peer_median is None or len(indices) < 3:
            continue
        med = _median_fraction([_normalized_peer_value(normalized[i], contract) for i in indices])
        threshold = Fraction(rule.max_abs_deviation_from_peer_median)
        for i in indices:
            if abs(_normalized_peer_value(normalized[i], contract) - med) > threshold:
                _add_warn(
                    i,
                    TrustReasonCode.OUTLIER_WARN,
                    (
                        f"Observation value {normalized[i].value} ({normalized[i].unit}) deviates "
                        f"from normalized cohort median {med} by more than "
                        f"{rule.max_abs_deviation_from_peer_median}."
                    ),
                )

    # 5. Finalize deterministic outcomes & immutable collections
    decisions: list[ObservationTrustDecision] = []
    accepted: list[MarketObservation] = []
    warned: list[MarketObservation] = []
    rejected_decisions: list[ObservationTrustDecision] = []
    usable: list[MarketObservation] = []

    for idx, obs in enumerate(normalized):
        if per_obs_rejected[idx]:
            outcome = TrustOutcome.REJECT
            reasons = tuple(per_obs_reasons[idx])
            explanation = "; ".join(per_obs_notes[idx])
        elif per_obs_warned[idx]:
            outcome = TrustOutcome.WARN
            reasons = tuple(per_obs_reasons[idx])
            explanation = "; ".join(per_obs_notes[idx])
        else:
            outcome = TrustOutcome.ACCEPT
            reasons = (TrustReasonCode.VALID_OBSERVATION,)
            explanation = (
                "Observation passed all trust-gate compatibility, freshness, and domain rules."
            )

        obs_hash = sha256_canonical_json(obs.to_canonical_dict())
        dec = ObservationTrustDecision(
            observation_index=idx,
            snapshot_id=obs.snapshot_id,
            instrument_id=obs.instrument_id,
            data_type=obs.data_type,
            observed_at=obs.observed_at,
            received_at=obs.received_at,
            value=obs.value,
            unit=obs.unit,
            currency=obs.currency,
            source=obs.source,
            outcome=outcome,
            reason_codes=reasons,
            explanation=explanation,
            observation_hash=obs_hash,
        )
        decisions.append(dec)

        is_dedup = TrustReasonCode.EXACT_DUPLICATE_DEDUPLICATED in reasons
        if outcome == TrustOutcome.REJECT:
            rejected_decisions.append(dec)
        elif outcome == TrustOutcome.WARN:
            warned.append(obs)
            if policy.allow_warn_outcomes and not is_dedup:
                usable.append(obs)
        else:
            accepted.append(obs)
            usable.append(obs)

    if required_data_type is not None:
        has_required = any(obs.data_type == required_data_type for obs in usable)
    else:
        has_required = len(usable) > 0

    if (
        not has_required
        or any(TrustReasonCode.SNAPSHOT_CONFLICT in d.reason_codes for d in rejected_decisions)
        or any(
            TrustReasonCode.CONFLICTING_DUPLICATE_OBSERVATION in d.reason_codes
            for d in rejected_decisions
        )
        or (rejected_decisions and not usable)
    ):
        gate_status = TrustOutcome.REJECT
    elif any(d.outcome == TrustOutcome.WARN for d in decisions) or rejected_decisions:
        gate_status = TrustOutcome.WARN
    else:
        gate_status = TrustOutcome.ACCEPT

    canonical_snapshot_payload = {
        "as_of": checked_as_of.isoformat(),
        "currency": contract.currency,
        "decisions": [d.to_canonical_dict() for d in decisions],
        "instrument_id": contract.instrument_id,
        "observations": [obs.to_canonical_dict() for obs in usable],
        "policy_id": policy.policy_id,
        "policy_version": policy.policy_version,
        "snapshot_id": expected_snapshot_id,
        "snapshot_schema_version": snapshot_schema_version,
        "trust_status": gate_status.value,
    }
    snap_hash = sha256_canonical_json(canonical_snapshot_payload)

    return TrustGateReport(
        snapshot_id=expected_snapshot_id,
        snapshot_schema_version=snapshot_schema_version,
        instrument_id=contract.instrument_id,
        currency=contract.currency,
        as_of=checked_as_of,
        policy_id=policy.policy_id,
        policy_version=policy.policy_version,
        decisions=tuple(decisions),
        accepted_observations=tuple(accepted),
        warned_observations=tuple(warned),
        rejected_decisions=tuple(rejected_decisions),
        usable_observations=tuple(usable),
        has_required_observation=has_required,
        required_data_type=required_data_type,
        trust_gate_status=gate_status,
        snapshot_hash=snap_hash,
    )


def build_validated_snapshot(
    contract: CanonicalBondContract,
    observations: Sequence[MarketObservationLike],
    *,
    policy: MarketQualityPolicy,
    as_of: datetime,
    required_data_type: MarketDataType | None = None,
    snapshot_id: str | None = None,
) -> tuple[ValidatedMarketSnapshot, TrustGateReport]:
    """Validate observations via the trust gate and freeze an immutable snapshot."""
    report = evaluate_market_trust_gate(
        contract,
        observations,
        policy=policy,
        as_of=as_of,
        required_data_type=required_data_type,
        snapshot_id=snapshot_id,
    )

    if (
        report.trust_gate_status == TrustOutcome.REJECT
        or not report.has_required_observation
        or not report.usable_observations
        or report.snapshot_id is None
        or report.snapshot_schema_version is None
    ):
        all_reject_codes = {code for dec in report.rejected_decisions for code in dec.reason_codes}
        if TrustReasonCode.SNAPSHOT_CONFLICT in all_reject_codes:
            err_code = ErrorCode.SNAPSHOT_BINDING_ERROR
        elif TrustReasonCode.CONFLICTING_DUPLICATE_OBSERVATION in all_reject_codes:
            err_code = ErrorCode.CONFLICTING_MARKET_DATA
        elif (
            TrustReasonCode.STALE_OBSERVATION in all_reject_codes
            or TrustReasonCode.FUTURE_OBSERVATION_TIMESTAMP in all_reject_codes
            or not observations
        ):
            err_code = ErrorCode.STALE_MARKET_DATA
        else:
            err_code = ErrorCode.MARKET_DATA_REJECTED

        req_label = required_data_type.value if required_data_type is not None else "market"
        detail_msg = (
            "No market observations provided; silent imputation is forbidden."
            if not observations
            else "; ".join(
                f"{d.data_type.value}: {d.explanation}" for d in report.rejected_decisions
            )
            or f"Required {req_label} observation is missing or excluded under strict policy."
        )
        raise IndentureError(
            [
                ErrorDetail(
                    code=err_code,
                    field_path="market_snapshot",
                    message=detail_msg,
                    remediation="Supply fresh, compatible, non-conflicting market observations.",
                )
            ]
        )

    snapshot = ValidatedMarketSnapshot(
        snapshot_id=report.snapshot_id,
        snapshot_schema_version=report.snapshot_schema_version,
        instrument_id=report.instrument_id,
        currency=report.currency,
        as_of=report.as_of,
        policy_id=report.policy_id,
        policy_version=report.policy_version,
        observations=report.usable_observations,
        decisions=report.decisions,
        trust_status=report.trust_gate_status,
        snapshot_hash=report.snapshot_hash,
    )
    return snapshot, report
