"""Comprehensive receipt hashing, canonical Decimal serialization, and replay tests."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

import pytest

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import DEFAULT_CALENDAR_REGISTRY
from indenture.domain import (
    ArscStatus,
    DayCountConvention,
    ErrorCode,
    IndentureError,
    MarketDataType,
    MarketQuoteUnit,
    ReplayOutcome,
    RoundingMode,
    canonical_decimal_str,
    canonical_output_decimal_str,
)
from indenture.marketdata import (
    DataTypeRulePolicy,
    MarketObservation,
    MarketQualityMetadata,
    MarketQualityPolicy,
    build_validated_snapshot,
)
from indenture.pricing import value_bond_from_snapshot
from indenture.receipts import (
    INTEGRITY_LIMITATION_NOTICE,
    RECEIPT_SCHEMA_VERSION,
    ReceiptAlgorithmVersions,
    ValuationEvidenceReceipt,
    build_valuation_receipt,
)
from indenture.replay import verify_and_replay_receipt
from indenture.risk import calculate_risk_metrics
from indenture.schedule import compile_schedule


def _build_fixture_receipt(
    termsheet_dict: dict[str, Any],
    *,
    data_type: MarketDataType = MarketDataType.YIELD,
    quote_value: str = "0.0715",
    include_arsc: bool = True,
    include_risk: bool = True,
    bump_size: str = "0.0001",
    non_deterministic_metadata: dict[str, object] | None = None,
) -> ValuationEvidenceReceipt:
    compiled = compile_term_sheet(termsheet_dict)
    contract = compiled.contract
    schedule_cal = DEFAULT_CALENDAR_REGISTRY.get(
        contract.schedule.calendar_id, contract.schedule.calendar_version
    )
    settlement_cal = (
        DEFAULT_CALENDAR_REGISTRY.get(
            contract.settlement.settlement_calendar_id, contract.schedule.calendar_version
        )
        if contract.settlement.settlement_calendar_id is not None
        else None
    )
    schedule = compile_schedule(contract, schedule_cal, settlement_cal)
    ledger = generate_cash_flows(contract, schedule)

    as_of = datetime(2026, 2, 10, 10, 30, tzinfo=UTC)
    unit = (
        MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value
        if data_type == MarketDataType.YIELD
        else MarketQuoteUnit.PER_100_FACE.value
    )
    policy = MarketQualityPolicy(
        policy_id="TEST_POLICY",
        policy_version="2026.1",
        instrument_profile="fixed_rate_bullet",
        rules_by_type={
            data_type: DataTypeRulePolicy(
                warn_max_age_seconds=300,
                reject_max_age_seconds=900,
                allowed_units=frozenset({unit}),
            )
        },
    )
    obs = MarketObservation(
        snapshot_schema_version="1.0",
        snapshot_id="SNAP-REC-001",
        instrument_id=contract.instrument_id,
        observed_at=as_of - timedelta(seconds=30),
        received_at=as_of - timedelta(seconds=10),
        data_type=data_type,
        value=Decimal(quote_value),
        unit=unit,
        currency=contract.currency,
        source="TEST_FEED",
        quality_metadata=MarketQualityMetadata(
            is_synthetic=True,
            quality_policy_id="TEST_POLICY",
            quality_policy_version="2026.1",
        ),
    )
    snapshot, _ = build_validated_snapshot(
        contract, [obs], policy=policy, as_of=as_of, required_data_type=data_type
    )
    snapshot_val = value_bond_from_snapshot(
        contract,
        schedule,
        ledger,
        snapshot,
        target_data_type=data_type,
        include_arsc=include_arsc,
    )
    risk_metrics = (
        calculate_risk_metrics(
            contract,
            schedule,
            ledger,
            snapshot_val.valuation.yield_annual,
            bump_size=bump_size,
        )
        if include_risk
        else None
    )
    return build_valuation_receipt(
        contract=contract,
        provenance=compiled.provenance,
        schedule_calendar=schedule_cal,
        settlement_calendar=settlement_cal,
        schedule=schedule,
        ledger=ledger,
        snapshot=snapshot,
        snapshot_valuation=snapshot_val,
        quality_policy=policy,
        risk_metrics=risk_metrics,
        non_deterministic_metadata=non_deterministic_metadata,
    )


@pytest.mark.replay
def test_canonical_output_decimal_str_supports_high_precision_and_matches_standard() -> None:
    """Output Decimal formatter supports >64-digit ARSC values and avoids scientific E notation."""
    for s in ("0", "-0.00", "100.0000", "1e-6", "12345.6789000"):
        d = Decimal(s)
        assert canonical_output_decimal_str(d) == canonical_decimal_str(d)

    hi = Decimal("100." + ("1234567890" * 8) + "000")
    out = canonical_output_decimal_str(hi)
    assert out == "100." + ("1234567890" * 7) + "123456789"
    assert "E" not in out
    assert canonical_output_decimal_str(Decimal("-0E+10")) == "0"
    assert canonical_output_decimal_str(Decimal("1E-12")) == "0.000000000001"
    # Extreme exponents serialize in bounded E-notation (DoS safe) and invalid values raise
    assert canonical_output_decimal_str(Decimal("1E+500")) == "1E+500"
    assert canonical_output_decimal_str(Decimal("1.25E-500")) == "1.25E-500"
    with pytest.raises(IndentureError) as exc_flt:
        canonical_output_decimal_str(1.25)  # type: ignore[arg-type]
    assert exc_flt.value.details[0].code == ErrorCode.FLOAT_INPUT_FORBIDDEN
    with pytest.raises(IndentureError) as exc_nan:
        canonical_output_decimal_str(Decimal("NaN"))
    assert exc_nan.value.details[0].code == ErrorCode.NON_FINITE_DECIMAL


@pytest.mark.replay
@pytest.mark.invariant
def test_replay_is_deterministic(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """INV-01: Full-pipeline replay produces byte-for-byte identical receipts and hashes."""
    r_yield = _build_fixture_receipt(
        valid_bullet_termsheet_dict,
        data_type=MarketDataType.YIELD,
        quote_value="0.0725",
        include_arsc=True,
        include_risk=True,
        bump_size="0.0002",
    )
    assert r_yield.receipt_schema_version == RECEIPT_SCHEMA_VERSION
    assert r_yield.integrity_notice == INTEGRITY_LIMITATION_NOTICE
    res_yield = verify_and_replay_receipt(r_yield, trusted_digest=r_yield.calculation_hash)
    assert res_yield.outcome == ReplayOutcome.VERIFIED
    assert res_yield.self_hash_matches is True
    assert res_yield.trusted_digest_matches is True
    assert all(stage.matches for stage in res_yield.stage_comparisons)
    assert res_yield.replayed_receipt is not None
    assert res_yield.replayed_receipt.to_canonical_json() == r_yield.to_canonical_json()

    # Non-deterministic metadata changes never alter calculation_hash (INV-01)
    r_other_meta = _build_fixture_receipt(
        valid_bullet_termsheet_dict,
        data_type=MarketDataType.YIELD,
        quote_value="0.0725",
        include_arsc=True,
        include_risk=True,
        bump_size="0.0002",
        non_deterministic_metadata={"host": "worker-9", "run_id": "abc-999"},
    )
    assert r_other_meta.calculation_hash == r_yield.calculation_hash
    assert r_other_meta.non_deterministic_metadata_hash != r_yield.non_deterministic_metadata_hash
    res_meta = verify_and_replay_receipt(
        json.loads(r_other_meta.to_canonical_json()),
        trusted_digest=r_yield.calculation_hash,
    )
    assert res_meta.outcome == ReplayOutcome.VERIFIED

    # Zero-coupon with CLEAN_PRICE (solver path) and settlement calendar also replays cleanly
    r_zcb = _build_fixture_receipt(
        valid_zero_coupon_termsheet_dict,
        data_type=MarketDataType.CLEAN_PRICE,
        quote_value="93.25",
        include_arsc=False,
        include_risk=True,
    )
    res_zcb = verify_and_replay_receipt(r_zcb, trusted_digest=r_zcb.calculation_hash)
    assert res_zcb.outcome == ReplayOutcome.VERIFIED
    assert res_zcb.replayed_receipt is not None
    assert res_zcb.replayed_receipt.calculation_hash == r_zcb.calculation_hash


@pytest.mark.replay
def test_tamper_detection_across_stages_and_trusted_digest(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Any payload, hash, or replayed output tamper must produce ReplayOutcome.MISMATCH."""
    receipt = _build_fixture_receipt(valid_bullet_termsheet_dict)
    base_dict: dict[str, Any] = json.loads(receipt.to_canonical_json())

    # 1. Single input field mutation (coupon_rate) without updating hash -> MISMATCH
    tamper_input = deepcopy(base_dict)
    tamper_input["calculation_payload"]["canonical_contract"]["coupon_rate"] = "0.0800"
    res_in = verify_and_replay_receipt(tamper_input)
    assert res_in.outcome == ReplayOutcome.MISMATCH
    assert not res_in.self_hash_matches

    # 2. Tamper output field (valuation_result) without updating stage hash -> MISMATCH
    tamper_out = deepcopy(base_dict)
    tamper_out["calculation_payload"]["valuation_result"]["dirty_price_per_100"] = "999.0000"
    res_out = verify_and_replay_receipt(tamper_out)
    assert res_out.outcome == ReplayOutcome.MISMATCH
    assert any("valuation_hash" in m for m in res_out.mismatches)

    # 3. Rewrite payload (coupon_rate) and recompute calculation_hash (adversary attack):
    # Stage hashes / trusted_digest still expose mismatch on replay.
    tamper_with_self_hash = deepcopy(base_dict)
    tamper_with_self_hash["calculation_payload"]["canonical_contract"]["coupon_rate"] = "0.0800"
    from indenture.receipts import compute_receipt_calculation_hash

    tamper_with_self_hash["calculation_hash"] = compute_receipt_calculation_hash(
        receipt_schema_version=tamper_with_self_hash["receipt_schema_version"],
        engine_version=tamper_with_self_hash["engine_version"],
        algorithm_versions=tamper_with_self_hash["algorithm_versions"],
        calculation_payload=tamper_with_self_hash["calculation_payload"],
    )
    res_self_fake = verify_and_replay_receipt(
        tamper_with_self_hash, trusted_digest=receipt.calculation_hash
    )
    assert res_self_fake.outcome == ReplayOutcome.MISMATCH
    assert res_self_fake.trusted_digest_matches is False

    # 4. Completely consistent forged receipt built for wrong coupon blocked by trusted_digest!
    forged_raw = deepcopy(valid_bullet_termsheet_dict)
    forged_raw["coupon_rate"] = "0.0730"
    forged_receipt = _build_fixture_receipt(forged_raw)
    res_trusted = verify_and_replay_receipt(forged_receipt, trusted_digest=receipt.calculation_hash)
    assert res_trusted.outcome == ReplayOutcome.MISMATCH
    assert res_trusted.trusted_digest_matches is False

    # 5. Extra payload/envelope keys, schedule/cashflow/ARSC tamper, & metadata hash mismatch
    tamper_extra_payload = deepcopy(base_dict)
    tamper_extra_payload["calculation_payload"]["injected"] = "evil"
    res_extra_p = verify_and_replay_receipt(tamper_extra_payload)
    assert res_extra_p.outcome == ReplayOutcome.MISMATCH
    assert any("Unexpected calculation_payload keys" in m for m in res_extra_p.mismatches)

    tamper_extra_env = deepcopy(base_dict)
    tamper_extra_env["unexpected_envelope"] = "evil"
    res_env = verify_and_replay_receipt(tamper_extra_env)
    assert res_env.outcome == ReplayOutcome.MISMATCH

    tamper_nondet = deepcopy(base_dict)
    tamper_nondet["non_deterministic_metadata_hash"] = "sha256:" + ("0" * 64)
    res_nd = verify_and_replay_receipt(tamper_nondet)
    assert res_nd.outcome == ReplayOutcome.MISMATCH

    tamper_arsc = deepcopy(base_dict)
    tamper_arsc["calculation_payload"]["arsc_certificate"]["status"] = "ROUNDING_UNRESOLVED"
    res_arsc = verify_and_replay_receipt(tamper_arsc)
    assert res_arsc.outcome == ReplayOutcome.MISMATCH
    assert any("arsc_hash" in m for m in res_arsc.mismatches)

    tamper_sched = deepcopy(base_dict)
    tamper_sched["calculation_payload"]["schedule_trace"]["calendar_id"] = "FAKE_CAL"
    res_sched = verify_and_replay_receipt(tamper_sched)
    assert res_sched.outcome == ReplayOutcome.MISMATCH
    assert any("schedule_hash" in m for m in res_sched.mismatches)


