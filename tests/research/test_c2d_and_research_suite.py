"""Reproducible C2D, ARSC, demand-recovery, ablation, and held-out split research tests."""

from __future__ import annotations

import json
from decimal import ROUND_HALF_EVEN, Context, Decimal
from pathlib import Path

import pytest

from indenture.cashflows import generate_cash_flows
from indenture.cli import main
from indenture.compiler import compile_term_sheet
from indenture.conventions import DEFAULT_CALENDAR_REGISTRY
from indenture.pricing import price_bond_from_yield
from indenture.research import (
    DEVELOPMENT_SEED,
    HELD_OUT_SEED,
    PERTURBATION_CATALOG,
    RESEARCH_GENERATOR_VERSION,
    build_development_scenarios,
    build_held_out_scenarios,
    independent_analytic_dirty_price_per_100,
    render_markdown_report,
    run_all_research_experiments,
    suite_to_canonical_dict,
)
from indenture.schedule import compile_schedule


@pytest.mark.research
def test_development_and_held_out_splits_are_disjoint_and_oracle_verified() -> None:
    """FR-RES-02 & FR-RES-06: Splits are disjoint and regular baselines match independent math."""
    dev = build_development_scenarios()
    held = build_held_out_scenarios()
    assert DEVELOPMENT_SEED != HELD_OUT_SEED
    assert {s.scenario_id for s in dev}.isdisjoint({s.scenario_id for s in held})
    assert {str(s.termsheet["instrument_id"]) for s in dev}.isdisjoint(
        {str(s.termsheet["instrument_id"]) for s in held}
    )
    assert all(s.split == "development" for s in dev)
    assert all(s.split == "held_out" for s in held)

    ctx120 = Context(prec=120, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999)
    oracle_verified_count = 0
    for spec in (*dev, *held):
        contract = compile_term_sheet(spec.termsheet).contract
        oracle = independent_analytic_dirty_price_per_100(contract, spec.baseline_yield)
        if oracle is not None:
            cal = DEFAULT_CALENDAR_REGISTRY.get(
                contract.schedule.calendar_id, contract.schedule.calendar_version
            )
            sched = compile_schedule(contract, cal)
            ledger = generate_cash_flows(contract, sched)
            val = price_bond_from_yield(contract, sched, ledger, spec.baseline_yield)
            assert ctx120.abs(ctx120.subtract(val.dirty_price_per_100, oracle)) <= Decimal("1e-44")
            oracle_verified_count += 1
    assert oracle_verified_count >= 4


@pytest.mark.research
def test_research_suite_execution_determinism_and_hypotheses() -> None:
    """Complete C2D, ARSC, demand-recovery, & ablation suite executes cleanly & reproducibly."""
    suite_a = run_all_research_experiments()
    suite_b = run_all_research_experiments()

    assert suite_a.generator_version == RESEARCH_GENERATOR_VERSION
    assert suite_a.config_hash == suite_b.config_hash
    assert suite_a.dataset_hash == suite_b.dataset_hash

    dev = build_development_scenarios()
    held = build_held_out_scenarios()
    expected_runs = (len(dev) + len(held)) * len(PERTURBATION_CATALOG)
    assert suite_a.c2d_study.summary.total_runs == expected_runs
    assert suite_a.c2d_study.summary.evaluated_runs > 0
    assert suite_a.c2d_study.summary.max_dirty_price_error_bps > Decimal("0")
    assert suite_a.c2d_study.summary.max_niad > Decimal("0")
    oracle_diffs = [r.independent_oracle_dirty_diff for r in suite_a.c2d_study.records]
    assert any(diff is not None and diff <= Decimal("1e-44") for diff in oracle_diffs)
    assert any(diff is None for diff in oracle_diffs)

    # Independent ARSC study confirms zero under-enclosures across all evaluated cases
    assert suite_a.arsc_study.zero_under_enclosures is True
    assert suite_a.arsc_study.boundary_unresolved_detected >= 1
    assert not suite_a.arsc_study.h3_verdict.falsified or (
        suite_a.arsc_study.h3_verdict.status in {"QUALIFIED", "FALSIFIED"}
    )

    # Demand recovery confirms <= 5% error only on clean wide books & severe stress failure (>100%)
    assert suite_a.demand_study.clean_isoelastic_max_rel_error <= Decimal("0.05")
    assert suite_a.demand_study.stress_regime_max_rel_error > Decimal("1")
    assert suite_a.demand_study.monotonic_degradation_observed is True
    assert suite_a.demand_study.h4_verdict.status == "PARTIALLY_SUPPORTED"
    assert suite_a.demand_study.h4_verdict.falsified is False

    # Every component ablation measures non-zero safeguard sensitivity
    assert len(suite_a.ablation_study.records) == 5
    assert all(r.impact_delta > Decimal("0") for r in suite_a.ablation_study.records)
    assert suite_a.h5_verdict.status == "SUPPORTED"

    # Canonical serialization and Markdown report render cleanly without floats
    dict_a = suite_to_canonical_dict(suite_a)
    dict_b = suite_to_canonical_dict(suite_b)
    assert dict_a["config_hash"] == dict_b["config_hash"]
    assert dict_a["dataset_hash"] == dict_b["dataset_hash"]
    assert dict_a["c2d_study"] == dict_b["c2d_study"]
    assert dict_a["demand_study"] == dict_b["demand_study"]
    assert dict_a["ablation_records"] == dict_b["ablation_records"]
    report_md = render_markdown_report(suite_a)
    assert "Hypotheses Verification Summary" in report_md
    assert suite_a.config_hash in report_md


@pytest.mark.research
@pytest.mark.integration
def test_cli_research_run_writes_artifacts_and_refuses_symlink_outdir(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`indenture research run --out-dir` writes raw JSON/Markdown and refuses symlinks."""
    out_dir = tmp_path / "research_out"
    exit_ok = main(["research", "run", "--out-dir", str(out_dir)])
    stdout_payload = json.loads(capsys.readouterr().out)
    assert exit_ok == 0
    assert stdout_payload["status"] == "COMPLETED"
    assert (out_dir / "raw_results.json").is_file()
    assert (out_dir / "EXPERIMENT_RESULTS.md").is_file()

    # Refuses symlink directory target cleanly
    target_dir = tmp_path / "real_target"
    target_dir.mkdir()
    link_dir = tmp_path / "sym_out"
    link_dir.symlink_to(target_dir)
    exit_sym = main(["research", "run", "--out-dir", str(link_dir)])
    capsys.readouterr()
    assert exit_sym == 1
    assert not (target_dir / "raw_results.json").exists()

    # Refuses regular file passed as --out-dir cleanly
    file_target = tmp_path / "not_a_dir.txt"
    file_target.write_text("existing", encoding="utf-8")
    exit_file = main(["research", "run", "--out-dir", str(file_target)])
    capsys.readouterr()
    assert exit_file == 1
    assert file_target.read_text(encoding="utf-8") == "existing"

    # Refuses symlinked raw_results.json target inside a valid output directory
    sym_dir = tmp_path / "sym_file_dir"
    sym_dir.mkdir()
    outside_file = tmp_path / "outside.json"
    outside_file.write_text("protected", encoding="utf-8")
    (sym_dir / "raw_results.json").symlink_to(outside_file)
    exit_sym_file = main(["research", "run", "--out-dir", str(sym_dir)])
    capsys.readouterr()
    assert exit_sym_file == 1
    assert outside_file.read_text(encoding="utf-8") == "protected"
