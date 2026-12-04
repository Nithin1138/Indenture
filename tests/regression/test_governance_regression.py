"""Regression checks for Indenture package metadata and repository invariants."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

import indenture


@pytest.mark.regression
def test_package_version_matches_pyproject(repo_root: Path) -> None:
    """Runtime `__version__` stays synchronized with `pyproject.toml`."""
    pyproject_data = tomllib.loads((repo_root / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject_data["project"]["version"] == indenture.__version__
    assert pyproject_data["project"]["name"] == "indenture"


@pytest.mark.regression
def test_py_typed_marker_is_present(repo_root: Path) -> None:
    """PEP 561 `py.typed` marker exists in the distributed package."""
    marker = repo_root / "src" / "indenture" / "py.typed"
    assert marker.is_file()
