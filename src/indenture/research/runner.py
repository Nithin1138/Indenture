"""End-to-end research suite orchestrator, serialization, and report rendering."""

from __future__ import annotations

import platform
import sys
from decimal import Decimal

from indenture.domain.canonical import DEFAULT_ENGINE_VERSION, sha256_canonical_json
from indenture.domain.decimals import canonical_output_decimal_str
from indenture.numerics import DEFAULT_DECIMAL_POLICY, DecimalPolicy
from indenture.research.ablation import run_ablation_study
from indenture.research.arsc_study import run_arsc_study
from indenture.research.c2d import run_c2d_study
from indenture.research.corpus import (
    DEVELOPMENT_SEED,
    HELD_OUT_SEED,
    PERTURBATION_CATALOG,
    RESEARCH_GENERATOR_VERSION,
    build_development_scenarios,
    build_held_out_scenarios,
)
from indenture.research.demand_recovery import run_demand_recovery_study
from indenture.research.models import (
    AblationStudyResult,
    ArscStudyResult,
    C2DStudyResult,
    DemandRecoveryStudyResult,
    HypothesisVerdict,
    ResearchSuiteResult,
)


def _d(val: Decimal | None) -> str | None:
    return canonical_output_decimal_str(val) if val is not None else None


def _verdict_dict(v: HypothesisVerdict) -> dict[str, object]:
    return {
        "caveat_or_null_finding": v.caveat_or_null_finding,
        "evidence_summary": v.evidence_summary,
        "falsified": v.falsified,
        "hypothesis_id": v.hypothesis_id,
        "statement": v.statement,
        "status": v.status,
    }


def _evaluate_h5_verification(
    ablation: AblationStudyResult,
    arsc: ArscStudyResult,
    c2d: C2DStudyResult,
) -> HypothesisVerdict:
    from datetime import date

    from indenture.conventions import DEFAULT_DAY_COUNT_REGISTRY
    from indenture.domain.enums import DayCountConvention
    from indenture.research.corpus import build_development_scenarios

    # Live multi-suite verification probes (differential oracle + day-count + INV-12 + ablation)
    oracle_ok = any(
        r.independent_oracle_dirty_diff is not None
        and r.independent_oracle_dirty_diff <= Decimal("1e-44")
        for r in c2d.records
    )
    isda_cross = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_ACT_ISDA).fraction(
        date(2024, 12, 20), date(2025, 1, 10)
    )
    act365_cross = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_365F).fraction(
        date(2024, 12, 20), date(2025, 1, 10)
    )
    leap_detected = isda_cross.fraction != act365_cross.fraction

    mid_resolved_ok = arsc.boundary_unresolved_detected >= 1 and arsc.zero_under_enclosures
    ablation_map = {r.ablation_id: r.impact_delta for r in ablation.records}
    all_ablations_nonzero = len(ablation_map) == 5 and all(
        delta > Decimal("0") for delta in ablation_map.values()
    )
    dev_count = len(build_development_scenarios())

    ok = oracle_ok and leap_detected and mid_resolved_ok and all_ablations_nonzero
    return HypothesisVerdict(
        hypothesis_id="H5",
        statement=(
            "Combined property, conformance, differential, and invariant suites detect defects "
            "(leap-year ISDA substitution, stub scaling, version bypasses) "
            "missed by naive fixed checks."
        ),
        falsified=not ok,
        status="SUPPORTED" if ok else "FALSIFIED",
        evidence_summary=(
            f"oracle_ok={oracle_ok}, leap_isda_vs_365f_detected={leap_detected}, "
            f"arsc_zero_under_enclosures={arsc.zero_under_enclosures}, "
            f"ablations_detected={len(ablation_map)}/5 (dev_scenarios={dev_count})."
        ),
        caveat_or_null_finding=(
            "Naive non-leap single-year ACT/ACT ISDA checks allow ACT/365F substitution (181/365) "
            "to survive unless cross-year leap vectors are explicitly tested."
        ),
    )


