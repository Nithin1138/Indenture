"""Frozen corpus generators and perturbation definitions for C2D experiments."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal

from indenture.domain.enums import BusinessDayConvention, DayCountConvention, StubRule
from indenture.research.models import ResearchScenarioSpec

RESEARCH_GENERATOR_VERSION = "1.0"
DEVELOPMENT_SEED = 20261205
HELD_OUT_SEED = 20261206


@dataclass(frozen=True, slots=True)
class PerturbationSpec:
    """Declarative convention or term-sheet perturbation for C2D propagation runs."""

    perturbation_id: str
    factor_count: int
    perturbed_terms: tuple[str, ...]
    description: str


PERTURBATION_CATALOG: tuple[PerturbationSpec, ...] = (
    PerturbationSpec(
        "dc_act365f",
        1,
        ("accrual_day_count", "yield_convention.time_basis"),
        "Swap to ACT/365F",
    ),
    PerturbationSpec(
        "dc_act360",
        1,
        ("accrual_day_count", "yield_convention.time_basis"),
        "Swap to ACT/360",
    ),
    PerturbationSpec(
        "dc_30e360",
        1,
        ("accrual_day_count", "yield_convention.time_basis"),
        "Swap to 30E/360",
    ),
    PerturbationSpec(
        "bdc_unadjusted",
        1,
        ("schedule.business_day_convention",),
        "Disable payment-date BDC adjustment",
    ),
    PerturbationSpec(
        "freq_annual",
        1,
        ("yield_convention.compounding_frequency_per_year",),
        "Swap compounding m_y=1",
    ),
    PerturbationSpec("eom_flip", 1, ("schedule.end_of_month",), "Toggle end_of_month flag"),
    PerturbationSpec(
        "stub_drop",
        1,
        ("schedule.stub_rule", "first_coupon_date"),
        "Assume stub_rule=NONE",
    ),
    PerturbationSpec("settle_direct_t0", 1, ("settlement",), "Collapse T+k settlement lag to T+0"),
    PerturbationSpec(
        "fact_dc_plus_bdc",
        2,
        ("accrual_day_count", "yield_convention.time_basis", "schedule.business_day_convention"),
        "ACT/360 + UNADJUSTED BDC",
    ),
    PerturbationSpec(
        "fact_dc_plus_freq",
        2,
        (
            "accrual_day_count",
            "yield_convention.time_basis",
            "yield_convention.compounding_frequency_per_year",
        ),
        "30E/360 + annual compounding",
    ),
    PerturbationSpec(
        "fact_triple_misconfig",
        3,
        (
            "accrual_day_count",
            "yield_convention.time_basis",
            "schedule.business_day_convention",
            "yield_convention.compounding_frequency_per_year",
        ),
        "ACT/360 + UNADJUSTED + annual compounding",
    ),
)


def _base_ts(
    *,
    instrument_id: str,
    currency: str,
    coupon_rate: str,
    freq: int,
    issue_date: str,
    accrual_start_date: str,
    maturity_date: str,
    roll_convention: str,
    eom: bool,
    stub_rule: str,
    first_coupon_date: str | None,
    last_coupon_date: str | None,
    bdc: str,
    calendar_id: str,
    day_count: str,
    settlement_date: str | None,
    trade_date: str | None = None,
    settlement_lag: int | None = None,
    settlement_cal: str | None = None,
    direction: str = "BACKWARD",
    source_tag: str = "research_corpus",
) -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "instrument_id": instrument_id,
        "instrument_type": "FIXED_RATE_BULLET",
        "currency": currency,
        "face_value_per_unit": "100.00",
        "coupon_rate": coupon_rate,
        "coupon_frequency_per_year": freq,
        "issue_date": issue_date,
        "accrual_start_date": accrual_start_date,
        "first_coupon_date": first_coupon_date,
        "last_coupon_date": last_coupon_date,
        "maturity_date": maturity_date,
        "schedule": {
            "generation_direction": direction,
            "roll_convention": roll_convention,
            "end_of_month": eom,
            "stub_rule": stub_rule,
            "business_day_convention": bdc,
            "calendar_id": calendar_id,
            "calendar_version": "2026.1",
        },
        "accrual_day_count": day_count,
        "settlement": {
            "trade_date": trade_date,
            "settlement_date": settlement_date,
            "settlement_lag_business_days": settlement_lag,
            "settlement_calendar_id": settlement_cal,
        },
        "yield_convention": {
            "method": "NOMINAL_PERIODIC",
            "compounding_frequency_per_year": freq,
            "time_basis": day_count,
        },
        "quote": {
            "basis": "PER_100_FACE",
            "tick": "0.0001",
            "rounding_mode": "ROUND_HALF_UP",
        },
        "provenance": {
            "term_sheet_source": source_tag,
            "source_reference": f"research/{instrument_id}.json",
        },
    }


def build_development_scenarios() -> tuple[ResearchScenarioSpec, ...]:
    """Return disjoint development baseline scenarios spanning regular and irregular bonds."""
    return (
        ResearchScenarioSpec(
            scenario_id="DEV-REG-30360-SEMI",
            split="development",
            structure_regime="regular",
            seed=DEVELOPMENT_SEED + 1,
            termsheet=_base_ts(
                instrument_id="DEV-REG-01",
                currency="USD",
                coupon_rate="0.0650",
                freq=2,
                issue_date="2025-01-15",
                accrual_start_date="2025-01-15",
                maturity_date="2030-01-15",
                roll_convention="DAY_15",
                eom=False,
                stub_rule="NONE",
                first_coupon_date=None,
                last_coupon_date=None,
                bdc=BusinessDayConvention.UNADJUSTED.value,
                calendar_id="WEEKEND_ONLY",
                day_count=DayCountConvention.THIRTY_360_US_NASD.value,
                settlement_date="2026-03-10",
            ),
            baseline_yield=Decimal("0.0620"),
            quantity_grid_step=Decimal("0.25"),
            order_count=18,
        ),
        ResearchScenarioSpec(
            scenario_id="DEV-REG-ISDA-QTR",
            split="development",
            structure_regime="regular",
            seed=DEVELOPMENT_SEED + 2,
            termsheet=_base_ts(
                instrument_id="DEV-REG-02",
                currency="USD",
                coupon_rate="0.0525",
                freq=4,
                issue_date="2024-03-15",
                accrual_start_date="2024-03-15",
                maturity_date="2028-03-15",
                roll_convention="DAY_15",
                eom=False,
                stub_rule="NONE",
                first_coupon_date=None,
                last_coupon_date=None,
                bdc=BusinessDayConvention.UNADJUSTED.value,
                calendar_id="WEEKEND_ONLY",
                day_count=DayCountConvention.ACT_ACT_ISDA.value,
                settlement_date="2025-05-01",
            ),
            baseline_yield=Decimal("0.0540"),
            quantity_grid_step=Decimal("0.25"),
            order_count=18,
        ),
        ResearchScenarioSpec(
            scenario_id="DEV-IRR-SHORT-STUB",
            split="development",
            structure_regime="irregular",
            seed=DEVELOPMENT_SEED + 3,
            termsheet=_base_ts(
                instrument_id="DEV-IRR-01",
                currency="INR",
                coupon_rate="0.0725",
                freq=2,
                issue_date="2025-04-15",
                accrual_start_date="2025-04-15",
                maturity_date="2030-01-15",
                roll_convention="DAY_15",
                eom=False,
                stub_rule=StubRule.SHORT_INITIAL.value,
                first_coupon_date="2025-07-15",
                last_coupon_date=None,
                bdc=BusinessDayConvention.MODIFIED_FOLLOWING.value,
                calendar_id="EXAMPLE_INR_CALENDAR",
                day_count=DayCountConvention.ACT_ACT_ICMA.value,
                settlement_date="2025-05-20",
            ),
            baseline_yield=Decimal("0.0710"),
            quantity_grid_step=Decimal("0.25"),
            order_count=18,
        ),
        ResearchScenarioSpec(
            scenario_id="DEV-IRR-EOM-LEAP",
            split="development",
            structure_regime="irregular",
            seed=DEVELOPMENT_SEED + 4,
            termsheet=_base_ts(
                instrument_id="DEV-IRR-02",
                currency="USD",
                coupon_rate="0.0800",
                freq=2,
                issue_date="2024-02-29",
                accrual_start_date="2024-02-29",
                maturity_date="2029-02-28",
                roll_convention="EOM",
                eom=True,
                stub_rule="NONE",
                first_coupon_date=None,
                last_coupon_date=None,
                bdc=BusinessDayConvention.MODIFIED_FOLLOWING.value,
                calendar_id="WEEKEND_ONLY",
                day_count=DayCountConvention.THIRTY_360_US_NASD.value,
                settlement_date=None,
                trade_date="2025-08-29",
                settlement_lag=2,
                settlement_cal="WEEKEND_ONLY",
            ),
            baseline_yield=Decimal("0.0765"),
            quantity_grid_step=Decimal("0.25"),
            order_count=18,
        ),
        ResearchScenarioSpec(
            scenario_id="DEV-IRR-HOLIDAY-LAG",
            split="development",
            structure_regime="irregular",
            seed=DEVELOPMENT_SEED + 5,
            termsheet=_base_ts(
                instrument_id="DEV-IRR-03",
                currency="INR",
                coupon_rate="0.0740",
                freq=2,
                issue_date="2026-01-26",
                accrual_start_date="2026-01-26",
                maturity_date="2031-01-26",
                roll_convention="DAY_26",
                eom=False,
                stub_rule="NONE",
                first_coupon_date=None,
                last_coupon_date=None,
                bdc=BusinessDayConvention.FOLLOWING.value,
                calendar_id="EXAMPLE_INR_CALENDAR",
                day_count=DayCountConvention.ACT_ACT_ISDA.value,
                settlement_date=None,
                trade_date="2026-08-14",
                settlement_lag=1,
                settlement_cal="EXAMPLE_INR_CALENDAR",
            ),
            baseline_yield=Decimal("0.0730"),
            quantity_grid_step=Decimal("0.25"),
            order_count=18,
        ),
    )


def build_held_out_scenarios() -> tuple[ResearchScenarioSpec, ...]:
    """Return stratified held-out baseline scenarios disjoint from development/unit fixtures."""
    return (
        ResearchScenarioSpec(
            scenario_id="HELD-REG-ANNUAL-ISDA",
            split="held_out",
            structure_regime="regular",
            seed=HELD_OUT_SEED + 1,
            termsheet=_base_ts(
                instrument_id="HELD-REG-01",
                currency="EUR",
                coupon_rate="0.04125",
                freq=1,
                issue_date="2025-05-10",
                accrual_start_date="2025-05-10",
                maturity_date="2033-05-10",
                roll_convention="DAY_10",
                eom=False,
                stub_rule="NONE",
                first_coupon_date=None,
                last_coupon_date=None,
                bdc=BusinessDayConvention.UNADJUSTED.value,
                calendar_id="WEEKEND_ONLY",
                day_count=DayCountConvention.ACT_ACT_ISDA.value,
                settlement_date="2027-11-18",
                source_tag="held_out_split",
            ),
            baseline_yield=Decimal("0.0435"),
            quantity_grid_step=Decimal("0.25"),
            order_count=20,
        ),
        ResearchScenarioSpec(
            scenario_id="HELD-REG-30360-SEMI",
            split="held_out",
            structure_regime="regular",
            seed=HELD_OUT_SEED + 2,
            termsheet=_base_ts(
                instrument_id="HELD-REG-02",
                currency="USD",
                coupon_rate="0.06625",
                freq=2,
                issue_date="2026-04-05",
                accrual_start_date="2026-04-05",
                maturity_date="2034-04-05",
                roll_convention="DAY_05",
                eom=False,
                stub_rule="NONE",
                first_coupon_date=None,
                last_coupon_date=None,
                bdc=BusinessDayConvention.UNADJUSTED.value,
                calendar_id="WEEKEND_ONLY",
                day_count=DayCountConvention.THIRTY_360_US_NASD.value,
                settlement_date="2027-06-22",
                source_tag="held_out_split",
            ),
            baseline_yield=Decimal("0.0640"),
            quantity_grid_step=Decimal("0.25"),
            order_count=20,
        ),
        ResearchScenarioSpec(
            scenario_id="HELD-IRR-LONG-FINAL",
            split="held_out",
            structure_regime="irregular",
            seed=HELD_OUT_SEED + 3,
            termsheet=_base_ts(
                instrument_id="HELD-IRR-01",
                currency="USD",
                coupon_rate="0.08875",
                freq=2,
                issue_date="2025-06-20",
                accrual_start_date="2025-06-20",
                maturity_date="2031-09-20",
                roll_convention="DAY_20",
                eom=False,
                stub_rule=StubRule.LONG_FINAL.value,
                first_coupon_date=None,
                last_coupon_date="2030-12-20",
                bdc=BusinessDayConvention.PRECEDING.value,
                calendar_id="WEEKEND_ONLY",
                day_count=DayCountConvention.ACT_ACT_ICMA.value,
                settlement_date="2028-02-01",
                direction="FORWARD",
                source_tag="held_out_split",
            ),
            baseline_yield=Decimal("0.0850"),
            quantity_grid_step=Decimal("0.25"),
            order_count=20,
        ),
        ResearchScenarioSpec(
            scenario_id="HELD-IRR-EOM-INR",
            split="held_out",
            structure_regime="irregular",
            seed=HELD_OUT_SEED + 4,
            termsheet=_base_ts(
                instrument_id="HELD-IRR-02",
                currency="INR",
                coupon_rate="0.0785",
                freq=2,
                issue_date="2024-08-31",
                accrual_start_date="2024-08-31",
                maturity_date="2032-02-29",
                roll_convention="EOM",
                eom=True,
                stub_rule="NONE",
                first_coupon_date=None,
                last_coupon_date=None,
                bdc=BusinessDayConvention.MODIFIED_FOLLOWING.value,
                calendar_id="EXAMPLE_INR_CALENDAR",
                day_count=DayCountConvention.THIRTY_360_US_NASD.value,
                settlement_date=None,
                trade_date="2026-09-30",
                settlement_lag=2,
                settlement_cal="EXAMPLE_INR_CALENDAR",
                source_tag="held_out_split",
            ),
            baseline_yield=Decimal("0.0760"),
            quantity_grid_step=Decimal("0.25"),
            order_count=20,
        ),
        ResearchScenarioSpec(
            scenario_id="HELD-IRR-HOLIDAY-OCT2",
            split="held_out",
            structure_regime="irregular",
            seed=HELD_OUT_SEED + 5,
            termsheet=_base_ts(
                instrument_id="HELD-IRR-03",
                currency="INR",
                coupon_rate="0.09375",
                freq=2,
                issue_date="2025-10-02",
                accrual_start_date="2025-10-02",
                maturity_date="2030-10-02",
                roll_convention="DAY_02",
                eom=False,
                stub_rule="NONE",
                first_coupon_date=None,
                last_coupon_date=None,
                bdc=BusinessDayConvention.FOLLOWING.value,
                calendar_id="EXAMPLE_INR_CALENDAR",
                day_count=DayCountConvention.ACT_ACT_ISDA.value,
                settlement_date=None,
                trade_date="2027-01-25",
                settlement_lag=2,
                settlement_cal="EXAMPLE_INR_CALENDAR",
                source_tag="held_out_split",
            ),
            baseline_yield=Decimal("0.0910"),
            quantity_grid_step=Decimal("0.25"),
            order_count=20,
        ),
    )


def apply_perturbation(
    base_termsheet: dict[str, object], perturbation_id: str
) -> dict[str, object]:
    """Return a deep-copied term sheet mutated by the named single/factorial perturbation."""
    ts = deepcopy(base_termsheet)
    sched = dict(ts["schedule"])  # type: ignore[call-overload]
    yc = dict(ts["yield_convention"])  # type: ignore[call-overload]
    settle = dict(ts["settlement"])  # type: ignore[call-overload]

    if perturbation_id in {"dc_act365f", "fact_dc_plus_bdc", "fact_dc_plus_freq"}:
        dc = (
            DayCountConvention.ACT_365F.value
            if perturbation_id == "dc_act365f"
            else DayCountConvention.ACT_360.value
            if perturbation_id == "fact_dc_plus_bdc"
            else DayCountConvention.THIRTY_E_360_EURO.value
        )
        ts["accrual_day_count"] = dc
        yc["time_basis"] = dc
    if perturbation_id in {"dc_act360", "fact_triple_misconfig"}:
        ts["accrual_day_count"] = DayCountConvention.ACT_360.value
        yc["time_basis"] = DayCountConvention.ACT_360.value
    if perturbation_id == "dc_30e360":
        ts["accrual_day_count"] = DayCountConvention.THIRTY_E_360_EURO.value
        yc["time_basis"] = DayCountConvention.THIRTY_E_360_EURO.value

    if perturbation_id in {"bdc_unadjusted", "fact_dc_plus_bdc", "fact_triple_misconfig"}:
        sched["business_day_convention"] = BusinessDayConvention.UNADJUSTED.value

    if perturbation_id in {"freq_annual", "fact_dc_plus_freq", "fact_triple_misconfig"}:
        yc["compounding_frequency_per_year"] = 1

    if perturbation_id == "eom_flip":
        sched["end_of_month"] = not bool(sched["end_of_month"])

    if perturbation_id == "stub_drop":
        sched["stub_rule"] = StubRule.NONE.value
        ts["first_coupon_date"] = None
        ts["last_coupon_date"] = None

    if perturbation_id == "settle_direct_t0" and settle.get("trade_date") is not None:
        settle["settlement_date"] = settle["trade_date"]
        settle["settlement_lag_business_days"] = None
        settle["settlement_calendar_id"] = None

    ts["schedule"] = sched
    ts["yield_convention"] = yc
    ts["settlement"] = settle
    return ts
