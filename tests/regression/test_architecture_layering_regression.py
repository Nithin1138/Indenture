"""Regression checks enforcing architectural layering, coercion safety, and float hygiene."""

from __future__ import annotations

import ast
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, get_args, get_origin

import pytest

from indenture.schema.common import StrictSchemaModel


@pytest.mark.regression
def test_core_packages_respect_acyclic_layering_and_io_isolation(repo_root: Path) -> None:
    """Core financial layers must enforce acyclic dependencies and isolate frameworks/I/O."""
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
        "io",
        "sys",
        "json",
        "csv",
        "tempfile",
        "shutil",
        "random",
        "secrets",
    }
    allowed_internal_deps: dict[str, frozenset[str]] = {
        "domain": frozenset({"domain"}),
        "provenance": frozenset({"provenance", "domain"}),
        "conventions": frozenset({"conventions", "domain"}),
        "schedule": frozenset({"schedule", "domain", "conventions"}),
        "numerics": frozenset({"numerics", "domain"}),
        "marketdata": frozenset({"marketdata", "domain", "numerics"}),
        "cashflows": frozenset({"cashflows", "domain", "conventions", "schedule", "numerics"}),
        "pricing": frozenset(
            {
                "pricing",
                "domain",
                "conventions",
                "schedule",
                "cashflows",
                "numerics",
                "marketdata",
            }
        ),
        "risk": frozenset(
            {"risk", "domain", "conventions", "schedule", "cashflows", "numerics", "pricing"}
        ),
        "demand": frozenset(
            {
                "demand",
                "domain",
                "conventions",
                "schedule",
                "cashflows",
                "numerics",
                "pricing",
                "risk",
            }
        ),
        "receipts": frozenset(
            {
                "receipts",
                "domain",
                "provenance",
                "conventions",
                "schedule",
                "cashflows",
                "numerics",
                "marketdata",
                "pricing",
                "risk",
            }
        ),
        "replay": frozenset(
            {
                "replay",
                "receipts",
                "domain",
                "provenance",
                "conventions",
                "schedule",
                "cashflows",
                "numerics",
                "marketdata",
                "pricing",
                "risk",
            }
        ),
    }
    banned_calls = {
        "eval",
        "exec",
        "__import__",
        "getcontext",
        "setcontext",
        "localcontext",
        "open",
    }
    banned_imported_names = {"getcontext", "setcontext", "localcontext", "float", "from_float"}

    def _check_internal_module(subpkg: str, module_name: str, py_file: Path) -> None:
        parts = module_name.split(".")
        assert parts[0] not in forbidden_roots, f"Forbidden import {module_name} in {py_file}"
        if parts[0] == "indenture":
            assert len(parts) >= 2 and parts[1] in allowed_internal_deps[subpkg], (
                f"Forbidden layered dependency {module_name} in {py_file} ({subpkg})"
            )

    for subpkg in allowed_internal_deps:
        pkg_dir = repo_root / "src" / "indenture" / subpkg
        assert pkg_dir.is_dir(), f"Missing package directory: {pkg_dir}"
        for py_file in pkg_dir.rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        _check_internal_module(subpkg, alias.name, py_file)
                elif isinstance(node, ast.ImportFrom):
                    assert node.level == 0, f"Forbidden relative import in {py_file}"
                    for alias in node.names:
                        assert alias.name not in banned_imported_names, (
                            f"Forbidden imported symbol {alias.name} in {py_file}"
                        )
                    if node.module:
                        _check_internal_module(subpkg, node.module, py_file)
                elif isinstance(node, ast.Attribute) and node.attr == "from_float":
                    raise AssertionError(f"Banned attribute access .from_float in {py_file}")
                elif isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name) and node.func.id in banned_calls:
                        raise AssertionError(f"Banned call {node.func.id} in {py_file}")
                    if isinstance(node.func, ast.Attribute) and node.func.attr in {
                        "from_float",
                        "getcontext",
                        "setcontext",
                        "localcontext",
                    }:
                        raise AssertionError(
                            f"Banned attribute call .{node.func.attr} in {py_file}"
                        )


