"""Reproducible C2D, ARSC, demand-recovery, and safeguard ablation research suite."""

from __future__ import annotations

from indenture.research.ablation import run_ablation_study
from indenture.research.arsc_study import run_arsc_study
from indenture.research.c2d import run_c2d_study
from indenture.research.corpus import (
    DEVELOPMENT_SEED,
    HELD_OUT_SEED,
    PERTURBATION_CATALOG,
    RESEARCH_GENERATOR_VERSION,
    PerturbationSpec,
    apply_perturbation,
    build_development_scenarios,
    build_held_out_scenarios,
)
from indenture.research.demand_recovery import run_demand_recovery_study
from indenture.research.ground_truth import independent_analytic_dirty_price_per_100
from indenture.research.models import (
    AblationRecord,
    AblationStudyResult,
    ArscScenarioRecord,
    ArscStudyResult,
    C2DScenarioRecord,
    C2DStudyResult,
    C2DSummaryMetrics,
    DemandRecoveryRecord,
    DemandRecoveryStudyResult,
    HypothesisVerdict,
    ResearchScenarioSpec,
    ResearchSuiteResult,
)
from indenture.research.runner import (
    render_markdown_report,
    run_all_research_experiments,
    suite_to_canonical_dict,
)

__all__ = [
    "DEVELOPMENT_SEED",
    "HELD_OUT_SEED",
    "PERTURBATION_CATALOG",
    "RESEARCH_GENERATOR_VERSION",
    "AblationRecord",
    "AblationStudyResult",
    "ArscScenarioRecord",
    "ArscStudyResult",
    "C2DScenarioRecord",
    "C2DStudyResult",
    "C2DSummaryMetrics",
    "DemandRecoveryRecord",
    "DemandRecoveryStudyResult",
    "HypothesisVerdict",
    "PerturbationSpec",
    "ResearchScenarioSpec",
    "ResearchSuiteResult",
    "apply_perturbation",
    "build_development_scenarios",
    "build_held_out_scenarios",
    "independent_analytic_dirty_price_per_100",
    "render_markdown_report",
    "run_ablation_study",
    "run_all_research_experiments",
    "run_arsc_study",
    "run_c2d_study",
    "run_demand_recovery_study",
    "suite_to_canonical_dict",
]
