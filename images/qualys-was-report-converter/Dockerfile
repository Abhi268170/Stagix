# Sandbox image for Qualys-WAS-Report-Converter (phase 0).
#
# Holds everything a task needs, because sandboxes have no package registry:
# the repo's Python dependencies, its test tools, a browser with the Playwright
# MCP server, and the agent harness. The repo itself is copied into /workspace
# per task.
#
# Build from the stagix repo root, with the target repo as the context:
#   docker build -t stagix-sandbox:qualys-was-report-converter \
#     -f images/qualys-was-report-converter/Dockerfile \
#     --build-context harness=images/harness <path-to-repo-checkout>

# Base images are pinned by digest; change the tag and digest together.
FROM node:22-trixie-slim@sha256:8aab0e10f343ab58893adc2250a47ec2bd1d3bf0d255e2d971a3045abbaea4e1 AS node

FROM python:3.11-slim-trixie@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

ARG PLAYWRIGHT_MCP_VERSION=0.0.88

ENV PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Node runtime for the Playwright MCP server.
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm && \
    ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

# The upgrade picks up fixes Debian has published since the base image was built.
RUN apt-get update && \
    apt-get upgrade -y && \
    apt-get install -y --no-install-recommends git ripgrep ca-certificates && \
    rm -rf /var/lib/apt/lists/*

# Playwright MCP server, and the Chromium build that matches its Playwright version.
RUN npm install -g @playwright/mcp@${PLAYWRIGHT_MCP_VERSION} && \
    cd /usr/local/lib/node_modules/@playwright/mcp && \
    npx --no-install playwright install --with-deps chromium && \
    npm cache clean --force && \
    rm -rf /var/lib/apt/lists/* /root/.npm

# npm and corepack were needed only for the install above. This repo is Python,
# so nothing at run time uses them, and npm's own bundled packages carry known
# vulnerabilities. The Playwright MCP server runs on node alone.
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/corepack \
           /usr/local/bin/npm /usr/local/bin/npx

# The repo's own dependencies and test tools.
COPY requirements.txt requirements-dev.txt /tmp/deps/
RUN pip install --no-cache-dir --upgrade pip setuptools && \
    pip install --no-cache-dir -r /tmp/deps/requirements-dev.txt && rm -rf /tmp/deps

# Agent harness, in its own environment so it cannot clash with the repo's packages.
ARG CLAUDE_AGENT_SDK_VERSION=0.2.199
RUN python -m venv /opt/stagix/venv && \
    /opt/stagix/venv/bin/pip install --no-cache-dir --upgrade pip && \
    /opt/stagix/venv/bin/pip uninstall -y setuptools && \
    /opt/stagix/venv/bin/pip install --no-cache-dir claude-agent-sdk==${CLAUDE_AGENT_SDK_VERSION}
COPY --from=harness run_task.py /opt/stagix/run_task.py

RUN useradd --create-home --uid 1000 agent && \
    mkdir /workspace /task && chown agent:agent /workspace /task
USER agent
WORKDIR /workspace

# The agent talks only to the gateway, and nothing else is reachable anyway.
ENV HOME=/home/agent \
    CLAUDE_CONFIG_DIR=/home/agent/.claude \
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
    DISABLE_TELEMETRY=1 \
    DISABLE_ERROR_REPORTING=1 \
    DISABLE_UPDATES=1
