# Image for the stagix services (orchestrator and gateways). Sandbox images are
# separate; see images/.
#
# Every base image is pinned by digest so a build cannot change under us. To
# update one, look up the new digest, change the tag and digest together, and
# rebuild.

# uv is needed only while building, so it is mounted into the build steps below
# and never copied into the image.
FROM ghcr.io/astral-sh/uv:0.13.17@sha256:8378047194bd6f361220fb1a9af9cebb3f348ae967f2c7d5997d47fc3dd64fe9 AS uv

FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# Docker client only; the orchestrator uses the host's daemon to start sandboxes.
COPY --from=docker:29-cli@sha256:cc8dfc3346c62e18fef4a763004e6a4a09edbe23c2796b5a531bc416fea27439 /usr/local/bin/docker /usr/local/bin/docker

# The upgrade picks up fixes Debian has published since the base image was built.
RUN apt-get update && \
    apt-get upgrade -y && \
    apt-get install -y --no-install-recommends git ca-certificates && \
    rm -rf /var/lib/apt/lists/* && \
    # Packages are installed with uv, so the image does not need its own pip.
    python -m pip uninstall -y pip

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

# Dependencies first, so code changes do not reinstall them.
COPY pyproject.toml uv.lock ./
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv uv sync --frozen --no-dev --no-install-project

COPY alembic.ini ./
COPY migrations ./migrations
COPY src ./src
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv uv sync --frozen --no-dev

ENV PATH=/app/.venv/bin:$PATH \
    STAGIX_CONFIG_DIR=/config \
    PYTHONUNBUFFERED=1
