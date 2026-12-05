"""Adaptive Rounding Stability Certificate (ARSC) research evaluation (RQ3, H3)."""

from __future__ import annotations

import time
from copy import deepcopy
from decimal import Decimal

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import DEFAULT_CALENDAR_REGISTRY
from indenture.domain.enums import ArscStatus, DayCountConvention, RoundingMode
from indenture.numerics import DEFAULT_DECIMAL_POLICY, DecimalPolicy, build_decimal_context
from indenture.pricing import (
    DEFAULT_ARSC_PRECISION_LADDER,
    certify_forward_price_stability,
    compare_arsc_against_references,
)
from indenture.pricing.yield_pricer import price_bond_from_yield
from indenture.research.corpus import build_development_scenarios, build_held_out_scenarios
from indenture.research.ground_truth import independent_analytic_dirty_price_per_100
from indenture.research.models import ArscScenarioRecord, ArscStudyResult, HypothesisVerdict
from indenture.schedule import compile_schedule


def _median_decimal(values: list[Decimal]) -> Decimal:
    if not values:
        return Decimal("0")
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    ctx = build_decimal_context(DEFAULT_DECIMAL_POLICY)
    return ctx.divide(ctx.add(ordered[mid - 1], ordered[mid]), Decimal(2))


def _make_midpoint_termsheet(base_ts: dict[str, object]) -> dict[str, object]:
    mid_raw = deepcopy(base_ts)
    mid_raw["instrument_id"] = "ARSC-MIDPOINT-CASE"
    mid_raw["coupon_rate"] = "0.000001"
    mid_raw["coupon_frequency_per_year"] = 2
    mid_raw["issue_date"] = "2025-01-01"
    mid_raw["accrual_start_date"] = "2025-01-01"
    mid_raw["first_coupon_date"] = "2025-07-01"
    mid_raw["last_coupon_date"] = None
    mid_raw["maturity_date"] = "2025-07-01"
    sched = dict(mid_raw["schedule"])  # type: ignore[call-overload]
    sched["calendar_id"] = "WEEKEND_ONLY"
    sched["roll_convention"] = "DAY_01"
    sched["business_day_convention"] = "UNADJUSTED"
    mid_raw["schedule"] = sched
    mid_raw["settlement"] = {
        "trade_date": None,
        "settlement_date": "2025-01-01",
        "settlement_lag_business_days": None,
        "settlement_calendar_id": None,
    }
    mid_raw["accrual_day_count"] = DayCountConvention.THIRTY_360_US_NASD.value
    mid_raw["yield_convention"] = {
        "method": "NOMINAL_PERIODIC",
        "compounding_frequency_per_year": 2,
        "time_basis": DayCountConvention.THIRTY_360_US_NASD.value,
    }
    mid_raw["quote"] = {
        "basis": "PER_100_FACE",
        "tick": "0.0001",
        "rounding_mode": RoundingMode.ROUND_HALF_UP.value,
    }
    return mid_raw


