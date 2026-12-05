"""Controlled test-only defect-contract probe suite (see test_real_mutation_suite.py)."""

from __future__ import annotations

import itertools
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Context, Decimal
from fractions import Fraction
from typing import Any

import pytest

from indenture.cashflows import CashFlowEvent, CashFlowLedger, CashFlowType, generate_cash_flows
from indenture.compiler import CompiledContractResult, compile_term_sheet
from indenture.conventions import (
    DEFAULT_CALENDAR_REGISTRY,
    DEFAULT_DAY_COUNT_REGISTRY,
    BusinessCalendar,
    DayCountContext,
)
from indenture.domain import (
    ArscStatus,
    CanonicalBondContract,
    DayCountConvention,
    MarketDataType,
    MarketQuoteUnit,
    ReplayOutcome,
    RoundingMode,
    TrustOutcome,
    canonical_json_encode,
)
from indenture.marketdata import (
    DataTypeRulePolicy,
    MarketObservation,
    MarketQualityMetadata,
    MarketQualityPolicy,
    build_validated_snapshot,
)
from indenture.numerics import DecimalPolicy, build_decimal_context, round_to_tick
from indenture.pricing import certify_forward_price_stability, price_bond_from_yield
from indenture.pricing.snapshot_valuation import value_bond_from_snapshot
from indenture.receipts import (
    ReceiptAlgorithmVersions,
    build_valuation_receipt,
    compute_receipt_calculation_hash,
)
from indenture.replay import verify_and_replay_receipt
from indenture.risk import calculate_risk_metrics
from indenture.schedule import BondSchedule, CouponPeriod, compile_schedule


@dataclass(frozen=True, slots=True)
class DefectCase:
    """Single controlled defect probe comparing baseline engine vs mutated test-only copy."""

    defect_id: str
    category: str
    description: str
    run_probe: Callable[[bool], bool]  # arg=False -> baseline engine, arg=True -> injected defect


def _make_baseline_bundle(
    ts_dict: dict[str, Any],
) -> tuple[
    CompiledContractResult,
    CanonicalBondContract,
    BusinessCalendar,
    BondSchedule,
    CashFlowLedger,
]:
    compiled = compile_term_sheet(ts_dict)
    contract = compiled.contract
    cal = DEFAULT_CALENDAR_REGISTRY.get(
        contract.schedule.calendar_id, contract.schedule.calendar_version
    )
    sched = compile_schedule(contract, cal)
    ledger = generate_cash_flows(contract, sched)
    return compiled, contract, cal, sched, ledger


