"""Integration tests for CLI term-sheet validation."""

from __future__ import annotations

import json
import subprocess
import sys
from copy import deepcopy as copy_termsheet
from pathlib import Path
from typing import Any

import pytest


@pytest.mark.integration
def test_cli_validate_valid_termsheet(
    tmp_path: Path,
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """`python -m indenture validate --termsheet ...` emits canonical JSON summary and exits 0."""
    ts_path = tmp_path / "bullet.json"
    ts_path.write_text(json.dumps(valid_bullet_termsheet_dict), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, "-m", "indenture", "validate", "--termsheet", str(ts_path)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    out = json.loads(result.stdout)
    assert out["status"] == "VALID"
    assert out["instrument_id"] == "IND-GOV-001"
    assert out["convention_fingerprint"].startswith("sha256:")


@pytest.mark.integration
def test_cli_validate_invalid_termsheet_returns_typed_error_without_traceback(
    tmp_path: Path,
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Invalid term sheet prints structured typed errors without Python stack traces."""
    bad_payload = dict(valid_bullet_termsheet_dict)
    bad_payload["coupon_rate"] = "-0.05"
    ts_path = tmp_path / "bad_bullet.json"
    ts_path.write_text(json.dumps(bad_payload), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, "-m", "indenture", "validate", "--termsheet", str(ts_path)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    assert "Traceback" not in result.stdout
    out = json.loads(result.stdout)
    assert out["status"] == "INVALID"
    assert any(err["code"] == "INVALID_INPUT_TYPE" for err in out["errors"])


@pytest.mark.integration
def test_cli_validate_accepts_json_numbers_optional_metadata_and_inline_holidays(
    tmp_path: Path,
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """UTF-8 JSON numeric literals, omitted metadata (with warning), and inline holidays succeed."""
    payload = copy_termsheet(valid_bullet_termsheet_dict)
    del payload["schema_version"]
    del payload["provenance"]
    payload["coupon_rate"] = 0.0725
    payload["face_value_per_unit"] = 1000.0
    payload["schedule"] = {
        **payload["schedule"],
        "calendar_id": "CUSTOM_HOLIDAY_CAL",
        "calendar_version": "2026.1",
        "holidays": ["2026-07-15", "2027-01-15"],
    }
    ts_path = tmp_path / "natural_evaluator.json"
    ts_path.write_text(json.dumps(payload), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, "-m", "indenture", "validate", "--termsheet", str(ts_path)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    out = json.loads(result.stdout)
    assert out["status"] == "VALID"
    assert out["canonical_contract"]["coupon_rate"] == "0.0725"
    assert out["canonical_contract"]["schedule"]["holidays"] == ["2026-07-15", "2027-01-15"]
    assert len(out["warnings"]) == 2
    assert any("schema_version omitted" in w for w in out["warnings"])
    assert any("provenance omitted" in w for w in out["warnings"])


@pytest.mark.integration
def test_cli_validate_rejects_missing_file_directory_and_bad_json(tmp_path: Path) -> None:
    """Missing files, directories, duplicate keys, bare NaN, and non-object JSON fail cleanly."""
    missing = subprocess.run(
        [sys.executable, "-m", "indenture", "validate", "--termsheet", str(tmp_path / "nope.json")],
        check=False,
        capture_output=True,
        text=True,
    )
    assert missing.returncode == 1
    assert json.loads(missing.stdout)["errors"][0]["code"] == "INPUT_FILE_ERROR"

    directory = subprocess.run(
        [sys.executable, "-m", "indenture", "validate", "--termsheet", str(tmp_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert directory.returncode == 1
    assert json.loads(directory.stdout)["errors"][0]["code"] == "INPUT_FILE_ERROR"

    dup_path = tmp_path / "dup.json"
    dup_path.write_text('{"a": "1", "a": "2"}', encoding="utf-8")
    dup = subprocess.run(
        [sys.executable, "-m", "indenture", "validate", "--termsheet", str(dup_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert dup.returncode == 1
    assert json.loads(dup.stdout)["errors"][0]["code"] == "INPUT_FILE_ERROR"

    nan_path = tmp_path / "nan.json"
    nan_path.write_text('{"coupon_rate": NaN}', encoding="utf-8")
    nan_res = subprocess.run(
        [sys.executable, "-m", "indenture", "validate", "--termsheet", str(nan_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert nan_res.returncode == 1
    assert json.loads(nan_res.stdout)["errors"][0]["code"] == "INPUT_FILE_ERROR"

    arr_path = tmp_path / "arr.json"
    arr_path.write_text("[1, 2, 3]", encoding="utf-8")
    arr_res = subprocess.run(
        [sys.executable, "-m", "indenture", "validate", "--termsheet", str(arr_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert arr_res.returncode == 1
    assert json.loads(arr_res.stdout)["errors"][0]["code"] == "INVALID_INPUT_TYPE"

    huge_int_path = tmp_path / "huge_int.json"
    huge_int_path.write_text('{"face_value_per_unit": ' + ("9" * 5000) + "}", encoding="utf-8")
    huge_res = subprocess.run(
        [sys.executable, "-m", "indenture", "validate", "--termsheet", str(huge_int_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert huge_res.returncode == 1
    assert "Traceback" not in huge_res.stderr
    assert json.loads(huge_res.stdout)["errors"][0]["code"] == "INPUT_FILE_ERROR"
