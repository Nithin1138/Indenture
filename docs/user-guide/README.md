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
# Single command — starts FastAPI (:8000) + Next.js (:3000) with clean Ctrl+C shutdown:
make web

# Or in two separate terminals:
# Terminal 1 — FastAPI HTTP adapter (http://127.0.0.1:8000)
uv run --locked --no-editable uvicorn indenture.api.app:app --host 127.0.0.1 --port 8000

# Terminal 2 — Next.js frontend (http://127.0.0.1:3000; local workbench only, not publicly deployed)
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

# Frontend & Playwright E2E checks (requires Chromium browser setup once):
pnpm --dir web exec playwright install chromium
pnpm --dir web typecheck && pnpm --dir web lint && pnpm --dir web test && pnpm --dir web build
pnpm --dir web test:e2e
pnpm --dir web audit --audit-level=moderate
```

## Running via Docker

```bash
make docker-test
```

*(Note: `Dockerfile` builds and executes **only** the Python engine offline evaluation (`indenture evaluate`) inside a non-root multi-stage Python 3.12 image pinned by verified immutable `@sha256:` digests for both `python:3.12-slim-bookworm` and `ghcr.io/astral-sh/uv:0.11.13`. It does not build or host the Next.js web application.)*

## Configuration and Offline Execution

Core execution and tests run offline with zero external API keys or live market-data feeds. Copy `.env.example` to `.env` only if local non-secret logging overrides are needed; `.env` is Git-ignored and must never be committed.