def run_all_research_experiments(
    *,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> ResearchSuiteResult:
    """Execute C2D, ARSC, demand-recovery, and ablation experiments reproducibly."""
    dev_specs = build_development_scenarios()
    held_specs = build_held_out_scenarios()

    config_payload: dict[str, object] = {
        "decimal_policy_prec": policy.prec,
        "decimal_policy_version": policy.policy_version,
        "development_seed": DEVELOPMENT_SEED,
        "generator_version": RESEARCH_GENERATOR_VERSION,
        "held_out_seed": HELD_OUT_SEED,
        "perturbation_ids": [p.perturbation_id for p in PERTURBATION_CATALOG],
        "reference_precision": 600,
    }
    dataset_payload: dict[str, object] = {
        "scenarios": [
            {
                "baseline_yield": canonical_output_decimal_str(s.baseline_yield),
                "order_count": s.order_count,
                "scenario_id": s.scenario_id,
                "seed": s.seed,
                "split": s.split,
                "termsheet": s.termsheet,
            }
            for s in (*dev_specs, *held_specs)
        ]
    }
    config_hash = sha256_canonical_json(config_payload)
    dataset_hash = sha256_canonical_json(dataset_payload)

    c2d_res = run_c2d_study(scenarios=(*dev_specs, *held_specs), policy=policy)
    arsc_res = run_arsc_study(reference_precision=600)
    demand_res = run_demand_recovery_study(policy=policy)
    ablation_res = run_ablation_study(policy=policy)
    h5_verdict = _evaluate_h5_verification(ablation_res, arsc_res, c2d_res)

    return ResearchSuiteResult(
        generator_version=RESEARCH_GENERATOR_VERSION,
        engine_version=DEFAULT_ENGINE_VERSION,
        python_version=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        platform_tag=f"{platform.system()}-{platform.machine()}",
        config_hash=config_hash,
        dataset_hash=dataset_hash,
        c2d_study=c2d_res,
        arsc_study=arsc_res,
        demand_study=demand_res,
        ablation_study=ablation_res,
        h5_verdict=h5_verdict,
    )


def suite_to_canonical_dict(suite: ResearchSuiteResult) -> dict[str, object]:
    """Serialize ResearchSuiteResult deterministically without floats."""
    c2d: C2DStudyResult = suite.c2d_study
    arsc: ArscStudyResult = suite.arsc_study
    dem: DemandRecoveryStudyResult = suite.demand_study
    abl: AblationStudyResult = suite.ablation_study
    return {
        "ablation_records": [
            {
                "ablation_id": r.ablation_id,
                "ablated_value": canonical_output_decimal_str(r.ablated_value),
                "baseline_metric_label": r.baseline_metric_label,
                "baseline_value": canonical_output_decimal_str(r.baseline_value),
                "failure_description": r.failure_description,
                "impact_delta": canonical_output_decimal_str(r.impact_delta),
                "removed_safeguard": r.removed_safeguard,
            }
            for r in abl.records
        ],
        "arsc_study": {
            "boundary_unresolved_detected": arsc.boundary_unresolved_detected,
            "interior_early_exit_rate": canonical_output_decimal_str(arsc.interior_early_exit_rate),
            "median_runtime_ratio_vs_fixed256": canonical_output_decimal_str(
                arsc.median_runtime_ratio_vs_fixed256
            ),
            "prec28_mismatch_count": arsc.prec28_mismatch_count,
            "prec50_mismatch_count": arsc.prec50_mismatch_count,
            "records": [
                {
                    "arsc_clean_width": _d(r.arsc_clean_width),
                    "arsc_runtime_ns": r.arsc_runtime_ns,
                    "arsc_status": r.arsc_status,
                    "case_id": r.case_id,
                    "encloses_600_digit_reference": r.encloses_600_digit_reference,
                    "fixed256_runtime_ns": r.fixed256_runtime_ns,
                    "fixed50_runtime_ns": r.fixed50_runtime_ns,
                    "prec100_rounded_matches_ref": r.prec100_rounded_matches_ref,
                    "prec28_rounded_matches_ref": r.prec28_rounded_matches_ref,
                    "prec50_rounded_matches_ref": r.prec50_rounded_matches_ref,
                    "regime": r.regime,
                    "resolved_precision": r.resolved_precision,
                    "yield_annual": canonical_output_decimal_str(r.yield_annual),
                }
                for r in arsc.records
            ],
            "reference_precision": arsc.reference_precision,
            "total_cases": arsc.total_cases,
            "zero_under_enclosures": arsc.zero_under_enclosures,
        },
        "c2d_study": {
            "dev_seed": c2d.dev_seed,
            "generator_version": c2d.generator_version,
            "held_out_seed": c2d.held_out_seed,
            "records": [
                {
                    "accrued_interest_abs_error": canonical_output_decimal_str(
                        r.accrued_interest_abs_error
                    ),
                    "cash_flow_date_mismatches": r.cash_flow_date_mismatches,
                    "clean_price_abs_error": canonical_output_decimal_str(r.clean_price_abs_error),
                    "clearing_price_delta": _d(r.clearing_price_delta),
                    "clearing_yield_delta_bps": _d(r.clearing_yield_delta_bps),
                    "demand_curve_niad": canonical_output_decimal_str(r.demand_curve_niad),
                    "dirty_price_abs_error": canonical_output_decimal_str(r.dirty_price_abs_error),
                    "dirty_price_error_bps": canonical_output_decimal_str(r.dirty_price_error_bps),
                    "elasticity_abs_delta": _d(r.elasticity_abs_delta),
                    "error_note": r.error_note,
                    "factor_count": r.factor_count,
                    "implied_yield_error_bps": _d(r.implied_yield_error_bps),
                    "independent_oracle_dirty_diff": _d(r.independent_oracle_dirty_diff),
                    "max_reservation_price_displacement": canonical_output_decimal_str(
                        r.max_reservation_price_displacement
                    ),
                    "mean_reservation_price_displacement": canonical_output_decimal_str(
                        r.mean_reservation_price_displacement
                    ),
                    "perturbation_id": r.perturbation_id,
                    "perturbed_terms": list(r.perturbed_terms),
                    "scenario_id": r.scenario_id,
                    "split": r.split,
                    "status": r.status,
                    "step_absorbed_null_demand_shift": r.step_absorbed_null_demand_shift,
                    "structure_regime": r.structure_regime,
                }
                for r in c2d.records
            ],
            "summary": {
                "evaluated_runs": c2d.summary.evaluated_runs,
                "factorial_median_niad": canonical_output_decimal_str(
                    c2d.summary.factorial_median_niad
                ),
                "held_out_median_niad": canonical_output_decimal_str(
                    c2d.summary.held_out_median_niad
                ),
                "irregular_median_dirty_error": canonical_output_decimal_str(
                    c2d.summary.irregular_median_dirty_error
                ),
                "max_clearing_price_delta": canonical_output_decimal_str(
                    c2d.summary.max_clearing_price_delta
                ),
                "max_dirty_price_error_bps": canonical_output_decimal_str(
                    c2d.summary.max_dirty_price_error_bps
                ),
                "max_niad": canonical_output_decimal_str(c2d.summary.max_niad),
                "null_step_absorbed_runs": c2d.summary.null_step_absorbed_runs,
                "regular_median_dirty_error": canonical_output_decimal_str(
                    c2d.summary.regular_median_dirty_error
                ),
                "rejected_perturbation_runs": c2d.summary.rejected_perturbation_runs,
                "single_factor_median_niad": canonical_output_decimal_str(
                    c2d.summary.single_factor_median_niad
                ),
                "total_runs": c2d.summary.total_runs,
            },
        },
        "config_hash": suite.config_hash,
        "dataset_hash": suite.dataset_hash,
        "demand_study": {
            "clean_isoelastic_max_rel_error": canonical_output_decimal_str(
                dem.clean_isoelastic_max_rel_error
            ),
            "monotonic_degradation_observed": dem.monotonic_degradation_observed,
            "records": [
                {
                    "abs_relative_error": canonical_output_decimal_str(r.abs_relative_error),
                    "data_provenance": r.data_provenance,
                    "estimated_elasticity": canonical_output_decimal_str(r.estimated_elasticity),
                    "estimation_mode": r.estimation_mode,
                    "regime_id": r.regime_id,
                    "stress_level": r.stress_level,
                    "true_elasticity": canonical_output_decimal_str(r.true_elasticity),
                }
                for r in dem.records
            ],
            "stress_regime_max_rel_error": canonical_output_decimal_str(
                dem.stress_regime_max_rel_error
            ),
        },
        "engine_version": suite.engine_version,
        "generator_version": suite.generator_version,
        "hypotheses": {
            "H1": _verdict_dict(c2d.h1_verdict),
            "H2": _verdict_dict(c2d.h2_verdict),
            "H3": _verdict_dict(arsc.h3_verdict),
            "H4": _verdict_dict(dem.h4_verdict),
            "H5": _verdict_dict(suite.h5_verdict),
        },
        "platform_tag": suite.platform_tag,
        "python_version": suite.python_version,
    }


def render_markdown_report(suite: ResearchSuiteResult) -> str:
    """Render reproducible Markdown report strictly matching executed metrics."""
    s = suite.c2d_study.summary
    arsc = suite.arsc_study
    dem = suite.demand_study
    verdicts = (
        suite.c2d_study.h1_verdict,
        suite.c2d_study.h2_verdict,
        arsc.h3_verdict,
        dem.h4_verdict,
        suite.h5_verdict,
    )
    lines: list[str] = [
        "# Indenture — Research Experiments & Ablation Results",
        "",
        f"- **Engine Version:** `{suite.engine_version}`",
        f"- **Generator Version:** `{suite.generator_version}` "
        f"(dev seed `{suite.c2d_study.dev_seed}`, held-out seed `{suite.c2d_study.held_out_seed}`)",
        f"- **Environment:** Python `{suite.python_version}` (`{suite.platform_tag}`)",
        f"- **Config Hash:** `{suite.config_hash}`",
        f"- **Dataset Hash:** `{suite.dataset_hash}`",
        "",
        "## 1. Hypotheses Verification Summary (`H1`-`H5`)",
        "",
        "| ID | Status | Evidence Summary | Limitations / Null Qualifications |",
        "|---|---|---|---|",
    ]
    for v in verdicts:
        lines.append(
            f"| `{v.hypothesis_id}` | **{v.status}** | {v.evidence_summary} | "
            f"{v.caveat_or_null_finding} |"
        )

    lines.extend(
        [
            "",
            "## 2. Convention-to-Demand (C2D) Propagation Summary (`RQ1`, `RQ2`)",
            "",
            f"- **Total Perturbation Runs:** `{s.total_runs}` "
            f"(`evaluated={s.evaluated_runs}`, "
            f"`structurally_rejected={s.rejected_perturbation_runs}`, "
            f"`step_absorbed_null_niad={s.null_step_absorbed_runs}`)",
            f"- **Regular Median Dirty Price Error (per 100):** "
            f"`{s.regular_median_dirty_error:.6f}`",
            f"- **Irregular / Boundary Median Dirty Price Error (per 100):** "
            f"`{s.irregular_median_dirty_error:.6f}`",
            f"- **Max Dirty Price Error (bps):** `{s.max_dirty_price_error_bps:.2f}`",
            f"- **Single-Factor Median NIAD:** `{s.single_factor_median_niad:.6f}`",
            f"- **Factorial Median NIAD:** `{s.factorial_median_niad:.6f}`",
            f"- **Held-Out Split Median NIAD:** `{s.held_out_median_niad:.6f}`",
            f"- **Max NIAD / Clearing Price Delta (per 100):** "
            f"`{s.max_niad:.6f}` / `{s.max_clearing_price_delta:.4f}`",
            "",
            "## 3. Adaptive Rounding Stability Certificate (ARSC) Evaluation (`RQ3`)",
            "",
            f"- **Reference Oracle Precision:** `{arsc.reference_precision}` digits",
            f"- **Evaluated Cases:** `{arsc.total_cases}` "
            f"(`zero_under_enclosures={arsc.zero_under_enclosures}`)",
            f"- **Interior Early Exit Rate (`prec=50`):** `{arsc.interior_early_exit_rate:.2%}`",
            f"- **Boundary Unresolved Midpoints Detected:** `{arsc.boundary_unresolved_detected}`",
            f"- **Fixed-Precision Tick Mismatches:** `prec=28` -> "
            f"`{arsc.prec28_mismatch_count}`, `prec=50` -> `{arsc.prec50_mismatch_count}`",
            f"- **Median Wall-Clock Runtime Ratio (`ARSC / fixed prec=256`):** "
            f"`{arsc.median_runtime_ratio_vs_fixed256:.2f}x`",
            "",
            "## 4. Synthetic Demand Estimator Recovery (`RQ4`)",
            "",
            "| Regime ID | Mode | Provenance | True Elasticity | Estimated | "
            "Rel Error / Diff | Stress Level |",
            "|---|---|---|---:|---:|---:|---:|",
        ]
    )
    for dr in dem.records:
        lines.append(
            f"| `{dr.regime_id}` | `{dr.estimation_mode}` | `{dr.data_provenance}` | "
            f"`{dr.true_elasticity:.4f}` | `{dr.estimated_elasticity:.4f}` | "
            f"`{dr.abs_relative_error:.6f}` | `{dr.stress_level}` |"
        )

    lines.extend(
        [
            "",
            "## 5. Component Ablation Matrix (`FR-RES-05`)",
            "",
            "| Ablation ID | Removed Safeguard | Metric | Baseline | Ablated | Delta |",
            "|---|---|---|---:|---:|---:|",
        ]
    )
    for ar in suite.ablation_study.records:
        lines.append(
            f"| `{ar.ablation_id}` | {ar.removed_safeguard} | `{ar.baseline_metric_label}` | "
            f"`{ar.baseline_value:.6f}` | `{ar.ablated_value:.6f}` | `{ar.impact_delta:.6f}` |"
        )

    lines.append("")
    return "\n".join(lines)
