"""Immutable data models for reproducible C2D, ARSC, demand, and ablation research."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class ResearchScenarioSpec:
    """Single deterministic bond & market scenario belonging to dev or held-out split."""

    scenario_id: str
    split: str  # "development" | "held_out"
    structure_regime: str  # "regular" | "irregular"
    seed: int
    termsheet: dict[str, object]
    baseline_yield: Decimal
    quantity_grid_step: Decimal
    order_count: int


@dataclass(frozen=True, slots=True)
class HypothesisVerdict:
    """Explicit falsification-criteria evaluation for one research hypothesis (H1..H5)."""

    hypothesis_id: str
    statement: str
    falsified: bool
    status: str  # "SUPPORTED" | "QUALIFIED" | "FALSIFIED"
    evidence_summary: str
    caveat_or_null_finding: str


@dataclass(frozen=True, slots=True)
class C2DScenarioRecord:
    """Raw scenario-level Convention-to-Demand perturbation measurement."""

    scenario_id: str
    split: str
    structure_regime: str
    perturbation_id: str
    factor_count: int
    perturbed_terms: tuple[str, ...]
    status: str  # "EVALUATED" | "STRUCTURALLY_REJECTED"
    independent_oracle_dirty_diff: Decimal | None
    cash_flow_date_mismatches: int
    accrued_interest_abs_error: Decimal
    dirty_price_abs_error: Decimal
    clean_price_abs_error: Decimal
    dirty_price_error_bps: Decimal
    implied_yield_error_bps: Decimal | None
    mean_reservation_price_displacement: Decimal
    max_reservation_price_displacement: Decimal
    demand_curve_niad: Decimal
    elasticity_abs_delta: Decimal | None
    clearing_price_delta: Decimal | None
    clearing_yield_delta_bps: Decimal | None
    step_absorbed_null_demand_shift: bool
    error_note: str | None = None


@dataclass(frozen=True, slots=True)
class C2DSummaryMetrics:
    """Aggregate distribution metrics across evaluated C2D scenarios."""

    total_runs: int
    evaluated_runs: int
    rejected_perturbation_runs: int
    null_step_absorbed_runs: int
    regular_median_dirty_error: Decimal
    irregular_median_dirty_error: Decimal
    single_factor_median_niad: Decimal
    factorial_median_niad: Decimal
    held_out_median_niad: Decimal
    max_dirty_price_error_bps: Decimal
    max_niad: Decimal
    max_clearing_price_delta: Decimal


@dataclass(frozen=True, slots=True)
class C2DStudyResult:
    """Complete Convention-to-Demand propagation experiment result (RQ1, RQ2, H1, H2)."""

    generator_version: str
    dev_seed: int
    held_out_seed: int
    records: tuple[C2DScenarioRecord, ...]
    summary: C2DSummaryMetrics
    h1_verdict: HypothesisVerdict
    h2_verdict: HypothesisVerdict


@dataclass(frozen=True, slots=True)
class ArscScenarioRecord:
    """Single ARSC vs fixed-precision comparison against a >= 512-digit reference."""

    case_id: str
    regime: str  # "interior" | "boundary_unresolved" | "boundary_tie_break"
    yield_annual: Decimal
    arsc_status: str
    resolved_precision: int | None
    encloses_600_digit_reference: bool
    prec28_rounded_matches_ref: bool
    prec50_rounded_matches_ref: bool
    prec100_rounded_matches_ref: bool
    arsc_clean_width: Decimal | None
    arsc_runtime_ns: int
    fixed50_runtime_ns: int
    fixed256_runtime_ns: int


@dataclass(frozen=True, slots=True)
class ArscStudyResult:
    """Aggregate Adaptive Rounding Stability Certificate evaluation (RQ3, H3)."""

    reference_precision: int
    records: tuple[ArscScenarioRecord, ...]
    total_cases: int
    zero_under_enclosures: bool
    interior_early_exit_rate: Decimal
    boundary_unresolved_detected: int
    prec28_mismatch_count: int
    prec50_mismatch_count: int
    median_runtime_ratio_vs_fixed256: Decimal
    h3_verdict: HypothesisVerdict


@dataclass(frozen=True, slots=True)
class DemandRecoveryRecord:
    """Single synthetic demand parameter recovery benchmark outcome."""

    regime_id: str
    estimation_mode: str
    data_provenance: str
    true_elasticity: Decimal
    estimated_elasticity: Decimal
    abs_relative_error: Decimal
    stress_level: int  # 0=clean, 1=rounded/sparse, 2=concentrated_stress


@dataclass(frozen=True, slots=True)
class DemandRecoveryStudyResult:
    """Aggregate demand recovery comparison across clean and stress regimes (RQ4, H4)."""

    records: tuple[DemandRecoveryRecord, ...]
    clean_isoelastic_max_rel_error: Decimal
    stress_regime_max_rel_error: Decimal
    monotonic_degradation_observed: bool
    h4_verdict: HypothesisVerdict


@dataclass(frozen=True, slots=True)
class AblationRecord:
    """Impact measured when removing a single architectural or numerical safeguard."""

    ablation_id: str
    removed_safeguard: str
    baseline_metric_label: str
    baseline_value: Decimal
    ablated_value: Decimal
    impact_delta: Decimal
    failure_description: str


@dataclass(frozen=True, slots=True)
class AblationStudyResult:
    """Complete component ablation matrix (FR-RES-05)."""

    records: tuple[AblationRecord, ...]


@dataclass(frozen=True, slots=True)
class ResearchSuiteResult:
    """Top-level reproducible research bundle with provenance, hashes, and reports."""

    generator_version: str
    engine_version: str
    python_version: str
    platform_tag: str
    config_hash: str
    dataset_hash: str
    c2d_study: C2DStudyResult
    arsc_study: ArscStudyResult
    demand_study: DemandRecoveryStudyResult
    ablation_study: AblationStudyResult
    h5_verdict: HypothesisVerdict
