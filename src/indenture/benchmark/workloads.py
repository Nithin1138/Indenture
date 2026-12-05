"""Deterministic representative single and batch workloads for benchmarking."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from indenture.batch import BatchItemSpec
from indenture.domain.enums import MarketDataType
from indenture.marketdata import MarketQualityPolicy, market_quality_policy_to_dict
from indenture.numerics import DEFAULT_DECIMAL_POLICY

BENCHMARK_SCHEMA_VERSION = "1.0"
BENCHMARK_SEED = 20261205
BENCHMARK_AS_OF_ISO = "2026-03-10T10:30:00+00:00"


@dataclass(frozen=True, slots=True)
class BenchmarkWorkloadSpec:
    """Named single-instrument benchmark workload definition."""

    workload_id: str
    label: str
    termsheet: dict[str, Any]
    market_observation: dict[str, Any]
    quality_policy: dict[str, Any]


def build_benchmark_quality_policy() -> dict[str, Any]:
    """Return an explicit zero-hidden-default quality policy for benchmark runs."""
    return {
        "policy_id": "BENCH_POLICY",
        "policy_version": "1.0",
        "instrument_profile": "benchmark_fixed_income",
        "max_clock_skew_seconds": 5,
        "require_policy_metadata_match": True,
        "allow_exact_duplicate_dedup": True,
        "allow_warn_outcomes": True,
        "rules_by_type": {
            "YIELD": {
                "warn_max_age_seconds": 120,
                "reject_max_age_seconds": 600,
                "allowed_units": ["DECIMAL_ANNUAL_YIELD"],
                "warn_min_value": "-0.05",
                "warn_max_value": "0.25",
                "reject_min_value": "-0.15",
                "reject_max_value": "0.50",
                "max_abs_deviation_from_peer_median": "0.05",
            },
            "CLEAN_PRICE": {
                "warn_max_age_seconds": 120,
                "reject_max_age_seconds": 600,
                "allowed_units": ["PER_100_FACE"],
                "warn_min_value": "10",
                "warn_max_value": "250",
                "reject_min_value": "0.0001",
                "reject_max_value": "1000",
                "max_abs_deviation_from_peer_median": "10",
            },
            "DIRTY_PRICE": {
                "warn_max_age_seconds": 120,
                "reject_max_age_seconds": 600,
                "allowed_units": ["PER_100_FACE"],
                "warn_min_value": "10",
                "warn_max_value": "250",
                "reject_min_value": "0.0001",
                "reject_max_value": "1000",
                "max_abs_deviation_from_peer_median": "10",
            },
        },
    }


def _obs(
    *,
    obs_id: str,
    instrument_id: str,
    currency: str,
    yield_value: str,
) -> dict[str, Any]:
    return {
        "snapshot_schema_version": "1.0",
        "snapshot_id": obs_id,
        "instrument_id": instrument_id,
        "observed_at": "2026-03-10T10:29:45+00:00",
        "received_at": "2026-03-10T10:29:50+00:00",
        "data_type": "YIELD",
        "value": yield_value,
        "unit": "DECIMAL_ANNUAL_YIELD",
        "currency": currency,
        "source": "BENCHMARK_SYNTH_FEED",
        "quality_metadata": {
            "is_synthetic": True,
            "quality_policy_id": "BENCH_POLICY",
            "quality_policy_version": "1.0",
        },
    }


def build_single_workloads() -> tuple[BenchmarkWorkloadSpec, ...]:
    """Return representative regular, irregular-stub, EOM-leap, neg-yield, and ICMA bonds."""
    policy = build_benchmark_quality_policy()

    def _prov(ref: str) -> dict[str, Any]:
        return {
            "term_sheet_source": "benchmark_fixture_corpus",
            "source_reference": f"benchmark/{ref}.json",
        }

    reg_ts: dict[str, Any] = {
        "schema_version": "1.0",
        "instrument_id": "BENCH-REG-USD-5Y",
        "instrument_type": "FIXED_RATE_BULLET",
        "currency": "USD",
        "face_value_per_unit": "1000.00",
        "coupon_rate": "0.0550",
        "coupon_frequency_per_year": 2,
        "issue_date": "2025-01-15",
        "accrual_start_date": "2025-01-15",
        "first_coupon_date": None,
        "last_coupon_date": None,
        "maturity_date": "2030-01-15",
        "accrual_day_count": "30_360_US_NASD",
        "schedule": {
            "calendar_id": "WEEKEND_ONLY",
            "calendar_version": "2026.1",
            "business_day_convention": "UNADJUSTED",
            "roll_convention": "DAY_15",
            "end_of_month": False,
            "generation_direction": "BACKWARD",
            "stub_rule": "NONE",
        },
        "settlement": {
            "trade_date": None,
            "settlement_date": "2026-03-10",
            "settlement_lag_business_days": None,
            "settlement_calendar_id": None,
        },
        "yield_convention": {
            "method": "NOMINAL_PERIODIC",
            "compounding_frequency_per_year": 2,
            "time_basis": "30_360_US_NASD",
        },
        "quote": {
            "basis": "PER_100_FACE",
            "tick": "0.0001",
            "rounding_mode": "ROUND_HALF_EVEN",
        },
        "provenance": _prov("BENCH-REG-USD-5Y"),
    }

    stub_ts: dict[str, Any] = {
        "schema_version": "1.0",
        "instrument_id": "BENCH-STUB-INR-6Y",
        "instrument_type": "FIXED_RATE_BULLET",
        "currency": "INR",
        "face_value_per_unit": "100.00",
        "coupon_rate": "0.0725",
        "coupon_frequency_per_year": 2,
        "issue_date": "2025-04-15",
        "accrual_start_date": "2025-04-15",
        "first_coupon_date": "2025-07-15",
        "last_coupon_date": None,
        "maturity_date": "2031-07-15",
        "accrual_day_count": "ACT_365F",
        "schedule": {
            "calendar_id": "EXAMPLE_INR_CALENDAR",
            "calendar_version": "2026.1",
            "business_day_convention": "FOLLOWING",
            "roll_convention": "DAY_15",
            "end_of_month": False,
            "generation_direction": "BACKWARD",
            "stub_rule": "SHORT_INITIAL",
        },
        "settlement": {
            "trade_date": "2026-03-09",
            "settlement_date": None,
            "settlement_lag_business_days": 1,
            "settlement_calendar_id": "EXAMPLE_INR_CALENDAR",
        },
        "yield_convention": {
            "method": "NOMINAL_PERIODIC",
            "compounding_frequency_per_year": 2,
            "time_basis": "ACT_365F",
        },
        "quote": {
            "basis": "PER_100_FACE",
            "tick": "0.0001",
            "rounding_mode": "ROUND_HALF_EVEN",
        },
        "provenance": _prov("BENCH-STUB-INR-6Y"),
    }

    leap_ts: dict[str, Any] = {
        "schema_version": "1.0",
        "instrument_id": "BENCH-LEAP-EOM-USD",
        "instrument_type": "FIXED_RATE_BULLET",
        "currency": "USD",
        "face_value_per_unit": "1000.00",
        "coupon_rate": "0.0600",
        "coupon_frequency_per_year": 4,
        "issue_date": "2024-02-29",
        "accrual_start_date": "2024-02-29",
        "first_coupon_date": None,
        "last_coupon_date": None,
        "maturity_date": "2029-02-28",
        "accrual_day_count": "ACT_ACT_ISDA",
        "schedule": {
            "calendar_id": "WEEKEND_ONLY",
            "calendar_version": "2026.1",
            "business_day_convention": "MODIFIED_FOLLOWING",
            "roll_convention": "EOM",
            "end_of_month": True,
            "generation_direction": "BACKWARD",
            "stub_rule": "NONE",
        },
        "settlement": {
            "trade_date": "2026-03-06",
            "settlement_date": None,
            "settlement_lag_business_days": 2,
            "settlement_calendar_id": "WEEKEND_ONLY",
        },
        "yield_convention": {
            "method": "NOMINAL_PERIODIC",
            "compounding_frequency_per_year": 4,
            "time_basis": "ACT_ACT_ISDA",
        },
        "quote": {
            "basis": "PER_100_FACE",
            "tick": "0.0001",
            "rounding_mode": "ROUND_HALF_EVEN",
        },
        "provenance": _prov("BENCH-LEAP-EOM-USD"),
    }

    neg_yield_ts = dict(reg_ts)
    neg_yield_ts["instrument_id"] = "BENCH-NEG-YIELD-EUR"
    neg_yield_ts["currency"] = "EUR"
    neg_yield_ts["provenance"] = _prov("BENCH-NEG-YIELD-EUR")

    icma_ts: dict[str, Any] = {
        "schema_version": "1.0",
        "instrument_id": "BENCH-ICMA-EUR-7Y",
        "instrument_type": "FIXED_RATE_BULLET",
        "currency": "EUR",
        "face_value_per_unit": "1000.00",
        "coupon_rate": "0.0325",
        "coupon_frequency_per_year": 1,
        "issue_date": "2024-05-31",
        "accrual_start_date": "2024-05-31",
        "first_coupon_date": None,
        "last_coupon_date": None,
        "maturity_date": "2031-05-31",
        "accrual_day_count": "ACT_ACT_ICMA",
        "schedule": {
            "calendar_id": "WEEKEND_ONLY",
            "calendar_version": "2026.1",
            "business_day_convention": "MODIFIED_FOLLOWING",
            "roll_convention": "EOM",
            "end_of_month": True,
            "generation_direction": "BACKWARD",
            "stub_rule": "NONE",
        },
        "settlement": {
            "trade_date": None,
            "settlement_date": "2026-03-10",
            "settlement_lag_business_days": None,
            "settlement_calendar_id": None,
        },
        "yield_convention": {
            "method": "NOMINAL_PERIODIC",
            "compounding_frequency_per_year": 1,
            "time_basis": "ACT_ACT_ICMA",
        },
        "quote": {
            "basis": "PER_100_FACE",
            "tick": "0.0001",
            "rounding_mode": "ROUND_HALF_EVEN",
        },
        "provenance": _prov("BENCH-ICMA-EUR-7Y"),
    }

    return (
        BenchmarkWorkloadSpec(
            workload_id="single_regular_bullet",
            label="5Y USD 30/360 Regular Semi-Annual",
            termsheet=reg_ts,
            market_observation=_obs(
                obs_id="OBS-BENCH-REG",
                instrument_id="BENCH-REG-USD-5Y",
                currency="USD",
                yield_value="0.0525",
            ),
            quality_policy=policy,
        ),
        BenchmarkWorkloadSpec(
            workload_id="single_irregular_stub",
            label="6Y INR ACT/365F SHORT_INITIAL + T+1 Holiday Lag",
            termsheet=stub_ts,
            market_observation=_obs(
                obs_id="OBS-BENCH-STUB",
                instrument_id="BENCH-STUB-INR-6Y",
                currency="INR",
                yield_value="0.0710",
            ),
            quality_policy=policy,
        ),
        BenchmarkWorkloadSpec(
            workload_id="single_eom_leap",
            label="5Y USD ACT/ACT ISDA EOM Leap Quarterly",
            termsheet=leap_ts,
            market_observation=_obs(
                obs_id="OBS-BENCH-LEAP",
                instrument_id="BENCH-LEAP-EOM-USD",
                currency="USD",
                yield_value="0.0585",
            ),
            quality_policy=policy,
        ),
        BenchmarkWorkloadSpec(
            workload_id="single_negative_yield",
            label="5Y EUR Negative Yield (-50 bps)",
            termsheet=neg_yield_ts,
            market_observation=_obs(
                obs_id="OBS-BENCH-NEG",
                instrument_id="BENCH-NEG-YIELD-EUR",
                currency="EUR",
                yield_value="-0.0050",
            ),
            quality_policy=policy,
        ),
        BenchmarkWorkloadSpec(
            workload_id="single_icma_eom",
            label="7Y EUR ACT/ACT ICMA Annual EOM",
            termsheet=icma_ts,
            market_observation=_obs(
                obs_id="OBS-BENCH-ICMA",
                instrument_id="BENCH-ICMA-EUR-7Y",
                currency="EUR",
                yield_value="0.0340",
            ),
            quality_policy=policy,
        ),
    )


def build_mixed_batch_items(
    count: int,
    *,
    include_arsc: bool = False,
    include_risk: bool = False,
    emit_receipt: bool = True,
) -> tuple[BatchItemSpec, ...]:
    """Generate deterministic mixed batch requests cycling through all 5 bond archetypes."""
    workloads = build_single_workloads()
    items: list[BatchItemSpec] = []
    for idx in range(count):
        base = workloads[idx % len(workloads)]
        items.append(
            BatchItemSpec(
                item_id=f"BENCH-ITEM-{idx:06d}",
                termsheet=base.termsheet,
                observations=(base.market_observation,),
                as_of=BENCHMARK_AS_OF_ISO,
                quality_policy=base.quality_policy,
                target_data_type=MarketDataType.YIELD,
                include_arsc=include_arsc,
                include_risk=include_risk,
                emit_receipt=emit_receipt,
                policy=DEFAULT_DECIMAL_POLICY,
            )
        )
    return tuple(items)


def to_batch_manifest_dict(items: tuple[BatchItemSpec, ...], batch_id: str) -> dict[str, object]:
    """Convert typed batch specs back to a raw JSON manifest dictionary."""
    serialized_items: list[dict[str, object]] = []
    for item in items:
        as_of_str = item.as_of if isinstance(item.as_of, str) else item.as_of.isoformat()
        obs: Mapping[str, Any] = item.observations[0]
        serialized_items.append(
            {
                "item_id": item.item_id,
                "termsheet": dict(item.termsheet),
                "market": dict(obs),
                "as_of": as_of_str,
                "quality_policy": (
                    market_quality_policy_to_dict(item.quality_policy)
                    if isinstance(item.quality_policy, MarketQualityPolicy)
                    else dict(item.quality_policy)
                ),
                "target_data_type": (
                    item.target_data_type.value if item.target_data_type is not None else None
                ),
                "include_arsc": item.include_arsc,
                "include_risk": item.include_risk,
                "emit_receipt": item.emit_receipt,
            }
        )
    return {
        "manifest_version": "1.0",
        "batch_id": batch_id,
        "items": serialized_items,
    }
