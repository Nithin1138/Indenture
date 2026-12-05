"""Self-contained offline evaluation showcase implementing PRD §12.3 checks."""

from __future__ import annotations

import copy
import sys
import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from indenture import __version__
from indenture.batch import BatchExecutionMode, run_batch_valuations
from indenture.benchmark import (
    BENCHMARK_AS_OF_ISO,
    build_benchmark_quality_policy,
    build_mixed_batch_items,
    build_single_workloads,
    run_benchmark_suite,
)
from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import DEFAULT_CALENDAR_REGISTRY, DEFAULT_DAY_COUNT_REGISTRY
from indenture.demand import (
    AuctionConfig,
    build_orderbook_demand_curve,
    clear_order_book_auction,
    estimate_log_log_elasticity,
    generate_heterogeneous_order_book,
    generate_isoelastic_observed_demand,
)
from indenture.domain.decimals import canonical_output_decimal_str
from indenture.domain.enums import (
    ArscStatus,
    AuctionMethod,
    BusinessDayConvention,
    DataProvenance,
    DayCountConvention,
    InstrumentType,
    MarketDataType,
    MarketQuoteUnit,
    NonCompetitiveAllocationMode,
    PriceBasis,
    ReplayOutcome,
    StubRule,
    TieBreakingRule,
)
from indenture.marketdata import (
    MarketQualityPolicy,
    build_validated_snapshot,
)
from indenture.marketdata.policy_parser import parse_quality_policy_mapping
from indenture.numerics import DEFAULT_DECIMAL_POLICY, build_decimal_context
from indenture.pricing import (
    certify_forward_price_stability,
    price_bond_from_yield,
    solve_yield_from_price,
    value_bond_from_snapshot,
)
from indenture.receipts import build_valuation_receipt
from indenture.replay import verify_and_replay_receipt
from indenture.risk import calculate_risk_metrics
from indenture.schedule import compile_schedule
from indenture.schema import MarketSnapshotInput, parse_market_snapshot

_CTX = build_decimal_context(DEFAULT_DECIMAL_POLICY)


