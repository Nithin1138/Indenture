"""Version-aware deterministic replay and cryptographic integrity verifier."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from indenture.cashflows import generate_cash_flows
from indenture.conventions.calendars import BusinessCalendar
from indenture.domain.canonical import (
    DEFAULT_ENGINE_VERSION as ENGINE_VERSION,
)
from indenture.domain.canonical import (
    canonical_json_encode,
    sha256_canonical_json,
)
from indenture.domain.contract import (
    CanonicalBondContract,
    QuoteSpec,
    ScheduleSpec,
    SettlementSpec,
    YieldConventionSpec,
)
from indenture.domain.decimals import parse_strict_decimal
from indenture.domain.enums import (
    BusinessDayConvention,
    DayCountConvention,
    DiscountDateBasis,
    GenerationDirection,
    InstrumentType,
    MarketDataType,
    QuoteBasis,
    ReplayOutcome,
    RoundingMode,
    StubRule,
    TrustOutcome,
    TrustReasonCode,
    YieldCompoundingMethod,
)
from indenture.domain.errors import IndentureError
from indenture.marketdata.models import (
    DataTypeRulePolicy,
    MarketObservation,
    MarketQualityMetadata,
    MarketQualityPolicy,
    ObservationTrustDecision,
    ValidatedMarketSnapshot,
)
from indenture.marketdata.trust_gate import evaluate_market_trust_gate
from indenture.numerics.context import DecimalPolicy
from indenture.pricing import DEFAULT_ARSC_PRECISION_LADDER, value_bond_from_snapshot
from indenture.provenance.models import ContractProvenance
from indenture.receipts import (
    INTEGRITY_LIMITATION_NOTICE,
    RECEIPT_SCHEMA_VERSION,
    ReceiptAlgorithmVersions,
    ValuationEvidenceReceipt,
    build_valuation_receipt,
    compute_receipt_calculation_hash,
)
from indenture.replay.models import ReplayVerificationResult, StageComparison
from indenture.risk import calculate_risk_metrics
from indenture.schedule import compile_schedule

_DEFAULT_ALGORITHM_VERSIONS = ReceiptAlgorithmVersions()

_EXPECTED_ENVELOPE_KEYS = frozenset(
    {
        "algorithm_versions",
        "calculation_hash",
        "calculation_payload",
        "engine_version",
        "integrity_notice",
        "non_deterministic_metadata",
        "non_deterministic_metadata_hash",
        "receipt_schema_version",
    }
)

_STAGE_HASH_KEYS: tuple[str, ...] = (
    "contract_hash",
    "market_snapshot_hash",
    "schedule_hash",
    "cashflow_hash",
    "valuation_hash",
    "arsc_hash",
    "verification_hash",
)


def _as_mapping(obj: object, label: str) -> Mapping[str, object]:
    if not isinstance(obj, Mapping):
        raise ValueError(f"Expected object mapping for '{label}'.")
    return obj


def _as_str(obj: object, label: str) -> str:
    if not isinstance(obj, str) or not obj:
        raise ValueError(f"Expected non-empty string for '{label}'.")
    return obj


def _as_optional_str(obj: object, label: str) -> str | None:
    if obj is None:
        return None
    return _as_str(obj, label)


def _as_strict_int(obj: object, label: str) -> int:
    if isinstance(obj, bool) or not isinstance(obj, int):
        raise ValueError(f"Expected strict int for '{label}'.")
    return obj


def _as_optional_int(obj: object, label: str) -> int | None:
    if obj is None:
        return None
    return _as_strict_int(obj, label)


def _as_strict_bool(obj: object, label: str) -> bool:
    if not isinstance(obj, bool):
        raise ValueError(f"Expected strict bool for '{label}'.")
    return obj


def _as_decimal(obj: object, label: str) -> Decimal:
    if isinstance(obj, bool) or not isinstance(obj, (str, int)):
        raise ValueError(f"Expected strict string or int Decimal representation for '{label}'.")
    try:
        return parse_strict_decimal(obj, field_path=label)
    except IndentureError as exc:
        raise ValueError(f"Invalid Decimal value for '{label}': {exc.details[0].message}") from exc


def _as_optional_decimal(obj: object, label: str) -> Decimal | None:
    if obj is None:
        return None
    return _as_decimal(obj, label)


def _as_date(obj: object, label: str) -> date:
    raw = _as_str(obj, label)
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date for '{label}': {raw!r}.") from exc


def _as_optional_date(obj: object, label: str) -> date | None:
    if obj is None:
        return None
    return _as_date(obj, label)


def _as_aware_datetime(obj: object, label: str) -> datetime:
    raw = _as_str(obj, label)
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO datetime for '{label}': {raw!r}.") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"Datetime '{label}' must be timezone-aware.")
    return dt


def _as_enum[EnumT: StrEnum](enum_cls: type[EnumT], obj: object, label: str) -> EnumT:
    raw = _as_str(obj, label)
    try:
        return enum_cls(raw)
    except ValueError as exc:
        raise ValueError(f"Unsupported {enum_cls.__name__} for '{label}': {raw!r}.") from exc


def _reconstruct_contract(raw: Mapping[str, object]) -> CanonicalBondContract:
    sched_raw = _as_mapping(raw.get("schedule"), "canonical_contract.schedule")
    settle_raw = _as_mapping(raw.get("settlement"), "canonical_contract.settlement")
    yield_raw = _as_mapping(raw.get("yield_convention"), "canonical_contract.yield_convention")
    quote_raw = _as_mapping(raw.get("quote"), "canonical_contract.quote")

    return CanonicalBondContract(
        schema_version=_as_str(raw.get("schema_version"), "canonical_contract.schema_version"),
        instrument_id=_as_str(raw.get("instrument_id"), "canonical_contract.instrument_id"),
        instrument_type=_as_enum(
            InstrumentType, raw.get("instrument_type"), "canonical_contract.instrument_type"
        ),
        currency=_as_str(raw.get("currency"), "canonical_contract.currency"),
        face_value_per_unit=_as_decimal(
            raw.get("face_value_per_unit"), "canonical_contract.face_value_per_unit"
        ),
        coupon_rate=_as_decimal(raw.get("coupon_rate"), "canonical_contract.coupon_rate"),
        coupon_frequency_per_year=_as_optional_int(
            raw.get("coupon_frequency_per_year"), "canonical_contract.coupon_frequency_per_year"
        ),
        issue_date=_as_date(raw.get("issue_date"), "canonical_contract.issue_date"),
        accrual_start_date=_as_date(
            raw.get("accrual_start_date"), "canonical_contract.accrual_start_date"
        ),
        first_coupon_date=_as_optional_date(
            raw.get("first_coupon_date"), "canonical_contract.first_coupon_date"
        ),
        last_coupon_date=_as_optional_date(
            raw.get("last_coupon_date"), "canonical_contract.last_coupon_date"
        ),
        maturity_date=_as_date(raw.get("maturity_date"), "canonical_contract.maturity_date"),
        schedule=ScheduleSpec(
            generation_direction=_as_enum(
                GenerationDirection,
                sched_raw.get("generation_direction"),
                "canonical_contract.schedule.generation_direction",
            ),
            roll_convention=_as_str(
                sched_raw.get("roll_convention"), "canonical_contract.schedule.roll_convention"
            ),
            end_of_month=_as_strict_bool(
                sched_raw.get("end_of_month"), "canonical_contract.schedule.end_of_month"
            ),
            stub_rule=_as_enum(
                StubRule, sched_raw.get("stub_rule"), "canonical_contract.schedule.stub_rule"
            ),
            business_day_convention=_as_enum(
                BusinessDayConvention,
                sched_raw.get("business_day_convention"),
                "canonical_contract.schedule.business_day_convention",
            ),
            calendar_id=_as_str(
                sched_raw.get("calendar_id"), "canonical_contract.schedule.calendar_id"
            ),
            calendar_version=_as_str(
                sched_raw.get("calendar_version"), "canonical_contract.schedule.calendar_version"
            ),
            holidays=_as_optional_date_tuple(sched_raw, "canonical_contract.schedule.holidays"),
        ),
        accrual_day_count=_as_enum(
            DayCountConvention, raw.get("accrual_day_count"), "canonical_contract.accrual_day_count"
        ),
        settlement=SettlementSpec(
            trade_date=_as_optional_date(
                settle_raw.get("trade_date"), "canonical_contract.settlement.trade_date"
            ),
            settlement_date=_as_optional_date(
                settle_raw.get("settlement_date"), "canonical_contract.settlement.settlement_date"
            ),
            settlement_lag_business_days=_as_optional_int(
                settle_raw.get("settlement_lag_business_days"),
                "canonical_contract.settlement.settlement_lag_business_days",
            ),
            settlement_calendar_id=_as_optional_str(
                settle_raw.get("settlement_calendar_id"),
                "canonical_contract.settlement.settlement_calendar_id",
            ),
        ),
        yield_convention=YieldConventionSpec(
            method=_as_enum(
                YieldCompoundingMethod,
                yield_raw.get("method"),
                "canonical_contract.yield_convention.method",
            ),
            compounding_frequency_per_year=_as_strict_int(
                yield_raw.get("compounding_frequency_per_year"),
                "canonical_contract.yield_convention.compounding_frequency_per_year",
            ),
            time_basis=_as_enum(
                DayCountConvention,
                yield_raw.get("time_basis"),
                "canonical_contract.yield_convention.time_basis",
            ),
            discount_date_basis=(
                _as_enum(
                    DiscountDateBasis,
                    yield_raw.get("discount_date_basis"),
                    "canonical_contract.yield_convention.discount_date_basis",
                )
                if "discount_date_basis" in yield_raw
                and yield_raw.get("discount_date_basis") is not None
                else None
            ),
        ),
        quote=QuoteSpec(
            basis=_as_enum(QuoteBasis, quote_raw.get("basis"), "canonical_contract.quote.basis"),
            tick=_as_decimal(quote_raw.get("tick"), "canonical_contract.quote.tick"),
            rounding_mode=_as_enum(
                RoundingMode,
                quote_raw.get("rounding_mode"),
                "canonical_contract.quote.rounding_mode",
            ),
        ),
    )


def _as_optional_date_tuple(raw: Mapping[str, object], field_path: str) -> tuple[date, ...] | None:
    if "holidays" not in raw:
        return None
    val = raw.get("holidays")
    if not isinstance(val, Sequence) or isinstance(val, (str, bytes)):
        raise ValueError(f"Expected sequence for '{field_path}'.")
    return tuple(_as_date(item, f"{field_path}[]") for item in val)


def _reconstruct_calendar(raw: Mapping[str, object], label: str) -> BusinessCalendar:
    raw_holidays = raw.get("holidays")
    raw_weekdays = raw.get("weekend_days")
    if not isinstance(raw_holidays, Sequence) or isinstance(raw_holidays, (str, bytes)):
        raise ValueError(f"Expected sequence for '{label}.holidays'.")
    if not isinstance(raw_weekdays, Sequence) or isinstance(raw_weekdays, (str, bytes)):
        raise ValueError(f"Expected sequence for '{label}.weekend_days'.")
    raw_desc = raw.get("description")
    if not isinstance(raw_desc, str):
        raise ValueError(f"Expected string for '{label}.description'.")
    return BusinessCalendar(
        calendar_id=_as_str(raw.get("calendar_id"), f"{label}.calendar_id"),
        version=_as_str(raw.get("version"), f"{label}.version"),
        weekend_days=frozenset(
            _as_strict_int(day, f"{label}.weekend_days") for day in raw_weekdays
        ),
        holidays=frozenset(_as_date(day, f"{label}.holidays") for day in raw_holidays),
        is_weekend_only=_as_strict_bool(raw.get("is_weekend_only"), f"{label}.is_weekend_only"),
        description=raw_desc,
    )


def _reconstruct_decimal_policy(
    raw: Mapping[str, object],
    contract: CanonicalBondContract,
) -> DecimalPolicy:
    raw_traps = raw.get("traps")
    if not isinstance(raw_traps, Sequence) or isinstance(raw_traps, (str, bytes)):
        raise ValueError("Expected sequence for 'numerical_policy.traps'.")
    quote_tick = _as_decimal(raw.get("quote_tick"), "numerical_policy.quote_tick")
    quote_rounding = _as_enum(
        RoundingMode, raw.get("quote_rounding_mode"), "numerical_policy.quote_rounding_mode"
    )
    if quote_tick != contract.quote.tick or quote_rounding != contract.quote.rounding_mode:
        raise ValueError(
            "numerical_policy quote rounding settings disagree with canonical_contract.quote."
        )
    return DecimalPolicy(
        policy_version=_as_str(raw.get("policy_version"), "numerical_policy.policy_version"),
        prec=_as_strict_int(raw.get("precision"), "numerical_policy.precision"),
        rounding_mode=_as_enum(
            RoundingMode, raw.get("rounding_mode"), "numerical_policy.rounding_mode"
        ),
        emin=_as_strict_int(raw.get("emin"), "numerical_policy.emin"),
        emax=_as_strict_int(raw.get("emax"), "numerical_policy.emax"),
        clamp=_as_strict_int(raw.get("clamp"), "numerical_policy.clamp"),
        traps=tuple(_as_str(t, "numerical_policy.traps[]") for t in raw_traps),
    )


def _reconstruct_quality_policy(raw: Mapping[str, object]) -> MarketQualityPolicy:
    raw_rules = _as_mapping(raw.get("rules_by_type"), "market_quality_policy.rules_by_type")
    rules: dict[MarketDataType, DataTypeRulePolicy] = {}
    for dtype_key, rule_obj in raw_rules.items():
        dtype = _as_enum(MarketDataType, dtype_key, "market_quality_policy.rules_by_type key")
        rmap = _as_mapping(rule_obj, f"market_quality_policy.rules_by_type[{dtype_key}]")
        raw_units = rmap.get("allowed_units")
        if not isinstance(raw_units, Sequence) or isinstance(raw_units, (str, bytes)):
            raise ValueError(f"Expected sequence for allowed_units on rule {dtype_key!r}.")
        rules[dtype] = DataTypeRulePolicy(
            warn_max_age_seconds=_as_strict_int(
                rmap.get("warn_max_age_seconds"), f"{dtype_key}.warn_max_age_seconds"
            ),
            reject_max_age_seconds=_as_strict_int(
                rmap.get("reject_max_age_seconds"), f"{dtype_key}.reject_max_age_seconds"
            ),
            allowed_units=frozenset(_as_str(u, f"{dtype_key}.allowed_units[]") for u in raw_units),
            warn_min_value=_as_optional_decimal(
                rmap.get("warn_min_value"), f"{dtype_key}.warn_min_value"
            ),
            warn_max_value=_as_optional_decimal(
                rmap.get("warn_max_value"), f"{dtype_key}.warn_max_value"
            ),
            reject_min_value=_as_optional_decimal(
                rmap.get("reject_min_value"), f"{dtype_key}.reject_min_value"
            ),
            reject_max_value=_as_optional_decimal(
                rmap.get("reject_max_value"), f"{dtype_key}.reject_max_value"
            ),
            max_abs_deviation_from_peer_median=_as_optional_decimal(
                rmap.get("max_abs_deviation_from_peer_median"),
                f"{dtype_key}.max_abs_deviation_from_peer_median",
            ),
        )
    return MarketQualityPolicy(
        policy_id=_as_str(raw.get("policy_id"), "market_quality_policy.policy_id"),
        policy_version=_as_str(raw.get("policy_version"), "market_quality_policy.policy_version"),
        instrument_profile=_as_str(
            raw.get("instrument_profile"), "market_quality_policy.instrument_profile"
        ),
        rules_by_type=rules,
        max_clock_skew_seconds=_as_strict_int(
            raw.get("max_clock_skew_seconds"), "market_quality_policy.max_clock_skew_seconds"
        ),
        require_policy_metadata_match=_as_strict_bool(
            raw.get("require_policy_metadata_match"),
            "market_quality_policy.require_policy_metadata_match",
        ),
        allow_exact_duplicate_dedup=_as_strict_bool(
            raw.get("allow_exact_duplicate_dedup"),
            "market_quality_policy.allow_exact_duplicate_dedup",
        ),
        allow_warn_outcomes=_as_strict_bool(
            raw.get("allow_warn_outcomes"), "market_quality_policy.allow_warn_outcomes"
        ),
    )


def _reconstruct_snapshot(
    raw: Mapping[str, object],
    expected_hash: str,
) -> ValidatedMarketSnapshot:
    raw_obs_seq = raw.get("observations")
    raw_dec_seq = raw.get("decisions")
    if not isinstance(raw_obs_seq, Sequence) or isinstance(raw_obs_seq, (str, bytes)):
        raise ValueError("Expected sequence for 'market_snapshot.observations'.")
    if not isinstance(raw_dec_seq, Sequence) or isinstance(raw_dec_seq, (str, bytes)):
        raise ValueError("Expected sequence for 'market_snapshot.decisions'.")

    observations: list[MarketObservation] = []
    for idx, obs_obj in enumerate(raw_obs_seq):
        om = _as_mapping(obs_obj, f"market_snapshot.observations[{idx}]")
        qm_raw = _as_mapping(
            om.get("quality_metadata"), f"market_snapshot.observations[{idx}].quality_metadata"
        )
        observations.append(
            MarketObservation(
                snapshot_schema_version=_as_str(
                    om.get("snapshot_schema_version"), f"obs[{idx}].snapshot_schema_version"
                ),
                snapshot_id=_as_str(om.get("snapshot_id"), f"obs[{idx}].snapshot_id"),
                instrument_id=_as_str(om.get("instrument_id"), f"obs[{idx}].instrument_id"),
                observed_at=_as_aware_datetime(om.get("observed_at"), f"obs[{idx}].observed_at"),
                received_at=_as_aware_datetime(om.get("received_at"), f"obs[{idx}].received_at"),
                data_type=_as_enum(MarketDataType, om.get("data_type"), f"obs[{idx}].data_type"),
                value=_as_decimal(om.get("value"), f"obs[{idx}].value"),
                unit=_as_str(om.get("unit"), f"obs[{idx}].unit"),
                currency=_as_str(om.get("currency"), f"obs[{idx}].currency"),
                source=_as_str(om.get("source"), f"obs[{idx}].source"),
                quality_metadata=MarketQualityMetadata(
                    is_synthetic=_as_strict_bool(
                        qm_raw.get("is_synthetic"), f"obs[{idx}].quality_metadata.is_synthetic"
                    ),
                    quality_policy_id=_as_str(
                        qm_raw.get("quality_policy_id"),
                        f"obs[{idx}].quality_metadata.quality_policy_id",
                    ),
                    quality_policy_version=_as_str(
                        qm_raw.get("quality_policy_version"),
                        f"obs[{idx}].quality_metadata.quality_policy_version",
                    ),
                ),
            )
        )

    decisions: list[ObservationTrustDecision] = []
    for idx, dec_obj in enumerate(raw_dec_seq):
        dm = _as_mapping(dec_obj, f"market_snapshot.decisions[{idx}]")
        raw_reasons = dm.get("reason_codes")
        if not isinstance(raw_reasons, Sequence) or isinstance(raw_reasons, (str, bytes)):
            raise ValueError(f"Expected sequence for 'decisions[{idx}].reason_codes'.")
        decisions.append(
            ObservationTrustDecision(
                observation_index=_as_strict_int(
                    dm.get("observation_index"), f"decisions[{idx}].observation_index"
                ),
                snapshot_id=_as_str(dm.get("snapshot_id"), f"decisions[{idx}].snapshot_id"),
                instrument_id=_as_str(dm.get("instrument_id"), f"decisions[{idx}].instrument_id"),
                data_type=_as_enum(
                    MarketDataType, dm.get("data_type"), f"decisions[{idx}].data_type"
                ),
                observed_at=_as_aware_datetime(
                    dm.get("observed_at"), f"decisions[{idx}].observed_at"
                ),
                received_at=_as_aware_datetime(
                    dm.get("received_at"), f"decisions[{idx}].received_at"
                ),
                value=_as_decimal(dm.get("value"), f"decisions[{idx}].value"),
                unit=_as_str(dm.get("unit"), f"decisions[{idx}].unit"),
                currency=_as_str(dm.get("currency"), f"decisions[{idx}].currency"),
                source=_as_str(dm.get("source"), f"decisions[{idx}].source"),
                outcome=_as_enum(TrustOutcome, dm.get("outcome"), f"decisions[{idx}].outcome"),
                reason_codes=tuple(
                    _as_enum(TrustReasonCode, r, f"decisions[{idx}].reason_codes[]")
                    for r in raw_reasons
                ),
                explanation=_as_str(dm.get("explanation"), f"decisions[{idx}].explanation"),
                observation_hash=_as_str(
                    dm.get("observation_hash"), f"decisions[{idx}].observation_hash"
                ),
            )
        )

    return ValidatedMarketSnapshot(
        snapshot_id=_as_str(raw.get("snapshot_id"), "market_snapshot.snapshot_id"),
        snapshot_schema_version=_as_str(
            raw.get("snapshot_schema_version"), "market_snapshot.snapshot_schema_version"
        ),
        instrument_id=_as_str(raw.get("instrument_id"), "market_snapshot.instrument_id"),
        currency=_as_str(raw.get("currency"), "market_snapshot.currency"),
        as_of=_as_aware_datetime(raw.get("as_of"), "market_snapshot.as_of"),
        policy_id=_as_str(raw.get("policy_id"), "market_snapshot.policy_id"),
        policy_version=_as_str(raw.get("policy_version"), "market_snapshot.policy_version"),
        observations=tuple(observations),
        decisions=tuple(decisions),
        trust_status=_as_enum(
            TrustOutcome, raw.get("trust_status"), "market_snapshot.trust_status"
        ),
        snapshot_hash=expected_hash,
    )


def _check_version_compatibility(
    schema_version: object,
    engine_version: object,
    raw_alg_versions: object,
    *,
    expected_schema_version: str,
    expected_engine_version: str,
    expected_algorithm_versions: Mapping[str, str],
) -> tuple[bool, tuple[str, ...]]:
    issues: list[str] = []
    if schema_version != expected_schema_version:
        issues.append(
            f"Unsupported receipt_schema_version {schema_version!r}; "
            f"expected {expected_schema_version!r}."
        )
    if engine_version != expected_engine_version:
        issues.append(
            f"Incompatible engine_version {engine_version!r}; expected {expected_engine_version!r}."
        )
    if not isinstance(raw_alg_versions, Mapping):
        issues.append("Missing or invalid algorithm_versions mapping.")
    else:
        expected_keys = set(expected_algorithm_versions.keys())
        actual_keys = set(raw_alg_versions.keys())
        if actual_keys != expected_keys:
            missing = sorted(expected_keys - actual_keys)
            extra = sorted(actual_keys - expected_keys)
            issues.append(
                f"Incompatible algorithm_versions keys (missing={missing}, extra={extra})."
            )
        else:
            for key in sorted(expected_keys):
                if raw_alg_versions[key] != expected_algorithm_versions[key]:
                    issues.append(
                        f"Incompatible algorithm_versions.{key}={raw_alg_versions[key]!r}; "
                        f"expected {expected_algorithm_versions[key]!r}."
                    )
    return (len(issues) == 0, tuple(issues))


def _mismatch_result(
    *,
    outcome: ReplayOutcome,
    schema_version: str | None,
    engine_version: str | None,
    stored_calc_hash: str | None,
    recomputed_payload_hash: str | None,
    replayed_calc_hash: str | None,
    trusted_digest: str | None,
    self_hash_matches: bool,
    trusted_digest_matches: bool | None,
    version_compatible: bool,
    verification_status: str | None,
    stage_comparisons: tuple[StageComparison, ...],
    mismatches: tuple[str, ...],
    reason: str,
    replayed_receipt: ValuationEvidenceReceipt | None,
) -> ReplayVerificationResult:
    return ReplayVerificationResult(
        outcome=outcome,
        receipt_schema_version=schema_version,
        engine_version=engine_version,
        stored_calculation_hash=stored_calc_hash,
        recomputed_payload_hash=recomputed_payload_hash,
        replayed_calculation_hash=replayed_calc_hash,
        trusted_digest=trusted_digest,
        self_hash_matches=self_hash_matches,
        trusted_digest_matches=trusted_digest_matches,
        version_compatible=version_compatible,
        verification_status=verification_status,
        stage_comparisons=stage_comparisons,
        mismatches=mismatches,
        reason=reason,
        replayed_receipt=replayed_receipt,
    )


def verify_and_replay_receipt(
    receipt: ValuationEvidenceReceipt | Mapping[str, object],
    *,
    trusted_digest: str | None = None,
    expected_algorithm_versions: ReceiptAlgorithmVersions = _DEFAULT_ALGORITHM_VERSIONS,
    expected_engine_version: str = ENGINE_VERSION,
    expected_receipt_schema_version: str = RECEIPT_SCHEMA_VERSION,
) -> ReplayVerificationResult:
    """Verify canonical integrity, stage digests, and full deterministic replay of a receipt."""
    raw_input: object = receipt
    if isinstance(raw_input, ValuationEvidenceReceipt):
        raw_receipt: Mapping[str, object] = raw_input.to_canonical_dict()
    elif isinstance(raw_input, Mapping):
        raw_receipt = raw_input
    else:
        return _mismatch_result(
            outcome=ReplayOutcome.MISMATCH,
            schema_version=None,
            engine_version=None,
            stored_calc_hash=None,
            recomputed_payload_hash=None,
            replayed_calc_hash=None,
            trusted_digest=trusted_digest,
            self_hash_matches=False,
            trusted_digest_matches=False if trusted_digest is not None else None,
            version_compatible=False,
            verification_status=None,
            stage_comparisons=(),
            mismatches=(f"Unsupported receipt input type: {type(raw_input).__name__}.",),
            reason="Receipt must be a ValuationEvidenceReceipt or JSON mapping.",
            replayed_receipt=None,
        )

    raw_schema = raw_receipt.get("receipt_schema_version")
    raw_engine = raw_receipt.get("engine_version")
    raw_algs = raw_receipt.get("algorithm_versions")
    stored_calc_hash_obj = raw_receipt.get("calculation_hash")
    raw_payload_obj = raw_receipt.get("calculation_payload")

    schema_str = raw_schema if isinstance(raw_schema, str) else None
    engine_str = raw_engine if isinstance(raw_engine, str) else None
    stored_hash_str = stored_calc_hash_obj if isinstance(stored_calc_hash_obj, str) else None

    expected_algs_dict = expected_algorithm_versions.to_canonical_dict()
    version_ok, version_issues = _check_version_compatibility(
        raw_schema,
        raw_engine,
        raw_algs,
        expected_schema_version=expected_receipt_schema_version,
        expected_engine_version=expected_engine_version,
        expected_algorithm_versions=expected_algs_dict,
    )
    if not version_ok:
        return _mismatch_result(
            outcome=ReplayOutcome.UNSUPPORTED_VERSION,
            schema_version=schema_str,
            engine_version=engine_str,
            stored_calc_hash=stored_hash_str,
            recomputed_payload_hash=None,
            replayed_calc_hash=None,
            trusted_digest=trusted_digest,
            self_hash_matches=False,
            trusted_digest_matches=False if trusted_digest is not None else None,
            version_compatible=False,
            verification_status=None,
            stage_comparisons=(),
            mismatches=version_issues,
            reason="; ".join(version_issues),
            replayed_receipt=None,
        )

    if not isinstance(raw_payload_obj, Mapping):
        return _mismatch_result(
            outcome=ReplayOutcome.MISMATCH,
            schema_version=schema_str,
            engine_version=engine_str,
            stored_calc_hash=stored_hash_str,
            recomputed_payload_hash=None,
            replayed_calc_hash=None,
            trusted_digest=trusted_digest,
            self_hash_matches=False,
            trusted_digest_matches=False if trusted_digest is not None else None,
            version_compatible=True,
            verification_status=None,
            stage_comparisons=(),
            mismatches=("Missing or invalid 'calculation_payload' object.",),
            reason="Receipt calculation_payload must be a canonical mapping.",
            replayed_receipt=None,
        )

    payload: dict[str, object] = dict(raw_payload_obj)
    alg_dict: dict[str, object] = dict(expected_algs_dict)

    try:
        recomputed_payload_hash = compute_receipt_calculation_hash(
            receipt_schema_version=expected_receipt_schema_version,
            engine_version=expected_engine_version,
            algorithm_versions=alg_dict,
            calculation_payload=payload,
        )
    except (TypeError, ValueError, RecursionError) as exc:
        return _mismatch_result(
            outcome=ReplayOutcome.MISMATCH,
            schema_version=schema_str,
            engine_version=engine_str,
            stored_calc_hash=stored_hash_str,
            recomputed_payload_hash=None,
            replayed_calc_hash=None,
            trusted_digest=trusted_digest,
            self_hash_matches=False,
            trusted_digest_matches=False if trusted_digest is not None else None,
            version_compatible=True,
            verification_status=None,
            stage_comparisons=(),
            mismatches=(f"Non-canonical value inside receipt calculation_payload: {exc}",),
            reason="Receipt payload failed canonical encoding before replay.",
            replayed_receipt=None,
        )

    self_hash_matches = stored_hash_str is not None and recomputed_payload_hash == stored_hash_str
    trusted_digest_matches: bool | None = None
    if trusted_digest is not None:
        trusted_digest_matches = (
            recomputed_payload_hash == trusted_digest and stored_hash_str == trusted_digest
        )

    mismatches: list[str] = []
    extra_envelope = sorted(set(raw_receipt.keys()) - _EXPECTED_ENVELOPE_KEYS)
    missing_envelope = sorted(_EXPECTED_ENVELOPE_KEYS - set(raw_receipt.keys()))
    if extra_envelope:
        mismatches.append(f"Unexpected top-level receipt keys: {extra_envelope}.")
    if missing_envelope:
        mismatches.append(f"Missing top-level receipt keys: {missing_envelope}.")
    if raw_receipt.get("integrity_notice") != INTEGRITY_LIMITATION_NOTICE:
        mismatches.append("Receipt integrity_notice does not match canonical engine notice.")

    nondet_meta = raw_receipt.get("non_deterministic_metadata")
    nondet_hash = raw_receipt.get("non_deterministic_metadata_hash")
    if not isinstance(nondet_meta, Mapping):
        mismatches.append("Receipt non_deterministic_metadata must be a mapping.")
    else:
        try:
            computed_nondet_hash = sha256_canonical_json(dict(nondet_meta))
            if nondet_hash != computed_nondet_hash:
                mismatches.append(
                    "Receipt non_deterministic_metadata_hash disagrees with "
                    "non_deterministic_metadata."
                )
        except (TypeError, ValueError, RecursionError) as exc:
            mismatches.append(f"Non-canonical non_deterministic_metadata: {exc}")

    if not self_hash_matches:
        mismatches.append(
            f"Stored calculation_hash {stored_hash_str!r} != recomputed payload hash "
            f"{recomputed_payload_hash!r}."
        )
    if trusted_digest is not None and not trusted_digest_matches:
        mismatches.append(
            f"Trusted digest {trusted_digest!r} does not match stored/recomputed calculation_hash."
        )

    try:
        contract = _reconstruct_contract(
            _as_mapping(payload.get("canonical_contract"), "calculation_payload.canonical_contract")
        )
        if contract.schema_version != "1.0":
            raise ValueError(
                f"Unsupported canonical_contract.schema_version {contract.schema_version!r}."
            )
        if (
            len(contract.currency) != 3
            or not contract.currency.isascii()
            or not contract.currency.isupper()
            or not contract.currency.isalpha()
        ):
            raise ValueError(f"Invalid canonical_contract.currency {contract.currency!r}.")
        if contract.issue_date > contract.maturity_date:
            raise ValueError("canonical_contract.issue_date exceeds maturity_date.")
        prov_map = _as_mapping(
            payload.get("contract_provenance"), "calculation_payload.contract_provenance"
        )
        provenance = ContractProvenance(
            term_sheet_source=_as_str(
                prov_map.get("term_sheet_source"), "contract_provenance.term_sheet_source"
            ),
            source_reference=_as_str(
                prov_map.get("source_reference"), "contract_provenance.source_reference"
            ),
        )
        cals_map = _as_mapping(payload.get("calendars"), "calculation_payload.calendars")
        schedule_cal = _reconstruct_calendar(
            _as_mapping(cals_map.get("schedule_calendar"), "calendars.schedule_calendar"),
            "calendars.schedule_calendar",
        )
        if contract.schedule.holidays is not None and not set(contract.schedule.holidays).issubset(
            set(schedule_cal.holidays)
        ):
            raise ValueError(
                "calendars.schedule_calendar missing contract inline schedule.holidays."
            )
        raw_settle_cal = cals_map.get("settlement_calendar")
        settlement_cal = (
            _reconstruct_calendar(
                _as_mapping(raw_settle_cal, "calendars.settlement_calendar"),
                "calendars.settlement_calendar",
            )
            if raw_settle_cal is not None
            else None
        )
        decimal_policy = _reconstruct_decimal_policy(
            _as_mapping(payload.get("numerical_policy"), "calculation_payload.numerical_policy"),
            contract,
        )
        raw_quality_pol = payload.get("market_quality_policy")
        quality_policy = (
            _reconstruct_quality_policy(
                _as_mapping(raw_quality_pol, "calculation_payload.market_quality_policy")
            )
            if raw_quality_pol is not None
            else None
        )
        snap_hash_str = _as_str(
            payload.get("market_snapshot_hash"), "calculation_payload.market_snapshot_hash"
        )
        snapshot = _reconstruct_snapshot(
            _as_mapping(payload.get("market_snapshot"), "calculation_payload.market_snapshot"),
            snap_hash_str,
        )
        val_map = _as_mapping(
            payload.get("valuation_result"), "calculation_payload.valuation_result"
        )
        bound_data_type = _as_enum(
            MarketDataType, val_map.get("bound_data_type"), "valuation_result.bound_data_type"
        )
        if quality_policy is not None:
            gate_check = evaluate_market_trust_gate(
                contract,
                snapshot.observations,
                policy=quality_policy,
                as_of=snapshot.as_of,
                required_data_type=bound_data_type,
                snapshot_id=snapshot.snapshot_id,
            )
            no_rejected_siblings = len(snapshot.decisions) == len(snapshot.observations) and all(
                d.outcome != TrustOutcome.REJECT for d in snapshot.decisions
            )
            if gate_check.trust_gate_status == TrustOutcome.REJECT or len(
                gate_check.usable_observations
            ) != len(snapshot.observations):
                mismatches.append(
                    "Stored usable market_snapshot observations failed trust-gate re-evaluation "
                    "under market_quality_policy."
                )
            elif no_rejected_siblings and (
                gate_check.trust_gate_status != snapshot.trust_status
                or gate_check.snapshot_hash != snapshot.snapshot_hash
            ):
                mismatches.append(
                    "Stored market_snapshot disagrees with re-evaluated trust gate under "
                    "market_quality_policy."
                )
            elif (
                not no_rejected_siblings
                and gate_check.trust_gate_status == TrustOutcome.WARN
                and snapshot.trust_status == TrustOutcome.ACCEPT
            ):
                mismatches.append(
                    "Stored market_snapshot trust_status cannot be ACCEPT when usable "
                    "observations trigger WARN under market_quality_policy."
                )
        raw_arsc = payload.get("arsc_certificate")
        include_arsc = raw_arsc is not None
        arsc_ladder: tuple[int, ...] = DEFAULT_ARSC_PRECISION_LADDER
        if raw_arsc is not None:
            arsc_map = _as_mapping(raw_arsc, "calculation_payload.arsc_certificate")
            raw_ladder = arsc_map.get("precision_ladder")
            if not isinstance(raw_ladder, Sequence) or isinstance(raw_ladder, (str, bytes)):
                raise ValueError("Expected sequence for 'arsc_certificate.precision_ladder'.")
            arsc_ladder = tuple(
                _as_strict_int(p, "arsc_certificate.precision_ladder[]") for p in raw_ladder
            )

        replayed_schedule = compile_schedule(contract, schedule_cal, settlement_cal)
        replayed_ledger = generate_cash_flows(contract, replayed_schedule, policy=decimal_policy)
        replayed_val = value_bond_from_snapshot(
            contract,
            replayed_schedule,
            replayed_ledger,
            snapshot,
            target_data_type=bound_data_type,
            include_arsc=include_arsc,
            arsc_precision_ladder=arsc_ladder,
            policy=decimal_policy,
        )
        raw_risk = val_map.get("risk_metrics")
        replayed_risk = None
        if raw_risk is not None:
            risk_map = _as_mapping(raw_risk, "valuation_result.risk_metrics")
            bump_size = _as_decimal(risk_map.get("bump_size"), "risk_metrics.bump_size")
            replayed_risk = calculate_risk_metrics(
                contract,
                replayed_schedule,
                replayed_ledger,
                replayed_val.valuation.yield_annual,
                bump_size=bump_size,
                policy=decimal_policy,
            )

        replayed_receipt = build_valuation_receipt(
            contract=contract,
            provenance=provenance,
            schedule_calendar=schedule_cal,
            settlement_calendar=settlement_cal,
            schedule=replayed_schedule,
            ledger=replayed_ledger,
            snapshot=snapshot,
            snapshot_valuation=replayed_val,
            quality_policy=quality_policy,
            risk_metrics=replayed_risk,
            algorithm_versions=expected_algorithm_versions,
            engine_version=expected_engine_version,
        )
    except (IndentureError, ValueError, TypeError) as exc:
        detail = exc.details[0].message if isinstance(exc, IndentureError) else str(exc)
        mismatches.append(f"Replay execution failed: {detail}")
        return _mismatch_result(
            outcome=ReplayOutcome.MISMATCH,
            schema_version=schema_str,
            engine_version=engine_str,
            stored_calc_hash=stored_hash_str,
            recomputed_payload_hash=recomputed_payload_hash,
            replayed_calc_hash=None,
            trusted_digest=trusted_digest,
            self_hash_matches=self_hash_matches,
            trusted_digest_matches=trusted_digest_matches,
            version_compatible=True,
            verification_status=None,
            stage_comparisons=(),
            mismatches=tuple(mismatches),
            reason="; ".join(mismatches),
            replayed_receipt=None,
        )

    stored_stages_raw = payload.get("stage_hashes")
    stored_stages: Mapping[str, object] = (
        stored_stages_raw if isinstance(stored_stages_raw, Mapping) else {}
    )
    replayed_stages_raw = replayed_receipt.calculation_payload.get("stage_hashes")
    replayed_stages: Mapping[str, object] = (
        replayed_stages_raw if isinstance(replayed_stages_raw, Mapping) else {}
    )

    stored_stage_actuals: dict[str, str | None] = {
        "contract_hash": sha256_canonical_json(payload.get("canonical_contract")),
        "market_snapshot_hash": sha256_canonical_json(payload.get("market_snapshot")),
        "schedule_hash": sha256_canonical_json(payload.get("schedule_trace")),
        "cashflow_hash": sha256_canonical_json(payload.get("cashflow_trace")),
        "valuation_hash": sha256_canonical_json(payload.get("valuation_result")),
        "arsc_hash": (
            sha256_canonical_json(payload.get("arsc_certificate"))
            if payload.get("arsc_certificate") is not None
            else None
        ),
        "verification_hash": sha256_canonical_json(payload.get("verification_result")),
    }

    stage_comparisons: list[StageComparison] = []
    for stage_key in _STAGE_HASH_KEYS:
        exp_val = stored_stages.get(stage_key)
        rep_val = replayed_stages.get(stage_key)
        actual_val = stored_stage_actuals[stage_key]
        exp_str = exp_val if isinstance(exp_val, str) else None
        rep_str = rep_val if isinstance(rep_val, str) else None
        ok = (exp_val == rep_val) and (exp_val == actual_val) and (stage_key in stored_stages)
        if not ok:
            mismatches.append(
                f"Stage digest mismatch for '{stage_key}': stored={exp_val!r}, "
                f"stored_actual={actual_val!r}, replayed={rep_val!r}."
            )
        stage_comparisons.append(
            StageComparison(
                stage=stage_key,
                expected_hash=exp_str,
                replayed_hash=rep_str,
                matches=ok,
                detail="matched" if ok else "mismatch",
            )
        )

    if replayed_receipt.calculation_hash != stored_hash_str:
        mismatches.append(
            f"Replayed calculation_hash {replayed_receipt.calculation_hash!r} != stored "
            f"{stored_hash_str!r}."
        )
    if trusted_digest is not None and replayed_receipt.calculation_hash != trusted_digest:
        mismatches.append(
            f"Replayed calculation_hash {replayed_receipt.calculation_hash!r} != trusted_digest "
            f"{trusted_digest!r}."
        )

    # Verify stored payload has exact deterministic schema keys and canonical contents
    replayed_payload = replayed_receipt.calculation_payload
    extra_keys = sorted(set(payload.keys()) - set(replayed_payload.keys()))
    if extra_keys:
        mismatches.append(f"Unexpected calculation_payload keys: {extra_keys}.")
    for key in sorted(replayed_payload.keys()):
        if canonical_json_encode(payload.get(key)) != canonical_json_encode(replayed_payload[key]):
            mismatches.append(f"Canonical section mismatch in '{key}'.")

    # Enforce INV-12: unresolved ARSC or failed invariant check must never yield VERIFIED replay
    rep_ver_raw = replayed_payload.get("verification_result")
    rep_ver_status: str | None = None
    if isinstance(rep_ver_raw, Mapping):
        raw_status = rep_ver_raw.get("status")
        if isinstance(raw_status, str):
            rep_ver_status = raw_status
    if rep_ver_status != "VERIFIED":
        mismatches.append(
            f"INV-12: Verification status is {rep_ver_status!r}; VERIFIED replay is blocked."
        )

    if mismatches:
        return _mismatch_result(
            outcome=ReplayOutcome.MISMATCH,
            schema_version=schema_str,
            engine_version=engine_str,
            stored_calc_hash=stored_hash_str,
            recomputed_payload_hash=recomputed_payload_hash,
            replayed_calc_hash=replayed_receipt.calculation_hash,
            trusted_digest=trusted_digest,
            self_hash_matches=self_hash_matches,
            trusted_digest_matches=trusted_digest_matches,
            version_compatible=True,
            verification_status=rep_ver_status,
            stage_comparisons=tuple(stage_comparisons),
            mismatches=tuple(mismatches),
            reason="; ".join(mismatches),
            replayed_receipt=replayed_receipt,
        )

    return ReplayVerificationResult(
        outcome=ReplayOutcome.VERIFIED,
        receipt_schema_version=schema_str,
        engine_version=engine_str,
        stored_calculation_hash=stored_hash_str,
        recomputed_payload_hash=recomputed_payload_hash,
        replayed_calculation_hash=replayed_receipt.calculation_hash,
        trusted_digest=trusted_digest,
        self_hash_matches=True,
        trusted_digest_matches=trusted_digest_matches,
        version_compatible=True,
        verification_status=rep_ver_status,
        stage_comparisons=tuple(stage_comparisons),
        mismatches=(),
        reason=(
            "Receipt calculation_hash, all stage digests, and deterministic full-pipeline replay "
            "verified cleanly."
        ),
        replayed_receipt=replayed_receipt,
    )