@pytest.mark.fault_injection
def test_fault_injection_detects_all_cataloged_financial_and_receipt_defects(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Every injected day-count, schedule, cashflow, pricing, trust, ARSC, & replay fault dies."""

    def _d01_30_360_missing_feb_eom(mutated: bool) -> bool:
        d1, d2 = date(2025, 2, 28), date(2025, 3, 31)
        if not mutated:
            dc = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.THIRTY_360_US_NASD).fraction(
                d1, d2, context=DayCountContext(end_of_month=True)
            )
            return Fraction(dc.exact_numerator, dc.exact_denominator) == Fraction(30, 360)
        # Mutant drops Feb-EOM -> day1 stays 28, day2 stays 31 -> 33/360
        num = 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (d2.day - d1.day)
        return Fraction(num, 360) == Fraction(30, 360)

    def _d02_act_isda_substituted_with_act365(mutated: bool) -> bool:
        d1, d2 = date(2024, 1, 1), date(2024, 7, 1)  # 2024 is leap year -> 182/366
        if not mutated:
            dc = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_ACT_ISDA).fraction(d1, d2)
            return Fraction(dc.exact_numerator, dc.exact_denominator) == Fraction(182, 366)
        return Fraction((d2 - d1).days, 365) == Fraction(182, 366)

    def _d03_act365_inclusive_off_by_one(mutated: bool) -> bool:
        d1, d2 = date(2025, 1, 1), date(2025, 1, 31)
        if not mutated:
            dc = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_365F).fraction(d1, d2)
            return Fraction(dc.exact_numerator, dc.exact_denominator) == Fraction(30, 365)
        return Fraction((d2 - d1).days + 1, 365) == Fraction(30, 365)

    def _d04_icma_discounts_to_adjusted_payment_date(mutated: bool) -> bool:
        # 2028-01-26 is Jan 26 holiday -> shifted payment_date != unadjusted accrual_end
        raw = deepcopy(valid_bullet_termsheet_dict)
        raw["accrual_day_count"] = DayCountConvention.ACT_ACT_ICMA.value
        raw["yield_convention"]["time_basis"] = DayCountConvention.ACT_ACT_ICMA.value
        raw["issue_date"] = "2028-01-26"
        raw["accrual_start_date"] = "2028-01-26"
        raw["first_coupon_date"] = "2028-07-26"
        raw["maturity_date"] = "2030-01-26"
        raw["schedule"]["roll_convention"] = "DAY_26"
        raw["settlement"]["settlement_date"] = "2028-02-10"
        _, contract, _, sched, ledger = _make_baseline_bundle(raw)
        val = price_bond_from_yield(contract, sched, ledger, "0.07")
        last_trace = val.cash_flow_traces[-1]
        if not mutated:
            return last_trace.discount_target_date == sched.periods[-1].accrual_end
        # Mutant discounts to adjusted payment_date when p_N != u_N
        return last_trace.payment_date == sched.periods[-1].accrual_end

    def _d05_schedule_leaks_adjusted_payment_into_next_accrual(mutated: bool) -> bool:
        raw = deepcopy(valid_bullet_termsheet_dict)
        raw["issue_date"] = "2028-01-26"
        raw["accrual_start_date"] = "2028-01-26"
        raw["first_coupon_date"] = "2028-07-26"
        raw["maturity_date"] = "2030-01-26"
        raw["schedule"]["roll_convention"] = "DAY_26"
        raw["settlement"]["settlement_date"] = "2028-02-10"
        _, _, _, sched, _ = _make_baseline_bundle(raw)
        if not mutated:
            return all(
                p0.accrual_end == p1.accrual_start for p0, p1 in itertools.pairwise(sched.periods)
            )
        # Period 1 ends 2029-01-26 (Republic Day -> payment_date=2029-01-29); leaking shifts p2
        bad_p2 = replace(sched.periods[2], accrual_start=sched.periods[1].payment_date)
        bad_sched = BondSchedule(
            instrument_id=sched.instrument_id,
            periods=(sched.periods[0], sched.periods[1], bad_p2, *sched.periods[3:]),
            unadjusted_dates=sched.unadjusted_dates,
            adjusted_payment_dates=sched.adjusted_payment_dates,
            full_reference_grid=sched.full_reference_grid,
            settlement_date=sched.settlement_date,
            calendar_id=sched.calendar_id,
            calendar_version=sched.calendar_version,
            is_weekend_only_calendar=sched.is_weekend_only_calendar,
        )
        return all(
            p0.accrual_end == p1.accrual_start for p0, p1 in itertools.pairwise(bad_sched.periods)
        )

    def _d06_bullet_principal_duplicated(mutated: bool) -> bool:
        _, _, _, _, ledger = _make_baseline_bundle(valid_bullet_termsheet_dict)
        if not mutated:
            return sum(1 for ev in ledger.events if ev.principal_per_100 != Decimal("0")) == 1
        dup_ev = CashFlowEvent(
            event_index=ledger.events[0].event_index,
            period_index=ledger.events[0].period_index,
            flow_type=CashFlowType.COUPON_AND_PRINCIPAL,
            accrual_start=ledger.events[0].accrual_start,
            accrual_end=ledger.events[0].accrual_end,
            payment_date=ledger.events[0].payment_date,
            accrual_fraction=ledger.events[0].accrual_fraction,
            accrual_fraction_numerator=ledger.events[0].accrual_fraction_numerator,
            accrual_fraction_denominator=ledger.events[0].accrual_fraction_denominator,
            nominal_reference_grid=ledger.events[0].nominal_reference_grid,
            coupon_per_100=ledger.events[0].coupon_per_100,
            principal_per_100=Decimal("100"),
            total_per_100=ledger.events[0].coupon_per_100 + Decimal("100"),
            coupon_amount=ledger.events[0].coupon_amount,
            principal_amount=ledger.face_value_per_unit,
            total_amount=ledger.events[0].coupon_amount + ledger.face_value_per_unit,
        )
        bad_ledger = CashFlowLedger(
            instrument_id=ledger.instrument_id,
            instrument_type=ledger.instrument_type,
            currency=ledger.currency,
            face_value_per_unit=ledger.face_value_per_unit,
            coupon_rate=ledger.coupon_rate,
            settlement_date=ledger.settlement_date,
            accrual_day_count=ledger.accrual_day_count,
            events=(dup_ev, *ledger.events[1:]),
            remaining_events=ledger.remaining_events,
            total_coupon_per_100=ledger.total_coupon_per_100,
            total_principal_per_100=Decimal("200"),
            total_coupon_amount=ledger.total_coupon_amount,
            total_principal_amount=ledger.face_value_per_unit * 2,
            decimal_policy=ledger.decimal_policy,
            arithmetic_flags=ledger.arithmetic_flags,
        )
        return sum(1 for ev in bad_ledger.events if ev.principal_per_100 != Decimal("0")) == 1

    def _d07_clean_dirty_wrong_accrued_sign(mutated: bool) -> bool:
        _, contract, _, sched, ledger = _make_baseline_bundle(valid_bullet_termsheet_dict)
        res = price_bond_from_yield(contract, sched, ledger, "0.0725")
        ctx = build_decimal_context(res.decimal_policy)
        expected_clean = ctx.subtract(
            res.dirty_price_per_100, res.accrued_interest.accrued_interest_per_100
        )
        if not mutated:
            return res.clean_price_per_100 == expected_clean
        wrong_clean = ctx.add(
            res.dirty_price_per_100, res.accrued_interest.accrued_interest_per_100
        )
        return wrong_clean == expected_clean

    def _d08_dv01_sign_inverted(mutated: bool) -> bool:
        _, contract, _, sched, ledger = _make_baseline_bundle(valid_bullet_termsheet_dict)
        risk = calculate_risk_metrics(contract, sched, ledger, "0.0725")
        if not mutated:
            return risk.dv01_per_100 > Decimal("0") and risk.modified_duration_years > Decimal("0")
        return -risk.dv01_per_100 > Decimal("0")

    def _d09_trust_gate_accepts_stale_quote(mutated: bool) -> bool:
        _, contract, _, _, _ = _make_baseline_bundle(valid_bullet_termsheet_dict)
        as_of = datetime(2026, 2, 10, 10, 30, tzinfo=UTC)
        pol = MarketQualityPolicy(
            policy_id="FI_POL",
            policy_version="1.0",
            instrument_profile="fixed_rate_bullet",
            rules_by_type={
                MarketDataType.YIELD: DataTypeRulePolicy(
                    warn_max_age_seconds=60,
                    reject_max_age_seconds=300,
                    allowed_units=frozenset({MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value}),
                )
            },
        )
        stale_obs = MarketObservation(
            snapshot_schema_version="1.0",
            snapshot_id="SNAP-STALE",
            instrument_id=contract.instrument_id,
            observed_at=as_of - timedelta(seconds=900),
            received_at=as_of - timedelta(seconds=5),
            data_type=MarketDataType.YIELD,
            value=Decimal("0.0725"),
            unit=MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value,
            currency=contract.currency,
            source="FI_FEED",
            quality_metadata=MarketQualityMetadata(
                is_synthetic=True, quality_policy_id="FI_POL", quality_policy_version="1.0"
            ),
        )
        if not mutated:
            try:
                build_validated_snapshot(
                    contract,
                    [stale_obs],
                    policy=pol,
                    as_of=as_of,
                    required_data_type=MarketDataType.YIELD,
                )
            except Exception:
                return True  # Rejected stale observation as required by INV-07
            return False
        # Mutant bypasses staleness rule (infinite reject window)
        mut_pol = MarketQualityPolicy(
            policy_id="FI_POL",
            policy_version="1.0",
            instrument_profile="fixed_rate_bullet",
            rules_by_type={
                MarketDataType.YIELD: DataTypeRulePolicy(
                    warn_max_age_seconds=99999,
                    reject_max_age_seconds=99999,
                    allowed_units=frozenset({MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value}),
                )
            },
        )
        snap, _ = build_validated_snapshot(
            contract,
            [stale_obs],
            policy=mut_pol,
            as_of=as_of,
            required_data_type=MarketDataType.YIELD,
        )
        return snap.trust_status == TrustOutcome.REJECT

    def _d10_tick_rounding_double_rounds(mutated: bool) -> bool:
        val = Decimal("100.00004999999999")
        tick = Decimal("0.0001")
        if not mutated:
            return round_to_tick(val, tick, RoundingMode.ROUND_HALF_UP) == Decimal("100.0000")
        # Mutant performs an intermediate Context(prec=8) rounding before tick rounding
        inter_ctx = Context(prec=8, rounding=ROUND_HALF_UP, Emin=-999999, Emax=999999)
        intermediate = inter_ctx.plus(val)
        return round_to_tick(intermediate, tick, RoundingMode.ROUND_HALF_UP) == Decimal("100.0000")

    def _d11_low_precision_bleeds_into_arsc_midpoint(mutated: bool) -> bool:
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
        _, contract, _, sched, ledger = _make_baseline_bundle(mid_raw)
        # +10^-60 pushes exact dirty price strictly below 100.00005 midpoint -> true tick 100.0000
        tiny_pos_yield = "0." + ("0" * 59) + "1"
        cert = certify_forward_price_stability(contract, sched, ledger, tiny_pos_yield)
        if not mutated:
            return (
                cert.status == ArscStatus.STABLE
                and cert.resolved_precision == 80
                and cert.certified_dirty_price_per_100 == Decimal("100.0000")
            )
        # Fixed prec=50 loses +10^-60 tie-break, wrongly rounding midpoint up to 100.0001.
        fixed_50 = price_bond_from_yield(
            contract, sched, ledger, tiny_pos_yield, policy=DecimalPolicy(prec=50)
        )
        return fixed_50.rounded_dirty_price_per_100 == Decimal("100.0000")

    def _d12_receipt_hash_leaks_nondeterministic_metadata(mutated: bool) -> bool:
        compiled, contract, cal, sched, ledger = _make_baseline_bundle(valid_bullet_termsheet_dict)
        as_of = datetime(2026, 2, 10, 10, 30, tzinfo=UTC)
        pol = MarketQualityPolicy(
            policy_id="FI_POL",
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
            snapshot_id="SNAP-FI-12",
            instrument_id=contract.instrument_id,
            observed_at=as_of - timedelta(seconds=10),
            received_at=as_of - timedelta(seconds=5),
            data_type=MarketDataType.YIELD,
            value=Decimal("0.0725"),
            unit=MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value,
            currency=contract.currency,
            source="FI_FEED",
            quality_metadata=MarketQualityMetadata(
                is_synthetic=True, quality_policy_id="FI_POL", quality_policy_version="1.0"
            ),
        )
        snap, _ = build_validated_snapshot(
            contract, [obs], policy=pol, as_of=as_of, required_data_type=MarketDataType.YIELD
        )
        sv = value_bond_from_snapshot(contract, sched, ledger, snap)
        r1 = build_valuation_receipt(
            contract=contract,
            provenance=compiled.provenance,
            schedule_calendar=cal,
            schedule=sched,
            ledger=ledger,
            snapshot=snap,
            snapshot_valuation=sv,
            non_deterministic_metadata={"host": "n1"},
        )
        r2 = build_valuation_receipt(
            contract=contract,
            provenance=compiled.provenance,
            schedule_calendar=cal,
            schedule=sched,
            ledger=ledger,
            snapshot=snap,
            snapshot_valuation=sv,
            non_deterministic_metadata={"host": "n2"},
        )
        if not mutated:
            return r1.calculation_hash == r2.calculation_hash
        # Mutant feeds non_deterministic_metadata into calculation_hash!
        h1 = compute_receipt_calculation_hash(
            receipt_schema_version=r1.receipt_schema_version,
            engine_version=r1.engine_version,
            algorithm_versions=dict(r1.algorithm_versions.to_canonical_dict()),
            calculation_payload={**dict(r1.calculation_payload), "meta": "n1"},
        )
        h2 = compute_receipt_calculation_hash(
            receipt_schema_version=r2.receipt_schema_version,
            engine_version=r2.engine_version,
            algorithm_versions=dict(r2.algorithm_versions.to_canonical_dict()),
            calculation_payload={**dict(r2.calculation_payload), "meta": "n2"},
        )
        return h1 == h2

    def _d13_replay_allows_verified_despite_rounding_unresolved(mutated: bool) -> bool:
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
        compiled, contract, cal, sched, ledger = _make_baseline_bundle(mid_raw)
        as_of = datetime(2026, 2, 10, 10, 30, tzinfo=UTC)
        pol = MarketQualityPolicy(
            policy_id="FI_POL",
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
            snapshot_id="SNAP-FI-13",
            instrument_id=contract.instrument_id,
            observed_at=as_of - timedelta(seconds=10),
            received_at=as_of - timedelta(seconds=5),
            data_type=MarketDataType.YIELD,
            value=Decimal("0"),
            unit=MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value,
            currency=contract.currency,
            source="FI_FEED",
            quality_metadata=MarketQualityMetadata(
                is_synthetic=True, quality_policy_id="FI_POL", quality_policy_version="1.0"
            ),
        )
        snap, _ = build_validated_snapshot(
            contract, [obs], policy=pol, as_of=as_of, required_data_type=MarketDataType.YIELD
        )
        sv = value_bond_from_snapshot(contract, sched, ledger, snap, include_arsc=True)
        receipt = build_valuation_receipt(
            contract=contract,
            provenance=compiled.provenance,
            schedule_calendar=cal,
            schedule=sched,
            ledger=ledger,
            snapshot=snap,
            snapshot_valuation=sv,
            quality_policy=pol,
        )
        res = verify_and_replay_receipt(receipt)
        if not mutated:
            return (
                res.outcome == ReplayOutcome.MISMATCH
                and res.verification_status == "BLOCKED_ROUNDING_UNRESOLVED"
            )
        # Test-only mutant replay verifier ignores INV-12 status gate when hashes match.
        mutant_outcome = (
            ReplayOutcome.VERIFIED
            if (
                res.self_hash_matches
                and res.version_compatible
                and all(s.matches for s in res.stage_comparisons)
            )
            else res.outcome
        )
        return mutant_outcome == ReplayOutcome.MISMATCH

    def _d14_replay_ignores_algorithm_version_bump(mutated: bool) -> bool:
        compiled, contract, cal, sched, ledger = _make_baseline_bundle(valid_bullet_termsheet_dict)
        as_of = datetime(2026, 2, 10, 10, 30, tzinfo=UTC)
        pol = MarketQualityPolicy(
            policy_id="FI_POL",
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
            snapshot_id="SNAP-FI-14",
            instrument_id=contract.instrument_id,
            observed_at=as_of - timedelta(seconds=10),
            received_at=as_of - timedelta(seconds=5),
            data_type=MarketDataType.YIELD,
            value=Decimal("0.0725"),
            unit=MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value,
            currency=contract.currency,
            source="FI_FEED",
            quality_metadata=MarketQualityMetadata(
                is_synthetic=True, quality_policy_id="FI_POL", quality_policy_version="1.0"
            ),
        )
        snap, _ = build_validated_snapshot(
            contract, [obs], policy=pol, as_of=as_of, required_data_type=MarketDataType.YIELD
        )
        sv = value_bond_from_snapshot(contract, sched, ledger, snap)
        bumped_algs = ReceiptAlgorithmVersions(pricing="9.9.9")
        bumped_receipt = build_valuation_receipt(
            contract=contract,
            provenance=compiled.provenance,
            schedule_calendar=cal,
            schedule=sched,
            ledger=ledger,
            snapshot=snap,
            snapshot_valuation=sv,
            algorithm_versions=bumped_algs,
        )
        if not mutated:
            res = verify_and_replay_receipt(bumped_receipt)
            return res.outcome == ReplayOutcome.UNSUPPORTED_VERSION
        # Test-only mutant trusts the receipt's own untrusted algorithm_versions header blindly
        raw_algs = bumped_receipt.algorithm_versions
        mutant_res = verify_and_replay_receipt(
            bumped_receipt,
            expected_algorithm_versions=raw_algs,
        )
        return mutant_res.outcome == ReplayOutcome.UNSUPPORTED_VERSION

    catalog: tuple[DefectCase, ...] = (
        DefectCase(
            "D-01", "DayCount", "30/360 US missing Feb-EOM adjustment", _d01_30_360_missing_feb_eom
        ),
        DefectCase(
            "D-02",
            "DayCount",
            "ACT/ACT ISDA replaced by ACT/365F",
            _d02_act_isda_substituted_with_act365,
        ),
        DefectCase(
            "D-03",
            "DayCount",
            "ACT/365F inclusive off-by-1 day count",
            _d03_act365_inclusive_off_by_one,
        ),
        DefectCase(
            "D-04",
            "Pricing",
            "ICMA discounting to adjusted payment_date instead of u_i",
            _d04_icma_discounts_to_adjusted_payment_date,
        ),
        DefectCase(
            "D-05",
            "Schedule",
            "Schedule leaks adjusted payment_date into accrual_start",
            _d05_schedule_leaks_adjusted_payment_into_next_accrual,
        ),
        DefectCase(
            "D-06",
            "CashFlows",
            "Duplicated bullet principal redemption",
            _d06_bullet_principal_duplicated,
        ),
        DefectCase(
            "D-07",
            "Pricing",
            "Clean/dirty identity flips accrued sign",
            _d07_clean_dirty_wrong_accrued_sign,
        ),
        DefectCase("D-08", "Risk", "DV01 / duration sign inverted", _d08_dv01_sign_inverted),
        DefectCase(
            "D-09",
            "MarketData",
            "Trust gate accepts stale quote past reject threshold",
            _d09_trust_gate_accepts_stale_quote,
        ),
        DefectCase(
            "D-10",
            "Numerics",
            "Quote tick rounding introduces intermediate double rounding",
            _d10_tick_rounding_double_rounds,
        ),
        DefectCase(
            "D-11",
            "ARSC",
            "Low precision truncation drops 10^-60 tie break",
            _d11_low_precision_bleeds_into_arsc_midpoint,
        ),
        DefectCase(
            "D-12",
            "Receipts",
            "Non-deterministic metadata leaks into calculation_hash",
            _d12_receipt_hash_leaks_nondeterministic_metadata,
        ),
        DefectCase(
            "D-13",
            "Replay",
            "ROUNDING_UNRESOLVED bypasses INV-12 VERIFIED block",
            _d13_replay_allows_verified_despite_rounding_unresolved,
        ),
        DefectCase(
            "D-14",
            "Replay",
            "Algorithm version bump bypasses UNSUPPORTED_VERSION",
            _d14_replay_ignores_algorithm_version_bump,
        ),
    )

    killed: list[str] = []
    survivors: list[str] = []
    for case in catalog:
        assert case.run_probe(False) is True, f"Baseline failed for {case.defect_id}"
        if not case.run_probe(True):
            killed.append(case.defect_id)
        else:
            survivors.append(case.defect_id)

    assert survivors == []
    assert len(killed) == 14


@pytest.mark.fault_injection
def test_documented_mutant_survivors_under_naive_checks(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Explicitly demonstrate documented naive-check survivors and out-of-domain boundaries."""
    # Survivor 1: If a naive check tests ACT/ACT ISDA solely within a non-leap year,
    # substituting ACT/365F produces identical 181/365 and survives undetected.
    d1, d2 = date(2025, 1, 15), date(2025, 7, 15)
    isda_res = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_ACT_ISDA).fraction(d1, d2)
    act365_res = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_365F).fraction(d1, d2)
    isda_nonleap = Fraction(isda_res.exact_numerator, isda_res.exact_denominator)
    act365_nonleap = Fraction(act365_res.exact_numerator, act365_res.exact_denominator)
    assert isda_nonleap == act365_nonleap  # Naive non-leap check cannot distinguish!

    # Domain boundary check: par-at-coupon DOES NOT hold inside a stub schedule (PRD §14.2)
    stub_raw = deepcopy(valid_bullet_termsheet_dict)
    stub_raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    stub_raw["schedule"]["business_day_convention"] = "UNADJUSTED"
    stub_raw["schedule"]["stub_rule"] = "SHORT_INITIAL"
    stub_raw["issue_date"] = "2025-04-15"
    stub_raw["accrual_start_date"] = "2025-04-15"
    stub_raw["first_coupon_date"] = "2025-07-15"
    stub_raw["settlement"]["settlement_date"] = "2025-07-15"
    _, c_stub, _, s_stub, l_stub = _make_baseline_bundle(stub_raw)
    val_stub = price_bond_from_yield(c_stub, s_stub, l_stub, stub_raw["coupon_rate"])
    # On coupon date 2025-07-15 after short stub (1/4 instead of 1/2), remaining future coupons
    # are regular so P_clean = 100, whereas mid-stub (2025-05-15) P_clean != 100!
    stub_mid_raw = deepcopy(stub_raw)
    stub_mid_raw["settlement"]["settlement_date"] = "2025-05-15"
    _, c_mid, _, s_mid, l_mid = _make_baseline_bundle(stub_mid_raw)
    val_mid = price_bond_from_yield(c_mid, s_mid, l_mid, stub_raw["coupon_rate"])
    assert val_stub.clean_price_per_100 == Decimal("100")
    assert val_mid.clean_price_per_100 != Decimal("100")
    _ = (DayCountContext, canonical_json_encode, CouponPeriod)