def _build_twenty_diverse_termsheets() -> tuple[tuple[str, dict[str, Any], Decimal], ...]:
    """Construct 20 distinct deterministic term sheets spanning regular, stub, leap, ZCB, ICMA."""
    base_workloads = build_single_workloads()
    cases: list[tuple[str, dict[str, Any], Decimal]] = []

    # First 5: base archetypes
    yield_map = {
        "single_regular_bullet": Decimal("0.0525"),
        "single_irregular_stub": Decimal("0.0710"),
        "single_eom_leap": Decimal("0.0585"),
        "single_negative_yield": Decimal("-0.0050"),
        "single_icma_eom": Decimal("0.0340"),
    }
    for wl in base_workloads:
        cases.append((wl.workload_id, copy.deepcopy(wl.termsheet), yield_map[wl.workload_id]))

    # Next 15: systematic variations across coupons, frequencies, calendars, ZCB, stubs, day counts
    reg_base = base_workloads[0].termsheet
    for idx, (dc, bdc, freq, cpn, settle_dt, y_val) in enumerate(
        (
            ("ACT_365F", "UNADJUSTED", 2, "0.0450", "2026-03-10", "0.0480"),
            ("ACT_360", "FOLLOWING", 4, "0.0620", "2026-03-10", "0.0600"),
            (
                DayCountConvention.THIRTY_E_360_EURO.value,
                "MODIFIED_FOLLOWING",
                1,
                "0.0380",
                "2026-03-10",
                "0.0410",
            ),
            ("ACT_ACT_ISDA", "FOLLOWING", 2, "0.0700", "2026-03-10", "0.0680"),
            ("30_360_US_NASD", "UNADJUSTED", 2, "0.0500", "2025-01-15", "0.0500"),
            ("ACT_365F", "MODIFIED_FOLLOWING", 2, "0.0825", "2026-06-01", "0.0800"),
            ("ACT_360", "UNADJUSTED", 4, "0.0250", "2026-09-15", "0.0290"),
            (
                DayCountConvention.THIRTY_E_360_EURO.value,
                "FOLLOWING",
                2,
                "0.0400",
                "2026-12-01",
                "0.0425",
            ),
            ("ACT_ACT_ISDA", "UNADJUSTED", 1, "0.0900", "2027-03-10", "-0.0025"),
            ("ACT_ACT_ICMA", "UNADJUSTED", 2, "0.0550", "2026-03-10", "0.0540"),
        ),
        start=6,
    ):
        ts = copy.deepcopy(reg_base)
        ts["instrument_id"] = f"EVAL-VAR-{idx:02d}"
        ts["accrual_day_count"] = dc
        ts["coupon_rate"] = cpn
        ts["coupon_frequency_per_year"] = freq
        sched = dict(ts["schedule"])
        sched["business_day_convention"] = bdc
        ts["schedule"] = sched
        yc = dict(ts["yield_convention"])
        yc["time_basis"] = dc
        yc["compounding_frequency_per_year"] = freq
        ts["yield_convention"] = yc
        settle = dict(ts["settlement"])
        settle["settlement_date"] = settle_dt
        ts["settlement"] = settle
        cases.append((f"eval_var_{idx:02d}", ts, Decimal(y_val)))

    # 3 stub variations (SHORT_INITIAL, SHORT_FINAL, LONG_FINAL)
    stub_inr = copy.deepcopy(base_workloads[1].termsheet)
    stub_inr["instrument_id"] = "EVAL-STUB-SHORT-FINAL-16"
    stub_inr["maturity_date"] = "2031-05-15"
    stub_inr["first_coupon_date"] = None
    stub_inr["last_coupon_date"] = "2031-04-15"
    s_cfg = dict(stub_inr["schedule"])
    s_cfg["generation_direction"] = "FORWARD"
    s_cfg["stub_rule"] = StubRule.SHORT_FINAL.value
    stub_inr["schedule"] = s_cfg
    cases.append(("eval_short_final_16", stub_inr, Decimal("0.0720")))

    long_final = copy.deepcopy(base_workloads[1].termsheet)
    long_final["instrument_id"] = "EVAL-STUB-LONG-FINAL-17"
    long_final["issue_date"] = "2025-04-15"
    long_final["accrual_start_date"] = "2025-04-15"
    long_final["maturity_date"] = "2031-12-15"
    long_final["first_coupon_date"] = None
    long_final["last_coupon_date"] = "2031-04-15"
    lf_cfg = dict(long_final["schedule"])
    lf_cfg["generation_direction"] = "FORWARD"
    lf_cfg["stub_rule"] = StubRule.LONG_FINAL.value
    long_final["schedule"] = lf_cfg
    cases.append(("eval_long_final_17", long_final, Decimal("0.0740")))

    long_init = copy.deepcopy(base_workloads[1].termsheet)
    long_init["instrument_id"] = "EVAL-STUB-LONG-INIT-18"
    long_init["issue_date"] = "2025-02-15"
    long_init["accrual_start_date"] = "2025-02-15"
    long_init["first_coupon_date"] = "2025-10-15"
    long_init["last_coupon_date"] = None
    long_init["maturity_date"] = "2031-10-15"
    li_cfg = dict(long_init["schedule"])
    li_cfg["roll_convention"] = "DAY_15"
    li_cfg["generation_direction"] = "BACKWARD"
    li_cfg["stub_rule"] = StubRule.LONG_INITIAL.value
    long_init["schedule"] = li_cfg
    cases.append(("eval_long_initial_18", long_init, Decimal("0.0730")))

    # 2 zero-coupon bonds (USD reg & INR holiday calendar)
    for z_idx, (cal_id, currency, z_dc, settle_cfg, y_val) in enumerate(
        (
            (
                "WEEKEND_ONLY",
                "USD",
                DayCountConvention.ACT_365F.value,
                {
                    "trade_date": None,
                    "settlement_date": "2026-03-10",
                    "settlement_lag_business_days": None,
                    "settlement_calendar_id": None,
                },
                "0.0490",
            ),
            (
                "EXAMPLE_INR_CALENDAR",
                "INR",
                DayCountConvention.ACT_ACT_ISDA.value,
                {
                    "trade_date": "2026-03-09",
                    "settlement_date": None,
                    "settlement_lag_business_days": 1,
                    "settlement_calendar_id": "EXAMPLE_INR_CALENDAR",
                },
                "0.0680",
            ),
        ),
        start=19,
    ):
        zcb = copy.deepcopy(reg_base)
        zcb["instrument_id"] = f"EVAL-ZCB-{z_idx:02d}"
        zcb["instrument_type"] = InstrumentType.ZERO_COUPON.value
        zcb["currency"] = currency
        zcb["coupon_rate"] = "0"
        zcb["coupon_frequency_per_year"] = None
        zcb["accrual_day_count"] = z_dc
        z_sched = dict(zcb["schedule"])
        z_sched["calendar_id"] = cal_id
        z_sched["business_day_convention"] = BusinessDayConvention.FOLLOWING.value
        zcb["schedule"] = z_sched
        zcb["settlement"] = settle_cfg
        z_yc = dict(zcb["yield_convention"])
        z_yc["time_basis"] = z_dc
        z_yc["compounding_frequency_per_year"] = 2
        zcb["yield_convention"] = z_yc
        cases.append((f"eval_zcb_{z_idx:02d}", zcb, Decimal(y_val)))

    return tuple(cases)