@pytest.mark.regression
def test_core_packages_contain_no_float_literals(repo_root: Path) -> None:
    """Core packages must never embed binary float literals or float(...) conversions."""
    for subpkg in (
        "domain",
        "provenance",
        "schema",
        "compiler",
        "conventions",
        "schedule",
        "numerics",
        "marketdata",
        "cashflows",
        "pricing",
        "risk",
        "demand",
        "receipts",
        "replay",
        "research",
        "batch",
        "benchmark",
        "evaluation",
        "api",
    ):
        pkg_dir = repo_root / "src" / "indenture" / subpkg
        for py_file in pkg_dir.rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert alias.name.split(".")[0].lower() != "quantlib", (
                            f"QuantLib must remain test-only; forbidden import in {py_file}"
                        )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    assert node.module.split(".")[0].lower() != "quantlib", (
                        f"QuantLib must remain test-only; forbidden import in {py_file}"
                    )
                if isinstance(node, ast.Constant) and isinstance(node.value, float):
                    raise AssertionError(f"Binary float literal {node.value!r} in {py_file}")
                if isinstance(node, ast.Call) and (
                    (isinstance(node.func, ast.Name) and node.func.id == "float")
                    or (isinstance(node.func, ast.Attribute) and node.func.attr == "from_float")
                ):
                    raise AssertionError(f"Float conversion call in {py_file}")


def _extract_ast_names(node: ast.expr) -> list[str]:
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Subscript):
        return [*_extract_ast_names(node.value), *_extract_ast_names(node.slice)]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return [*_extract_ast_names(node.left), *_extract_ast_names(node.right)]
    if isinstance(node, ast.Tuple):
        names: list[str] = []
        for elt in node.elts:
            names.extend(_extract_ast_names(elt))
        return names
    return []


def _contains_bare_scalar(
    ann: Any,
    bare_scalars: set[Any],
    *,
    allow_annotated: bool = False,
) -> bool:
    if ann in bare_scalars:
        return True
    origin = get_origin(ann)
    if origin is Annotated:
        if allow_annotated:
            return False
        args = get_args(ann)
        return _contains_bare_scalar(args[0], bare_scalars, allow_annotated=False)
    if origin is None:
        return False
    return any(
        _contains_bare_scalar(arg, bare_scalars, allow_annotated=allow_annotated)
        for arg in get_args(ann)
    )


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
                    if isinstance(stmt, ast.AnnAssign):
                        for name in _extract_ast_names(stmt.annotation):
                            assert name not in forbidden_bare_names, (
                                f"{py_file.name}:{node.name} uses bare {name}; "
                                "use a strict validated schema type instead."
                            )

    def iter_subclasses(cls: type[StrictSchemaModel]) -> list[type[StrictSchemaModel]]:
        subs: list[type[StrictSchemaModel]] = []
        for sub in cls.__subclasses__():
            subs.append(sub)
            subs.extend(iter_subclasses(sub))
        return subs

    bare_scalars: set[Any] = {str, int, bool, date, datetime, Decimal}
    for model_cls in iter_subclasses(StrictSchemaModel):
        for field_name, field_info in model_cls.model_fields.items():
            assert not _contains_bare_scalar(field_info.annotation, {float}), (
                f"{model_cls.__name__}.{field_name} cannot annotate float."
            )
            if len(field_info.metadata) == 0 and _contains_bare_scalar(
                field_info.annotation, bare_scalars, allow_annotated=True
            ):
                raise AssertionError(
                    f"{model_cls.__name__}.{field_name} uses bare {field_info.annotation!r} "
                    "without strict validator metadata."
                )


@pytest.mark.regression
def test_batch_layer_isolates_from_research_benchmark_cli_and_network(repo_root: Path) -> None:
    """Layer-3 batch orchestration must never import cli, research, benchmark, or I/O helpers."""
    forbidden_roots = {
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
        "io",
        "json",
        "random",
        "secrets",
    }
    forbidden_indenture = {"cli", "research", "benchmark", "evaluation", "api"}
    batch_dir = repo_root / "src" / "indenture" / "batch"
    for py_file in batch_dir.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root not in forbidden_roots, (
                        f"Forbidden import {alias.name} in {py_file}"
                    )
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0, f"Forbidden relative import in {py_file}"
                if node.module:
                    parts = node.module.split(".")
                    assert parts[0] not in forbidden_roots, (
                        f"Forbidden import {node.module} in {py_file}"
                    )
                    if parts[0] == "indenture" and len(parts) >= 2:
                        assert parts[1] not in forbidden_indenture, (
                            f"Forbidden cross-layer import {node.module} in {py_file}"
                        )

    for layer_name in ("research", "benchmark"):
        layer_dir = repo_root / "src" / "indenture" / layer_name
        for py_file in layer_dir.rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        parts = alias.name.split(".")
                        assert not (parts[0] == "indenture" and parts[1:2] == ["cli"]), (
                            f"Layer {layer_name} must not import CLI ({alias.name} in {py_file})"
                        )
                elif isinstance(node, ast.ImportFrom):
                    assert node.level == 0, f"Forbidden relative import in {py_file}"
                    if node.module:
                        parts = node.module.split(".")
                        assert not (parts[0] == "indenture" and parts[1:2] == ["cli"]), (
                            f"Layer {layer_name} must not import CLI ({node.module} in {py_file})"
                        )
