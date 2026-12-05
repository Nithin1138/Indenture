"""Unit smoke tests for the Indenture package scaffold."""

from __future__ import annotations

import json
import runpy
import sys
from decimal import Decimal

import pytest

import indenture
from indenture.cli import format_status_payload, main
from indenture.domain.canonical import DEFAULT_ENGINE_VERSION


@pytest.mark.unit
def test_package_metadata_is_defined() -> None:
    """Package exposes valid version and current implementation status."""
    assert indenture.__version__ == "0.1.0"
    assert indenture.__version__ == DEFAULT_ENGINE_VERSION
    assert indenture.PROJECT_STATUS == "research-experiments-ready"


@pytest.mark.unit
def test_cli_status_returns_zero_and_valid_json(capsys: pytest.CaptureFixture[str]) -> None:
    """The `status` subcommand emits deterministic JSON and exits 0."""
    exit_code = main(["status"])
    captured = capsys.readouterr()

    assert exit_code == 0
    payload = json.loads(captured.out)
    assert payload["product"] == "Indenture"
    assert payload["package"] == "indenture"
    assert payload["version"] == indenture.__version__
    assert payload["status"] == "research-experiments-ready"
    assert payload == format_status_payload()


@pytest.mark.unit
def test_cli_help_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    """Invoking CLI with no subcommand prints help and exits cleanly."""
    exit_code = main([])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "usage: indenture" in captured.out


@pytest.mark.unit
def test_decimal_string_construction_precision() -> None:
    """Verify Python's Decimal environment handles exact string construction."""
    rate = Decimal("0.0725")
    face = Decimal("100.00")
    assert rate * face == Decimal("7.250000")


@pytest.mark.unit
def test_module_main_entrypoint(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Executing `indenture.__main__` delegates to `cli.main` cleanly."""
    monkeypatch.setattr(sys, "argv", ["indenture", "status"])
    with pytest.raises(SystemExit) as exc_info:
        runpy.run_module("indenture", run_name="__main__")
    assert exc_info.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["package"] == "indenture"
