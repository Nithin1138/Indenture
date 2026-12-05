"""Thin Layer-4 FastAPI HTTP adapter over Indenture's Python engine."""

from __future__ import annotations

from indenture.api.app import app, create_app

__all__ = ["app", "create_app"]
