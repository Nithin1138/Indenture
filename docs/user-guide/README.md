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

## Running the Web Workbench Locally

```bash
# Terminal 1 — FastAPI HTTP adapter (http://127.0.0.1:8000)
uv run --locked --no-editable uvicorn indenture.api.app:app --host 127.0.0.1 --port 8000

# Terminal 2 — Next.js frontend (http://127.0.0.1:3000)
pnpm --dir web install --frozen-lockfile
pnpm --dir web build && pnpm --dir web start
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

*(Note: `Dockerfile` runs `indenture evaluate` offline inside a non-root multi-stage Python 3.12 image pinned by verified immutable `@sha256:` digests for both `python:3.12-slim-bookworm` and `ghcr.io/astral-sh/uv:0.11.13`.)*

## Configuration and Offline Execution

Core execution and tests run offline with zero external API keys or live market-data feeds. Copy `.env.example` to `.env` only if local non-secret logging overrides are needed; `.env` is Git-ignored and must never be committed.
