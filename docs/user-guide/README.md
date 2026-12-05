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

*(Note: `Dockerfile` runs `indenture evaluate` offline in a non-root multi-stage Python 3.12 image. Pin base-image `@sha256:` digests on a host with Docker daemon and OCI registry access prior to final immutable image release.)*

## Configuration and Offline Execution

Core execution and tests run offline with zero external API keys or live market-data feeds. Copy `.env.example` to `.env` only if local non-secret logging overrides are needed; `.env` is Git-ignored and must never be committed.
