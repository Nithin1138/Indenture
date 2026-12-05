FROM python:3.15-slim-bookworm@sha256:498829c717b1e59fc42f0e7865eafe4e04ca0f70a3769d4ae70ba218df54507c AS builder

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

FROM python:3.15-slim-bookworm@sha256:498829c717b1e59fc42f0e7865eafe4e04ca0f70a3769d4ae70ba218df54507c AS runtime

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
