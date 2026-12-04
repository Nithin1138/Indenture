"""Integration smoke tests for the Indenture CLI entrypoint."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

import indenture


@pytest.mark.integration
def test_module_cli_version_invocation() -> None:
    """`python -m indenture --version` executes in a clean subprocess."""
    result = subprocess.run(
        [sys.executable, "-m", "indenture", "--version"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert f"indenture {indenture.__version__}" in result.stdout


@pytest.mark.integration
def test_module_cli_status_invocation() -> None:
    """`python -m indenture status` executes end-to-end without network access."""
    result = subprocess.run(
        [sys.executable, "-m", "indenture", "status"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["package"] == "indenture"
    assert payload["version"] == indenture.__version__
