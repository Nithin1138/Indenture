# User Guide

## Environment Setup

Indenture requires Python `3.12+` (`.python-version` pins `3.12`) and [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync --locked --all-groups --no-editable
```

## Running Locally

```bash
make run
```

## Running Verification Checks

```bash
make lint
make format-check
make typecheck
make test
make build
```

## Running via Docker

```bash
make docker-test
```

## Configuration and Offline Execution

Core execution and tests run offline with zero external API keys or live market-data feeds. Copy `.env.example` to `.env` only if local non-secret logging overrides are needed; `.env` is Git-ignored and must never be committed.