@pytest.mark.replay
def test_receipt_builder_cross_artifact_identity_guards(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """build_valuation_receipt rejects mismatched schedule/ledger/calendar/risk artifacts."""
    compiled_a = compile_term_sheet(valid_bullet_termsheet_dict)
    compiled_b = compile_term_sheet(valid_zero_coupon_termsheet_dict)
    cal_a = DEFAULT_CALENDAR_REGISTRY.get(
        compiled_a.contract.schedule.calendar_id,
        compiled_a.contract.schedule.calendar_version,
    )
    cal_b = DEFAULT_CALENDAR_REGISTRY.get(
        compiled_b.contract.schedule.calendar_id,
        compiled_b.contract.schedule.calendar_version,
    )
    sched_a = compile_schedule(compiled_a.contract, cal_a)
    sched_b = compile_schedule(compiled_b.contract, cal_b, cal_b)
    ledger_a = generate_cash_flows(compiled_a.contract, sched_a)

    as_of = datetime(2026, 2, 10, 10, 30, tzinfo=UTC)
    policy = MarketQualityPolicy(
        policy_id="GUARD_POL",
        policy_version="1.0",
        instrument_profile="fixed_rate_bullet",
        rules_by_type={
            MarketDataType.YIELD: DataTypeRulePolicy(
                warn_max_age_seconds=300,
                reject_max_age_seconds=900,
                allowed_units=frozenset({MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value}),
            )
        },
    )
    obs = MarketObservation(
        snapshot_schema_version="1.0",
        snapshot_id="SNAP-GUARD",
        instrument_id=compiled_a.contract.instrument_id,
        observed_at=as_of - timedelta(seconds=10),
        received_at=as_of - timedelta(seconds=5),
        data_type=MarketDataType.YIELD,
        value=Decimal("0.0725"),
        unit=MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value,
        currency=compiled_a.contract.currency,
        source="GUARD_FEED",
        quality_metadata=MarketQualityMetadata(
            is_synthetic=True, quality_policy_id="GUARD_POL", quality_policy_version="1.0"
        ),
    )
    snap, _ = build_validated_snapshot(
        compiled_a.contract,
        [obs],
        policy=policy,
        as_of=as_of,
        required_data_type=MarketDataType.YIELD,
    )
    val_a = value_bond_from_snapshot(compiled_a.contract, sched_a, ledger_a, snap)
    with pytest.raises(IndentureError) as exc_sched:
        build_valuation_receipt(
            contract=compiled_a.contract,
            provenance=compiled_a.provenance,
            schedule_calendar=cal_a,
            schedule=sched_b,
            ledger=ledger_a,
            snapshot=snap,
            snapshot_valuation=val_a,
        )
    assert exc_sched.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_cal:
        build_valuation_receipt(
            contract=compiled_a.contract,
            provenance=compiled_a.provenance,
            schedule_calendar=cal_b,
            schedule=sched_a,
            ledger=ledger_a,
            snapshot=snap,
            snapshot_valuation=val_a,
        )
    assert exc_cal.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT


@pytest.mark.replay
@pytest.mark.invariant
def test_fingerprint_prevents_incompatible_replay(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """INV-10: Unsupported schema, engine, or algorithm versions return UNSUPPORTED_VERSION."""
    receipt = _build_fixture_receipt(valid_bullet_termsheet_dict)
    base_dict: dict[str, Any] = json.loads(receipt.to_canonical_json())

    bad_schema = deepcopy(base_dict)
    bad_schema["receipt_schema_version"] = "9.9"
    res_schema = verify_and_replay_receipt(bad_schema)
    assert res_schema.outcome == ReplayOutcome.UNSUPPORTED_VERSION
    assert not res_schema.version_compatible

    bad_engine = deepcopy(base_dict)
    bad_engine["engine_version"] = "0.0.1-legacy"
    res_engine = verify_and_replay_receipt(bad_engine)
    assert res_engine.outcome == ReplayOutcome.UNSUPPORTED_VERSION
    assert not res_engine.version_compatible

    bad_alg = deepcopy(base_dict)
    bad_alg["algorithm_versions"]["pricing"] = "2.0"
    res_alg = verify_and_replay_receipt(bad_alg)
    assert res_alg.outcome == ReplayOutcome.UNSUPPORTED_VERSION
    assert not res_alg.version_compatible

    # Direct mismatch via custom expected versions check
    res_custom = verify_and_replay_receipt(
        receipt,
        expected_algorithm_versions=ReceiptAlgorithmVersions(arsc="2.0"),
    )
    assert res_custom.outcome == ReplayOutcome.UNSUPPORTED_VERSION


@pytest.mark.replay
@pytest.mark.invariant
def test_verification_failure_blocks_verified_status(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """INV-12: ROUNDING_UNRESOLVED ARSC blocks VERIFIED receipt and VERIFIED replay status."""
    mid_raw = deepcopy(valid_bullet_termsheet_dict)
    mid_raw["coupon_rate"] = "0.000001"
    mid_raw["accrual_start_date"] = "2025-01-01"
    mid_raw["issue_date"] = "2025-01-01"
    mid_raw["first_coupon_date"] = "2025-07-01"
    mid_raw["maturity_date"] = "2025-07-01"
    mid_raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    mid_raw["schedule"]["roll_convention"] = "DAY_01"
    mid_raw["settlement"]["settlement_date"] = "2025-01-01"
    mid_raw["accrual_day_count"] = DayCountConvention.THIRTY_360_US_NASD.value
    mid_raw["yield_convention"]["time_basis"] = DayCountConvention.THIRTY_360_US_NASD.value
    mid_raw["quote"]["tick"] = "0.0001"
    mid_raw["quote"]["rounding_mode"] = RoundingMode.ROUND_HALF_UP.value

    unresolved_receipt = _build_fixture_receipt(
        mid_raw,
        data_type=MarketDataType.YIELD,
        quote_value="0",
        include_arsc=True,
        include_risk=False,
    )
    arsc_payload = unresolved_receipt.calculation_payload["arsc_certificate"]
    ver_payload = unresolved_receipt.calculation_payload["verification_result"]
    assert isinstance(arsc_payload, dict)
    assert isinstance(ver_payload, dict)
    assert arsc_payload["status"] == ArscStatus.ROUNDING_UNRESOLVED.value
    assert ver_payload["status"] == "BLOCKED_ROUNDING_UNRESOLVED"

    res = verify_and_replay_receipt(
        unresolved_receipt, trusted_digest=unresolved_receipt.calculation_hash
    )
    assert res.outcome != ReplayOutcome.VERIFIED
    assert res.outcome == ReplayOutcome.MISMATCH
    assert res.verification_status == "BLOCKED_ROUNDING_UNRESOLVED"
    assert any("INV-12" in m for m in res.mismatches)


@pytest.mark.replay
@pytest.mark.regression
def test_replay_blocks_sibling_reject_trust_gate_bypass(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Tampered receipt containing a sibling REJECT observation must re-run trust gate & fail."""
    clean_receipt = _build_fixture_receipt(
        valid_bullet_termsheet_dict,
        data_type=MarketDataType.YIELD,
        quote_value="0.0725",
        include_arsc=True,
        include_risk=False,
    )
    from indenture.domain import sha256_canonical_json
    from indenture.receipts import compute_receipt_calculation_hash

    tampered = clean_receipt.to_canonical_dict()
    payload = dict(cast(dict[str, Any], tampered["calculation_payload"]))
    mkt_snap = dict(cast(dict[str, Any], payload["market_snapshot"]))
    raw_obs_list = cast(list[dict[str, Any]], mkt_snap["observations"])
    usable_obs = dict(raw_obs_list[0])
    bad_sibling = dict(usable_obs)
    bad_sibling["value"] = "-99.0"
    bad_sibling["unit"] = "BAD_UNIT"
    mkt_snap["observations"] = [usable_obs, bad_sibling]
    new_snap_hash = sha256_canonical_json(mkt_snap)
    payload["market_snapshot"] = mkt_snap
    payload["market_snapshot_hash"] = new_snap_hash
    stage_hashes = dict(cast(dict[str, Any], payload["stage_hashes"]))
    stage_hashes["market_snapshot_hash"] = new_snap_hash
    payload["stage_hashes"] = stage_hashes
    tampered["calculation_payload"] = payload
    tampered["calculation_hash"] = compute_receipt_calculation_hash(
        receipt_schema_version=str(tampered["receipt_schema_version"]),
        engine_version=str(tampered["engine_version"]),
        algorithm_versions=cast(dict[str, object], tampered["algorithm_versions"]),
        calculation_payload=cast(dict[str, object], payload),
    )

    replayed = verify_and_replay_receipt(tampered)
    assert replayed.outcome == ReplayOutcome.MISMATCH
    assert any(
        "market_snapshot" in s.stage and not s.matches for s in replayed.stage_comparisons
    ) or any("snapshot" in m.lower() or "decision" in m.lower() for m in replayed.mismatches)
