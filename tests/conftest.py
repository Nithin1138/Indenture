"""Shared pytest fixtures for the Indenture test suite."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def repo_root() -> Path:
    """Return the root directory of the Indenture repository."""
    return Path(__file__).resolve().parent.parent
