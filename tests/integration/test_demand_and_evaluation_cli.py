"""End-to-end integration tests for demand CLI subcommands, fixtures, and `evaluate`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from indenture.cli import main


@pytest.mark.integration
def test_fixtures_and_demand_cli_round_trip(
    repo_root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """All committed fixtures validate, price, replay, batch, and run both demand CLI modes."""
    fixtures = repo_root / "fixtures"
    ts_path = fixtures / "bonds" / "regular_usd_5y.json"
    mkt_path = fixtures / "market" / "regular_usd_yield.json"
    pol_path = fixtures / "policy" / "explicit_market_policy.json"
    batch_path = fixtures / "batch" / "sample_batch.json"
    obs_path = fixtures / "demand" / "observed_sample.json"
    ob_path = fixtures / "demand" / "orderbook_sample.json"

    receipt_out = tmp_path / "fixture_receipt.json"
    assert main(["validate", "--termsheet", str(ts_path)]) == 0
    capsys.readouterr()

    assert (
        main(
            [
                "price",
                "--termsheet",
                str(ts_path),
                "--market",
                str(mkt_path),
                "--as-of",
                "2026-03-10T10:30:00+00:00",
                "--policy",
                str(pol_path),
                "--include-arsc",
                "--include-risk",
                "--out",
                str(receipt_out),
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert main(["verify", "--receipt", str(receipt_out)]) == 0
    capsys.readouterr()

    assert main(["batch", "--manifest", str(batch_path), "--mode", "SEQUENTIAL"]) == 0
    batch_out = json.loads(capsys.readouterr().out)
    assert batch_out["succeeded_count"] == 3
    assert batch_out["failed_count"] == 0

    obs_out_file = tmp_path / "obs_out.json"
    assert main(["demand", "observed", "--input", str(obs_path), "--out", str(obs_out_file)]) == 0
    obs_payload = json.loads(capsys.readouterr().out)
    assert obs_payload["status"] == "VALID"
    assert obs_payload["estimation_mode"] == "OBSERVED_PRICE_QUANTITY"
    assert obs_payload["data_provenance"] == "SYNTHETIC_EXPERIMENT"
    assert obs_out_file.is_file()

    ob_out_file = tmp_path / "ob_out.json"
    assert (
        main(
            [
                "demand",
                "orderbook",
                "--termsheet",
                str(ts_path),
                "--input",
                str(ob_path),
                "--out",
                str(ob_out_file),
            ]
        )
        == 0
    )
    ob_payload = json.loads(capsys.readouterr().out)
    assert ob_payload["status"] == "VALID"
    assert ob_payload["estimation_mode"] == "ORDERBOOK_IMPLIED"
    assert ob_payload["data_provenance"] == "SYNTHETIC_EXPERIMENT"
    assert ob_payload["auction"]["clearing_price_per_100"] is not None
    assert ob_out_file.is_file()


@pytest.mark.integration
def test_cli_evaluate_showcase_meets_prd_13_checks_and_180s_sla(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`indenture evaluate` satisfies every PRD §12.3 offline verification check."""
    out_file = tmp_path / "eval_summary.json"
    exit_code = main(["evaluate", "--out", str(out_file)])
    payload = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert payload["status"] == "PASS"
    assert payload["offline_mode"] is True
    assert payload["within_180s_sla"] is True
    assert payload["validated_termsheets_count"] == 20
    assert payload["unique_convention_fingerprints"] == 20
    assert payload["conformance_six_daycounts_ok"] is True
    assert payload["arsc_midpoint_unresolved_and_tie_break_ok"] is True
    assert payload["receipt_replay_verified_outcome"] == "VERIFIED"
    assert payload["tampered_receipt_outcome"] == "MISMATCH"
    assert payload["inv11_seq_vs_pool_parity_20_items"] is True
    assert payload["demand_observed_synthetic"]["estimation_mode"] == "OBSERVED_PRICE_QUANTITY"
    assert payload["demand_orderbook_synthetic"]["estimation_mode"] == "ORDERBOOK_IMPLIED"
    assert out_file.is_file()


@pytest.mark.integration
def test_demand_and_evaluate_cli_handle_two_point_as_of_and_reject_symlinks(
    repo_root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Two-point arc CLI, --as-of order filtering, bad inputs, and --out symlinks behave cleanly."""
    fixtures = repo_root / "fixtures"
    ts_path = fixtures / "bonds" / "regular_usd_5y.json"
    ob_path = fixtures / "demand" / "orderbook_sample.json"
    obs_raw = json.loads((fixtures / "demand" / "observed_sample.json").read_text(encoding="utf-8"))
    two_pt = dict(obs_raw)
    two_pt["observations"] = obs_raw["observations"][:2]
    two_pt_path = tmp_path / "two_point.json"
    two_pt_path.write_text(json.dumps(two_pt), encoding="utf-8")

    assert main(["demand", "observed", "--input", str(two_pt_path)]) == 0
    two_payload = json.loads(capsys.readouterr().out)
    assert two_payload["method"] == "two_point_midpoint_arc"

    # Filtering order book with explicit valid window timestamp succeeds
    assert (
        main(
            [
                "demand",
                "orderbook",
                "--termsheet",
                str(ts_path),
                "--input",
                str(ob_path),
                "--as-of",
                "2026-03-10T10:30:00+00:00",
            ]
        )
        == 0
    )
    capsys.readouterr()

    # Non-overlapping future --as-of filters out expired orders cleanly (0 steps, undersubscribed)
    assert (
        main(
            [
                "demand",
                "orderbook",
                "--termsheet",
                str(ts_path),
                "--input",
                str(ob_path),
                "--as-of",
                "2026-03-11T10:30:00+00:00",
            ]
        )
        == 0
    )
    expired_payload = json.loads(capsys.readouterr().out)
    assert expired_payload["steps_count"] == 0
    assert expired_payload["auction"]["is_undersubscribed"] is True
    assert expired_payload["auction"]["clearing_price_per_100"] is None

    # Naive or malformed --as-of fails with typed ERROR (exit 1)
    assert (
        main(
            [
                "demand",
                "orderbook",
                "--termsheet",
                str(ts_path),
                "--input",
                str(ob_path),
                "--as-of",
                "2026-03-10T10:30:00",
            ]
        )
        == 1
    )
    capsys.readouterr()

    # Symlink --out targets refused cleanly across demand and evaluate subcommands
    protected = tmp_path / "protected.json"
    protected.write_text("safe", encoding="utf-8")
    sym_out = tmp_path / "sym.json"
    sym_out.symlink_to(protected)

    for argv in (
        ["demand", "observed", "--input", str(two_pt_path), "--out", str(sym_out)],
        [
            "demand",
            "orderbook",
            "--termsheet",
            str(ts_path),
            "--input",
            str(ob_path),
            "--out",
            str(sym_out),
        ],
        ["evaluate", "--out", str(sym_out)],
    ):
        assert main(argv) == 1
        capsys.readouterr()
        assert protected.read_text(encoding="utf-8") == "safe"