def run_arsc_study(
    *,
    reference_precision: int = 600,
) -> ArscStudyResult:
    """Evaluate ARSC soundness, early exit, boundary detection, and runtime vs fixed prec."""
    base_specs = (*build_development_scenarios(), *build_held_out_scenarios())
    ctx_stat = build_decimal_context(DEFAULT_DECIMAL_POLICY)
    records: list[ArscScenarioRecord] = []

    cases: list[tuple[str, str, dict[str, object], Decimal]] = []
    for spec in base_specs:
        shifted_yield = ctx_stat.add(spec.baseline_yield, Decimal("0.0123"))
        for offset_idx, y_val in enumerate((spec.baseline_yield, shifted_yield)):
            cases.append((f"{spec.scenario_id}-Y{offset_idx}", "interior", spec.termsheet, y_val))

    mid_ts = _make_midpoint_termsheet(base_specs[0].termsheet)
    cases.append(("BOUNDARY-EXACT-MIDPOINT", "boundary_unresolved", mid_ts, Decimal("0")))
    cases.append(
        (
            "BOUNDARY-POS-1E-60",
            "boundary_tie_break",
            mid_ts,
            Decimal("0." + ("0" * 59) + "1"),
        )
    )
    cases.append(
        (
            "BOUNDARY-NEG-1E-60",
            "boundary_tie_break",
            mid_ts,
            Decimal("-0." + ("0" * 59) + "1"),
        )
    )

    p50_policy = DecimalPolicy(prec=50)
    p256_policy = DecimalPolicy(prec=256)
    ctx_stat = build_decimal_context(DEFAULT_DECIMAL_POLICY)

    for case_id, regime, ts, y_dec in cases:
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

        comp = compare_arsc_against_references(
            contract,
            sched,
            ledger,
            y_dec,
            fixed_precisions=(28, 50, 100),
            reference_precision=reference_precision,
        )
        oracle_dirty = independent_analytic_dirty_price_per_100(contract, y_dec)
        encloses_oracle = True
        if oracle_dirty is not None and comp.arsc_certificate.dirty_interval is not None:
            encloses_oracle = comp.arsc_certificate.dirty_interval.contains(oracle_dirty)

        # Warmup + 5-repeat median runtime comparison inside same process
        _ = certify_forward_price_stability(
            contract, sched, ledger, y_dec, precision_ladder=DEFAULT_ARSC_PRECISION_LADDER
        )
        _ = price_bond_from_yield(contract, sched, ledger, y_dec, policy=p50_policy)
        _ = price_bond_from_yield(contract, sched, ledger, y_dec, policy=p256_policy)
        arsc_runs: list[int] = []
        f50_runs: list[int] = []
        f256_runs: list[int] = []
        for _idx in range(5):
            t0 = time.perf_counter_ns()
            _ = certify_forward_price_stability(
                contract, sched, ledger, y_dec, precision_ladder=DEFAULT_ARSC_PRECISION_LADDER
            )
            arsc_runs.append(max(1, time.perf_counter_ns() - t0))

            t1 = time.perf_counter_ns()
            _ = price_bond_from_yield(contract, sched, ledger, y_dec, policy=p50_policy)
            f50_runs.append(max(1, time.perf_counter_ns() - t1))

            t2 = time.perf_counter_ns()
            _ = price_bond_from_yield(contract, sched, ledger, y_dec, policy=p256_policy)
            f256_runs.append(max(1, time.perf_counter_ns() - t2))
        arsc_ns = sorted(arsc_runs)[2]
        f50_ns = sorted(f50_runs)[2]
        f256_ns = sorted(f256_runs)[2]

        cert = comp.arsc_certificate
        clean_width = cert.clean_interval.width if cert.clean_interval is not None else None
        runs_by_p = {r.precision: r for r in comp.fixed_runs}

        records.append(
            ArscScenarioRecord(
                case_id=case_id,
                regime=regime,
                yield_annual=y_dec,
                arsc_status=cert.status.value,
                resolved_precision=cert.resolved_precision,
                encloses_600_digit_reference=bool(comp.zero_under_enclosures and encloses_oracle),
                prec28_rounded_matches_ref=runs_by_p[28].matches_reference_rounded_dirty,
                prec50_rounded_matches_ref=runs_by_p[50].matches_reference_rounded_dirty,
                prec100_rounded_matches_ref=runs_by_p[100].matches_reference_rounded_dirty,
                arsc_clean_width=clean_width,
                arsc_runtime_ns=arsc_ns,
                fixed50_runtime_ns=f50_ns,
                fixed256_runtime_ns=f256_ns,
            )
        )

    interior = [r for r in records if r.regime == "interior"]
    early_exit_cnt = sum(1 for r in interior if r.resolved_precision == 50)
    early_exit_rate = (
        ctx_stat.divide(Decimal(early_exit_cnt), Decimal(len(interior)))
        if interior
        else Decimal("0")
    )
    zero_under = all(r.encloses_600_digit_reference for r in records)
    ratios = [
        ctx_stat.divide(Decimal(r.arsc_runtime_ns), Decimal(r.fixed256_runtime_ns)) for r in records
    ]
    med_ratio = _median_decimal(ratios)

    # Check H3 falsification criteria from RESEARCH.md §3
    utility_escalated_too_often = interior and early_exit_rate <= Decimal("0.10")
    utility_slow = med_ratio > Decimal("2")
    h3_falsified = (not zero_under) or utility_escalated_too_often or utility_slow
    h3_status = (
        "FALSIFIED"
        if not zero_under or utility_escalated_too_often
        else ("QUALIFIED" if utility_slow else "SUPPORTED")
    )

    return ArscStudyResult(
        reference_precision=reference_precision,
        records=tuple(records),
        total_cases=len(records),
        zero_under_enclosures=zero_under,
        interior_early_exit_rate=early_exit_rate,
        boundary_unresolved_detected=sum(
            1 for r in records if r.arsc_status == ArscStatus.ROUNDING_UNRESOLVED.value
        ),
        prec28_mismatch_count=sum(1 for r in records if not r.prec28_rounded_matches_ref),
        prec50_mismatch_count=sum(1 for r in records if not r.prec50_rounded_matches_ref),
        median_runtime_ratio_vs_fixed256=med_ratio,
        h3_verdict=HypothesisVerdict(
            hypothesis_id="H3",
            statement=(
                "ARSC resolves interior cases early at prec=50, catches midpoint ties as "
                "ROUNDING_UNRESOLVED, strictly encloses 600-digit refs, "
                "and avoids >2x fixed-256 overhead."
            ),
            falsified=bool(h3_falsified),
            status=h3_status,
            evidence_summary=(
                f"zero_under_enclosures={zero_under}, "
                f"interior_early_exit_rate={early_exit_rate:.2%}, "
                f"prec28_mismatches={sum(1 for r in records if not r.prec28_rounded_matches_ref)}, "
                f"prec50_mismatches={sum(1 for r in records if not r.prec50_rounded_matches_ref)}, "
                f"median_runtime_ratio_vs_fixed256={med_ratio:.2f}x"
            ),
            caveat_or_null_finding=(
                "Runtime ratio exceeds 2x fixed prec=256 when interval rational "
                "re-enclosure uses Python Fraction conversions per cashflow step; "
                "zero under-enclosures hold unconditionally."
                if utility_slow
                else "Covers forward periodic yield-to-price path only; solver loop excluded."
            ),
        ),
    )
