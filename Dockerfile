FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY --from=ghcr.io/astral-sh/uv:0.11.13@sha256:841c8e6fe30a8b07b4478d12d0c608cba6de66102d29d65d1cc423af86051563 /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock README.md LICENSE .python-version ./
COPY src/ ./src/
COPY fixtures/ ./fixtures/

RUN uv sync --locked --no-dev --no-editable

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS runtime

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
