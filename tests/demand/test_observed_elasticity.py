"""Unit and synthetic-recovery tests for observed demand elasticity estimators (FR-DEM-01..03)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Context, Decimal, Inexact, localcontext

import pytest

from indenture.demand import (
    LOG_LOG_CAVEATS,
    ObservedDataPoint,
    ObservedDemandManifest,
    SamePriceAggregationMode,
    estimate_log_log_elasticity,
    estimate_two_point_arc_elasticity,
    generate_isoelastic_observed_demand,
)
from indenture.domain import (
    DataProvenance,
    DemandEstimationMode,
    ErrorCode,
    IndentureError,
    ObservationType,
    PriceBasis,
)
from indenture.numerics import DecimalPolicy, build_decimal_context
from indenture.schema import parse_observed_demand, parse_orderbook_demand

_T0 = datetime(2026, 12, 4, 10, 0, 0, tzinfo=UTC)
_CHECK_CTX = build_decimal_context()


@pytest.mark.demand
def test_worked_example_4_two_point_arc_and_comparability_guards() -> None:
    """Worked Example 4 observed arc formula plus unit, comparability, and degenerate guards."""
    raw = {
        "schema_version": "1.0",
        "instrument_id": "PB-GOV-001",
        "estimation_mode": "OBSERVED_PRICE_QUANTITY",
        "data_provenance": "EMPIRICAL",
        "price_basis": "DIRTY_PRICE",
        "quantity_unit": "FACE_AMOUNT",
        "observations": [
            {
                "observation_id": "OBS-1",
                "observed_at": "2026-12-04T10:00:00+05:30",
                "price": "99.0",
                "quantity": "1200",
                "observation_type": "SUBMITTED_ORDER",
            },
            {
                "observation_id": "OBS-2",
                "observed_at": "2026-12-04T10:05:00+05:30",
                "price": "101.0",
                "quantity": "1000",
                "observation_type": "SUBMITTED_ORDER",
            },
        ],
    }
    parsed = parse_observed_demand(raw)
    res = estimate_two_point_arc_elasticity(parsed)
    assert res.estimation_mode == DemandEstimationMode.OBSERVED_PRICE_QUANTITY
    assert res.data_provenance == DataProvenance.EMPIRICAL
    assert res.provenance_label == "[EMPIRICAL | OBSERVED_PRICE_QUANTITY]"
    assert res.price_midpoint == Decimal("100")
    assert res.quantity_midpoint == Decimal("1100")
    expected_eps = _CHECK_CTX.divide(Decimal(-100), Decimal(11))
    assert _CHECK_CTX.abs(_CHECK_CTX.subtract(res.signed_elasticity, expected_eps)) <= Decimal(
        "1E-40"
    )
    assert res.abs_elasticity == _CHECK_CTX.abs(res.signed_elasticity)

    # Explicit unit normalization scales quantities consistently without changing elasticity
    scaled = estimate_two_point_arc_elasticity(
        parsed,
        target_quantity_unit="LOTS_1000",
        unit_conversion_factors={"FACE_AMOUNT": "1", "LOTS_1000": "1000"},
    )
    assert scaled.quantity_unit == "LOTS_1000"
    assert scaled.quantity_1 == Decimal("1.2")
    assert scaled.quantity_2 == Decimal("1")
    assert _CHECK_CTX.abs(
        _CHECK_CTX.subtract(scaled.signed_elasticity, res.signed_elasticity)
    ) <= Decimal("1E-40")

    with pytest.raises(IndentureError) as exc_unit:
        estimate_two_point_arc_elasticity(parsed, target_quantity_unit="UNKNOWN_UNIT")
    assert exc_unit.value.details[0].code == ErrorCode.MISSING_CONVENTION_CONTEXT

    # Zero price change & zero mean quantity fail with INSUFFICIENT_DEMAND_DATA
    same_p = ObservedDemandManifest(
        schema_version="1.0",
        instrument_id="PB-GOV-001",
        estimation_mode=DemandEstimationMode.OBSERVED_PRICE_QUANTITY,
        data_provenance=DataProvenance.EMPIRICAL,
        price_basis=PriceBasis.DIRTY_PRICE,
        quantity_unit="FACE_AMOUNT",
        observations=(
            ObservedDataPoint("1", _T0, Decimal("100"), Decimal("500"), ObservationType.INDICATION),
            ObservedDataPoint(
                "2",
                _T0 + timedelta(minutes=1),
                Decimal("100"),
                Decimal("600"),
                ObservationType.INDICATION,
            ),
        ),
    )
    with pytest.raises(IndentureError) as exc_sp:
        estimate_two_point_arc_elasticity(same_p)
    assert exc_sp.value.details[0].code == ErrorCode.INSUFFICIENT_DEMAND_DATA

    zero_q = ObservedDemandManifest(
        schema_version="1.0",
        instrument_id="PB-GOV-001",
        estimation_mode=DemandEstimationMode.OBSERVED_PRICE_QUANTITY,
        data_provenance=DataProvenance.EMPIRICAL,
        price_basis=PriceBasis.DIRTY_PRICE,
        quantity_unit="FACE_AMOUNT",
        observations=(
            ObservedDataPoint("1", _T0, Decimal("99"), Decimal("0"), ObservationType.INDICATION),
            ObservedDataPoint(
                "2",
                _T0 + timedelta(minutes=1),
                Decimal("101"),
                Decimal("0"),
                ObservationType.INDICATION,
            ),
        ),
    )
    with pytest.raises(IndentureError) as exc_zq:
        estimate_two_point_arc_elasticity(zero_q)
    assert exc_zq.value.details[0].code == ErrorCode.INSUFFICIENT_DEMAND_DATA

    # Mixing observation types rejected by default, flagged when overridden
    mixed = ObservedDemandManifest(
        schema_version="1.0",
        instrument_id="PB-GOV-001",
        estimation_mode=DemandEstimationMode.OBSERVED_PRICE_QUANTITY,
        data_provenance=DataProvenance.EMPIRICAL,
        price_basis=PriceBasis.DIRTY_PRICE,
        quantity_unit="FACE_AMOUNT",
        observations=(
            ObservedDataPoint("1", _T0, Decimal("99"), Decimal("500"), ObservationType.INDICATION),
            ObservedDataPoint(
                "2",
                _T0 + timedelta(minutes=1),
                Decimal("101"),
                Decimal("600"),
                ObservationType.EXECUTED_TRADE_PROXY,
            ),
        ),
    )
    with pytest.raises(IndentureError) as exc_mix:
        estimate_two_point_arc_elasticity(mixed)
    assert exc_mix.value.details[0].code == ErrorCode.INSUFFICIENT_DEMAND_DATA

    mixed_ok = estimate_two_point_arc_elasticity(mixed, allow_mixed_observation_types=True)
    assert any("MIXED_OBSERVATION_TYPES" in w for w in mixed_ok.warnings)
    assert any("POSITIVE_OBSERVED_ELASTICITY" in w for w in mixed_ok.warnings)

    # Reject mode coercion from ORDERBOOK_IMPLIED
    ob = parse_orderbook_demand(
        {
            "schema_version": "1.0",
            "instrument_id": "PB-GOV-001",
            "estimation_mode": "ORDERBOOK_IMPLIED",
            "data_provenance": "SYNTHETIC_EXPERIMENT",
            "price_basis": "DIRTY_PRICE",
            "quantity_unit": "FACE_AMOUNT",
            "orders": [
                {
                    "order_id": "O-1",
                    "instrument_id": "PB-GOV-001",
                    "quantity": "100",
                    "quantity_unit": "FACE_AMOUNT",
                    "limit_type": "MAXIMUM_PRICE",
                    "limit_value": "100",
                    "valid_from": "2026-12-04T10:00:00Z",
                    "valid_until": "2026-12-04T11:00:00Z",
                    "source_type": "SYNTH",
                }
            ],
        }
    )
    with pytest.raises(IndentureError) as exc_mode:
        estimate_two_point_arc_elasticity(ob)  # type: ignore[arg-type]
    assert exc_mode.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE


@pytest.mark.demand
def test_log_log_ols_recovery_gates_aggregation_and_diagnostics() -> None:
    """Test log-log OLS eligibility, parameter recovery, noise recovery, and warnings."""
    # 1. Exact clean noiseless isoelastic recovery (eps = -12.50)
    clean_ds = generate_isoelastic_observed_demand(
        instrument_id="PB-GOV-001",
        seed=7,
        true_scale_a="1000000",
        true_elasticity="-12.50",
        prices=["98.0", "99.0", "100.0", "101.0", "102.0"],
    )
    assert clean_ds.data_provenance == DataProvenance.SYNTHETIC_EXPERIMENT
    assert clean_ds.observed_manifest is not None
    ols_clean = estimate_log_log_elasticity(clean_ds.observed_manifest)
    assert ols_clean.provenance_label == "[SYNTHETIC_EXPERIMENT | OBSERVED_PRICE_QUANTITY]"
    assert _CHECK_CTX.abs(
        _CHECK_CTX.subtract(ols_clean.estimated_elasticity, Decimal("-12.50"))
    ) <= Decimal("1E-35")
    assert _CHECK_CTX.abs(_CHECK_CTX.subtract(ols_clean.r_squared, Decimal("1"))) <= Decimal(
        "1E-35"
    )
    assert ols_clean.caveats == LOG_LOG_CAVEATS
    assert ols_clean.degrees_of_freedom == 3

    # 2. Seeded noisy synthetic recovery checks determinism and finite SE/CI
    noisy_ds1 = generate_isoelastic_observed_demand(
        instrument_id="PB-GOV-001",
        seed=42,
        true_scale_a="500000",
        true_elasticity="-8.0",
        prices=["98.0", "99.0", "99.5", "100.0", "100.5", "101.0", "102.0", "103.0"],
        noise_log_amplitude="0.005",
    )
    noisy_ds2 = generate_isoelastic_observed_demand(
        instrument_id="PB-GOV-001",
        seed=42,
        true_scale_a="500000",
        true_elasticity="-8.0",
        prices=["98.0", "99.0", "99.5", "100.0", "100.5", "101.0", "102.0", "103.0"],
        noise_log_amplitude="0.005",
    )
    assert noisy_ds1 == noisy_ds2
    assert noisy_ds1.observed_manifest is not None
    ols_noisy = estimate_log_log_elasticity(noisy_ds1.observed_manifest)
    assert _CHECK_CTX.abs(
        _CHECK_CTX.subtract(ols_noisy.estimated_elasticity, Decimal("-8.0"))
    ) < Decimal("0.25")
    assert (
        ols_noisy.ci_95_lower_normal
        <= ols_noisy.estimated_elasticity
        <= ols_noisy.ci_95_upper_normal
    )

    # 3. Sample size & distinct price gates + zero-quantity refusal (no offset injection)
    too_few = generate_isoelastic_observed_demand(
        instrument_id="PB-GOV-001",
        seed=1,
        true_scale_a="100",
        true_elasticity="-2",
        prices=["99", "100", "101", "102"],
    )
    assert too_few.observed_manifest is not None
    with pytest.raises(IndentureError) as exc_n:
        estimate_log_log_elasticity(too_few.observed_manifest)
    assert exc_n.value.details[0].code == ErrorCode.INSUFFICIENT_DEMAND_DATA

    few_distinct = ObservedDemandManifest(
        schema_version="1.0",
        instrument_id="PB-GOV-001",
        estimation_mode=DemandEstimationMode.OBSERVED_PRICE_QUANTITY,
        data_provenance=DataProvenance.EMPIRICAL,
        price_basis=PriceBasis.DIRTY_PRICE,
        quantity_unit="FACE_AMOUNT",
        observations=tuple(
            ObservedDataPoint(
                f"P-{i}",
                _T0 + timedelta(minutes=i),
                Decimal("99") if i < 3 else Decimal("101"),
                Decimal("100"),
                ObservationType.SUBMITTED_ORDER,
            )
            for i in range(5)
        ),
    )
    with pytest.raises(IndentureError) as exc_dp:
        estimate_log_log_elasticity(few_distinct)
    assert exc_dp.value.details[0].code == ErrorCode.INSUFFICIENT_DEMAND_DATA

    # Zero-quantity point refused by default, flagged if exclude_non_positive=True
    with_zero = ObservedDemandManifest(
        schema_version="1.0",
        instrument_id="PB-GOV-001",
        estimation_mode=DemandEstimationMode.OBSERVED_PRICE_QUANTITY,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        price_basis=PriceBasis.DIRTY_PRICE,
        quantity_unit="FACE_AMOUNT",
        observations=(
            *clean_ds.observed_manifest.observations,
            ObservedDataPoint(
                "Z-1",
                _T0 + timedelta(minutes=99),
                Decimal("105"),
                Decimal("0"),
                ObservationType.SUBMITTED_ORDER,
            ),
        ),
    )
    with pytest.raises(IndentureError) as exc_zero:
        estimate_log_log_elasticity(with_zero)
    assert exc_zero.value.details[0].code == ErrorCode.INSUFFICIENT_DEMAND_DATA

    ols_excl = estimate_log_log_elasticity(with_zero, exclude_non_positive=True)
    assert ols_excl.excluded_non_positive_count == 1
    assert any("EXCLUDED_NON_POSITIVE_OBSERVATIONS" in w for w in ols_excl.warnings)

    # Constant quantity across 5 distinct prices emits ZERO_QUANTITY_VARIANCE warning and R^2=1
    const_q = generate_isoelastic_observed_demand(
        instrument_id="PB-GOV-001",
        seed=2,
        true_scale_a="500",
        true_elasticity="0",
        prices=["98", "99", "100", "101", "102"],
    )
    assert const_q.observed_manifest is not None
    ols_const = estimate_log_log_elasticity(const_q.observed_manifest)
    assert ols_const.r_squared == Decimal("1")
    assert any("ZERO_QUANTITY_VARIANCE" in w for w in ols_const.warnings)

    # SamePriceAggregationMode collapses repeated price buckets
    repeated = ObservedDemandManifest(
        schema_version="1.0",
        instrument_id="PB-GOV-001",
        estimation_mode=DemandEstimationMode.OBSERVED_PRICE_QUANTITY,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        price_basis=PriceBasis.DIRTY_PRICE,
        quantity_unit="FACE_AMOUNT",
        observations=tuple(
            ObservedDataPoint(
                f"R-{i}",
                _T0 + timedelta(minutes=i),
                Decimal(str(98 + (i % 5))),
                Decimal("500"),
                ObservationType.SUBMITTED_ORDER,
            )
            for i in range(10)
        ),
    )
    ols_sum = estimate_log_log_elasticity(
        repeated, aggregation_mode=SamePriceAggregationMode.SUM_QUANTITIES
    )
    assert ols_sum.sample_size == 5
    assert ols_sum.distinct_price_count == 5

    ols_mean = estimate_log_log_elasticity(
        repeated, aggregation_mode=SamePriceAggregationMode.MEAN_QUANTITY
    )
    assert ols_mean.sample_size == 5

    # Explicit pair_indices selection & n_obs != 2 guard
    pair_res = estimate_two_point_arc_elasticity(repeated, pair_indices=(0, 1))
    assert pair_res.price_1 == Decimal("98")
    with pytest.raises(IndentureError) as exc_len:
        estimate_two_point_arc_elasticity(repeated)
    assert exc_len.value.details[0].code == ErrorCode.INSUFFICIENT_DEMAND_DATA

    # Duplicate observation_id rejected on direct domain manifest
    with pytest.raises(IndentureError) as exc_dup_obs:
        ObservedDemandManifest(
            schema_version="1.0",
            instrument_id="PB-GOV-001",
            estimation_mode=DemandEstimationMode.OBSERVED_PRICE_QUANTITY,
            data_provenance=DataProvenance.EMPIRICAL,
            price_basis=PriceBasis.DIRTY_PRICE,
            quantity_unit="FACE_AMOUNT",
            observations=(
                ObservedDataPoint(
                    "DUP-1", _T0, Decimal("99"), Decimal("100"), ObservationType.INDICATION
                ),
                ObservedDataPoint(
                    "DUP-1",
                    _T0 + timedelta(minutes=1),
                    Decimal("101"),
                    Decimal("90"),
                    ObservationType.INDICATION,
                ),
            ),
        )
    assert exc_dup_obs.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    # prec=80 synthetic recovery & ambient Context(prec=5, traps=[Inexact]) isolation
    hi_pol = DecimalPolicy(prec=80)
    ds80 = generate_isoelastic_observed_demand(
        instrument_id="PB-GOV-001",
        seed=11,
        true_scale_a="100000",
        true_elasticity="-6.5",
        prices=["98", "99", "100", "101", "102"],
        policy=hi_pol,
    )
    assert ds80.observed_manifest is not None
    with localcontext(Context(prec=5, traps=[Inexact])):
        ols80 = estimate_log_log_elasticity(ds80.observed_manifest, policy=hi_pol)
        pair80 = estimate_two_point_arc_elasticity(
            ds80.observed_manifest, pair_indices=(0, 1), policy=hi_pol
        )
    assert _CHECK_CTX.abs(
        _CHECK_CTX.subtract(ols80.estimated_elasticity, Decimal("-6.5"))
    ) <= Decimal("1E-50")
    assert pair80.signed_elasticity < Decimal("0")


@pytest.mark.demand
def test_log_log_ols_student_t_hc3_bootstrap_and_influence_diagnostics() -> None:
    """Verify Student-t CI, HC3 robust SE, pairs bootstrap CI, and Cook's D diagnostics."""
    # 1. Small-sample n=5 (df=3): Student-t critical quantile (~3.182446) strictly exceeds 1.96
    small_ds = generate_isoelastic_observed_demand(
        instrument_id="PB-STAT-1",
        seed=99,
        true_scale_a="100000",
        true_elasticity="-3.0",
        prices=["96", "98", "100", "102", "104"],
        noise_log_amplitude="0.03",
    )
    assert small_ds.observed_manifest is not None
    ols_small = estimate_log_log_elasticity(small_ds.observed_manifest)
    assert ols_small.degrees_of_freedom == 3
    assert _CHECK_CTX.abs(
        _CHECK_CTX.subtract(ols_small.student_t_critical_95, Decimal("3.1824463053"))
    ) < Decimal("1E-8")
    assert any("SMALL_SAMPLE_OLS_WARNING" in w for w in ols_small.warnings)
    assert (ols_small.ci_95_upper_student_t - ols_small.ci_95_lower_student_t) > (
        ols_small.ci_95_upper_normal - ols_small.ci_95_lower_normal
    )
    assert ols_small.elasticity_se_hc3 is not None
    assert ols_small.ci_95_lower_hc3_student_t is not None
    assert ols_small.ci_95_upper_hc3_student_t is not None
    assert ols_small.ci_95_lower_bootstrap is not None
    assert ols_small.ci_95_upper_bootstrap is not None
    assert ols_small.bootstrap_valid_draws >= 900
    assert ols_small == estimate_log_log_elasticity(small_ds.observed_manifest)

    # 2. Sample n >= 15 suppresses SMALL_SAMPLE_OLS_WARNING and detects high-Cook's-D outlier
    large_prices = [str(90 + i) for i in range(15)]
    large_ds = generate_isoelastic_observed_demand(
        instrument_id="PB-STAT-OUTLIER",
        seed=101,
        true_scale_a="1000000",
        true_elasticity="-2.5",
        prices=large_prices,
        noise_log_amplitude="0.01",
    )
    assert large_ds.observed_manifest is not None
    ols_clean_large = estimate_log_log_elasticity(large_ds.observed_manifest)
    assert not any("SMALL_SAMPLE_OLS_WARNING" in w for w in ols_clean_large.warnings)
    assert ols_clean_large.max_cooks_distance < Decimal("1")

    # Inject a single extreme outlier at high leverage edge point (index 14, quantity * 10)
    obs_mod = list(large_ds.observed_manifest.observations)
    outlier = obs_mod[-1]
    obs_mod[-1] = ObservedDataPoint(
        "OUTLIER-14",
        outlier.observed_at,
        outlier.price,
        outlier.quantity * Decimal("10"),
        outlier.observation_type,
    )
    outlier_manifest = ObservedDemandManifest(
        schema_version="1.0",
        instrument_id="PB-STAT-OUTLIER",
        estimation_mode=DemandEstimationMode.OBSERVED_PRICE_QUANTITY,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        price_basis=PriceBasis.DIRTY_PRICE,
        quantity_unit="FACE_AMOUNT",
        observations=tuple(obs_mod),
    )
    ols_out = estimate_log_log_elasticity(outlier_manifest)
    assert ols_out.max_cooks_distance > Decimal("1")
    assert "OUTLIER-14" in ols_out.influential_observation_ids
    assert any("INFLUENTIAL_OBSERVATION_DETECTED" in w for w in ols_out.warnings)
    assert ols_out.elasticity_se_hc3 is not None
    assert ols_out.elasticity_se_hc3 != ols_out.elasticity_standard_error
    assert ols_clean_large.log_price_span > Decimal("0.14")
    assert not any("NARROW_PRICE_DISPERSION_WARNING" in w for w in ols_clean_large.warnings)
    assert not any("UNIDENTIFIED_ELASTICITY_SIGN_WARNING" in w for w in ols_clean_large.warnings)

    # 3. Narrow noisy support (99.5..100.5, noise=0.04) triggers dispersion & sign warnings
    narrow_noisy = generate_isoelastic_observed_demand(
        instrument_id="PB-NARROW-STRESS",
        seed=20261205 + 103,
        true_scale_a="100000000",
        true_elasticity="-2.50",
        prices=["99.50", "99.75", "100.00", "100.25", "100.50"],
        noise_log_amplitude="0.04",
    )
    assert narrow_noisy.observed_manifest is not None
    ols_narrow = estimate_log_log_elasticity(narrow_noisy.observed_manifest)
    assert ols_narrow.log_price_span < Decimal("0.05")
    assert any("NARROW_PRICE_DISPERSION_WARNING" in w for w in ols_narrow.warnings)
    assert any("UNIDENTIFIED_ELASTICITY_SIGN_WARNING" in w for w in ols_narrow.warnings)
