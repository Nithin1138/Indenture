"""Safeguard ablation experiment suite removing one control at a time (FR-RES-05)."""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import DEFAULT_CALENDAR_REGISTRY
from indenture.demand import build_orderbook_demand_curve, generate_heterogeneous_order_book
from indenture.domain.enums import (
    DayCountConvention,
    MarketDataType,
    MarketQuoteUnit,
    ReplayOutcome,
)
from indenture.marketdata import (
    DataTypeRulePolicy,
    MarketObservation,
    MarketQualityMetadata,
    MarketQualityPolicy,
    build_validated_snapshot,
)
from indenture.numerics import DEFAULT_DECIMAL_POLICY, DecimalPolicy, build_decimal_context
from indenture.pricing import (
    certify_forward_price_stability,
    price_bond_from_yield,
    value_bond_from_snapshot,
)
from indenture.receipts import ReceiptAlgorithmVersions, build_valuation_receipt
from indenture.replay import verify_and_replay_receipt
from indenture.research.corpus import DEVELOPMENT_SEED, build_development_scenarios
from indenture.research.models import AblationRecord, AblationStudyResult
from indenture.risk import calculate_risk_metrics
from indenture.schedule import compile_schedule


def run_ablation_study(
    *,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> AblationStudyResult:
    """Measure isolated impact when ablating five core Indenture safeguards."""
    ctx = build_decimal_context(policy)
    scenarios = build_development_scenarios()
    records: list[AblationRecord] = []

    # 1. Ablate convention context: ACT_ACT_ISDA leap year replaced by ACT_365F
    leap_ts = deepcopy(scenarios[1].termsheet)  # 2024..2028 regular ISDA quarterly
    c_isda = compile_term_sheet(leap_ts).contract
    cal = DEFAULT_CALENDAR_REGISTRY.get(
        c_isda.schedule.calendar_id, c_isda.schedule.calendar_version
    )
    s_isda = compile_schedule(c_isda, cal)
    l_isda = generate_cash_flows(c_isda, s_isda, policy=policy)
    p_isda = price_bond_from_yield(
        c_isda, s_isda, l_isda, scenarios[1].baseline_yield, policy=policy
    )

    abl_dc_ts = deepcopy(leap_ts)
    abl_dc_ts["accrual_day_count"] = DayCountConvention.ACT_365F.value
    yc_abl = dict(abl_dc_ts["yield_convention"])  # type: ignore[call-overload]
    yc_abl["time_basis"] = DayCountConvention.ACT_365F.value
    abl_dc_ts["yield_convention"] = yc_abl
    c_365 = compile_term_sheet(abl_dc_ts).contract
    s_365 = compile_schedule(c_365, cal)
    l_365 = generate_cash_flows(c_365, s_365, policy=policy)
    p_365 = price_bond_from_yield(c_365, s_365, l_365, scenarios[1].baseline_yield, policy=policy)
    records.append(
        AblationRecord(
            ablation_id="ABL-01-CONVENTION-CONTEXT",
            removed_safeguard="Explicit ACT/ACT ISDA leap-year day count (substituted ACT/365F)",
            baseline_metric_label="dirty_price_per_100",
            baseline_value=p_isda.dirty_price_per_100,
            ablated_value=p_365.dirty_price_per_100,
            impact_delta=ctx.abs(
                ctx.subtract(p_365.dirty_price_per_100, p_isda.dirty_price_per_100)
            ),
            failure_description=(
                "Replacing ACT/ACT ISDA with ACT/365F across 2024-2028 misprices coupon "
                "and discount year fractions across leap-year intervals."
            ),
        )
    )

    # 2. Ablate stub-aware coupon accrual: naive full-period coupon (c/freq)*100 on short stub
    stub_ts = deepcopy(scenarios[2].termsheet)  # SHORT_INITIAL 2025-04-15 -> 2025-07-15
    c_stub = compile_term_sheet(stub_ts).contract
    cal_inr = DEFAULT_CALENDAR_REGISTRY.get(
        c_stub.schedule.calendar_id, c_stub.schedule.calendar_version
    )
    s_stub = compile_schedule(c_stub, cal_inr)
    l_stub = generate_cash_flows(c_stub, s_stub, policy=policy)
    true_first_coupon = l_stub.events[0].coupon_per_100
    naive_first_coupon = ctx.divide(
        ctx.multiply(c_stub.coupon_rate, Decimal("100")),
        Decimal(c_stub.coupon_frequency_per_year or 2),
    )
    records.append(
        AblationRecord(
            ablation_id="ABL-02-STUB-HANDLING",
            removed_safeguard="Stub-aware day-count coupon scaling (using naive c/freq shortcut)",
            baseline_metric_label="initial_stub_coupon_per_100",
            baseline_value=true_first_coupon,
            ablated_value=naive_first_coupon,
            impact_delta=ctx.abs(ctx.subtract(naive_first_coupon, true_first_coupon)),
            failure_description=(
                "Applying c/m shortcut on the short initial stub overpays the first coupon by "
                "paying a full 6-month coupon instead of a 3-month stub fraction."
            ),
        )
    )

    # 3. Ablate adaptive ARSC escalation ladder: fixed prec=50 on +10^-60 midpoint tie
    mid_ts = deepcopy(scenarios[0].termsheet)
    mid_ts["coupon_rate"] = "0.000001"
    mid_ts["issue_date"] = "2025-01-01"
    mid_ts["accrual_start_date"] = "2025-01-01"
    mid_ts["first_coupon_date"] = "2025-07-01"
    mid_ts["maturity_date"] = "2025-07-01"
    sched_m = dict(mid_ts["schedule"])  # type: ignore[call-overload]
    sched_m["roll_convention"] = "DAY_01"
    mid_ts["schedule"] = sched_m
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
    l_mid = generate_cash_flows(c_mid, s_mid, policy=policy)
    y_tie = "0." + ("0" * 59) + "1"
    cert = certify_forward_price_stability(c_mid, s_mid, l_mid, y_tie)
    fixed50 = price_bond_from_yield(c_mid, s_mid, l_mid, y_tie, policy=DecimalPolicy(prec=50))
    if cert.certified_dirty_price_per_100 is None:
        raise RuntimeError("ARSC tie-break benchmark unexpectedly returned None")
    records.append(
        AblationRecord(
            ablation_id="ABL-03-ARSC-ADAPTIVE-PRECISION",
            removed_safeguard="Adaptive precision escalation (using fixed prec=50)",
            baseline_metric_label="rounded_dirty_price_per_100",
            baseline_value=cert.certified_dirty_price_per_100,
            ablated_value=fixed50.rounded_dirty_price_per_100,
            impact_delta=ctx.abs(
                ctx.subtract(
                    fixed50.rounded_dirty_price_per_100, cert.certified_dirty_price_per_100
                )
            ),
            failure_description=(
                "Fixed prec=50 drops +10^-60 tie-break and emits 100.0001 instead of the true "
                "rounded price 100.0000 resolved at prec=80 by ARSC."
            ),
        )
    )

    # 4. Ablate nonlinear kernel mapping: linear duration approx on wide (+/-250bps) order book
    c_base, _, l_base = compile_term_sheet(scenarios[0].termsheet).contract, None, None
    s_base = compile_schedule(c_base, cal)
    l_base = generate_cash_flows(c_base, s_base, policy=policy)
    book = generate_heterogeneous_order_book(
        contract=c_base,
        seed=DEVELOPMENT_SEED + 301,
        num_competitive_orders=20,
        base_yield=scenarios[0].baseline_yield,
        spread_bps_max=250,
        policy=policy,
    )
    if book.orderbook_manifest is None:
        raise RuntimeError("Synthetic heterogeneous book missing orderbook_manifest")
    true_curve = build_orderbook_demand_curve(
        c_base, s_base, l_base, book.orderbook_manifest, policy=policy
    )
    p0 = price_bond_from_yield(
        c_base, s_base, l_base, scenarios[0].baseline_yield, policy=policy
    ).dirty_price_per_100
    dmod = calculate_risk_metrics(
        c_base, s_base, l_base, scenarios[0].baseline_yield, policy=policy
    ).modified_duration_years
    lin_errors: list[Decimal] = []
    for mo in true_curve.mapped_orders:
        if mo.limit_value is None or mo.reservation_price_per_100 is None:
            continue
        dy = ctx.subtract(mo.limit_value, scenarios[0].baseline_yield)
        p_lin = ctx.multiply(p0, ctx.subtract(Decimal("1"), ctx.multiply(dmod, dy)))
        lin_errors.append(ctx.abs(ctx.subtract(p_lin, mo.reservation_price_per_100)))
    max_lin_err = max(lin_errors, default=Decimal("0"))
    records.append(
        AblationRecord(
            ablation_id="ABL-04-KERNEL-YIELD-MAPPING",
            removed_safeguard=(
                "Exact nonlinear pricing kernel for order limits (using 1st-order D_mod)"
            ),
            baseline_metric_label="max_reservation_price_error_per_100",
            baseline_value=Decimal("0"),
            ablated_value=max_lin_err,
            impact_delta=max_lin_err,
            failure_description=(
                "Replacing nonlinear kernel valuation with first-order modified-duration scaling "
                "ignores convexity across +/-250 bps investor limits."
            ),
        )
    )

    # 5. Ablate version compatibility gate in replay verifier: legacy/bumped receipt silently passes
    compiled_b = compile_term_sheet(scenarios[0].termsheet)
    as_of = datetime(2026, 3, 10, 10, 30, tzinfo=UTC)
    qp = MarketQualityPolicy(
        policy_id="ABL_POL",
        policy_version="1.0",
        instrument_profile="fixed_rate_bullet",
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
        snapshot_id="SNAP-ABL-05",
        instrument_id=c_base.instrument_id,
        observed_at=as_of - timedelta(seconds=10),
        received_at=as_of - timedelta(seconds=5),
        data_type=MarketDataType.YIELD,
        value=scenarios[0].baseline_yield,
        unit=MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value,
        currency=c_base.currency,
        source="ABL_FEED",
        quality_metadata=MarketQualityMetadata(
            is_synthetic=True, quality_policy_id="ABL_POL", quality_policy_version="1.0"
        ),
    )
    snap, _ = build_validated_snapshot(
        c_base, [obs], policy=qp, as_of=as_of, required_data_type=MarketDataType.YIELD
    )
    sv = value_bond_from_snapshot(c_base, s_base, l_base, snap, policy=policy)
    cal_base = DEFAULT_CALENDAR_REGISTRY.get(
        c_base.schedule.calendar_id, c_base.schedule.calendar_version
    )
    bumped_algs = ReceiptAlgorithmVersions(pricing="9.9.9")
    bumped_receipt = build_valuation_receipt(
        contract=c_base,
        provenance=compiled_b.provenance,
        schedule_calendar=cal_base,
        schedule=s_base,
        ledger=l_base,
        snapshot=snap,
        snapshot_valuation=sv,
        algorithm_versions=bumped_algs,
    )
    strict_res = verify_and_replay_receipt(bumped_receipt)
    ablated_res = verify_and_replay_receipt(bumped_receipt, expected_algorithm_versions=bumped_algs)
    strict_blocked = (
        Decimal("1") if strict_res.outcome == ReplayOutcome.UNSUPPORTED_VERSION else Decimal("0")
    )
    ablated_blocked = (
        Decimal("1") if ablated_res.outcome == ReplayOutcome.UNSUPPORTED_VERSION else Decimal("0")
    )
    records.append(
        AblationRecord(
            ablation_id="ABL-05-RECEIPT-VERSION-GATING",
            removed_safeguard="Pinned algorithm_versions check during replay verification (INV-10)",
            baseline_metric_label="incompatible_replay_blocked_indicator",
            baseline_value=strict_blocked,
            ablated_value=ablated_blocked,
            impact_delta=ctx.abs(ctx.subtract(strict_blocked, ablated_blocked)),
            failure_description=(
                "Disabling pinned algorithm_versions checking allows bumped algorithm version "
                "9.9.9 receipts to report VERIFIED instead of UNSUPPORTED_VERSION."
            ),
        )
    )
    return AblationStudyResult(records=tuple(records))
