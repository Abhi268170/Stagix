# On-premise coding agent platform: plan and design

Dec 10, 2026 · @Abhijith

## Contents

- [Summary](#summary)
- [Goals](#goals)
- [Non-goals (for now)](#non-goals-for-now)
- [How it works](#how-it-works)
- [Components](#components)
- [Security model and threats](#security-model-and-threats)
- [Decisions to make](#decisions-to-make)
- [Rollout plan](#rollout-plan)
- [Risks, success metrics and open questions](#risks-success-metrics-and-open-questions)
- [References](#references)

## Summary

We will run a coding agent platform on our own infrastructure. Engineers hand it a task ("fix this bug", "add tests for this module"), and it returns a draft pull request for a human to review. Claude is the first model, through our existing API key. The platform must later support other inference providers and our internal tools without changing how agents run.

The agent runs in an isolated sandbox that we host. It reaches models only through an LLM gateway and internal tools only through an MCP gateway. Sandboxes never hold real credentials.

## Goals

- Engineers can delegate well-scoped tasks and get a reviewable draft PR back.
- The agent's code runs in isolation on our infrastructure, with no general internet access.
- One place to control model keys, providers, budgets and usage reporting.
- One place to control which internal tools agents can use, with an audit trail.
- Start on a single machine, then grow to a cluster without redesigning.

## Non-goals (for now)

- Merging without human review.
- Self-hosting the model itself. Code is still sent to the inference provider (see [Decisions to make](#decisions-to-make)).
- Replacing developers' interactive tools such as Claude Code in the IDE.

## How it works

Every task gets a fresh, sealed sandbox. The agent inside can reach only two gateways, and the gateways add the real credentials on the way out.

> **Figure: platform architecture · 8 parts** (diagram not included in the source text)
>
> The sandbox is the only place agent-chosen code runs; everything that touches credentials sits outside it.

### One task, end to end

1. An engineer submits a task: repo, request, optional model.
2. The orchestrator checks the engineer may use that repo, then queues the task.
3. It clones the repo with the bot app's credentials and copies it into a new sandbox.
4. It gives the sandbox a short-lived task token, valid only for this task and only through the gateways.
5. The agent loop runs: model calls go through the LLM gateway, internal tool calls through the MCP gateway.
6. The agent edits code and runs tests until it is done or hits its turn, time or token limit.
7. The orchestrator copies the changed files back safely, commits them and opens a draft PR.
8. The sandbox is destroyed and the token expires. The transcript, diff, usage and cost are kept.
9. A human reviews the PR and merges or rejects it.

## Components

The platform has eleven parts. The first six are core. The rest decide whether it is safe and useful in practice.

| # | Component | What it does | Key design points |
|---|-----------|--------------|-------------------|
| 1 | **Agent loop (harness)** | Runs the model ↔ tools cycle: read files, edit, run commands, repeat until done. | Use the Claude Agent SDK rather than writing our own. Cap turns and wall-clock time. Each repo gets a `CLAUDE.md` saying how to build and test it. |
| 2 | **Sandbox** | The isolated machine where the agent's commands run. | One fresh sandbox per task, destroyed afterwards. Non-root, no Linux capabilities, read-only root filesystem, CPU/memory/process limits. gVisor or a microVM for untrusted code. Prebuilt images and a warm pool for fast starts. |
| 3 | **Orchestrator** | Accepts tasks, starts sandboxes, tracks state, collects results. | Queue and concurrency limits (global and per team). Timeouts and cancel. Every exit path destroys the sandbox. Recovers cleanly after a crash. |
| 4 | **Git integration** | Gets code in and changes out as a draft PR. | A GitHub App (or GitLab equivalent) with short-lived, per-repo tokens. Clone and push from the orchestrator, not the sandbox. Never run host-side git in a folder the agent could edit. |
| 5 | **LLM gateway** | Proxy between sandboxes and model providers. | Holds the real API keys. Accepts only per-task tokens. Routes by model name, streams responses, counts tokens, enforces budgets, logs usage. Other providers through LiteLLM or Anthropic-compatible endpoints. |
| 6 | **MCP gateway** | One endpoint in front of our internal tool servers. | Checks the task token, adds upstream credentials itself, allowlists tools per server, logs every call. |
| 7 | **Network egress control** | Limits what sandboxes can reach. | Default: only the two gateways, the git host and internal package mirrors. Enforced by firewall or network policy plus an allowlist proxy. |
| 8 | **Secrets and identity** | Decides who the agent acts as. | Short-lived, narrowly-scoped credentials per task. Nothing long-lived inside a sandbox. Secret scanning on allowed repos. |
| 9 | **Repo environments** | Lets the agent build and test each repo. | Per-repo images or devcontainers, service containers (databases, caches), and cached dependencies. Usually the biggest source of early failures. |
| 10 | **Observability and cost** | Records what happened and what it cost. | Full transcript, diff, token usage, cost and outcome per task. OpenTelemetry export to our existing monitoring. Prompt caching to control cost. |
| 11 | **Entry points and review** | How engineers start tasks and approve results. | Start with one entry point (CLI, Slack command or issue label). Draft PRs only, branch protection and required review on agent PRs. |

## Security model and threats

We assume the agent will sometimes be manipulated, and design so that a manipulated agent can do little damage. The agent reads repo files, issue text, tool results and sometimes web pages. Any of these can contain instructions aimed at it.

| Threat | Example | Main defences |
|--------|---------|---------------|
| **Prompt injection** | A README or issue tells the agent to send secrets somewhere. | No internet, no long-lived secrets in the sandbox, read-only tools by default, human review of every PR. |
| **Data exfiltration through allowed channels** | Secrets hidden in a PR description, a git push, a package upload or DNS lookups. | Treat every allowed destination as an outbound channel. Scan PR content, block uploads to mirrors, restrict DNS. |
| **Sandbox escape** | A kernel exploit from inside a plain container. | gVisor or microVM isolation, non-root, no capabilities, patched hosts. |
| **Host-side tooling tricked** | Planted git hooks or git config, or symlinks to host files, abused when the host collects results. | Host never runs git in a sandbox-writable folder. Copy back only regular files, folders and links; never follow links. |
| **Credential leakage** | A token appears in logs, transcripts or PR text. | Per-task tokens that expire after the task. Redaction in logs. Real keys only in the gateways. |
| **Runaway cost or loops** | An agent repeats failing steps for hours. | Turn limits, time limits and per-task token budgets in the gateway. |
| **Over-privileged tools** | The agent uses a write tool it never needed. | Per-server tool allowlists in the MCP gateway; start read-only. |

> **Note:** The inference provider still receives the code the agent works on. The proof of concept accepts this on the existing API terms. The organisation adds zero data retention to the contract before rollout, and a client repo is used only after that client has consented.

## Decisions to make

Fifteen decisions shape the build. Decisions 2, 3 and 4 block the pilot, decision 13 blocks the first client repo, and decision 1 is deferred to rollout. "Decided" means settled on Dec 10 for the proof of concept and pilot. "Proposed" is a recommendation that nobody has confirmed yet.

| # | Decision | Options | Recommendation | Status |
|---|----------|---------|----------------|--------|
| 1 | **Data sent to the model provider** | API with standard terms; API with zero data retention; self-hosted model | Existing API key on its current terms for the proof of concept. The organisation adds zero data retention to the contract before rollout. A client's consent must state the terms in force when it is given | Deferred to rollout |
| 2 | **Sandbox isolation level** | Plain containers; gVisor; Kata Containers or Firecracker microVMs | gVisor before the first client repo and from the pilot onward; plain containers only for the proof of concept on internal repos | Proposed |
| 3 | **Who the agent acts as** | One service account; one bot identity per project; acting as the requesting user (OAuth token exchange) | One bot identity per project, so credentials for different clients never mix; plan per-user identity for MCP tools later | Proposed |
| 4 | **Git identity and PR flow** | Personal token; bot user; GitHub App / GitLab app | A git-provider interface in the orchestrator, because the host varies by project. GitHub App with short-lived per-repo tokens first; GitLab and others added as projects need them. Draft PRs only | Decided: GitHub first |
| 5 | **Agent harness** | Claude Agent SDK; open-source harness (e.g. OpenHands); build our own | Claude Agent SDK | Proposed |
| 6 | **Where sandboxes run at scale** | Docker on VMs; Kubernetes with Agent Sandbox; self-hosted E2B (Firecracker) | Proof of concept and pilot: one machine that we run ourselves, with Docker. Production: the organisation's Kubernetes with Agent Sandbox, run by the existing cluster team. Keep the sandbox driver behind an interface so the move needs no redesign | Decided for the pilot; handover open |
| 7 | **Network policy** | Fully offline; package mirrors only; allowlist proxy; open internet | Sandboxes reach only the two gateways and package registries through an allowlist proxy. They do not reach the git host, because the orchestrator does all git work. MCP servers behind the gateway that need the internet (Context7) get their own list of named hosts | Proposed |
| 8 | **Multi-provider approach** | Our gateway routes to Anthropic-compatible endpoints; LiteLLM behind our gateway; LiteLLM only | Our gateway for auth, budgets and logs, with LiteLLM behind it for non-Anthropic models. Provider and key are chosen per project, because a client may require its own provider account. Phase 0 wires up Anthropic only, with routing by model name already in place | Decided for phase 0; rest proposed |
| 9 | **Which MCP servers and tools** | Internal tools, read-only first; internal tools, read and write; general servers only | No internal tools yet. An organisation-managed catalogue of general servers (Playwright, Context7), switched on per team and per member | Decided |
| 10 | **First entry point** | CLI; Slack command; issue label; IDE; small web UI | A small web UI on top of an orchestrator HTTP API, so a CLI can follow at little cost | Decided |
| 11 | **Budgets and cost controls** | Per task; per project; per team; per month | Token budget per task from day one; per-project budgets before the first client repo, so client costs are reported separately; team budgets before wider rollout | Proposed |
| 12 | **Pilot scope** | Repos; teams; task types | Phase 0: one personal repo of the phase 0 owner. Pilot: internal repos plus client repos whose client has consented; up to 5 tasks at once; 2–3 repos with fast, reliable tests; bug fixes, tests, small refactors | Decided: scope and load; repos and teams open |
| 13 | **Project model for client work** | No separation; one record per project; a separate deployment per client | One record per project holding its git host and credential, allowed models and provider, MCP servers, budget, and who may read its transcripts | Open |
| 14 | **Where MCP servers run** | All behind the gateway; all inside the sandbox; split by kind | Split. Servers that act on the sandbox (Playwright driving the app under test) run inside it, under its network rules. Servers that call out (Context7) run behind the gateway | Decided for phase 0 |
| 15 | **Sign-in for the web UI** | None, on a private network; GitHub sign-in; organisation SSO | GitHub sign-in for the proof of concept, which also answers whether the engineer may use the repo; organisation SSO at production | Decided for phase 0 |

## Rollout plan

We build in three phases, and each starts only after its gate is passed. Dates are set once decisions 2–4 are made.

> **Figure: rollout · 3 phases, 2 gates** (diagram not included in the source text)
>
> The proof of concept proves the flow; the pilot proves value; production adds scale and identity.

### Phase 0 scope (proof of concept)

Phase 0 is the proof of concept. Its scope was locked on Dec 10. Anything not listed under "In scope" waits for the pilot.

**In scope**

| Part | What phase 0 builds |
|------|---------------------|
| **Repo** | [Qualys-WAS-Report-Converter](https://github.com/Abhi268170/Qualys-WAS-Report-Converter), a personal repo of the phase 0 owner. It is a small Flask app (about 2,200 lines) with an upload page, so Playwright has something to drive, and it needs no outside services. It has no tests yet; see "Repo preparation" below. No client repos. |
| **Entry point** | A minimal web UI: submit a task, then see its status, transcript, cost and PR link. GitHub sign-in identifies the engineer and checks their access to the repo. |
| **Orchestrator** | One process with an HTTP API, a queue and a concurrency limit. Turn, time and token limits per task. Every exit path destroys the sandbox, including a restart after a crash. |
| **Sandbox** | One hardened Docker container per task: non-root, no capabilities, read-only root filesystem, CPU, memory and process limits. One prebuilt image for the repo, with its dependencies and a browser included. |
| **Agent loop** | Claude Agent SDK inside the sandbox, guided by the repo's `CLAUDE.md`. |
| **Git** | GitHub App with short-lived per-repo tokens. Clone and push on the host, safe copy-back, draft PR. |
| **LLM gateway** | Anthropic only. Holds the real key, accepts per-task tokens, routes by model name, counts tokens, enforces the per-task budget and logs usage. |
| **MCP** | Context7 behind a minimal MCP gateway (token check, tool allowlist, call log). Playwright inside the sandbox, able to reach only the app running there. Both are on for every task. |
| **Network** | Sandboxes reach the two gateways and nothing else. The MCP gateway reaches Context7's host only. |
| **Records** | Transcript, diff, token usage, cost and outcome per task, shown in the web UI. |
| **Storage** | Postgres from phase 0, in a container on the machine with its data on a named volume, so the pilot and production need no database change. Task, usage and sign-in data live in Postgres; transcripts and diffs are files on disk. Only the orchestrator writes to the database: the gateways check task tokens by signature and report usage to the orchestrator. |

**Out of scope until the pilot or later**

- Client repos, the project model (decision 13) and client consent.
- gVisor or microVM isolation, Kubernetes and warm pools.
- Other model providers and LiteLLM.
- Other git hosts.
- Internal MCP tools, and per-team or per-member MCP switches.
- Package registry access from the sandbox.
- Team and project budgets, organisation SSO and OpenTelemetry export.
- Live transcript streaming, cancel and retry buttons, and a diff view in the web UI.

**Settings (confirmed Dec 10)**

- Dependencies are baked into the image. A task that needs a new dependency fails in phase 0.
- Up to 2 tasks run at once in phase 0; the limit rises to 5 for the pilot.
- 2 CPUs and 4 GB per sandbox with a browser. This is an estimate, to be measured once the image exists. The chosen machine (8 CPUs, 24 GB of memory with about 13 GB free in normal use, 40 GB of free disk) fits two sandboxes at that size. Disk is the tightest resource, so images and old task records need pruning.
- Phase 0 runs 10 real tasks, and at least half must produce a PR the reviewer accepts with small edits or none.

**Done when**

- [ ] An engineer signs in with GitHub, submits a task in the web UI and gets a draft PR, with no manual step in between. *Built and tested against a fake GitHub; not yet done by a person. Needs the app's callback URL set to `http://localhost:8700/auth/github/callback`.*
- [ ] 10 real tasks from the repo's backlog have run, and at least half produced a PR the reviewer accepted with small edits or none. *3 of 10 run so far: issues #7, #5 and #11, as pull requests #12, #13 and #14. Acceptance is the reviewer's call.*
- [x] One task has used Context7 and one has used Playwright against the app, and the gateway log shows the Context7 calls.
- [x] From inside a sandbox there is no route to the internet and no real key in the environment, files or process list.
- [x] A task token is rejected by both gateways after its task ends.
- [x] A task that passes its turn, time or token limit is stopped and its sandbox is gone. *The token budget is checked before each model call, so a task can pass it by one call.*
- [x] Killing the orchestrator mid-task leaves no sandbox running after it restarts.
- [x] A symlink and a git hook planted in the sandbox have no effect on the host during copy-back.
- [x] Transcript, diff, usage and cost are visible for every task. *Exception: a task cut off by an orchestrator restart keeps its usage and cost but loses its transcript and diff.*

**Build status (Dec 10)**

- [x] Skeleton: Postgres, migrations and the orchestrator API, run with `docker compose`.
- [x] LLM gateway: per-task tokens signed by the orchestrator, routing by model name, usage and cost recorded, token budget enforced, tokens revoked when a task ends.
- [x] Sandbox runner: a hardened container per task on a network that reaches only the gateway, the Agent SDK harness, safe copy-in and copy-back, limits, cleanup and restart recovery.
- [x] Git: GitHub App token per repo, clone and push on the host, draft pull request. First result: pull request #12 for issue #7, in about 75 seconds for about $0.22.
- [x] MCP gateway with Context7 behind a tool allowlist and a call log, and Playwright inside the sandbox.
- [x] Web UI with GitHub sign-in at `http://localhost:8700`. Write access to the repo is checked for every task.
- [x] The "Done when" checks, as a script: `uv run python checks/phase0_checks.py`. Seven pass; the first two need a person.

**Needed before the build starts**

- [x] Repo: Qualys-WAS-Report-Converter (see the table above).
- [x] GitHub App: the repo is personal, so its owner creates the app on their own account and installs it on this one repo. No organisation owner is involved.
- [x] Machine: the phase 0 owner's workstation (WSL2, Docker 28, cgroup v2, no gVisor installed).
- [x] API key: a separate key for phase 0 with its own spend limit, created and checked against the API on Dec 10. It lives only in the LLM gateway's configuration. Secrets are kept in `~/.config/stagix/`, outside both repos.

**Repo preparation**

The repo does not yet meet the "fast, reliable tests" condition, so these come before the first agent task.

- [x] A synthetic sample Qualys WAS report. It is generated by `tests/make_sample_pdf.py` from made-up data and never stored, so `*.pdf` stays git-ignored.
- [x] Smoke tests (`tests/test_smoke.py`) that run the sample through the parser, the DOCX generator and the upload flow.
- [x] A `CLAUDE.md` saying how to install, run the app and run the tests.
- [x] A sandbox image, `stagix-sandbox:qualys-was-report-converter` (1.5 GB), defined in `images/qualys-was-report-converter/`. Checked offline, non-root, with no capabilities and a read-only root filesystem: the tests pass and headless Chromium completes the upload flow. The agent harness is not in the image yet.
- [x] Pull request #1 is merged, so the first three items are on `main`.
- [x] The ten task issues are on GitHub as issues #2 to #11. Their source text is in `tasks/phase0/issues/`.

**Risk accepted for phase 0**

The sandbox is a plain Docker container on a workstation that also holds other projects and credentials. A container escape would expose them. This is acceptable only because the repo and every task come from the phase 0 owner. Sandboxes get no host folders mounted and no Docker socket, and gVisor is installed before any code or task from someone else is run.

### Exit criteria

- **Proof of concept → pilot:** a real task runs end to end on one machine and produces a correct draft PR. Sandboxes have no internet and no real keys. Security has reviewed the design and agreed decisions 2–4. No client repo is used until decision 13 is settled and that client has consented. The full checklist is under [Phase 0 scope](#phase-0-scope-proof-of-concept).
- **Pilot → production:** pilot teams have used it on real work for several weeks. Merge rate, reviewer time and cost per merged PR meet targets agreed before the pilot. No security incidents. The main environment failures are fixed or documented.
- **Production:** runs on shared infrastructure with SSO, per-team budgets, monitoring and an on-call owner.

## Risks, success metrics and open questions

### Delivery risks

- **Repo environments are harder than expected.** Agents fail because tests can't run, not because the model is weak. *Mitigation:* pick pilot repos with fast, reliable tests and invest in per-repo images early.
- **Low-quality PRs erode trust.** *Mitigation:* narrow task types, draft PRs, and a feedback channel from reviewers.
- **Cost grows faster than value.** *Mitigation:* per-task budgets, prompt caching, and cost per merged PR as a tracked metric.
- **Other providers behave differently.** A model that works for chat can fail at tool use. *Mitigation:* evaluate each model on our own task set before offering it.
- **Security sign-off stalls the pilot.** *Mitigation:* settle decisions 2–4 with Security first, and decision 13 before the first client repo.

### Success metrics for the pilot

- Share of agent PRs merged (with or without small edits).
- Reviewer time per agent PR compared with a human PR of similar size.
- Median task duration and cost per merged PR.
- Share of tasks failing because of environment problems rather than the agent.
- Security incidents or policy violations: target zero.

### Open questions

- [x] Zero data retention: out of scope for the proof of concept. The organisation adds it to the contract before rollout.
- [x] Kubernetes: the organisation runs it and has people operating it. We run the proof of concept ourselves on one machine.
- [x] Git host: varies by project (client work and product work). GitHub is built first, behind a git-provider interface.
- [x] Internal tools: none can be connected yet. We start with general MCP servers (Playwright, Context7), managed by the organisation per team and per member.
- [x] Peak load: up to 5 tasks at once in the pilot.
- [ ] Which teams and repos volunteer for the pilot, and which client is asked first?
- [ ] Client consent: who signs on the client side, and what must it state (provider, retention terms in force, which repos, whether PRs are marked as agent-written)?
- [ ] Client-owned git hosts: does the client install our app in their organisation or issue us a credential, and can the orchestrator reach a host behind a client VPN?
- [ ] Transcripts contain client code. Where are they stored, for how long, and who may read them?
- [x] Playwright: in phase 0 it runs inside the sandbox and reaches only the app running there. Opening external sites would mean internet access, so that is revisited only if a pilot team needs it.
- [ ] Context7 receives the agent's queries, so it is an outbound channel. Is that acceptable for client projects, and for which ones?
- [ ] Package registries: phase 0 bakes dependencies into the image and gives sandboxes no registry access. For the pilot, do we have internal mirrors, or do we use an allowlist proxy to the public registries?
- [ ] Does the Agent SDK work well enough with non-Claude models through the gateway? Test this before promising other providers "without changing how agents run".
- [ ] When does the Kubernetes team get involved, and do they accept gVisor or Kata node pools on their clusters?
- [ ] Hardware for 5 sandboxes at once. A browser in each sandbox pushes the need well above the floor of 1 CPU and 1 GB; a first estimate is 2 CPUs and 4 GB each, to be measured.

## References

- **Hosting the Agent SDK:** session patterns, resources, credential proxy, multi-tenant isolation.
- **Agent SDK secure deployment:** isolation options and network controls.
- **Agent SDK MCP guide:** connecting agents to MCP servers.
- **Hosting cookbook:** Docker and Kubernetes examples.
- **Kubernetes Agent Sandbox:** sandbox resources on Kubernetes with gVisor or Kata.
- **E2B open-source infrastructure:** self-hostable Firecracker sandboxes.
- **Firecracker getting started:** microVM basics.
- **FastMCP proxy and composition:** building an MCP gateway.
- **OpenTelemetry for the Agent SDK:** exporting traces, metrics and logs.
