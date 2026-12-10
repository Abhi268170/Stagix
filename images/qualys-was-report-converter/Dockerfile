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

FROM node:22-bookworm-slim AS node

FROM python:3.11-slim-bookworm

ARG PLAYWRIGHT_MCP_VERSION=0.0.86

ENV PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Node runtime for the Playwright MCP server.
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm && \
    ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

RUN apt-get update && \
    apt-get install -y --no-install-recommends git ripgrep ca-certificates && \
    rm -rf /var/lib/apt/lists/*

# Playwright MCP server, and the Chromium build that matches its Playwright version.
RUN npm install -g @playwright/mcp@${PLAYWRIGHT_MCP_VERSION} && \
    cd /usr/local/lib/node_modules/@playwright/mcp && \
    npx --no-install playwright install --with-deps chromium && \
    npm cache clean --force && \
    rm -rf /var/lib/apt/lists/* /root/.npm

# The repo's own dependencies and test tools.
COPY requirements.txt requirements-dev.txt /tmp/deps/
RUN pip install --no-cache-dir -r /tmp/deps/requirements-dev.txt && rm -rf /tmp/deps

# Agent harness, in its own environment so it cannot clash with the repo's packages.
ARG CLAUDE_AGENT_SDK_VERSION=0.2.190
RUN python -m venv /opt/stagix/venv && \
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