def run_evaluation_showcase() -> dict[str, Any]:
    """Execute the deterministic 13-point end-to-end evaluation showcase (PRD §12.3)."""
    start_ns = time.perf_counter_ns()

    cases = _build_twenty_diverse_termsheets()
    fingerprints: set[str] = set()
    clean_dirty_max_err = Decimal("0")
    roundtrip_max_err = Decimal("0")
    total_cashflows = 0

    for _case_id, ts, y_val in cases:
        compiled = compile_term_sheet(ts)
        contract = compiled.contract
        fingerprints.add(compiled.convention_fingerprint)

        sched_cal = DEFAULT_CALENDAR_REGISTRY.get(
            contract.schedule.calendar_id, contract.schedule.calendar_version
        )
        settle_cal = (
            DEFAULT_CALENDAR_REGISTRY.get(
                contract.settlement.settlement_calendar_id, contract.schedule.calendar_version
            )
            if contract.settlement.settlement_calendar_id is not None
            else None
        )
        sched = compile_schedule(contract, sched_cal, settle_cal)
        ledger = generate_cash_flows(contract, sched, policy=DEFAULT_DECIMAL_POLICY)
        total_cashflows += len(ledger.events)

        val = price_bond_from_yield(contract, sched, ledger, y_val, policy=DEFAULT_DECIMAL_POLICY)
        reconcile_err = _CTX.abs(
            _CTX.subtract(
                _CTX.subtract(val.dirty_price_per_100, val.clean_price_per_100),
                val.accrued_interest.accrued_interest_per_100,
            )
        )
        clean_dirty_max_err = max(clean_dirty_max_err, reconcile_err)

        solved = solve_yield_from_price(
            contract, sched, ledger, val.dirty_price_per_100, PriceBasis.DIRTY_PRICE
        )
        roundtrip_err = _CTX.abs(_CTX.subtract(solved.yield_annual, y_val))
        roundtrip_max_err = max(roundtrip_max_err, roundtrip_err)

    # Conformance, ARSC +10^-60 tie-break & INV-12 midpoint block checks
    from datetime import date

    isda_impl = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_ACT_ISDA)
    leap_cross_res = isda_impl.fraction(date(2024, 12, 20), date(2025, 1, 10))
    expected_leap_cross = _CTX.add(
        _CTX.divide(Decimal(12), Decimal(366)),
        _CTX.divide(Decimal(9), Decimal(365)),
    )
    additivity_ok = True
    for add_dc in (
        DayCountConvention.ACT_360,
        DayCountConvention.ACT_365F,
        DayCountConvention.THIRTY_E_360_EURO,
    ):
        impl = DEFAULT_DAY_COUNT_REGISTRY.get(add_dc)
        f_ab = impl.fraction(date(2025, 1, 15), date(2025, 4, 10)).fraction
        f_bc = impl.fraction(date(2025, 4, 10), date(2025, 7, 15)).fraction
        f_ac = impl.fraction(date(2025, 1, 15), date(2025, 7, 15)).fraction
        if _CTX.abs(_CTX.subtract(_CTX.add(f_ab, f_bc), f_ac)) > Decimal("1e-45"):
            additivity_ok = False
    dc_ok = (
        additivity_ok
        and _CTX.abs(_CTX.subtract(leap_cross_res.fraction, expected_leap_cross))
        <= Decimal("1e-45")
        and len(DEFAULT_DAY_COUNT_REGISTRY.list_conventions()) == 6
    )

    mid_ts = copy.deepcopy(cases[0][1])
    mid_ts["instrument_id"] = "EVAL-ARSC-MIDPOINT"
    mid_ts["coupon_rate"] = "0.000001"
    mid_ts["issue_date"] = "2025-01-01"
    mid_ts["accrual_start_date"] = "2025-01-01"
    mid_ts["first_coupon_date"] = None
    mid_ts["last_coupon_date"] = None
    mid_ts["maturity_date"] = "2025-07-01"
    mid_sched = dict(mid_ts["schedule"])
    mid_sched["roll_convention"] = "DAY_01"
    mid_sched["business_day_convention"] = "UNADJUSTED"
    mid_ts["schedule"] = mid_sched
    mid_ts["accrual_day_count"] = DayCountConvention.THIRTY_360_US_NASD.value
    mid_ts["yield_convention"] = {
        "method": "NOMINAL_PERIODIC",
        "compounding_frequency_per_year": 2,
        "time_basis": DayCountConvention.THIRTY_360_US_NASD.value,
    }
    mid_ts["settlement"] = {
        "trade_date": None,
        "settlement_date": "2025-01-01",
        "settlement_lag_business_days": None,
        "settlement_calendar_id": None,
    }
    c_mid = compile_term_sheet(mid_ts).contract
    cal_w = DEFAULT_CALENDAR_REGISTRY.get(
        c_mid.schedule.calendar_id, c_mid.schedule.calendar_version
    )
    s_mid = compile_schedule(c_mid, cal_w)
    l_mid = generate_cash_flows(c_mid, s_mid)
    cert_unresolved = certify_forward_price_stability(c_mid, s_mid, l_mid, "0")
    cert_tie = certify_forward_price_stability(c_mid, s_mid, l_mid, "0." + ("0" * 59) + "1")
    arsc_checks_ok = (
        cert_unresolved.status == ArscStatus.ROUNDING_UNRESOLVED
        and cert_tie.status == ArscStatus.STABLE
        and cert_tie.certified_dirty_price_per_100 == Decimal("100.0000")
    )

    # Canonical receipt, VERIFIED replay & tampered MISMATCH
    first_comp = compile_term_sheet(cases[0][1])
    first_c = first_comp.contract
    first_cal = DEFAULT_CALENDAR_REGISTRY.get(
        first_c.schedule.calendar_id, first_c.schedule.calendar_version
    )
    first_s = compile_schedule(first_c, first_cal)
    first_l = generate_cash_flows(first_c, first_s)
    as_of_dt = datetime.fromisoformat(BENCHMARK_AS_OF_ISO)
    raw_pol = build_benchmark_quality_policy()
    qual_pol: MarketQualityPolicy = parse_quality_policy_mapping(raw_pol)
    obs: MarketSnapshotInput = parse_market_snapshot(
        {
            "snapshot_schema_version": "1.0",
            "snapshot_id": "SNAP-EVAL-01",
            "instrument_id": first_c.instrument_id,
            "observed_at": "2026-03-10T10:29:45+00:00",
            "received_at": "2026-03-10T10:29:50+00:00",
            "data_type": MarketDataType.YIELD.value,
            "value": "0.0525",
            "unit": MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value,
            "currency": first_c.currency,
            "source": "SYNTHETIC_EVAL_FEED",
            "quality_metadata": {
                "is_synthetic": True,
                "quality_policy_id": qual_pol.policy_id,
                "quality_policy_version": qual_pol.policy_version,
            },
        }
    )
    snap, _ = build_validated_snapshot(
        first_c, [obs], policy=qual_pol, as_of=as_of_dt, required_data_type=MarketDataType.YIELD
    )
    snap_val = value_bond_from_snapshot(
        first_c, first_s, first_l, snap, target_data_type=MarketDataType.YIELD, include_arsc=True
    )
    risk_res = calculate_risk_metrics(first_c, first_s, first_l, snap_val.valuation.yield_annual)
    receipt = build_valuation_receipt(
        contract=first_c,
        provenance=first_comp.provenance,
        schedule_calendar=first_cal,
        schedule=first_s,
        ledger=first_l,
        snapshot=snap,
        snapshot_valuation=snap_val,
        quality_policy=qual_pol,
        risk_metrics=risk_res,
    )
    replay_verified = verify_and_replay_receipt(receipt, trusted_digest=receipt.calculation_hash)
    tampered_dict = receipt.to_canonical_dict()
    calc_obj = tampered_dict["calculation_payload"]
    if not isinstance(calc_obj, dict):
        raise RuntimeError("Unexpected receipt calculation_payload type")
    calc_payload = dict(calc_obj)
    val_obj = calc_payload["valuation_result"]
    if not isinstance(val_obj, dict):
        raise RuntimeError("Unexpected receipt valuation_result type")
    val_out = dict(val_obj)
    val_out["dirty_price_per_100"] = "99.9999"
    calc_payload["valuation_result"] = val_out
    tampered_dict["calculation_payload"] = calc_payload
    replay_tampered = verify_and_replay_receipt(tampered_dict)

    # Demand modes (OBSERVED_PRICE_QUANTITY + ORDERBOOK_IMPLIED, labelled SYNTHETIC_EXPERIMENT)
    obs_synth = generate_isoelastic_observed_demand(
        instrument_id=first_c.instrument_id,
        seed=20261205,
        true_scale_a="100000000",
        true_elasticity="-2.5",
        prices=[Decimal("92"), Decimal("96"), Decimal("100"), Decimal("104"), Decimal("108")],
        noise_log_amplitude="0",
    )
    if obs_synth.observed_manifest is None:
        raise RuntimeError("Evaluation synthetic observed manifest unexpected None")
    ols_res = estimate_log_log_elasticity(obs_synth.observed_manifest)

    book_synth = generate_heterogeneous_order_book(
        contract=first_c,
        seed=20261205,
        num_competitive_orders=10,
        base_yield="0.0525",
        spread_bps_max=100,
        lot_size=Decimal("1000"),
        auction=AuctionConfig(
            supply_quantity=Decimal("20000"),
            auction_method=AuctionMethod.UNIFORM_PRICE,
            lot_size=Decimal("1000"),
            tie_breaking=TieBreakingRule.PRO_RATA,
            non_competitive_allocation=NonCompetitiveAllocationMode.NONE,
        ),
    )
    if book_synth.orderbook_manifest is None:
        raise RuntimeError("Evaluation synthetic orderbook manifest unexpected None")
    curve = build_orderbook_demand_curve(first_c, first_s, first_l, book_synth.orderbook_manifest)
    auction = clear_order_book_auction(first_c, first_s, first_l, book_synth.orderbook_manifest)

    # INV-11 batch parity & quick benchmark
    parity_items = build_mixed_batch_items(20)
    seq_b = run_batch_valuations(
        parity_items, batch_id="EVAL-SEQ", execution_mode=BatchExecutionMode.SEQUENTIAL
    )
    pool_b = run_batch_valuations(
        parity_items,
        batch_id="EVAL-POOL",
        execution_mode=BatchExecutionMode.PROCESS_POOL,
        workers=2,
    )
    quick_bench = run_benchmark_suite(profile="quick", workers=2)

    elapsed_ms = _CTX.divide(Decimal(time.perf_counter_ns() - start_ns), Decimal("1000000"))
    reg_bench = quick_bench.single_workloads[0]

    checks_ok = (
        len(cases) >= 20
        and len(fingerprints) == len(cases)
        and clean_dirty_max_err <= Decimal("1e-12")
        and roundtrip_max_err <= Decimal("1e-22")
        and dc_ok
        and arsc_checks_ok
        and replay_verified.outcome == ReplayOutcome.VERIFIED
        and replay_tampered.outcome == ReplayOutcome.MISMATCH
        and seq_b.failed_count == 0
        and seq_b.items == pool_b.items
        and all(pt.parity_verified and pt.failed_count == 0 for pt in quick_bench.scaling_curve)
        and ols_res.data_provenance == DataProvenance.SYNTHETIC_EXPERIMENT
        and _CTX.abs(_CTX.subtract(ols_res.estimated_elasticity, Decimal("-2.5")))
        <= Decimal("0.01")
        and curve.data_provenance == DataProvenance.SYNTHETIC_EXPERIMENT
        and curve.is_step_function
        and auction.clearing_price_per_100 is not None
        and elapsed_ms <= Decimal("180000")
    )

    return {
        "status": "PASS" if checks_ok else "FAIL",
        "engine_version": __version__,
        "python_version": (
            f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        ),
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "offline_mode": True,
        "elapsed_ms": canonical_output_decimal_str(elapsed_ms),
        "within_180s_sla": elapsed_ms <= Decimal("180000"),
        "validated_termsheets_count": len(cases),
        "unique_convention_fingerprints": len(fingerprints),
        "total_cashflows_traced": total_cashflows,
        "max_clean_dirty_reconcile_err": canonical_output_decimal_str(clean_dirty_max_err),
        "max_price_yield_roundtrip_err": canonical_output_decimal_str(roundtrip_max_err),
        "conformance_six_daycounts_ok": dc_ok,
        "arsc_midpoint_unresolved_and_tie_break_ok": arsc_checks_ok,
        "receipt_replay_verified_outcome": replay_verified.outcome.value,
        "tampered_receipt_outcome": replay_tampered.outcome.value,
        "inv11_seq_vs_pool_parity_20_items": seq_b.items == pool_b.items,
        "demand_observed_synthetic": {
            "estimation_mode": ols_res.estimation_mode.value,
            "data_provenance": ols_res.data_provenance.value,
            "provenance_label": ols_res.provenance_label,
            "estimated_elasticity": canonical_output_decimal_str(ols_res.estimated_elasticity),
        },
        "demand_orderbook_synthetic": {
            "estimation_mode": curve.estimation_mode.value,
            "data_provenance": curve.data_provenance.value,
            "provenance_label": curve.provenance_label,
            "steps_count": len(curve.steps),
            "clearing_price_per_100": (
                canonical_output_decimal_str(auction.clearing_price_per_100)
                if auction.clearing_price_per_100 is not None
                else None
            ),
        },
        "quick_benchmark_summary": {
            "regular_warm_p50_ms": canonical_output_decimal_str(reg_bench.warm_p50_ms),
            "regular_throughput_per_sec": canonical_output_decimal_str(
                reg_bench.warm_throughput_per_sec
            ),
            "pool_startup_overhead_ms": canonical_output_decimal_str(
                quick_bench.pool_startup_overhead_ms
            ),
        },
    }
