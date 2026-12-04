# Contributing to Indenture

Thank you for your interest in contributing to **Indenture**. This document outlines the development environment, engineering standards, and verification expectations for contributors.

## Development Setup

Indenture targets **Python 3.12+** (baseline runtime pinned to `3.12` in `.python-version` and `Dockerfile`) and uses [`uv`](https://docs.astral.sh/uv/) for deterministic dependency management.

```bash
# Install dependencies from the committed lockfile
uv sync --locked --all-groups --no-editable

# Verify the local environment
make check
```

## Local Verification Commands

Run the exact same checks locally that GitHub Actions runs in CI:

```bash
make lint          # Ruff lint checks
make format-check  # Ruff formatting verification
make typecheck     # Static type checking (mypy)
make test          # Full pytest suite with coverage
make build         # Build wheel and sdist and verify package metadata
```

## Engineering Standards

1. **Precision and determinism:** Financial inputs and calculations must use explicit `decimal.Decimal` contexts constructed from strings or integers, never binary `float` values.
2. **Explicit conventions:** Never introduce hidden material defaults for day-count conventions, business-day rules, calendars, compounding frequencies, or settlement lags.
3. **Pure domain core:** Keep financial domain logic decoupled from CLI, filesystem, network, and experimental research modules.
4. **Evidence-first testing:** Every financial rule requires unit, invariant, conformance, or property-based tests before it is marked supported. Do not fabricate benchmark figures or weaken failing assertions.
5. **Public repository hygiene:** Never commit `.env` files, credentials, API keys, private assessment materials, or internal development transcripts.

## Pull Request Checklist

- [ ] Code passes `make lint`, `make format-check`, and `make typecheck` with zero warnings or errors.
- [ ] All tests in `tests/unit/`, `tests/integration/`, `tests/property/`, and `tests/regression/` pass via `make test`.
- [ ] New dependencies are justified and captured in `uv.lock`.
- [ ] Documentation accurately distinguishes implemented behavior from planned specifications.
