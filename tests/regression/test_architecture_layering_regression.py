"""Regression checks enforcing architectural layering, coercion safety, and float hygiene."""

from __future__ import annotations

import ast
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from indenture.schema.common import StrictSchemaModel


@pytest.mark.regression
def test_domain_and_provenance_have_no_framework_or_io_imports(repo_root: Path) -> None:
    """Domain and provenance packages must avoid frameworks, I/O, or upward imports."""
    forbidden_roots = {
        "pydantic",
        "argparse",
        "fastapi",
        "httpx",
        "requests",
        "os",
        "pathlib",
        "subprocess",
        "socket",
        "urllib",
        "http",
        "importlib",
    }
    forbidden_prefixes = (
        "indenture.cli",
        "indenture.schema",
        "indenture.compiler",
        "indenture.research",
    )
    banned_calls = {"eval", "exec", "__import__"}

    for subpkg in ("domain", "provenance"):
        pkg_dir = repo_root / "src" / "indenture" / subpkg
        assert pkg_dir.is_dir(), f"Missing package directory: {pkg_dir}"
        for py_file in pkg_dir.rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root = alias.name.split(".")[0]
                        assert root not in forbidden_roots, (
                            f"Forbidden import {alias.name} in {py_file}"
                        )
                        assert not alias.name.startswith(forbidden_prefixes), (
                            f"Forbidden upward import {alias.name} in {py_file}"
                        )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    root = node.module.split(".")[0]
                    assert root not in forbidden_roots, (
                        f"Forbidden import {node.module} in {py_file}"
                    )
                    assert not node.module.startswith(forbidden_prefixes), (
                        f"Forbidden upward import {node.module} in {py_file}"
                    )
                elif (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in banned_calls
                ):
                    raise AssertionError(f"Banned dynamic call {node.func.id} in {py_file}")


@pytest.mark.regression
def test_core_packages_contain_no_float_literals(repo_root: Path) -> None:
    """Core packages must never embed binary float literals."""
    for subpkg in ("domain", "provenance", "schema", "compiler"):
        pkg_dir = repo_root / "src" / "indenture" / subpkg
        for py_file in pkg_dir.rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, float):
                    raise AssertionError(f"Binary float literal {node.value!r} in {py_file}")


@pytest.mark.regression
def test_strict_schema_models_forbid_bare_scalar_annotations(repo_root: Path) -> None:
    """Every StrictSchemaModel subclass field must use strict validated types or enums."""
    import indenture.schema  # noqa: F401  # ensure all subclasses are loaded

    forbidden_bare_names = {"str", "int", "float", "bool", "date", "datetime", "Decimal"}
    schema_dir = repo_root / "src" / "indenture" / "schema"
    for py_file in schema_dir.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for stmt in node.body:
                    if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.annotation, ast.Name):
                        assert stmt.annotation.id not in forbidden_bare_names, (
                            f"{py_file.name}:{node.name} uses bare {stmt.annotation.id}; "
                            "use a strict validated schema type instead."
                        )

    def iter_subclasses(cls: type[StrictSchemaModel]) -> list[type[StrictSchemaModel]]:
        subs: list[type[StrictSchemaModel]] = []
        for sub in cls.__subclasses__():
            subs.append(sub)
            subs.extend(iter_subclasses(sub))
        return subs

    for model_cls in iter_subclasses(StrictSchemaModel):
        for field_name, field_info in model_cls.model_fields.items():
            assert field_info.annotation is not float, (
                f"{model_cls.__name__}.{field_name} cannot annotate float."
            )
            if field_info.annotation in {str, int, bool, date, datetime, Decimal}:
                assert len(field_info.metadata) > 0, (
                    f"{model_cls.__name__}.{field_name} uses bare {field_info.annotation!r} "
                    "without strict validator metadata."
                )
