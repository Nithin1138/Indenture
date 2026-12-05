# syntax=docker/dockerfile:1

# Note: Pin immutable @sha256: base-image digests once built in an environment with registry access.
FROM python:3.12-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY --from=ghcr.io/astral-sh/uv:0.11.13 /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock README.md LICENSE .python-version ./
COPY src/ ./src/
COPY fixtures/ ./fixtures/

RUN uv sync --locked --no-dev --no-editable

FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

RUN groupadd --system indenture && useradd --system --gid indenture indenture

WORKDIR /app

COPY --from=builder --chown=indenture:indenture /app/.venv /app/.venv
COPY --from=builder --chown=indenture:indenture /app/pyproject.toml /app/README.md /app/LICENSE ./
COPY --from=builder --chown=indenture:indenture /app/fixtures ./fixtures

USER indenture

ENTRYPOINT ["indenture"]
CMD ["evaluate"]
