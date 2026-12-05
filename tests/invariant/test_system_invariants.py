"""Named system invariant tests completing INV-01 through INV-12 traceability."""

from __future__ import annotations

import concurrent.futures
import itertools
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from indenture.cashflows import CashFlowType, generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import DEFAULT_CALENDAR_REGISTRY
from indenture.domain import (
    BusinessDayConvention,
    DayCountConvention,
    GenerationDirection,
    IndentureError,
    InstrumentType,
    MarketDataType,
    MarketQuoteUnit,
    RoundingMode,
    StubRule,
)
from indenture.marketdata import (
    DataTypeRulePolicy,
    MarketObservation,
    MarketQualityMetadata,
    MarketQualityPolicy,
    build_validated_snapshot,
)
from indenture.numerics import DecimalPolicy, build_decimal_context
from indenture.pricing import price_bond_from_yield, value_bond_from_snapshot
from indenture.receipts import build_valuation_receipt
from indenture.risk import calculate_risk_metrics
from indenture.schedule import compile_schedule


def _evaluate_receipt_task(payload: tuple[dict[str, Any], str, str]) -> str:
    """Top-level picklable worker evaluating a complete bond receipt in a fresh process."""
    termsheet, yield_str, prec_str = payload
    compiled = compile_term_sheet(termsheet)
    contract = compiled.contract
    cal = DEFAULT_CALENDAR_REGISTRY.get(
        contract.schedule.calendar_id, contract.schedule.calendar_version
    )
    settle_cal = (
        DEFAULT_CALENDAR_REGISTRY.get(
            contract.settlement.settlement_calendar_id, contract.schedule.calendar_version
        )
        if contract.settlement.settlement_calendar_id is not None
        else None
    )
    sched = compile_schedule(contract, cal, settle_cal)
    policy = DecimalPolicy(prec=int(prec_str))
    ledger = generate_cash_flows(contract, sched, policy=policy)
    as_of = datetime(2026, 2, 10, 10, 30, tzinfo=UTC)
    qp = MarketQualityPolicy(
        policy_id="PARALLEL_POL",
        policy_version="1.0",
        instrument_profile="worker",
        rules_by_type={
            MarketDataType.YIELD: DataTypeRulePolicy(
                warn_max_age_seconds=120,
                reject_max_age_seconds=600,
                allowed_units=frozenset({MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value}),
            )
        },
    )
    obs = MarketObservation(
        snapshot_schema_version="1.0",
        snapshot_id=f"SNAP-{contract.instrument_id}",
        instrument_id=contract.instrument_id,
        observed_at=as_of - timedelta(seconds=15),
        received_at=as_of - timedelta(seconds=5),
        data_type=MarketDataType.YIELD,
        value=Decimal(yield_str),
        unit=MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value,
        currency=contract.currency,
        source="PARALLEL_WORKER_FEED",
        quality_metadata=MarketQualityMetadata(
            is_synthetic=True, quality_policy_id="PARALLEL_POL", quality_policy_version="1.0"
        ),
    )
    snap, _ = build_validated_snapshot(
        contract, [obs], policy=qp, as_of=as_of, required_data_type=MarketDataType.YIELD
    )
    val = value_bond_from_snapshot(contract, sched, ledger, snap, include_arsc=True, policy=policy)
    risk = calculate_risk_metrics(
        contract, sched, ledger, val.valuation.yield_annual, policy=policy
    )
    receipt = build_valuation_receipt(
        contract=contract,
        provenance=compiled.provenance,
        schedule_calendar=cal,
        settlement_calendar=settle_cal,
        schedule=sched,
        ledger=ledger,
        snapshot=snap,
        snapshot_valuation=val,
        quality_policy=qp,
        risk_metrics=risk,
    )
    return receipt.to_canonical_json()


