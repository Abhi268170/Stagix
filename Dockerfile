# Image for the stagix services (orchestrator and gateways). Sandbox images are
# separate; see images/.
FROM python:3.12-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.6.6 /uv /usr/local/bin/uv
# Docker client only; the orchestrator uses the host's daemon to start sandboxes.
COPY --from=docker:28-cli /usr/local/bin/docker /usr/local/bin/docker

RUN apt-get update && \
    apt-get install -y --no-install-recommends git ca-certificates && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

# Dependencies first, so code changes do not reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY alembic.ini ./
COPY migrations ./migrations
COPY src ./src
RUN uv sync --frozen --no-dev

ENV PATH=/app/.venv/bin:$PATH \
    STAGIX_CONFIG_DIR=/config \
    PYTHONUNBUFFERED=1
