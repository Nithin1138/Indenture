"""Unit and invariant tests for the market-data trust gate and snapshot binding (INV-07, INV-09)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from copy import deepcopy
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions.calendars import DEFAULT_CALENDAR_REGISTRY
from indenture.domain import (
    ErrorCode,
    IndentureError,
    MarketDataType,
    MarketQuoteUnit,
    TrustOutcome,
    TrustReasonCode,
    canonical_json_encode,
)
from indenture.marketdata import (
    DataTypeRulePolicy,
    MarketObservation,
    MarketQualityMetadata,
    MarketQualityPolicy,
    ValidatedMarketSnapshot,
    build_validated_snapshot,
    evaluate_market_trust_gate,
)
from indenture.numerics import DecimalPolicy
from indenture.pricing import (
    price_bond_from_yield,
    value_bond_from_snapshot,
)
from indenture.schedule import compile_schedule
from indenture.schema import parse_market_snapshot

IST = timezone(timedelta(hours=5, minutes=30))


def _explicit_policy(*, allow_warn: bool = True, allow_dedup: bool = True) -> MarketQualityPolicy:
    return MarketQualityPolicy(
        policy_id="SAMPLE-MARKET-POLICY",
        policy_version="1.0",
        instrument_profile="IN_GOV_FIXED",
        rules_by_type={
            MarketDataType.YIELD: DataTypeRulePolicy(
                allowed_units=frozenset({MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value}),
                warn_max_age_seconds=300,
                reject_max_age_seconds=900,
                warn_min_value=Decimal("-0.05"),
                warn_max_value=Decimal("0.30"),
                reject_min_value=Decimal("-0.20"),
                reject_max_value=Decimal("0.60"),
                max_abs_deviation_from_peer_median=Decimal("0.015"),
            ),
            MarketDataType.CLEAN_PRICE: DataTypeRulePolicy(
                allowed_units=frozenset(
                    {
                        MarketQuoteUnit.PER_100_FACE.value,
                        MarketQuoteUnit.CURRENCY_AMOUNT.value,
                    }
                ),
                warn_max_age_seconds=300,
                reject_max_age_seconds=900,
                warn_min_value=Decimal("50"),
                warn_max_value=Decimal("160"),
                reject_min_value=Decimal("1"),
                reject_max_value=Decimal("300"),
            ),
            MarketDataType.DIRTY_PRICE: DataTypeRulePolicy(
                allowed_units=frozenset(
                    {
                        MarketQuoteUnit.PER_100_FACE.value,
                        MarketQuoteUnit.CURRENCY_AMOUNT.value,
                    }
                ),
                warn_max_age_seconds=300,
                reject_max_age_seconds=900,
                warn_min_value=Decimal("50"),
                warn_max_value=Decimal("160"),
                reject_min_value=Decimal("1"),
                reject_max_value=Decimal("300"),
            ),
            MarketDataType.DISCOUNT_FACTOR: DataTypeRulePolicy(
                allowed_units=frozenset({MarketQuoteUnit.UNITLESS_FACTOR.value}),
                warn_max_age_seconds=300,
                reject_max_age_seconds=900,
                warn_min_value=Decimal("0.01"),
                warn_max_value=Decimal("1.50"),
                reject_min_value=Decimal("0.0001"),
                reject_max_value=Decimal("2.00"),
            ),
        },
        max_clock_skew_seconds=0,
        require_policy_metadata_match=True,
        allow_exact_duplicate_dedup=allow_dedup,
        allow_warn_outcomes=allow_warn,
    )


def _obs(
    *,
    snapshot_id: str = "MD-0001",
    instrument_id: str = "IND-GOV-001",
    observed_at: datetime = datetime(2026, 2, 10, 10, 0, 0, tzinfo=IST),
    received_at: datetime = datetime(2026, 2, 10, 10, 0, 2, tzinfo=IST),
    data_type: MarketDataType = MarketDataType.YIELD,
    value: Decimal = Decimal("0.0700"),
    unit: str = "DECIMAL_ANNUAL_YIELD",
    currency: str = "INR",
    source: str = "BLOOMBERG_SAMPLE",
    policy_id: str = "SAMPLE-MARKET-POLICY",
    policy_version: str = "1.0",
) -> MarketObservation:
    return MarketObservation(
        snapshot_schema_version="1.0",
        snapshot_id=snapshot_id,
        instrument_id=instrument_id,
        observed_at=observed_at,
        received_at=received_at,
        data_type=data_type,
        value=value,
        unit=unit,
        currency=currency,
        source=source,
        quality_metadata=MarketQualityMetadata(
            is_synthetic=True,
            quality_policy_id=policy_id,
            quality_policy_version=policy_version,
        ),
    )


@pytest.mark.unit
def test_canonical_json_encode_matches_stdlib_json_deterministically() -> None:
    """Pure canonical encoder must match stdlib json.dumps(sort_keys=True, ensure_ascii=True)."""
    payload: Mapping[str, Any] = {
        "zeta": [True, False, None, 42, -7],
        "alpha": 'line\n\tquote"slash\\emoji\U0001f680',
        "nested": {"b": "0.0725", "a": "caf\u00e9"},
    }
    assert canonical_json_encode(payload) == json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )


@pytest.mark.unit
def test_market_trust_gate_rejects_invalid_required_data(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """INV-07: invalid, stale, future, mismatched, outlier, or missing data cannot silently pass."""
    contract = compile_term_sheet(deepcopy(valid_bullet_termsheet_dict)).contract
    policy = _explicit_policy()
    as_of = datetime(2026, 2, 10, 10, 2, 0, tzinfo=IST)

    # 1. Fresh valid observation via Pydantic schema input passes with ACCEPT
    schema_snap = parse_market_snapshot(
        {
            "snapshot_schema_version": "1.0",
            "snapshot_id": "MD-0001",
            "instrument_id": "IND-GOV-001",
            "observed_at": "2026-02-10T10:00:00+05:30",
            "received_at": "2026-02-10T10:00:02+05:30",
            "data_type": "YIELD",
            "value": "0.0700",
            "unit": "DECIMAL_ANNUAL_YIELD",
            "currency": "INR",
            "source": "SYNTHETIC_SAMPLE",
            "quality_metadata": {
                "is_synthetic": True,
                "quality_policy_id": "SAMPLE-MARKET-POLICY",
                "quality_policy_version": "1.0",
            },
        }
    )
    snap, rep = build_validated_snapshot(
        contract,
        [schema_snap],
        policy=policy,
        as_of=as_of,
        required_data_type=MarketDataType.YIELD,
    )
    assert rep.trust_gate_status == TrustOutcome.ACCEPT
    assert isinstance(snap, ValidatedMarketSnapshot)
    assert snap.snapshot_hash.startswith("sha256:")

    # 2. Missing required data never imputes silently
    with pytest.raises(IndentureError) as exc_empty:
        build_validated_snapshot(
            contract,
            [],
            policy=policy,
            as_of=as_of,
            required_data_type=MarketDataType.YIELD,
        )
    assert exc_empty.value.details[0].code == ErrorCode.STALE_MARKET_DATA

    # 3. Border-stale -> WARN, usable if allow_warn=True; rejected if allow_warn=False
    border_stale = _obs(observed_at=as_of - timedelta(seconds=600))
    border_rep = evaluate_market_trust_gate(
        contract,
        [border_stale],
        policy=policy,
        as_of=as_of,
        required_data_type=MarketDataType.YIELD,
    )
    assert border_rep.trust_gate_status == TrustOutcome.WARN
    assert border_rep.decisions[0].reason_codes == (TrustReasonCode.BORDER_STALE_OBSERVATION,)

    with pytest.raises(IndentureError):
        build_validated_snapshot(
            contract,
            [border_stale],
            policy=_explicit_policy(allow_warn=False),
            as_of=as_of,
            required_data_type=MarketDataType.YIELD,
        )

    # 4. Expired-stale -> REJECT + STALE_MARKET_DATA
    expired = _obs(observed_at=as_of - timedelta(seconds=901))
    with pytest.raises(IndentureError) as exc_stale:
        build_validated_snapshot(
            contract,
            [expired],
            policy=policy,
            as_of=as_of,
            required_data_type=MarketDataType.YIELD,
        )
    assert exc_stale.value.details[0].code == ErrorCode.STALE_MARKET_DATA

    # 5. Future observation timestamp -> REJECT
    future_obs = _obs(
        observed_at=as_of + timedelta(seconds=10), received_at=as_of + timedelta(seconds=12)
    )
    fut_rep = evaluate_market_trust_gate(contract, [future_obs], policy=policy, as_of=as_of)
    assert TrustReasonCode.FUTURE_OBSERVATION_TIMESTAMP in fut_rep.decisions[0].reason_codes
    assert fut_rep.trust_gate_status == TrustOutcome.REJECT

    # 6. Instrument, currency, unit, and policy metadata mismatches -> REJECT
    bad_cases = [
        (_obs(instrument_id="OTHER-BOND"), TrustReasonCode.INSTRUMENT_MISMATCH),
        (_obs(currency="USD"), TrustReasonCode.CURRENCY_MISMATCH),
        (_obs(unit="PERCENT_ANNUAL_YIELD"), TrustReasonCode.INCOMPATIBLE_UNIT),
        (_obs(policy_id="WRONG-POLICY"), TrustReasonCode.POLICY_METADATA_MISMATCH),
    ]
    for bad_obs, expected_code in bad_cases:
        rep_bad = evaluate_market_trust_gate(contract, [bad_obs], policy=policy, as_of=as_of)
        assert rep_bad.trust_gate_status == TrustOutcome.REJECT
        assert expected_code in rep_bad.decisions[0].reason_codes

    # 7. Hard outlier and domain violation -> REJECT without silent clipping
    outlier = _obs(value=Decimal("0.75"))
    out_rep = evaluate_market_trust_gate(contract, [outlier], policy=policy, as_of=as_of)
    assert out_rep.trust_gate_status == TrustOutcome.REJECT
    assert out_rep.decisions[0].value == Decimal("0.75")
    assert TrustReasonCode.OUTLIER_REJECT in out_rep.decisions[0].reason_codes

    invalid_comp = _obs(value=Decimal("-2.00"))
    comp_rep = evaluate_market_trust_gate(contract, [invalid_comp], policy=policy, as_of=as_of)
    assert comp_rep.trust_gate_status == TrustOutcome.REJECT
    assert TrustReasonCode.OUTLIER_REJECT in comp_rep.decisions[0].reason_codes

    # 8. Conflicting duplicates -> REJECT BOTH + CONFLICTING_MARKET_DATA
    obs_a = _obs(value=Decimal("0.0700"))
    obs_b = _obs(value=Decimal("0.0750"))
    with pytest.raises(IndentureError) as exc_conf:
        build_validated_snapshot(
            contract,
            [obs_a, obs_b],
            policy=policy,
            as_of=as_of,
            required_data_type=MarketDataType.YIELD,
        )
    assert exc_conf.value.details[0].code == ErrorCode.CONFLICTING_MARKET_DATA

    # 9. Exact duplicates -> deduplicated cleanly with WARN
    dup_snap, dup_rep = build_validated_snapshot(
        contract,
        [obs_a, obs_a],
        policy=policy,
        as_of=as_of,
        required_data_type=MarketDataType.YIELD,
    )
    assert dup_rep.trust_gate_status == TrustOutcome.WARN
    assert len(dup_snap.observations) == 1
    assert dup_rep.decisions[1].reason_codes == (TrustReasonCode.EXACT_DUPLICATE_DEDUPLICATED,)

    # 10. Cohort peer median deviation flags WARN while preserving exact quote value
    q1 = _obs(source="SRC_1", value=Decimal("0.0700"))
    q2 = _obs(source="SRC_2", value=Decimal("0.0710"))
    q3 = _obs(source="SRC_3", value=Decimal("0.1100"))
    med_rep = evaluate_market_trust_gate(contract, [q1, q2, q3], policy=policy, as_of=as_of)
    assert med_rep.trust_gate_status == TrustOutcome.WARN
    assert TrustReasonCode.OUTLIER_WARN in med_rep.decisions[2].reason_codes
    assert med_rep.decisions[2].value == Decimal("0.1100")


@pytest.mark.unit
def test_valuation_binds_single_snapshot(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """INV-09: valuation binds cleanly to exactly one validated snapshot and rejects mixing."""
    contract = compile_term_sheet(deepcopy(valid_bullet_termsheet_dict)).contract
    cal = DEFAULT_CALENDAR_REGISTRY.get(
        contract.schedule.calendar_id, contract.schedule.calendar_version
    )
    schedule = compile_schedule(contract, cal)
    ledger = generate_cash_flows(contract, schedule)
    policy = _explicit_policy()
    as_of = datetime(2026, 2, 10, 10, 2, 0, tzinfo=IST)

    # Reject mixed snapshot_ids inside a single snapshot build
    y1 = _obs(snapshot_id="SNAP-A", source="S1", value=Decimal("0.0700"))
    p1 = _obs(
        snapshot_id="SNAP-B",
        source="S2",
        data_type=MarketDataType.CLEAN_PRICE,
        value=Decimal("100.50"),
        unit="PER_100_FACE",
    )
    with pytest.raises(IndentureError) as exc_mix:
        build_validated_snapshot(contract, [y1, p1], policy=policy, as_of=as_of)
    assert exc_mix.value.details[0].code == ErrorCode.SNAPSHOT_BINDING_ERROR

    # Bind single YIELD snapshot -> Valuation + optional ARSC certificate
    snap_y, _ = build_validated_snapshot(
        contract,
        [y1],
        policy=policy,
        as_of=as_of,
        required_data_type=MarketDataType.YIELD,
    )
    bound_val = value_bond_from_snapshot(
        contract,
        schedule,
        ledger,
        snap_y,
        include_arsc=True,
    )
    direct = price_bond_from_yield(contract, schedule, ledger, Decimal("0.0700"))
    assert bound_val.snapshot_id == "SNAP-A"
    assert bound_val.snapshot_hash == snap_y.snapshot_hash
    assert bound_val.valuation.dirty_price_per_100 == direct.dirty_price_per_100
    assert bound_val.arsc_certificate is not None

    # Bind CLEAN_PRICE snapshot -> inverse yield solve, and reject ARSC request on inverse path
    p_same = _obs(
        snapshot_id="SNAP-P",
        data_type=MarketDataType.CLEAN_PRICE,
        value=direct.clean_price_per_100,
        unit="PER_100_FACE",
    )
    snap_p, _ = build_validated_snapshot(
        contract,
        [p_same],
        policy=policy,
        as_of=as_of,
        required_data_type=MarketDataType.CLEAN_PRICE,
    )
    with pytest.raises(IndentureError) as exc_scope:
        value_bond_from_snapshot(contract, schedule, ledger, snap_p, include_arsc=True)
    assert exc_scope.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    bound_solve = value_bond_from_snapshot(contract, schedule, ledger, snap_p, include_arsc=False)
    assert bound_solve.solve_result is not None
    assert abs(bound_solve.valuation.yield_annual - Decimal("0.0700")) <= Decimal("1E-12")

    # Reject DISCOUNT_FACTOR on coupon bond, accept on zero-coupon bond
    df_obs = _obs(
        snapshot_id="SNAP-DF",
        data_type=MarketDataType.DISCOUNT_FACTOR,
        value=Decimal("0.9000"),
        unit="UNITLESS_FACTOR",
    )
    snap_df, _ = build_validated_snapshot(contract, [df_obs], policy=policy, as_of=as_of)
    with pytest.raises(IndentureError) as exc_df:
        value_bond_from_snapshot(contract, schedule, ledger, snap_df)
    assert exc_df.value.details[0].code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT

    zcb_raw = deepcopy(valid_zero_coupon_termsheet_dict)
    zcb = compile_term_sheet(zcb_raw).contract
    zcb_cal = DEFAULT_CALENDAR_REGISTRY.get(zcb.schedule.calendar_id, zcb.schedule.calendar_version)
    zcb_sched = compile_schedule(zcb, zcb_cal, settlement_calendar=zcb_cal)
    zcb_ledger = generate_cash_flows(zcb, zcb_sched)
    zcb_df_obs = _obs(
        snapshot_id="SNAP-ZCB-DF",
        instrument_id=zcb.instrument_id,
        currency=zcb.currency,
        data_type=MarketDataType.DISCOUNT_FACTOR,
        value=Decimal("0.9200"),
        unit="UNITLESS_FACTOR",
    )
    zcb_snap, _ = build_validated_snapshot(zcb, [zcb_df_obs], policy=policy, as_of=as_of)
    zcb_val = value_bond_from_snapshot(zcb, zcb_sched, zcb_ledger, zcb_snap)
    assert abs(zcb_val.valuation.dirty_price_per_100 - Decimal("92")) <= Decimal("1E-12")

    # Reject contract/snapshot mismatch
    with pytest.raises(IndentureError) as exc_inst:
        value_bond_from_snapshot(zcb, zcb_sched, zcb_ledger, snap_y)
    assert exc_inst.value.details[0].code == ErrorCode.SNAPSHOT_BINDING_ERROR


@pytest.mark.unit
def test_trust_gate_timezone_offsets_currency_amount_and_tamper_guards(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Test UTC conflict detection, received_at future checks, CURRENCY_AMOUNT, and hash tamper."""
    raw = deepcopy(valid_bullet_termsheet_dict)
    raw["face_value_per_unit"] = "1000.00"
    contract = compile_term_sheet(raw).contract
    cal = DEFAULT_CALENDAR_REGISTRY.get(
        contract.schedule.calendar_id, contract.schedule.calendar_version
    )
    sched = compile_schedule(contract, cal)
    ledger = generate_cash_flows(contract, sched)
    policy = _explicit_policy()
    as_of = datetime(2026, 2, 10, 10, 2, 0, tzinfo=IST)

    # 1. Timezone-equivalent conflicting quotes (+05:30 vs UTC Z) must still conflict
    utc_tz = UTC
    q_ist = _obs(
        observed_at=datetime(2026, 2, 10, 10, 0, 0, tzinfo=IST),
        value=Decimal("0.0700"),
    )
    q_utc_conflict = _obs(
        observed_at=datetime(2026, 2, 10, 4, 30, 0, tzinfo=utc_tz),
        value=Decimal("0.0725"),
    )
    tz_rep = evaluate_market_trust_gate(
        contract,
        [q_ist, q_utc_conflict],
        policy=policy,
        as_of=as_of,
    )
    assert tz_rep.trust_gate_status == TrustOutcome.REJECT
    assert all(
        TrustReasonCode.CONFLICTING_DUPLICATE_OBSERVATION in d.reason_codes
        for d in tz_rep.decisions
    )

    # 2. Rejected copy in same group must not evict valid duplicate
    q_bad_policy = _obs(policy_id="OTHER-POLICY", value=Decimal("0.0700"))
    q_good = _obs(policy_id="SAMPLE-MARKET-POLICY", value=Decimal("0.0700"))
    dedup_rep = evaluate_market_trust_gate(
        contract,
        [q_bad_policy, q_good],
        policy=policy,
        as_of=as_of,
        required_data_type=MarketDataType.YIELD,
    )
    assert TrustReasonCode.EXACT_DUPLICATE_DEDUPLICATED not in dedup_rep.decisions[1].reason_codes
    assert dedup_rep.decisions[1].outcome == TrustOutcome.ACCEPT
    assert dedup_rep.trust_gate_status == TrustOutcome.WARN

    # 3. received_at > as_of rejected even when observed_at <= as_of
    q_future_recv = _obs(
        observed_at=as_of - timedelta(seconds=10),
        received_at=as_of + timedelta(seconds=60),
    )
    recv_rep = evaluate_market_trust_gate(contract, [q_future_recv], policy=policy, as_of=as_of)
    assert recv_rep.trust_gate_status == TrustOutcome.REJECT
    assert TrustReasonCode.FUTURE_OBSERVATION_TIMESTAMP in recv_rep.decisions[0].reason_codes

    # 4. Mixed snapshot_schema_version triggers SNAPSHOT_CONFLICT / SNAPSHOT_BINDING_ERROR
    q_v2 = _obs(source="SRC_V2", value=Decimal("0.0700"))
    q_v2_obj = MarketObservation(
        snapshot_schema_version="2.0",
        snapshot_id=q_v2.snapshot_id,
        instrument_id=q_v2.instrument_id,
        observed_at=q_v2.observed_at,
        received_at=q_v2.received_at,
        data_type=q_v2.data_type,
        value=q_v2.value,
        unit=q_v2.unit,
        currency=q_v2.currency,
        source=q_v2.source,
        quality_metadata=q_v2.quality_metadata,
    )
    with pytest.raises(IndentureError) as exc_sv:
        build_validated_snapshot(contract, [q_good, q_v2_obj], policy=policy, as_of=as_of)
    assert exc_sv.value.details[0].code == ErrorCode.SNAPSHOT_BINDING_ERROR

    # 5. CURRENCY_AMOUNT normalization for outlier policy & solver target scaling (face=1000)
    direct = price_bond_from_yield(contract, sched, ledger, Decimal("0.0700"))
    cur_clean = (direct.clean_price_per_100 * Decimal("1000")) / Decimal("100")
    q_cur = _obs(
        data_type=MarketDataType.CLEAN_PRICE,
        value=cur_clean,
        unit="CURRENCY_AMOUNT",
    )
    snap_cur, rep_cur = build_validated_snapshot(
        contract,
        [q_cur],
        policy=policy,
        as_of=as_of,
        required_data_type=MarketDataType.CLEAN_PRICE,
    )
    assert rep_cur.trust_gate_status == TrustOutcome.ACCEPT
    bound_cur = value_bond_from_snapshot(contract, sched, ledger, snap_cur)
    assert abs(bound_cur.valuation.yield_annual - Decimal("0.0700")) <= Decimal("1E-12")

    # Overflow during CURRENCY_AMOUNT scaling under tight emax -> INVALID_PRICE_TARGET
    tight_policy = DecimalPolicy(prec=50, emin=-3, emax=3)
    raw_small_face = deepcopy(valid_bullet_termsheet_dict)
    raw_small_face["face_value_per_unit"] = "1.00"
    small_face_contract = compile_term_sheet(raw_small_face).contract
    sf_cal = DEFAULT_CALENDAR_REGISTRY.get(
        small_face_contract.schedule.calendar_id, small_face_contract.schedule.calendar_version
    )
    sf_sched = compile_schedule(small_face_contract, sf_cal)
    sf_ledger = generate_cash_flows(small_face_contract, sf_sched)
    sf_policy = MarketQualityPolicy(
        policy_id="SAMPLE-MARKET-POLICY",
        policy_version="1.0",
        instrument_profile="HIGH_SCALE",
        rules_by_type={
            MarketDataType.CLEAN_PRICE: DataTypeRulePolicy(
                allowed_units=frozenset({MarketQuoteUnit.CURRENCY_AMOUNT.value}),
                warn_max_age_seconds=300,
                reject_max_age_seconds=900,
                reject_min_value=Decimal("1"),
                reject_max_value=Decimal("10000000"),
            )
        },
    )
    sf_obs = _obs(
        data_type=MarketDataType.CLEAN_PRICE,
        value=Decimal("200"),
        unit="CURRENCY_AMOUNT",
    )
    snap_sf, _ = build_validated_snapshot(
        small_face_contract,
        [sf_obs],
        policy=sf_policy,
        as_of=as_of,
        required_data_type=MarketDataType.CLEAN_PRICE,
    )
    with pytest.raises(IndentureError) as exc_cur_ovf:
        value_bond_from_snapshot(
            small_face_contract, sf_sched, sf_ledger, snap_sf, policy=tight_policy
        )
    assert exc_cur_ovf.value.details[0].code == ErrorCode.INVALID_PRICE_TARGET

    # 6. High-yield negative clean price accepted when explicit policy bound permits it
    neg_clean_policy = MarketQualityPolicy(
        policy_id="SAMPLE-MARKET-POLICY",
        policy_version="1.0",
        instrument_profile="HIGH_YIELD",
        rules_by_type={
            MarketDataType.CLEAN_PRICE: DataTypeRulePolicy(
                allowed_units=frozenset({MarketQuoteUnit.PER_100_FACE.value}),
                warn_max_age_seconds=300,
                reject_max_age_seconds=900,
                reject_min_value=Decimal("-50"),
                warn_min_value=Decimal("-40"),
                warn_max_value=Decimal("200"),
                reject_max_value=Decimal("300"),
            )
        },
    )
    neg_clean_obs = _obs(
        data_type=MarketDataType.CLEAN_PRICE,
        value=Decimal("-5"),
        unit="PER_100_FACE",
    )
    neg_rep = evaluate_market_trust_gate(
        contract, [neg_clean_obs], policy=neg_clean_policy, as_of=as_of
    )
    assert neg_rep.trust_gate_status == TrustOutcome.ACCEPT

    # 7. Peer quorum ignores dedup copies; allow_exact_duplicate_dedup=False rejects duplicates
    q_dup_src = _obs(source="SAME", value=Decimal("0.0700"))
    q_other = _obs(source="OTHER", value=Decimal("0.1100"))
    rep_quorum = evaluate_market_trust_gate(
        contract,
        [q_dup_src, q_dup_src, q_other],
        policy=policy,
        as_of=as_of,
    )
    assert TrustReasonCode.OUTLIER_WARN not in rep_quorum.decisions[2].reason_codes

    strict_dup = _explicit_policy(allow_dedup=False)
    rep_no_dedup = evaluate_market_trust_gate(
        contract, [q_dup_src, q_dup_src], policy=strict_dup, as_of=as_of
    )
    assert rep_no_dedup.decisions[1].outcome == TrustOutcome.REJECT

    # 8. Tampered snapshot_hash & bad manual unit rejection
    with pytest.raises(IndentureError) as exc_hash:
        ValidatedMarketSnapshot(
            snapshot_id=snap_cur.snapshot_id,
            snapshot_schema_version=snap_cur.snapshot_schema_version,
            instrument_id=snap_cur.instrument_id,
            currency=snap_cur.currency,
            as_of=snap_cur.as_of,
            policy_id=snap_cur.policy_id,
            policy_version=snap_cur.policy_version,
            observations=snap_cur.observations,
            decisions=snap_cur.decisions,
            trust_status=snap_cur.trust_status,
            snapshot_hash="sha256:0000",
        )
    assert exc_hash.value.details[0].code == ErrorCode.SNAPSHOT_BINDING_ERROR

    # 9. Inverted policy threshold validation
    with pytest.raises(IndentureError) as exc_pol:
        DataTypeRulePolicy(
            allowed_units=frozenset({MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value}),
            warn_max_age_seconds=10,
            reject_max_age_seconds=20,
            warn_min_value=Decimal("0.01"),
            reject_min_value=Decimal("0.05"),
        )
    assert exc_pol.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE
