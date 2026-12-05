"""Tests for Phase 2 schemas, typed errors, and canonical contract compiler."""

from __future__ import annotations

from copy import deepcopy as clone_payload
from dataclasses import FrozenInstanceError
from decimal import Decimal
from typing import Any

import pytest

from indenture.compiler import compile_term_sheet, compile_term_sheet_batch
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.decimals import canonical_decimal_str, parse_strict_decimal
from indenture.domain.enums import DayCountConvention, InstrumentType
from indenture.domain.errors import ErrorCode, IndentureError
from indenture.schema import (
    MarketSnapshotInput,
    ObservedDemandInput,
    OrderBookDemandInput,
    parse_market_snapshot,
    parse_observed_demand,
    parse_orderbook_demand,
)


@pytest.mark.unit
def test_compile_valid_bullet_contract(valid_bullet_termsheet_dict: dict[str, Any]) -> None:
    """Valid bullet term sheet compiles into an immutable canonical contract."""
    result = compile_term_sheet(valid_bullet_termsheet_dict)
    contract = result.contract

    assert isinstance(contract, CanonicalBondContract)
    assert contract.instrument_id == "IND-GOV-001"
    assert contract.instrument_type == InstrumentType.FIXED_RATE_BULLET
    assert contract.coupon_rate == Decimal("0.0725")
    assert contract.face_value_per_unit == Decimal("100")
    assert contract.accrual_day_count == DayCountConvention.THIRTY_360_US_NASD
    assert result.convention_fingerprint.startswith("sha256:")
    assert len(result.convention_fingerprint) == 7 + 64
    assert result.provenance.source_reference == "fixtures/bonds/IND-GOV-001.json"
    assert "coupon_rate" in result.provenance.field_sources
    assert "maturity_date" in result.provenance.field_sources
    assert "quote.rounding_mode" in result.provenance.field_sources

    with pytest.raises(FrozenInstanceError):
        contract.coupon_rate = Decimal("0.05")  # type: ignore[misc]

    # Provenance mapping must be immutable
    with pytest.raises(TypeError):
        result.provenance.field_sources["extra"] = result.provenance.field_sources["currency"]  # type: ignore[index]


@pytest.mark.unit
def test_compile_valid_zero_coupon_contract(
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Zero-coupon bond with T+1 settlement lag compiles cleanly."""
    result = compile_term_sheet(valid_zero_coupon_termsheet_dict)
    assert result.contract.instrument_type == InstrumentType.ZERO_COUPON
    assert result.contract.coupon_rate == Decimal("0")
    assert result.contract.coupon_frequency_per_year is None
    assert result.contract.settlement.settlement_lag_business_days == 1


@pytest.mark.unit
@pytest.mark.parametrize(
    ("path", "bad_value"),
    [
        (("face_value_per_unit",), 100.0),
        (("coupon_rate",), 0.0725),
        (("quote", "tick"), 0.0001),
    ],
)
def test_rejects_binary_float_inputs(
    valid_bullet_termsheet_dict: dict[str, Any],
    path: tuple[str, ...],
    bad_value: float,
) -> None:
    """Binary floats in financial fields are rejected with FLOAT_INPUT_FORBIDDEN."""
    payload = clone_payload(valid_bullet_termsheet_dict)
    target: dict[str, Any] = payload
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = bad_value

    with pytest.raises(IndentureError) as exc_info:
        compile_term_sheet(payload)

    assert any(err.code == ErrorCode.FLOAT_INPUT_FORBIDDEN for err in exc_info.value.details)


@pytest.mark.unit
@pytest.mark.parametrize("bad_str", ["NaN", "nan", "Infinity", "-Infinity", "inf", "sNaN"])
def test_rejects_non_finite_decimals(
    valid_bullet_termsheet_dict: dict[str, Any],
    bad_str: str,
) -> None:
    """Non-finite decimal strings fail with NON_FINITE_DECIMAL."""
    payload = clone_payload(valid_bullet_termsheet_dict)
    payload["coupon_rate"] = bad_str

    with pytest.raises(IndentureError) as exc_info:
        compile_term_sheet(payload)

    assert any(err.code == ErrorCode.NON_FINITE_DECIMAL for err in exc_info.value.details)


@pytest.mark.unit
@pytest.mark.parametrize(
    "bad_decimal",
    [
        "1_000",
        "7.25e-2",
        "1e100000000",
        "\u0661\u0660\u0660",
        "\uff11\uff10\uff10",
        ".5",
        "5.",
        "",
        "abc",
        True,
        None,
        ["100"],
        pytest.param(10**5000, id="huge-int"),
        pytest.param("1" * 130, id="oversized-str"),
    ],
)
def test_decimal_parser_rejects_malformed_unbounded_or_ambiguous_inputs(
    bad_decimal: object,
) -> None:
    """Strict decimal parser rejects underscores, sci-notation, non-ASCII, bools, and huge ints."""
    with pytest.raises(IndentureError):
        parse_strict_decimal(bad_decimal, "test_field")


@pytest.mark.unit
def test_canonical_decimal_str_handles_negative_zero_and_bounds() -> None:
    """Canonical decimal formatting normalizes -0 and rejects huge exponents."""
    assert canonical_decimal_str(Decimal("-0.000")) == "0"
    assert canonical_decimal_str(Decimal("-12.3400")) == "-12.34"
    assert parse_strict_decimal(100, "int_ok") == Decimal("100")

    with pytest.raises(IndentureError) as exc_nan:
        canonical_decimal_str(Decimal("NaN"))
    assert exc_nan.value.details[0].code == ErrorCode.NON_FINITE_DECIMAL

    with pytest.raises(IndentureError) as exc_exp:
        canonical_decimal_str(Decimal("1e1000"))
    assert exc_exp.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(ValueError):
        IndentureError([])


@pytest.mark.unit
def test_rejects_unknown_fields(valid_bullet_termsheet_dict: dict[str, Any]) -> None:
    """Unknown material fields are rejected rather than silently ignored."""
    payload = clone_payload(valid_bullet_termsheet_dict)
    payload["unexpected_override"] = "something"

    with pytest.raises(IndentureError) as exc_info:
        compile_term_sheet(payload)

    assert any(err.code == ErrorCode.UNKNOWN_FIELD_FORBIDDEN for err in exc_info.value.details)


@pytest.mark.unit
@pytest.mark.parametrize(
    "missing_field",
    [
        "accrual_day_count",
        "schedule",
        "settlement",
        "yield_convention",
        "quote",
        "currency",
    ],
)
def test_rejects_missing_required_conventions_no_hidden_defaults(
    valid_bullet_termsheet_dict: dict[str, Any],
    missing_field: str,
) -> None:
    """Missing material fields return MISSING_REQUIRED_TERM instead of defaults."""
    payload = clone_payload(valid_bullet_termsheet_dict)
    del payload[missing_field]

    with pytest.raises(IndentureError) as exc_info:
        compile_term_sheet(payload)

    assert any(err.code == ErrorCode.MISSING_REQUIRED_TERM for err in exc_info.value.details)


@pytest.mark.unit
def test_rejects_invalid_date_orders_and_eom_anchor(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Invalid date ordering and non-EOM anchor with end_of_month=True fail clearly."""
    bad_order = clone_payload(valid_bullet_termsheet_dict)
    bad_order["accrual_start_date"] = "2031-01-15"
    with pytest.raises(IndentureError) as exc_order:
        compile_term_sheet(bad_order)
    assert any(d.code == ErrorCode.INVALID_DATE_ORDER for d in exc_order.value.details)

    bad_last_eq = clone_payload(valid_bullet_termsheet_dict)
    bad_last_eq["last_coupon_date"] = bad_last_eq["accrual_start_date"]
    with pytest.raises(IndentureError) as exc_last_eq:
        compile_term_sheet(bad_last_eq)
    assert any(d.code == ErrorCode.INVALID_DATE_ORDER for d in exc_last_eq.value.details)

    bad_eom = clone_payload(valid_bullet_termsheet_dict)
    bad_eom["schedule"]["end_of_month"] = True
    with pytest.raises(IndentureError) as exc_eom:
        compile_term_sheet(bad_eom)
    assert any(d.code == ErrorCode.INVALID_EOM_ANCHOR for d in exc_eom.value.details)


@pytest.mark.unit
def test_rejects_ambiguous_settlement_and_invalid_direct_settlement_dates(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Ambiguous settlement configs and out-of-range settlement dates fail clearly."""
    both_settle = clone_payload(valid_bullet_termsheet_dict)
    both_settle["settlement"]["trade_date"] = "2026-02-09"
    both_settle["settlement"]["settlement_lag_business_days"] = 1
    both_settle["settlement"]["settlement_calendar_id"] = "EXAMPLE_INR_CALENDAR"
    with pytest.raises(IndentureError) as exc_both:
        compile_term_sheet(both_settle)
    assert any(d.code == ErrorCode.AMBIGUOUS_SETTLEMENT for d in exc_both.value.details)

    unused_cal = clone_payload(valid_bullet_termsheet_dict)
    unused_cal["settlement"]["settlement_calendar_id"] = "EXAMPLE_INR_CALENDAR"
    with pytest.raises(IndentureError) as exc_cal:
        compile_term_sheet(unused_cal)
    assert any(d.code == ErrorCode.AMBIGUOUS_SETTLEMENT for d in exc_cal.value.details)

    pre_accrual = clone_payload(valid_bullet_termsheet_dict)
    pre_accrual["settlement"]["settlement_date"] = "2020-01-01"
    with pytest.raises(IndentureError) as exc_pre:
        compile_term_sheet(pre_accrual)
    assert any(d.code == ErrorCode.INVALID_DATE_ORDER for d in exc_pre.value.details)

    post_mat = clone_payload(valid_bullet_termsheet_dict)
    post_mat["settlement"]["settlement_date"] = "2030-01-15"
    with pytest.raises(IndentureError) as exc_mat:
        compile_term_sheet(post_mat)
    assert any(d.code == ErrorCode.MATURED_INSTRUMENT for d in exc_mat.value.details)

    icma_zcb = clone_payload(valid_zero_coupon_termsheet_dict)
    icma_zcb["accrual_day_count"] = "ACT_ACT_ICMA"
    with pytest.raises(IndentureError) as exc_icma:
        compile_term_sheet(icma_zcb)
    assert any(d.code == ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT for d in exc_icma.value.details)


@pytest.mark.unit
def test_rejects_zero_coupon_stubs_and_mismatched_roll_days(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """Zero-coupon coupons/stubs and mismatched roll_convention vs anchor fail cleanly."""
    zcb_stub = clone_payload(valid_zero_coupon_termsheet_dict)
    zcb_stub["schedule"]["stub_rule"] = "SHORT_INITIAL"
    with pytest.raises(IndentureError) as exc_zcb_stub:
        compile_term_sheet(zcb_stub)
    assert any(d.code == ErrorCode.INVALID_SCHEDULE_STUB for d in exc_zcb_stub.value.details)

    bad_roll = clone_payload(valid_bullet_termsheet_dict)
    bad_roll["schedule"]["roll_convention"] = "DAY_20"
    with pytest.raises(IndentureError) as exc_roll:
        compile_term_sheet(bad_roll)
    assert any(d.code == ErrorCode.INVALID_SCHEDULE_STUB for d in exc_roll.value.details)

    bad_dir = clone_payload(valid_bullet_termsheet_dict)
    bad_dir["schedule"]["stub_rule"] = "SHORT_FINAL"
    with pytest.raises(IndentureError) as exc_dir:
        compile_term_sheet(bad_dir)
    assert any(d.code == ErrorCode.INVALID_SCHEDULE_STUB for d in exc_dir.value.details)


@pytest.mark.unit
def test_semantic_fingerprint_invariance_and_eom_canonicalization(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Equivalent inputs (including EOM vs DAY_31 on month-end) produce equal fingerprints."""
    base = compile_term_sheet(valid_bullet_termsheet_dict)

    reformatted = clone_payload(valid_bullet_termsheet_dict)
    reformatted["face_value_per_unit"] = "100.0000"
    reformatted["coupon_rate"] = "0.072500"
    reformatted["provenance"]["source_reference"] = "different/path/only.json"
    reversed_payload = {k: reformatted[k] for k in reversed(list(reformatted.keys()))}
    equiv = compile_term_sheet(reversed_payload)
    assert equiv.convention_fingerprint == base.convention_fingerprint

    eom_a = clone_payload(valid_bullet_termsheet_dict)
    eom_a["issue_date"] = "2025-01-31"
    eom_a["accrual_start_date"] = "2025-01-31"
    eom_a["first_coupon_date"] = "2025-07-31"
    eom_a["maturity_date"] = "2030-01-31"
    eom_a["schedule"]["end_of_month"] = True
    eom_a["schedule"]["roll_convention"] = "EOM"

    eom_b = clone_payload(eom_a)
    eom_b["schedule"]["roll_convention"] = "DAY_31"

    assert compile_term_sheet(eom_a).convention_fingerprint == (
        compile_term_sheet(eom_b).convention_fingerprint
    )

    changed = clone_payload(valid_bullet_termsheet_dict)
    changed["accrual_day_count"] = "30E_360_EURO"
    assert compile_term_sheet(changed).convention_fingerprint != base.convention_fingerprint


@pytest.mark.unit
def test_batch_compile_isolates_errors_and_preserves_order(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """One invalid item never corrupts or reorders valid items in batch compilation."""
    invalid_item = clone_payload(valid_bullet_termsheet_dict)
    invalid_item["coupon_rate"] = 0.05

    batch_result = compile_term_sheet_batch(
        [valid_bullet_termsheet_dict, invalid_item, valid_zero_coupon_termsheet_dict]
    )

    assert len(batch_result.items) == 3
    assert batch_result.success_count == 2
    assert batch_result.failure_count == 1
    assert batch_result.items[0].ok and batch_result.items[0].result is not None
    assert batch_result.items[0].result.contract.instrument_id == "IND-GOV-001"
    assert not batch_result.items[1].ok and batch_result.items[1].error is not None
    assert any(
        d.code == ErrorCode.FLOAT_INPUT_FORBIDDEN for d in batch_result.items[1].error.details
    )
    assert batch_result.items[2].ok and batch_result.items[2].result is not None
    assert batch_result.items[2].result.contract.instrument_id == "IND-ZCB-001"


@pytest.mark.unit
def test_market_snapshot_and_demand_schemas_parse_and_validate() -> None:
    """Market snapshot, observed demand, and order-book schemas enforce strict rules."""
    snap = parse_market_snapshot(
        {
            "snapshot_schema_version": "1.0",
            "snapshot_id": "MD-SAMPLE-0001",
            "instrument_id": "IND-GOV-001",
            "observed_at": "2026-12-04T10:00:00+05:30",
            "received_at": "2026-12-04T10:00:02+05:30",
            "data_type": "YIELD",
            "value": "0.0690",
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
    assert isinstance(snap, MarketSnapshotInput)

    # Non-ISO currency and non-positive price snapshot must fail
    with pytest.raises(IndentureError):
        parse_market_snapshot(
            {
                "snapshot_schema_version": "1.0",
                "snapshot_id": "MD-SAMPLE-0002",
                "instrument_id": "IND-GOV-001",
                "observed_at": "2026-12-04T10:00:00+05:30",
                "received_at": "2026-12-04T10:00:02+05:30",
                "data_type": "DIRTY_PRICE",
                "value": "-10",
                "unit": "PER_100_FACE",
                "currency": "NOT_ISO",
                "source": "SYNTHETIC_SAMPLE",
                "quality_metadata": {
                    "is_synthetic": True,
                    "quality_policy_id": "SAMPLE-MARKET-POLICY",
                    "quality_policy_version": "1.0",
                },
            }
        )

    obs = parse_observed_demand(
        {
            "schema_version": "1.0",
            "instrument_id": "IND-GOV-001",
            "estimation_mode": "OBSERVED_PRICE_QUANTITY",
            "data_provenance": "SYNTHETIC_EXPERIMENT",
            "price_basis": "DIRTY_PRICE",
            "quantity_unit": "FACE_AMOUNT",
            "observations": [
                {
                    "observation_id": "OBS-1",
                    "observed_at": "2026-12-04T10:00:00+05:30",
                    "price": "99.00",
                    "quantity": "1200",
                    "observation_type": "SUBMITTED_ORDER",
                },
                {
                    "observation_id": "OBS-2",
                    "observed_at": "2026-12-04T10:05:00+05:30",
                    "price": "101.00",
                    "quantity": "1000",
                    "observation_type": "SUBMITTED_ORDER",
                },
            ],
        }
    )
    assert isinstance(obs, ObservedDemandInput)

    # Empty observations rejected with INSUFFICIENT_DEMAND_DATA
    with pytest.raises(IndentureError) as exc_empty_obs:
        parse_observed_demand(
            {
                "schema_version": "1.0",
                "instrument_id": "IND-GOV-001",
                "estimation_mode": "OBSERVED_PRICE_QUANTITY",
                "data_provenance": "SYNTHETIC_EXPERIMENT",
                "price_basis": "DIRTY_PRICE",
                "quantity_unit": "FACE_AMOUNT",
                "observations": [],
            }
        )
    assert exc_empty_obs.value.details[0].code == ErrorCode.INSUFFICIENT_DEMAND_DATA

    ob = parse_orderbook_demand(
        {
            "schema_version": "1.0",
            "instrument_id": "IND-GOV-001",
            "estimation_mode": "ORDERBOOK_IMPLIED",
            "data_provenance": "SYNTHETIC_EXPERIMENT",
            "price_basis": "DIRTY_PRICE",
            "quantity_unit": "FACE_AMOUNT",
            "orders": [
                {
                    "order_id": "ORD-001",
                    "instrument_id": "IND-GOV-001",
                    "quantity": "1000000",
                    "quantity_unit": "FACE_AMOUNT",
                    "limit_type": "MINIMUM_YIELD",
                    "limit_value": "0.0710",
                    "valid_from": "2026-12-04T10:00:00+05:30",
                    "valid_until": "2026-12-04T12:00:00+05:30",
                    "source_type": "SYNTHETIC_ORDERBOOK",
                }
            ],
            "auction": {
                "supply_quantity": "1000000",
                "auction_method": "UNIFORM_PRICE",
                "lot_size": "1000",
                "tie_breaking": "PRO_RATA",
                "non_competitive_allocation": "NONE",
            },
        }
    )
    assert isinstance(ob, OrderBookDemandInput)

    # Zero lot_size or invalid order window must fail
    with pytest.raises(IndentureError):
        parse_orderbook_demand(
            {
                "schema_version": "1.0",
                "instrument_id": "IND-GOV-001",
                "estimation_mode": "ORDERBOOK_IMPLIED",
                "data_provenance": "SYNTHETIC_EXPERIMENT",
                "price_basis": "DIRTY_PRICE",
                "quantity_unit": "FACE_AMOUNT",
                "orders": [
                    {
                        "order_id": "ORD-001",
                        "instrument_id": "IND-GOV-001",
                        "quantity": "1000000",
                        "quantity_unit": "FACE_AMOUNT",
                        "limit_type": "MAXIMUM_PRICE",
                        "limit_value": "0",
                        "valid_from": "2026-12-04T12:00:00+05:30",
                        "valid_until": "2026-12-04T10:00:00+05:30",
                        "source_type": "SYNTHETIC_ORDERBOOK",
                    }
                ],
            }
        )


@pytest.mark.unit
def test_optional_envelope_metadata_emits_explicit_warnings_and_inline_holidays_resolve(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Omitted schema_version/provenance warn cleanly, and inline holidays work across schedules."""
    from datetime import date

    from indenture.conventions import resolve_contract_calendars
    from indenture.schedule import compile_schedule

    payload = clone_payload(valid_bullet_termsheet_dict)
    del payload["schema_version"]
    del payload["provenance"]
    payload["schedule"]["calendar_id"] = "CUSTOM_EU_DESK"
    payload["schedule"]["holidays"] = ["2027-07-15", "2026-07-15"]

    compiled = compile_term_sheet(payload)
    assert compiled.contract.schema_version == "1.0"
    assert len(compiled.warnings) == 2
    assert compiled.contract.schedule.holidays == (date(2026, 7, 15), date(2027, 7, 15))

    sched_cal, settle_cal = resolve_contract_calendars(compiled.contract)
    assert settle_cal is None
    assert date(2026, 7, 15) in sched_cal.holidays
    sched = compile_schedule(compiled.contract, sched_cal)
    jul_event = next(ev for ev in sched.periods if ev.accrual_end == date(2026, 7, 15))
    assert jul_event.payment_date > date(2026, 7, 15)
