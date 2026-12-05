"""End-to-end CLI integration tests for `price`, `replay`, and `verify`."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from indenture.cli import main
from indenture.domain import DayCountConvention, ReplayOutcome, RoundingMode


def _sample_market_payload(
    instrument_id: str,
    currency: str,
    *,
    policy_id: str = "CLI_POLICY",
    policy_version: str = "1.0",
    data_type: str = "YIELD",
    value: str = "0.0725",
    unit: str = "DECIMAL_ANNUAL_YIELD",
) -> dict[str, Any]:
    return {
        "snapshot_schema_version": "1.0",
        "snapshot_id": "SNAP-CLI-001",
        "instrument_id": instrument_id,
        "observed_at": "2026-02-10T10:29:00+00:00",
        "received_at": "2026-02-10T10:29:30+00:00",
        "data_type": data_type,
        "value": value,
        "unit": unit,
        "currency": currency,
        "source": "CLI_INTEGRATION_FEED",
        "quality_metadata": {
            "is_synthetic": True,
            "quality_policy_id": policy_id,
            "quality_policy_version": policy_version,
        },
    }


def _explicit_policy_payload() -> dict[str, Any]:
    return {
        "policy_id": "CLI_POLICY",
        "policy_version": "1.0",
        "instrument_profile": "fixed_rate_bullet",
        "max_clock_skew_seconds": 0,
        "require_policy_metadata_match": True,
        "allow_exact_duplicate_dedup": True,
        "allow_warn_outcomes": True,
        "rules_by_type": {
            "YIELD": {
                "warn_max_age_seconds": 120,
                "reject_max_age_seconds": 600,
                "allowed_units": ["DECIMAL_ANNUAL_YIELD"],
                "warn_min_value": None,
                "warn_max_value": None,
                "reject_min_value": None,
                "reject_max_value": None,
                "max_abs_deviation_from_peer_median": None,
            }
        },
    }


@pytest.mark.integration
def test_cli_price_replay_verify_roundtrip_and_tamper_rejection(
    tmp_path: Path,
    valid_bullet_termsheet_dict: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """CLI `price`, `replay`, and `verify` emit, replay, and reject tampered receipts cleanly."""
    ts_file = tmp_path / "termsheet.json"
    mkt_file = tmp_path / "market.json"
    receipt_file = tmp_path / "receipt.json"
    replayed_file = tmp_path / "replayed.json"

    ts_file.write_text(json.dumps(valid_bullet_termsheet_dict), encoding="utf-8")
    mkt_file.write_text(
        json.dumps(
            _sample_market_payload(
                valid_bullet_termsheet_dict["instrument_id"],
                valid_bullet_termsheet_dict["currency"],
            )
        ),
        encoding="utf-8",
    )

    # Missing explicit policy is rejected cleanly (no hidden defaults)
    err_code = main(
        [
            "price",
            "--termsheet",
            str(ts_file),
            "--market",
            str(mkt_file),
            "--as-of",
            "2026-02-10T10:30:00+00:00",
        ]
    )
    capsys.readouterr()
    assert err_code == 1

    # Valid `price` invocation writes deterministic canonical receipt
    price_code = main(
        [
            "price",
            "--termsheet",
            str(ts_file),
            "--market",
            str(mkt_file),
            "--as-of",
            "2026-02-10T10:30:00+00:00",
            "--warn-age-seconds",
            "120",
            "--reject-age-seconds",
            "600",
            "--include-arsc",
            "--include-risk",
            "--out",
            str(receipt_file),
        ]
    )
    price_out = json.loads(capsys.readouterr().out)
    assert price_code == 0
    assert receipt_file.is_file()
    stored_digest = price_out["calculation_hash"]
    assert price_out["calculation_payload"]["verification_result"]["status"] == "VERIFIED"

    # `replay` succeeds and outputs VERIFIED
    replay_code = main(
        [
            "replay",
            "--receipt",
            str(receipt_file),
            "--trusted-digest",
            stored_digest,
            "--out",
            str(replayed_file),
        ]
    )
    replay_out = json.loads(capsys.readouterr().out)
    assert replay_code == 0
    assert replay_out["outcome"] == ReplayOutcome.VERIFIED.value
    assert replayed_file.read_text(encoding="utf-8") == receipt_file.read_text(encoding="utf-8")

    # Empty or malformed --trusted-digest is rejected with exit 1 (never bypasses verification)
    empty_dig_code = main(["verify", "--receipt", str(receipt_file), "--trusted-digest", ""])
    capsys.readouterr()
    assert empty_dig_code == 1

    bad_dig_code = main(
        ["replay", "--receipt", str(receipt_file), "--trusted-digest", "not-a-sha256"]
    )
    capsys.readouterr()
    assert bad_dig_code == 1

    # `verify` succeeds
    verify_code = main(
        [
            "verify",
            "--receipt",
            str(receipt_file),
            "--trusted-digest",
            stored_digest,
        ]
    )
    verify_out = json.loads(capsys.readouterr().out)
    assert verify_code == 0
    assert verify_out["outcome"] == ReplayOutcome.VERIFIED.value

    # Tampered receipt exits 1 with MISMATCH and refuses to write --out
    tampered = deepcopy(price_out)
    tampered["calculation_payload"]["canonical_contract"]["coupon_rate"] = "0.0999"
    tampered_file = tmp_path / "tampered.json"
    tampered_out_file = tmp_path / "should_not_exist.json"
    tampered_file.write_text(json.dumps(tampered), encoding="utf-8")
    tamper_code = main(["replay", "--receipt", str(tampered_file), "--out", str(tampered_out_file)])
    tamper_out = json.loads(capsys.readouterr().out)
    assert tamper_code == 1
    assert tamper_out["outcome"] == ReplayOutcome.MISMATCH.value
    assert not tampered_out_file.exists()

    # Incompatible schema version exits 1 with UNSUPPORTED_VERSION
    legacy = deepcopy(price_out)
    legacy["receipt_schema_version"] = "0.9"
    legacy_file = tmp_path / "legacy.json"
    legacy_file.write_text(json.dumps(legacy), encoding="utf-8")
    legacy_code = main(["verify", "--receipt", str(legacy_file)])
    legacy_out = json.loads(capsys.readouterr().out)
    assert legacy_code == 1
    assert legacy_out["outcome"] == ReplayOutcome.UNSUPPORTED_VERSION.value


@pytest.mark.integration
def test_cli_policy_validation_symlinks_and_unresolved_arsc_inv12(
    tmp_path: Path,
    valid_bullet_termsheet_dict: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Strict --policy parsing, symlink --out refusal, and INV-12 unresolved ARSC CLI flow."""
    ts_file = tmp_path / "ts.json"
    mkt_file = tmp_path / "mkt.json"
    pol_file = tmp_path / "policy.json"

    pol = _explicit_policy_payload()
    ts_file.write_text(json.dumps(valid_bullet_termsheet_dict), encoding="utf-8")
    mkt_file.write_text(
        json.dumps(
            _sample_market_payload(
                valid_bullet_termsheet_dict["instrument_id"],
                valid_bullet_termsheet_dict["currency"],
            )
        ),
        encoding="utf-8",
    )
    pol_file.write_text(json.dumps(pol), encoding="utf-8")

    # Explicit --policy succeeds
    ok_code = main(
        [
            "price",
            "--termsheet",
            str(ts_file),
            "--market",
            str(mkt_file),
            "--as-of",
            "2026-02-10T10:30:00+00:00",
            "--policy",
            str(pol_file),
        ]
    )
    capsys.readouterr()
    assert ok_code == 0

    # Mutual exclusion: --policy + --warn-age-seconds rejected
    ambig_code = main(
        [
            "price",
            "--termsheet",
            str(ts_file),
            "--market",
            str(mkt_file),
            "--as-of",
            "2026-02-10T10:30:00+00:00",
            "--policy",
            str(pol_file),
            "--warn-age-seconds",
            "60",
        ]
    )
    capsys.readouterr()
    assert ambig_code == 1

    # String boolean coercion ("false") or missing top-level key rejected in --policy
    bad_pol = deepcopy(pol)
    bad_pol["allow_warn_outcomes"] = "false"
    bad_pol_file = tmp_path / "bad_policy.json"
    bad_pol_file.write_text(json.dumps(bad_pol), encoding="utf-8")
    bad_pol_code = main(
        [
            "price",
            "--termsheet",
            str(ts_file),
            "--market",
            str(mkt_file),
            "--as-of",
            "2026-02-10T10:30:00+00:00",
            "--policy",
            str(bad_pol_file),
        ]
    )
    capsys.readouterr()
    assert bad_pol_code == 1

    # Dangling symlink --out is refused cleanly
    dangling_link = tmp_path / "dangling_out.json"
    dangling_link.symlink_to(tmp_path / "nonexistent_target.json")
    sym_code = main(
        [
            "price",
            "--termsheet",
            str(ts_file),
            "--market",
            str(mkt_file),
            "--as-of",
            "2026-02-10T10:30:00+00:00",
            "--policy",
            str(pol_file),
            "--out",
            str(dangling_link),
        ]
    )
    capsys.readouterr()
    assert sym_code == 1
    assert not (tmp_path / "nonexistent_target.json").exists()

    # Multi-observation snapshot with conflicting policy metadata is rejected in CLI mode
    mixed_mkt = tmp_path / "mixed_mkt.json"
    mixed_mkt.write_text(
        json.dumps(
            {
                "observations": [
                    _sample_market_payload(
                        valid_bullet_termsheet_dict["instrument_id"],
                        valid_bullet_termsheet_dict["currency"],
                        policy_id="POL_A",
                    ),
                    _sample_market_payload(
                        valid_bullet_termsheet_dict["instrument_id"],
                        valid_bullet_termsheet_dict["currency"],
                        policy_id="POL_B",
                    ),
                ]
            }
        ),
        encoding="utf-8",
    )
    mixed_code = main(
        [
            "price",
            "--termsheet",
            str(ts_file),
            "--market",
            str(mixed_mkt),
            "--as-of",
            "2026-02-10T10:30:00+00:00",
            "--warn-age-seconds",
            "120",
            "--reject-age-seconds",
            "600",
        ]
    )
    capsys.readouterr()
    assert mixed_code == 1

    # INV-12: price emits BLOCKED_ROUNDING_UNRESOLVED receipt, and verify returns exit 1
    mid_ts = deepcopy(valid_bullet_termsheet_dict)
    mid_ts["coupon_rate"] = "0.000001"
    mid_ts["accrual_start_date"] = "2025-01-01"
    mid_ts["issue_date"] = "2025-01-01"
    mid_ts["first_coupon_date"] = "2025-07-01"
    mid_ts["maturity_date"] = "2025-07-01"
    mid_ts["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    mid_ts["schedule"]["roll_convention"] = "DAY_01"
    mid_ts["settlement"]["settlement_date"] = "2025-01-01"
    mid_ts["accrual_day_count"] = DayCountConvention.THIRTY_360_US_NASD.value
    mid_ts["yield_convention"]["time_basis"] = DayCountConvention.THIRTY_360_US_NASD.value
    mid_ts["quote"]["tick"] = "0.0001"
    mid_ts["quote"]["rounding_mode"] = RoundingMode.ROUND_HALF_UP.value

    mid_ts_file = tmp_path / "mid_ts.json"
    mid_mkt_file = tmp_path / "mid_mkt.json"
    mid_receipt_file = tmp_path / "mid_receipt.json"
    mid_ts_file.write_text(json.dumps(mid_ts), encoding="utf-8")
    mid_mkt_file.write_text(
        json.dumps(_sample_market_payload(mid_ts["instrument_id"], mid_ts["currency"], value="0")),
        encoding="utf-8",
    )
    mid_price_code = main(
        [
            "price",
            "--termsheet",
            str(mid_ts_file),
            "--market",
            str(mid_mkt_file),
            "--as-of",
            "2026-02-10T10:30:00+00:00",
            "--policy",
            str(pol_file),
            "--include-arsc",
            "--out",
            str(mid_receipt_file),
        ]
    )
    mid_out = json.loads(capsys.readouterr().out)
    assert mid_price_code == 0
    assert (
        mid_out["calculation_payload"]["verification_result"]["status"]
        == "BLOCKED_ROUNDING_UNRESOLVED"
    )
    mid_verify_code = main(["verify", "--receipt", str(mid_receipt_file)])
    mid_verify_out = json.loads(capsys.readouterr().out)
    assert mid_verify_code == 1
    assert mid_verify_out["outcome"] == ReplayOutcome.MISMATCH.value
    assert mid_verify_out["verification_status"] == "BLOCKED_ROUNDING_UNRESOLVED"