@pytest.mark.invariant
def test_schedule_has_no_missing_or_duplicate_periods(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """INV-02: Every supported contractual coupon period is represented exactly once."""
    for direction in (GenerationDirection.BACKWARD.value, GenerationDirection.FORWARD.value):
        for freq in (1, 2, 4, 12):
            raw = deepcopy(valid_bullet_termsheet_dict)
            raw["coupon_frequency_per_year"] = freq
            raw["first_coupon_date"] = None
            raw["last_coupon_date"] = None
            raw["schedule"]["generation_direction"] = direction
            contract = compile_term_sheet(raw).contract
            cal = DEFAULT_CALENDAR_REGISTRY.get(
                contract.schedule.calendar_id, contract.schedule.calendar_version
            )
            sched = compile_schedule(contract, cal)

            assert len(sched.periods) == 5 * freq
            indices = [p.period_index for p in sched.periods]
            assert indices == list(range(1, len(sched.periods) + 1))
            assert sched.periods[0].accrual_start == contract.accrual_start_date
            assert sched.periods[-1].accrual_end == contract.maturity_date
            for prev, nxt in itertools.pairwise(sched.periods):
                assert prev.accrual_end == nxt.accrual_start
            assert len({(p.accrual_start, p.accrual_end) for p in sched.periods}) == len(
                sched.periods
            )

    # EOM / Feb-29 & LONG_INITIAL / LONG_FINAL stubs preserve contiguous partition INV-02
    for stub_cfg in (
        ("NONE", "BACKWARD", "2024-02-29", "2026-02-28", None, None, "EOM", True, 2),
        (
            "LONG_INITIAL",
            "BACKWARD",
            "2024-06-01",
            "2026-07-15",
            "2025-01-15",
            None,
            "DAY_15",
            False,
            2,
        ),
        (
            "LONG_FINAL",
            "FORWARD",
            "2024-01-15",
            "2026-09-01",
            None,
            "2026-01-15",
            "DAY_15",
            False,
            2,
        ),
    ):
        raw_s = deepcopy(valid_bullet_termsheet_dict)
        raw_s["schedule"]["stub_rule"] = stub_cfg[0]
        raw_s["schedule"]["generation_direction"] = stub_cfg[1]
        raw_s["issue_date"] = stub_cfg[2]
        raw_s["accrual_start_date"] = stub_cfg[2]
        raw_s["maturity_date"] = stub_cfg[3]
        raw_s["first_coupon_date"] = stub_cfg[4]
        raw_s["last_coupon_date"] = stub_cfg[5]
        raw_s["schedule"]["roll_convention"] = stub_cfg[6]
        raw_s["schedule"]["end_of_month"] = stub_cfg[7]
        raw_s["coupon_frequency_per_year"] = stub_cfg[8]
        raw_s["settlement"]["settlement_date"] = stub_cfg[2]
        c_s = compile_term_sheet(raw_s).contract
        cal_s = DEFAULT_CALENDAR_REGISTRY.get(
            c_s.schedule.calendar_id, c_s.schedule.calendar_version
        )
        sched_s = compile_schedule(c_s, cal_s)
        assert sched_s.periods[0].accrual_start == c_s.accrual_start_date
        assert sched_s.periods[-1].accrual_end == c_s.maturity_date
        for prev, nxt in itertools.pairwise(sched_s.periods):
            assert prev.accrual_end == nxt.accrual_start
        assert len({(p.accrual_start, p.accrual_end) for p in sched_s.periods}) == len(
            sched_s.periods
        )

    # Zero-coupon bond declares zero coupon periods cleanly
    zcb = compile_term_sheet(valid_zero_coupon_termsheet_dict).contract
    zcb_cal = DEFAULT_CALENDAR_REGISTRY.get(zcb.schedule.calendar_id, zcb.schedule.calendar_version)
    zcb_sched = compile_schedule(zcb, zcb_cal, zcb_cal)
    assert len(zcb_sched.periods) == 0

    # Single-period FORWARD with first_coupon_date == maturity_date matches BACKWARD identically
    single_fwd = deepcopy(valid_bullet_termsheet_dict)
    single_fwd["accrual_start_date"] = "2025-01-15"
    single_fwd["issue_date"] = "2025-01-15"
    single_fwd["first_coupon_date"] = "2025-07-15"
    single_fwd["last_coupon_date"] = None
    single_fwd["maturity_date"] = "2025-07-15"
    single_fwd["settlement"]["settlement_date"] = "2025-01-15"
    single_fwd["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    single_fwd["schedule"]["generation_direction"] = GenerationDirection.FORWARD.value
    single_bwd = deepcopy(single_fwd)
    single_bwd["schedule"]["generation_direction"] = GenerationDirection.BACKWARD.value
    cal_w = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    s_fwd = compile_schedule(compile_term_sheet(single_fwd).contract, cal_w)
    s_bwd = compile_schedule(compile_term_sheet(single_bwd).contract, cal_w)
    assert s_fwd.periods == s_bwd.periods and len(s_fwd.periods) == 1


@pytest.mark.invariant
def test_bullet_principal_redeemed_once(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """INV-03: Bullet principal is redeemed exactly once at contractual maturity."""
    for stub_cfg in (
        ("NONE", "2025-01-15", "2030-01-15", None, None),
        ("SHORT_INITIAL", "2025-04-15", "2030-01-15", "2025-07-15", None),
        ("LONG_INITIAL", "2024-11-15", "2030-01-15", "2025-07-15", None),
        ("SHORT_FINAL", "2025-01-15", "2029-10-15", None, "2029-07-15"),
        ("LONG_FINAL", "2025-01-15", "2030-03-15", None, "2029-07-15"),
    ):
        raw = deepcopy(valid_bullet_termsheet_dict)
        raw["face_value_per_unit"] = "1000.00"
        raw["issue_date"] = stub_cfg[1]
        raw["accrual_start_date"] = stub_cfg[1]
        raw["maturity_date"] = stub_cfg[2]
        raw["schedule"]["stub_rule"] = stub_cfg[0]
        raw["first_coupon_date"] = stub_cfg[3]
        raw["last_coupon_date"] = stub_cfg[4]
        if stub_cfg[0] in {StubRule.SHORT_FINAL.value, StubRule.LONG_FINAL.value}:
            raw["schedule"]["generation_direction"] = GenerationDirection.FORWARD.value
        contract = compile_term_sheet(raw).contract
        cal = DEFAULT_CALENDAR_REGISTRY.get(
            contract.schedule.calendar_id, contract.schedule.calendar_version
        )
        sched = compile_schedule(contract, cal)
        ledger = generate_cash_flows(contract, sched)

        principal_events = [ev for ev in ledger.events if ev.principal_per_100 != Decimal("0")]
        assert len(principal_events) == 1
        final_ev = principal_events[0]
        assert final_ev == ledger.events[-1]
        assert final_ev.flow_type == CashFlowType.COUPON_AND_PRINCIPAL
        assert final_ev.principal_per_100 == Decimal("100")
        assert final_ev.principal_amount == Decimal("1000.00")
        assert ledger.total_principal_per_100 == Decimal("100")
        assert ledger.total_principal_amount == Decimal("1000.00")

    # ACT_ACT_ICMA & explicit discount_date_basis modes preserve INV-04 reconciliation
    icma_raw = deepcopy(valid_bullet_termsheet_dict)
    icma_raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    icma_raw["accrual_day_count"] = DayCountConvention.ACT_ACT_ICMA.value
    icma_raw["yield_convention"]["time_basis"] = DayCountConvention.ACT_ACT_ICMA.value
    c_icma = compile_term_sheet(icma_raw).contract
    cal_w = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    sched_icma = compile_schedule(c_icma, cal_w)
    ledger_icma = generate_cash_flows(c_icma, sched_icma)
    res_icma = price_bond_from_yield(c_icma, sched_icma, ledger_icma, "0.0625")
    ctx_icma = build_decimal_context(res_icma.decimal_policy)
    assert res_icma.clean_price_per_100 == ctx_icma.subtract(
        res_icma.dirty_price_per_100, res_icma.accrued_interest.accrued_interest_per_100
    )

    zcb = compile_term_sheet(valid_zero_coupon_termsheet_dict).contract
    zcb_cal = DEFAULT_CALENDAR_REGISTRY.get(zcb.schedule.calendar_id, zcb.schedule.calendar_version)
    zcb_ledger = generate_cash_flows(zcb, compile_schedule(zcb, zcb_cal, zcb_cal))
    assert zcb.instrument_type == InstrumentType.ZERO_COUPON
    assert len(zcb_ledger.events) == 1
    assert zcb_ledger.events[0].flow_type == CashFlowType.PRINCIPAL
    assert zcb_ledger.total_principal_per_100 == Decimal("100")


@pytest.mark.invariant
def test_clean_dirty_reconciliation(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """INV-04: Dirty price equals clean price plus accrued interest under declared conventions."""
    bullet = compile_term_sheet(valid_bullet_termsheet_dict).contract
    cal = DEFAULT_CALENDAR_REGISTRY.get(
        bullet.schedule.calendar_id, bullet.schedule.calendar_version
    )
    sched = compile_schedule(bullet, cal)
    ledger = generate_cash_flows(bullet, sched)

    for y_str in ("-0.15", "0", "0.045", "0.0725", "0.18"):
        res = price_bond_from_yield(bullet, sched, ledger, y_str)
        ctx = build_decimal_context(res.decimal_policy)
        assert res.clean_price_per_100 == ctx.subtract(
            res.dirty_price_per_100, res.accrued_interest.accrued_interest_per_100
        )
        assert ctx.abs(
            ctx.subtract(
                ctx.add(res.clean_price_per_100, res.accrued_interest.accrued_interest_per_100),
                res.dirty_price_per_100,
            )
        ) <= Decimal("1e-48")
        assert res.accrued_interest.accrued_interest_per_100 > Decimal("0")

    # ACT_ACT_ICMA & explicit discount_date_basis modes preserve INV-04 reconciliation
    icma_raw = deepcopy(valid_bullet_termsheet_dict)
    icma_raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    icma_raw["accrual_day_count"] = DayCountConvention.ACT_ACT_ICMA.value
    icma_raw["yield_convention"]["time_basis"] = DayCountConvention.ACT_ACT_ICMA.value
    c_icma = compile_term_sheet(icma_raw).contract
    cal_w = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    sched_icma = compile_schedule(c_icma, cal_w)
    ledger_icma = generate_cash_flows(c_icma, sched_icma)
    res_icma = price_bond_from_yield(c_icma, sched_icma, ledger_icma, "0.0625")
    ctx_icma = build_decimal_context(res_icma.decimal_policy)
    assert res_icma.clean_price_per_100 == ctx_icma.subtract(
        res_icma.dirty_price_per_100, res_icma.accrued_interest.accrued_interest_per_100
    )

    zcb = compile_term_sheet(valid_zero_coupon_termsheet_dict).contract
    zcb_cal = DEFAULT_CALENDAR_REGISTRY.get(zcb.schedule.calendar_id, zcb.schedule.calendar_version)
    zcb_sched = compile_schedule(zcb, zcb_cal, zcb_cal)
    zcb_ledger = generate_cash_flows(zcb, zcb_sched)
    zcb_res = price_bond_from_yield(zcb, zcb_sched, zcb_ledger, "0.05")
    assert zcb_res.accrued_interest.accrued_interest_per_100 == Decimal("0")
    assert zcb_res.clean_price_per_100 == zcb_res.dirty_price_per_100


@pytest.mark.invariant
def test_price_monotonic_in_yield(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """INV-05: For positive fixed cash flows, price strictly decreases as yield increases."""
    yields = ("-0.50", "-0.05", "0", "0.03", "0.0725", "0.15", "0.40")
    for ts in (valid_bullet_termsheet_dict, valid_zero_coupon_termsheet_dict):
        contract = compile_term_sheet(ts).contract
        cal = DEFAULT_CALENDAR_REGISTRY.get(
            contract.schedule.calendar_id, contract.schedule.calendar_version
        )
        settle_cal = (
            DEFAULT_CALENDAR_REGISTRY.get(
                contract.settlement.settlement_calendar_id, contract.schedule.calendar_version
            )
            if contract.settlement.settlement_calendar_id is not None
            else None
        )
        sched = compile_schedule(contract, cal, settle_cal)
        ledger = generate_cash_flows(contract, sched)
        dirty_prices = [
            price_bond_from_yield(contract, sched, ledger, y).dirty_price_per_100 for y in yields
        ]
        clean_prices = [
            price_bond_from_yield(contract, sched, ledger, y).clean_price_per_100 for y in yields
        ]
        for hi, lo in itertools.pairwise(dirty_prices):
            assert hi > lo
        for hi, lo in itertools.pairwise(clean_prices):
            assert hi > lo


@pytest.mark.invariant
def test_schedule_date_adjustments(valid_bullet_termsheet_dict: dict[str, Any]) -> None:
    """INV-06: Payment-date adjustment preserves unadjusted accrual dates across conventions."""
    # Construct maturity 2030-01-26 (Saturday + Republic Day on Jan 26 INR calendar)
    base = deepcopy(valid_bullet_termsheet_dict)
    base["issue_date"] = "2028-01-26"
    base["accrual_start_date"] = "2028-01-26"
    base["first_coupon_date"] = "2028-07-26"
    base["maturity_date"] = "2030-01-26"
    base["schedule"]["roll_convention"] = "DAY_26"
    base["settlement"]["settlement_date"] = "2028-02-10"

    unadj_raw = deepcopy(base)
    unadj_raw["schedule"]["business_day_convention"] = BusinessDayConvention.UNADJUSTED.value
    unadj_contract = compile_term_sheet(unadj_raw).contract
    cal = DEFAULT_CALENDAR_REGISTRY.get(
        unadj_contract.schedule.calendar_id, unadj_contract.schedule.calendar_version
    )
    unadj_sched = compile_schedule(unadj_contract, cal)
    expected_boundaries = [(p.accrual_start, p.accrual_end) for p in unadj_sched.periods]

    saw_shifted_payment = False
    for bdc in (
        BusinessDayConvention.FOLLOWING.value,
        BusinessDayConvention.MODIFIED_FOLLOWING.value,
        BusinessDayConvention.PRECEDING.value,
    ):
        adj_raw = deepcopy(base)
        adj_raw["schedule"]["business_day_convention"] = bdc
        adj_raw["yield_convention"]["discount_date_basis"] = "ADJUSTED_PAYMENT_DATE"
        adj_contract = compile_term_sheet(adj_raw).contract
        adj_sched = compile_schedule(adj_contract, cal)
        assert [(p.accrual_start, p.accrual_end) for p in adj_sched.periods] == expected_boundaries
        for p in adj_sched.periods:
            assert cal.is_business_day(p.payment_date)
            if p.payment_date != p.accrual_end:
                saw_shifted_payment = True
    assert saw_shifted_payment

    unadj_disc_raw = deepcopy(base)
    unadj_disc_raw["schedule"]["business_day_convention"] = BusinessDayConvention.FOLLOWING.value
    unadj_disc_raw["yield_convention"]["discount_date_basis"] = "UNADJUSTED_ACCRUAL_DATE"
    ud_contract = compile_term_sheet(unadj_disc_raw).contract
    ud_sched = compile_schedule(ud_contract, cal)
    assert [(p.accrual_start, p.accrual_end) for p in ud_sched.periods] == expected_boundaries
    ud_val = price_bond_from_yield(
        ud_contract, ud_sched, generate_cash_flows(ud_contract, ud_sched), "0.06"
    )
    assert all(tr.discount_target_date == tr.accrual_end for tr in ud_val.cash_flow_traces)


@pytest.mark.invariant
def test_rounding_policy_is_explicit(valid_bullet_termsheet_dict: dict[str, Any]) -> None:
    """INV-08: Numerical precision and quote rounding follow explicit declared policy only."""
    # Value whose half-tick rounding discriminates between ROUND_HALF_UP and ROUND_FLOOR
    raw_up = deepcopy(valid_bullet_termsheet_dict)
    raw_up["coupon_rate"] = "0.0725"
    raw_up["quote"]["tick"] = "0.01"
    raw_up["quote"]["rounding_mode"] = RoundingMode.ROUND_HALF_UP.value

    raw_floor = deepcopy(raw_up)
    raw_floor["quote"]["rounding_mode"] = RoundingMode.ROUND_FLOOR.value

    c_up = compile_term_sheet(raw_up).contract
    c_floor = compile_term_sheet(raw_floor).contract
    cal = DEFAULT_CALENDAR_REGISTRY.get(c_up.schedule.calendar_id, c_up.schedule.calendar_version)
    s_up = compile_schedule(c_up, cal)
    s_floor = compile_schedule(c_floor, cal)
    l_up = generate_cash_flows(c_up, s_up, policy=DecimalPolicy(prec=50))
    l_floor = generate_cash_flows(c_floor, s_floor, policy=DecimalPolicy(prec=50))

    r_up = price_bond_from_yield(c_up, s_up, l_up, "0.0700", policy=DecimalPolicy(prec=50))
    r_floor = price_bond_from_yield(
        c_floor, s_floor, l_floor, "0.0700", policy=DecimalPolicy(prec=50)
    )
    assert r_up.dirty_price_per_100 == r_floor.dirty_price_per_100
    assert r_up.rounded_dirty_price_per_100 != r_floor.rounded_dirty_price_per_100

    # Explicit DecimalPolicy rejects low/negative/wrong types without falling back silently
    with pytest.raises(IndentureError):
        DecimalPolicy(prec=0)


@pytest.mark.invariant
def test_parallel_equals_sequential(
    valid_bullet_termsheet_dict: dict[str, Any],
    valid_zero_coupon_termsheet_dict: dict[str, Any],
) -> None:
    """INV-11: Process-pool parallel execution matches sequential order and receipts identically."""
    tasks: list[tuple[dict[str, Any], str, str]] = []
    for idx, (dc, y_val, prec) in enumerate(
        (
            (DayCountConvention.THIRTY_360_US_NASD.value, "0.0725", "50"),
            (DayCountConvention.ACT_365F.value, "0.0685", "80"),
            (DayCountConvention.ACT_ACT_ISDA.value, "0.0550", "50"),
            (DayCountConvention.ACT_ACT_ICMA.value, "0.0810", "64"),
        )
    ):
        ts = deepcopy(valid_bullet_termsheet_dict)
        ts["instrument_id"] = f"PAR-BULLET-{idx}"
        ts["accrual_day_count"] = dc
        ts["yield_convention"]["time_basis"] = dc
        tasks.append((ts, y_val, prec))

    zcb = deepcopy(valid_zero_coupon_termsheet_dict)
    zcb["instrument_id"] = "PAR-ZCB-0"
    tasks.append((zcb, "0.0490", "50"))

    sequential_receipts = [_evaluate_receipt_task(t) for t in tasks]
    with concurrent.futures.ProcessPoolExecutor(max_workers=2) as pool:
        parallel_receipts = list(pool.map(_evaluate_receipt_task, tasks))

    assert parallel_receipts == sequential_receipts
