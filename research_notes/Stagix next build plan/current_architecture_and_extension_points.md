# Stagix: current architecture and extension points (read from the code, 2026-12-18)

All sources are files in `/home/abhi/stagix` at commit `77e435c` (branch `master`, clean tree). References are `path:line`. Line numbers come from `cat -n` of each file. Anything under "Inferences" is reasoning, not something read directly. No code was run; no containers were touched.

Paths are shortened as follows: `orch/` = `src/stagix/orchestrator/`, `src/` = `src/stagix/`.

---

## 1. Services and processes

### Takeaway
Four compose services on one machine: Postgres, an orchestrator (API + web UI + in-process worker + Docker control), an LLM gateway and an MCP gateway. Sandboxes are extra containers started by the orchestrator on an internal network whose only other members are the two gateways. Only the orchestrator touches the database; gateways are stateless apart from an in-memory ledger.

### Cited Findings
- Compose project `stagix`, services `postgres`, `orchestrator`, `llm-gateway`, `mcp-gateway` — `compose.yaml:5-88`.
- `postgres`: image `postgres:17`, env from `~/.config/stagix/postgres.env`, published on `127.0.0.1:54329`, volume `pgdata`, network `services` only — `compose.yaml:8-21`.
- `orchestrator`: built from the root `Dockerfile`; command `alembic upgrade head && uvicorn stagix.orchestrator.app:app --host 0.0.0.0 --port 8700`; env `WORKER_ENABLED=true`; mounts `/var/run/docker.sock`, volume `taskdata:/data`, and six secret files (`postgres.env`, `internal.env`, `task-token-private.pem`, `github-app.env`, `github-app.pem`, `session.env`); published on `127.0.0.1:8700`; network `services` only; no `user:` line, so it runs as the image default user (root) — `compose.yaml:23-51`, `compose.yaml:56,75` are the only `user:` lines.
- `llm-gateway`: `uvicorn stagix.llm_gateway.app:app --factory --port 8701`, `user: 1000:1000`, mounts `llm-gateway.env`, `internal.env`, `task-token-public.pem`; networks `services` and `sandbox`; no published port — `compose.yaml:53-70`.
- `mcp-gateway`: same shape on port 8702 with `mcp-gateway.env` — `compose.yaml:72-88`.
- Networks: `services` (default bridge) and `sandbox` named `stagix-sandbox`, `internal: true`, driver option `com.docker.network.bridge.gateway_mode_ipv4: isolated` (no host address on the network) — `compose.yaml:90-99`.
- Service image: `python:3.12-slim-bookworm`, `uv` 0.6.6, the Docker CLI copied from `docker:28-cli`, `git` and `ca-certificates`; `STAGIX_CONFIG_DIR=/config` — `Dockerfile:3-27`.
- Dependencies: `alembic`, `fastapi`, `httpx2`, `itsdangerous`, `psycopg[binary]`, `pydantic-settings`, `pyjwt[crypto]`, `python-multipart`, `sqlalchemy[asyncio]`, `uvicorn[standard]`; dev: `pytest`, `httpx2` — `pyproject.toml:6-33`. No scheduler, queue, mail, OTel or OIDC library is a dependency.
- Orchestrator settings (`Settings`): `postgres_*`, `stagix_internal_secret`, `task_token_private_key_path`, `github_app_id`, `github_app_private_key_path`, `stagix_session_secret`, `public_url` (default `http://localhost:8700`), `sandbox_images` (legacy dict with one hard-coded repo), `max_concurrent_tasks=2`, `worker_enabled=False`, `default_model="claude-opus-5-5"`, `data_dir=/data`, `llm_gateway_url`, `sandbox_llm_gateway_url`, `mcp_gateway_url`, `sandbox_mcp_gateway_url`, `task_max_turns=60`, `task_max_seconds=1800`, `task_max_tokens=5_000_000`, `task_max_cost_usd=2.00`, `task_min_cost_usd=0.05` — `src/config.py:19-75`.
- `LLMGatewaySettings`: `anthropic_api_key`, `anthropic_base_url`, `stagix_internal_secret`, `task_token_public_key_path`, `orchestrator_url`, `default_model` — `src/config.py:93-107`.
- `MCPGatewaySettings`: `stagix_internal_secret`, `task_token_public_key_path`, `orchestrator_url`, `context7_api_key`; the server catalogue is a code property `servers` returning one entry, `context7` → `https://mcp.context7.com/mcp` with `allowed_tools=["resolve-library-id","query-docs"]` — `src/config.py:110-141`.
- Secret separation stated and implemented by which env files each settings class loads: "the gateways never see the database password, and the orchestrator never sees the model key" — `src/config.py:3-6,22-29,96-98,121-123`.
- Orchestrator app: FastAPI with docs/openapi disabled; routers `internal`, `auth`, `org_api`, `api`; static mount `/static`; `GET /healthz` (runs `select 1`); `GET /` serves `static/index.html`; lifespan starts `run_worker(settings)` as an asyncio task when `worker_enabled` — `orch/app.py:27-62`.
- Service-to-service calls:
  - Gateways → orchestrator: `HttpOrchestratorLink` with header `authorization: Bearer <stagix_internal_secret>`, calling `GET /internal/tasks/{task_id}/gateway-state`, `POST /internal/usage`, `POST /internal/tool-calls` — `src/task_ledger.py:69-114`; checked by `require_internal` with `hmac.compare_digest` — `orch/internal.py:18-26`.
  - Orchestrator → gateways: `POST {gateway}/internal/revoke/{task_id}` with the same bearer secret, for both gateways — `orch/runner.py:160-172`; handlers at `src/llm_gateway/app.py:93-100`, `src/mcp_gateway/app.py:108-114`.
  - Sandbox → gateways: the per-task token only (below).
- Task token: JWT, algorithm `EdDSA`, audience `stagix-gateways`; claims `sub` (task id), `aud`, `iat`, `exp`, `max_tokens`, optional `max_cost_usd` (string), `models` (sorted list), `tool_servers` (sorted list); required claims on verify are `sub`, `exp`, `aud`, `max_tokens` — `src/tokens.py:14-79`. Issued in `run_task` with `ttl_seconds=task.max_seconds + 300` — `orch/runner.py:188-196`. The private key is read from disk on every task start — `orch/runner.py:192`.
- Database access: async SQLAlchemy engine with `pool_pre_ping=True`, session per request via `get_session`; module docstring: "Only the orchestrator writes to the database" — `src/db.py:1-23`.

### Inferences
- The same `stagix_internal_secret` authenticates both directions and both gateways, so a compromise of either gateway process lets it write arbitrary usage/tool-call rows and read gateway-state for any task id (it cannot mint task tokens; it only has the public key).
- The orchestrator is the highest-value target: it runs as root, holds the Docker socket, the DB password, the token signing key, the GitHub App key and the session secret in one process.
- Nothing is reachable from outside the machine (all published ports bind to `127.0.0.1`), which matters for any inbound webhook (GitHub review events, Jira, ADO, chat).

### Gaps
- The contents of the env files under `~/.config/stagix/` were not read (outside the repo, and secrets).
- Whether the `sandbox` network provides DNS for the names `llm-gateway`/`mcp-gateway` is assumed from Docker's behaviour, not verified by running anything.

---

## 2. Data model

### Takeaway
Fourteen tables in one Postgres schema: `tasks`, `usage_events`, `tool_calls`, `accounts`, and the organisation chain `organisations → business_units → projects → memberships` with side tables `org_admins`, `bu_heads`, `project_repos`, `restrictions`, `member_grants`, `requests`. People are plain lower-case strings (`login`), never foreign keys. Money is not stored as balances: "used" is always recomputed from `tasks.reserved_usd` and `usage_events.cost_usd`.

### Cited Findings
Tables and columns (all from `src/models.py`):
- `tasks` (`Task`, lines 31-62): `id` uuid PK; `repo` String(200) NOT NULL ("owner/name"); `issue_number` int null; `request` Text; `model` String(100) null; `status` String(20) indexed, default `queued`; `created_by` String(100) (comment still says "GitHub login"); `max_turns`; `max_seconds`; `max_tokens` BigInteger; `created_at`, `started_at`, `finished_at`; `error` Text; `branch` String(200); `pr_url` String(500); `project_id` FK `projects.id` nullable, indexed (no ondelete); `reserved_usd` Numeric(10,4) default 0; `source` String(30) default `typed` ("typed", "github_issue" or "document"); `document_name` String(300); `tools` JSON list.
- `TaskStatus` values: `queued`, `running`, `succeeded`, `failed`, `limit_exceeded`, `cancelled`; `is_final` = not queued/running — lines 18-28. `CANCELLED` is defined but used nowhere else in `src/` (grep for `CANCELLED|cancel` finds only `models.py:24` and the worker's asyncio cancels).
- `usage_events` (`UsageEvent`, 65-80): `id` bigserial; `task_id` FK `tasks.id` ON DELETE CASCADE, indexed; `created_at`; `model`; `request_id` String(100) UNIQUE nullable; `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens` BigInteger; `cost_usd` Numeric(12,6).
- `tool_calls` (`ToolCall`, 83-95): `id`; `task_id` FK CASCADE; `created_at`; `server` String(100); `tool` String(200); `arguments` Text (JSON, truncated); `ok` bool; `duration_ms`.
- `accounts` (`Account`, 98-118): `login` String(100) PK (lower case); `name`; `password_hash` String(300) null until invite accepted; `invite_hash` String(100) indexed; `invite_expires_at`; `invited_by`; `created_at`; `last_sign_in_at`. There is no email column and no disabled/deleted flag.
- `organisations` (128-134): `id`, `name`, `monthly_limit_usd` Numeric(12,2), `created_at`.
- `org_admins` (137-141): PK (`org_id` FK CASCADE, `login`).
- `business_units` (144-151): `id`, `org_id` FK CASCADE, `name`, `monthly_limit_usd`; unique (`org_id`,`name`).
- `bu_heads` (154-158): PK (`bu_id` FK CASCADE, `login`).
- `projects` (161-170): `id`, `bu_id` FK CASCADE indexed, `name`, `limit_period` String(10) ("monthly"/"fixed"), `limit_usd`, `created_at`; unique (`bu_id`,`name`).
- `project_repos` (173-186): `id`, `project_id` FK CASCADE, `full_name` String(200) UNIQUE, `sandbox_image` String(200), `is_client`, `consent_by`, `consent_at`, `created_at`.
- `memberships` (189-204): `id`, `project_id` FK CASCADE, `login` indexed, `role` String(20) ("manager"/"member"), `designation` String(100), `limit_usd`, `tools_off` JSON list, `preferred_model`, `created_at`; unique (`project_id`,`login`).
- `restrictions` (207-218): `id`, `scope` String(20) ("org","bu","project","membership"), `scope_id` uuid indexed (not a foreign key), `kind` String(10) ("model"/"tool"), `item` String(100), `set_by`; unique (`scope`,`scope_id`,`kind`,`item`).
- `member_grants` (221-231): `id`, `membership_id` FK CASCADE, `kind` String(10), `item`, `granted_by`; unique (`membership_id`,`kind`,`item`).
- `requests` (`AccessRequest`, 234-255): `id`, `kind` String(10) ("budget","model","tool"), `requester` indexed, `target` String(20), `target_id` uuid, `approver_scope` String(20) ("project","bu","org"), `approver_id` uuid indexed, `item` String(100), `amount_usd`, `note` Text, `status` String(10) indexed ("open","approved","declined"), `decided_by`, `decided_at`, `decision_note`, `created_at`.

Migrations (`migrations/versions/`), in chain order: `74067c969292` (tasks, usage_events) → `e845fa62d9af` (usage_events.request_id + unique) → `d2e2b48579c5` (tool_calls) → `fbedeaef556a` (a `users` table keyed by `github_id`) → `4550bef06f1f` (organisation tables; adds `project_id`, `reserved_usd`, `source`, `document_name`, `tools` to `tasks`) → `3cbfb18f8411` (creates `accounts`, drops `users`). Head is `3cbfb18f8411` — revision/down_revision lines of each file, e.g. `3cbfb18f8411_accounts_replace_users.py:15-16`, `4550bef06f1f_organisation_structure.py:15-16,137-143`. Migrations run at orchestrator start (`compose.yaml:25`).

Limits and reservations:
- `committed(session, project_id=, bu_id=, login=, since=)` sums, per task, `greatest(reserved_usd, spent)` while status is in `ACTIVE = ("queued","running")`, else `spent` (sum of `usage_events.cost_usd`); joins `tasks` to `projects` (inner join, so tasks without a project never count); `login` filter is `lower(tasks.created_by)`; `since` filters on `tasks.created_at` — `orch/org.py:28,90-121`.
- `levels_for` returns four `Level`s, tightest first: member (`memberships.limit_usd`, project scope + login, period of the project), project, business unit (monthly), organisation (monthly) — `orch/org.py:142-153`. `project_since` = month start for monthly projects, `None` for fixed — `orch/org.py:138-139`. `month_start` is UTC — `orch/org.py:45-47`.
- Reservation at task creation: refuse if any level's `remaining < task_min_cost_usd` (message from `WHO_TO_ASK`), then `reserved = min(all remaining, task_max_cost_usd)` — `orch/api.py:203-207`. The membership row is locked `with_for_update()` for the duration of the request — `orch/api.py:155-157`.
- Release is implicit: when a task leaves queued/running, `committed` counts only its actual spend — `orch/org.py:106`.
- Hand-down checks: `check_org_limit`, `check_bu_limit`, `check_project_limit`, `check_member_limit` raise `HandOutError` when a limit would exceed what the level above has free, or drop below what is handed out below; fixed-period projects are not carved from the BU's monthly limit — `orch/org.py:164-211`.
- Prices: `PRICES` for `claude-fable-5-2`, `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5` (USD per million; input/output/cache_read), cache-write multipliers 1.25 (5 min) and 2 (1 h), Haiku long-prompt price above 100,000 prompt tokens; `cost_usd(model, usage)` quantised to 6 decimals; raises `KeyError` for unknown models — `src/pricing.py:10-77`.
- Model/tool catalogue is hard-coded: `CATALOG = {"model": {all PRICES keys}, "tool": {"context7", "playwright"}}` — `orch/org.py:31-36`.
- Allowed-list inheritance: `_off` loads `restrictions` for the given scope ids; `access_for_project` reports `blocked_by` (org/bu/project); `access_for_member` computes `open`, `blocked_by` ("org","bu","manager","project"), `granted`, `chosen` (tools are chosen unless in `memberships.tools_off`) — `orch/org.py:217-276`.

### Inferences
- `reserved_usd` is Numeric(10,4) while `usage_events.cost_usd` is Numeric(12,6); comparisons mix scales but stay exact in `Decimal`.
- Because a monthly window filters on `tasks.created_at`, a task created on the last day of a month and running into the next counts wholly against the old month.
- A monthly organisation/BU limit counts reservation for queued tasks, so a long queue can block new tasks even though nothing has been spent.
- There is no table for: audit events, notifications, sessions/runs within a task, pull-request state, specs/requirements, agent configuration (instructions/skills), schedules, external-system connections, API keys.

### Gaps
- The exact DDL in each migration was not compared column-by-column against `models.py`; only the operation list was read.

---

## 3. Task lifecycle end to end

### Takeaway
`POST /api/tasks` validates membership, model/tool access and money, inserts a `queued` row, and returns. An in-process worker loop claims rows with `FOR UPDATE SKIP LOCKED`, and `run_task` does everything else in one coroutine: token, host clone, sandbox, harness, collect, decide, commit, push, draft PR, cleanup. Nothing about a running task is persisted except its `running` status and the usage/tool-call rows the gateways report, so an orchestrator restart fails every running task and loses its transcript.

### Cited Findings
Entry (`create_task`, `orch/api.py:139-223`):
1. Multipart form fields: `project_id`, `repo_id` (both required), `source` (`typed` default), `request` (≤20,000 chars), `issue_number`, `model`, `document` — lines 145-151.
2. Caller must have a `memberships` row on the project (else 403 "You are not on this project."); repo must belong to the project — lines 154-163.
3. Model: explicit `model`, else `member.preferred_model`, else `settings.default_model` if open, else first open model; must be in the member's open models — lines 166-172. Tools: every catalogue tool with `chosen` true — line 173.
4. Source handling: `github_issue` calls `GitHubApp.issue_text(repo, n)` and prepends it to the typed text; `document` sanitises the name (`_safe_name`), allows `.md .txt .pdf .docx` up to 5 MB, and rewrites the request to point at `/task/input/<name>`; anything else but `typed` is 422 — lines 175-200, constants at 31-32, 134-136.
5. Money check and reservation — lines 203-207.
6. `Task(...)` insert with `max_turns/max_seconds/max_tokens` copied from settings; the document is written to `<data_dir>/tasks/<task_id>/input/<name>` before commit — lines 209-221.

Queue and claim (`orch/worker.py`):
- `CLAIM` SQL: `update tasks set status='running', started_at=now() where id = (select id from tasks where status='queued' order by created_at for update skip locked limit 1) returning id` — lines 17-26.
- `run_worker`: calls `recover_after_restart()`, then loops every 2 s, starting `asyncio.create_task(run_task(settings, task_id))` while fewer than `max_concurrent_tasks` are running; on shutdown cancels all — lines 54-67.
- `recover_after_restart`: `destroy_leftover_sandboxes()` (removes every container with label `stagix.task`), then sets every `running` task to `failed` with error "The orchestrator restarted while this task was running." — lines 29-44; `src/sandbox/docker.py:112-117`.

`run_task` (`orch/runner.py:175-298`), in order:
1. Load `Task`; load `ProjectRepo` by `full_name == task.repo` if `task.project_id` — 177-179.
2. `work = <data_dir>/tasks/<task_id>`; remove leftover `checkout`, `tree`, `out` — 180-183; `task_dir` at 140-141.
3. `model = task.model or settings.default_model`; tools = `task.tools` for project tasks, `["context7","playwright"]` for legacy tasks — 184-187.
4. `issue_task_token(...)` with `max_cost_usd=task.reserved_usd`, `models=[model]`, `tool_servers=[t for t in tools if t in GATEWAY_TOOL_SERVERS]` (`GATEWAY_TOOL_SERVERS = ("context7",)`, line 45) — 188-196.
5. Build `DockerSandbox(task_id, image, env)` with image `repo.sandbox_image` or legacy `settings.sandbox_images[task.repo]`; env: `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN` (the task token), `STAGIX_MCP_GATEWAY_URL`, `STAGIX_TOOLS`, `ANTHROPIC_MODEL`, `ANTHROPIC_DEFAULT_OPUS_MODEL`, `ANTHROPIC_DEFAULT_SONNET_MODEL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL`, `CLAUDE_CODE_SUBAGENT_MODEL` (all pinned to the one model) — 197-212.
6. Inside `try`: `GitHubApp(...).repo_access(task.repo)` (one-hour installation token restricted to that repo with `contents: write`, `pull_requests: write`; also reads `default_branch`) — 216-217; `src/github_app.py:59-76`.
7. Host clone: `git clone --quiet --depth 1 --branch <default_branch> https://github.com/<repo>.git <work>/checkout` with the token passed as an `http.extraheader` via `GIT_CONFIG_*` env; host git always runs with `GIT_ENV` (no global/system config, `HOME=/nonexistent`) and `GIT_SAFE` (`core.hooksPath=/dev/null`, `core.fsmonitor=false`, `protocol.file.allow=never`) — 33-41, 81-89, 218-223; `src/github_app.py:24-32`.
8. `sandbox.start()`; `copy_in(pack_dir(checkout), "/workspace")` (`.git` excluded); `copy_in(pack_files({"request.md", "config.json" = {"model","max_turns"}, optional "input/<document>"}), "/task")` — 225-231.
9. `sandbox.run_harness(timeout=task.max_seconds)`; output written to `work/harness.log` — 233-234.
10. `collect_results` (even after timeout): `copy_out("/task/out", 50 MB)` → `safe_extract` to `work/out`; parse `out/result.json` (must be a regular file and a dict); `clean_summary` strips signature lines; `copy_out("/workspace", 200 MB)` → `safe_extract` to `work/tree`; then `git --git-dir=<checkout>/.git --work-tree=<work>/tree add --all` and `diff --cached --binary` → `work/diff.patch` — 102-127, 236-243.
11. `_usage(task_id)` sums tokens and cost from `usage_events`; `decide_outcome(result, timed_out, tokens_used, max_tokens, cost_used, max_cost)` — precedence: time limit → money → tokens → no result → `outcome == "success"` → `error_max_turns` → failed — 56-78, 144-157, 246-254.
12. If `SUCCEEDED` and the diff is non-empty: fail if the task token bytes appear in the diff or summary (257-258); else `bot_identity`, `branch_name(task_id)` = `stagix/task-<first 8 hex>`, `title_from_request`, `commit_changes` (commit as `<slug>[bot]`), `git push origin HEAD:refs/heads/<branch>`, `open_draft_pr` (base = default branch, `draft: true`), body from `pr_body` (summary, `Closes #n` when `issue_number`, task id, requester, model) — 255-280; `orch/pull_request.py:8-38`; `src/github_app.py:87-105`.
13. Any exception → `FAILED` with "Platform error: ..." — 281-283.
14. `finally`: `sandbox.destroy()`; delete `checkout` and `tree`; write `status`, `error`, `branch`, `pr_url`, `finished_at`; `_revoke_token` at both gateways — 284-298.

Limits enforcement during the run:
- Time: `asyncio.wait_for` around the harness `docker exec`; on timeout kills the exec client and runs `kill -9 -1` in the container — `src/sandbox/docker.py:80-103`.
- Turns: passed to the SDK as `max_turns` inside the sandbox — `images/harness/run_task.py:112`.
- Tokens and money: checked by each gateway's `Ledger.admit` before each call — `src/task_ledger.py:136-153`.

States and what is stored where:
- Postgres: the `tasks` row (status transitions `queued → running → succeeded | failed | limit_exceeded`), `usage_events`, `tool_calls`.
- Disk under `<data_dir>/tasks/<task_id>/` (volume `taskdata`): `input/<document>` (at creation), `harness.log`, `out/transcript.jsonl`, `out/result.json`, `diff.patch`; `checkout/` and `tree/` only during the run — `orch/runner.py:140-141,234,286-288`; served by `ARTIFACTS` map `orch/api.py:262-266`.
- A `succeeded` task with an empty diff ends `SUCCEEDED` with no branch and no `pr_url` (the PR block is skipped when `diff.strip()` is empty) — `orch/runner.py:255`.

Lost on an orchestrator restart (`recover_after_restart`):
- The sandbox itself (force-removed), therefore `/task/out/transcript.jsonl`, `result.json` and the working tree, which exist only in the sandbox's tmpfs until `collect_results` — `src/sandbox/docker.py:63-66`, `orch/runner.py:109,122`.
- `harness.log` (only written after the harness returns) — `orch/runner.py:233-234`.
- The task ends `failed`; queued tasks are untouched and are picked up again. Usage and tool-call rows already reported survive. The token is not explicitly revoked on this path, but gateway-state reports `active=False` because status is no longer `running` — `orch/internal.py:67`.

### Inferences
- Everything from clone to PR is one linear coroutine with no persisted phase, so adding verification rounds, review rounds, cancel or resume means restructuring `run_task` into persisted steps, not adding a flag.
- The sandbox stays alive after the harness exits (its main process is `sleep infinity`, `src/sandbox/docker.py:68`) and is only removed in `finally`. That gives a natural window, already used by `collect_results`, in which the platform could `docker exec` its own lint/build/test commands and re-run the harness with the failures, while the task is still `running` and its token still valid (TTL is `max_seconds + 300`, so extra rounds would need a longer TTL or a re-issued token).
- The transcript is opened in append mode (`images/harness/run_task.py:122`), so a second harness run in the same sandbox would extend it; but `make_baseline_commit` runs on every start and would fold the first round's changes into a new "Baseline" commit inside the sandbox (`run_task.py:95-103,151`), changing what the agent's own `git diff` shows. The host diff is unaffected because it uses the host clone.
- `--depth 1` means the agent never sees history, and the base commit SHA is not recorded anywhere, which matters for "bring a PR up to date".

### Gaps
- Whether a `docker exec`'d harness keeps running inside the container after the orchestrator process dies was not tested (relevant to restart-safe execution). The current code removes the container on restart regardless.

---

## 4. Sandbox

### Takeaway
One hardened plain Docker container per task, driven entirely through the `docker` CLI over the host socket. No host mounts; files move as tar streams over `docker exec`. The harness is a single Python script baked into each repo's image; its instructions, built-in tool list and tool notes are constants in that script.

### Cited Findings
- `docker run` flags (`DockerSandbox.start`, `src/sandbox/docker.py:56-69`): `--detach`, `--name stagix-task-<task_id>`, `--label stagix.task=<task_id>`, `--network stagix-sandbox`, `--read-only`, `--cap-drop ALL`, `--security-opt no-new-privileges`, `--user 1000:1000`, `--pids-limit 512`, `--memory 4g`, `--cpus 2`, `--tmpfs /workspace:exec,uid=1000,gid=1000,size=1g`, `--tmpfs /task:uid=1000,gid=1000,size=64m`, `--tmpfs /tmp:exec,size=512m`, `--tmpfs /home/agent:uid=1000,gid=1000,size=256m`, `--env K=V` for each env entry, image, command `sleep infinity`.
- Not set: `--runtime`, a custom seccomp/AppArmor profile, `--memory-swap`, ulimits, `--ipc`, disk quota beyond the tmpfs sizes (read from the same lines).
- `copy_in`: `docker exec --interactive <name> tar -x -C <dest>` with the archive on stdin — 71-72. `copy_out`: `docker exec <name> tar -c -C <path> --exclude=./.git .` with an output byte cap that kills the process and raises `UnsafeArchive` — 74-78, 31-43.
- `run_harness`: `docker exec <name> /opt/stagix/venv/bin/python /opt/stagix/run_task.py`, stdout+stderr combined, `communicate()` (no streaming), last 200,000 bytes kept; on timeout returns `(None, b"")` — 16, 80-95.
- `destroy`: `docker rm --force --volumes` — 105-109.
- `safe_extract` (`src/sandbox/archive.py:68-132`): only regular files, directories and symlinks; skips absolute paths, `..`, any path with a `.git` component, hard links, devices, pipes; never writes through a symlink (`O_NOFOLLOW`, parents must be real directories); caps of 200 MB and 20,000 entries (the `/task/out` call still uses the default 200 MB extract cap after a 50 MB transfer cap); file mode reduced to 0755/0644; symlinks are created last and never opened. Returns the list of skipped names, which `collect_results` discards (`orch/runner.py:109,122`).
- `pack_dir` excludes any `.git` component and sets owner uid/gid 1000; `pack_files` builds a small tar with 0644 files — `src/sandbox/archive.py:22-54`.
- Sandbox image for the test repo (`images/qualys-was-report-converter/Dockerfile`): base `python:3.11-slim-bookworm` plus Node 22 copied in; `git`, `ripgrep`; `@playwright/mcp@0.0.86` with Chromium; the repo's `requirements-dev.txt`; a separate venv `/opt/stagix/venv` with `claude-agent-sdk==0.2.190`; `COPY --from=harness run_task.py /opt/stagix/run_task.py`; user `agent` uid 1000; env `CLAUDE_CONFIG_DIR=/home/agent/.claude`, `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`, `DISABLE_TELEMETRY=1`, `DISABLE_ERROR_REPORTING=1`, `DISABLE_UPDATES=1` — lines 13-61. Built by hand with the target repo as build context — lines 8-11.
- Harness (`images/harness/run_task.py`):
  - Reads `/task/config.json` (`model`, `max_turns`) and `/task/request.md`; writes `/task/out/transcript.jsonl` (one JSON line per SDK message, flushed per message) and `/task/out/result.json` — 18-20, 122-126, 146-156.
  - `ClaudeAgentOptions`: `cwd=/workspace`; `system_prompt` = preset `claude_code` with `append=instructions()`; `setting_sources=["project"]` (the repo's own `CLAUDE.md`/project settings); `permission_mode="dontAsk"`; `tools=TOOLS` (`Read, Write, Edit, Glob, Grep, Bash`); `allowed_tools` adds `mcp__<name>__*` for enabled tool servers; `disallowed_tools=["WebSearch","WebFetch"]` — 22, 106-119.
  - Tool servers: `playwright` as a local stdio server (`playwright-mcp --headless --isolated --no-sandbox --browser chromium`); `context7` as HTTP at `<STAGIX_MCP_GATEWAY_URL>/mcp/context7` with `Authorization: Bearer <task token>`; enabled set comes from env `STAGIX_TOOLS` filtered to keys of `TOOL_NOTES` — 23-58.
  - `INSTRUCTIONS` is a module constant (unattended, no internet, do not commit/push, final message becomes the PR description, no signature) with a `{tools}` slot — 61-78.
  - `result.json` fields: `outcome` (SDK `subtype`), `is_error`, `error`, `summary`, `num_turns`, `duration_ms`, `stop_reason`; exit code 0 only on `success` — 133-156.
  - `make_baseline_commit`: `git init`, add all, commit "Baseline" inside `/workspace` so the agent can diff — 95-103.

### Inferences
- Because the harness and SDK version are copied into each repo image, changing instructions, tools or the SDK means rebuilding every repo image. Per-task variation is possible today only through env vars and `/task/config.json`.
- `setting_sources=["project"]` means a repo's own `.claude/` content (settings, and any skills or hooks the SDK honours from project settings) already influences the agent. That is the existing, unreviewed channel for "agent optimisations": whoever can merge to the repo controls it.
- `/task` and `/task/out` are writable by uid 1000, the same user the agent's Bash runs as, so `transcript.jsonl` and `result.json` can be rewritten by the agent. The code treats them as untrusted for parsing, but they are also the only record of what the agent did; they are not audit-grade.
- Playwright and built-in tool use (Bash, Read, Edit) are visible only in that agent-writable transcript; only Context7 calls are logged independently.
- The driver surface the runner depends on is small (`start`, `copy_in`, `copy_out`, `run_harness`, `stop_processes`, `destroy`, `destroy_leftover_sandboxes`), with no abstract interface; `checks/phase0_checks.py` also uses `DockerSandbox` directly (line 99).

### Gaps
- Which exact project-level settings the pinned SDK version loads under `setting_sources=["project"]` (hooks, skills, MCP config) was not verified; it depends on the SDK, not on this repo.

---

## 5. Gateways

### Takeaway
Both gateways are thin pass-through proxies that authenticate the task token, ask the shared in-memory `Ledger` whether the task is still running and inside budget, add the real upstream credential, and report a summary row to the orchestrator in the background. Neither stores request or response content. The LLM gateway is wired to exactly one provider (Anthropic Messages API).

### Cited Findings
LLM gateway (`src/llm_gateway/app.py`):
- Route `/v1/{path}` for GET and POST; token from `x-api-key` or `Authorization: Bearer` — 56-60, 102-110.
- Allowed upstream paths: POST `messages`, POST `messages/count_tokens`, GET `models`, GET `models/<id>`; everything else 404 — 48-53, 112-113.
- `ledger.admit(claims)`: 401 if task ended, 403 if budget used up, 503 if the orchestrator cannot be asked — 115-124.
- For POST: body must be a JSON object; a missing `model` is filled with `settings.default_model` (the body is re-serialised); the model must be in `PRICES` (400) and in `claims.models` when present (403) — 126-144.
- Forwarded request headers: `content-type`, `accept`, `anthropic-version`, `anthropic-beta`, `user-agent`; sets `x-api-key` to the real key and `accept-encoding: identity`; forwarded response headers: `content-type`, `request-id`, `retry-after`, `anthropic-ratelimit-*` — 39-40, 146-163.
- Single upstream client with `base_url=settings.anthropic_base_url`, timeout 600 s — 76-80.
- Usage is counted only for POST `messages` with status 200; streamed responses are relayed chunk by chunk through `UsageReader.feed_stream`, and `record()` runs in `finally` (also when the client disconnects) — 164-199.
- `UsageReader` reads `message_start.message` (model, id, usage) and merges cumulative `message_delta.usage`; maps `cache_creation_input_tokens` and `cache_creation.ephemeral_1h_input_tokens` into 5-minute and 1-hour cache writes — `src/llm_gateway/sse.py:21-71`.
- `record()` builds `UsageReport(task_id, model, usage, cost_usd(model, usage), request_id = upstream "request-id" header or message id)`; the model is the response's model if it is in `PRICES`, else the requested one — 167-180.
- `POST /internal/revoke/{task_id}` → `ledger.revoke` — 93-100.

Ledger (`src/task_ledger.py`):
- Per-task `_Entry(active, tokens_used, checked_at, cost_used, revoked)` in a dict; state is fetched from the orchestrator when unknown or stale (30 s for active tasks, 5 s for inactive; never again once revoked) and merged with `max()` of local and remote counts — 120-160.
- `admit` raises `TaskNotActive`, or `BudgetExhausted` when `tokens_used >= claims.max_tokens` or `cost_used >= claims.max_cost_usd` — 148-153.
- `record` adds the finished call's tokens and cost locally and posts to the orchestrator in a background asyncio task with 5 attempts and exponential back-off, then logs and drops — 162-190.

Orchestrator side (`orch/internal.py`):
- `GET /internal/tasks/{id}/gateway-state` → `active = (status == running)`, summed tokens and cost — 54-67.
- `POST /internal/usage` inserts a `usage_events` row with `ON CONFLICT (request_id) DO NOTHING` — 70-79.
- `POST /internal/tool-calls` inserts a `tool_calls` row — 91-98.

MCP gateway (`src/mcp_gateway/app.py`):
- `POST /mcp/{name}`; GET/DELETE return 405 (no server-initiated stream, no sessions kept) — 116-121.
- Checks: bearer task token; server name in `settings.servers` (404); `claims.tool_servers` contains the name when the claim is present (403); `ledger.admit` (both ended and budget-exhausted map to 401) — 123-143.
- Parses the JSON-RPC body (single or batch); for `tools/call` messages, any tool not in `server.allowed_tools` causes the whole request to be answered with JSON-RPC errors and a failed `ToolCallReport`; nothing is forwarded — 145-177.
- Forwards with headers `content-type`, `accept`, `mcp-session-id`, `mcp-protocol-version` plus the server's own credential headers; response capped at 5 MB (checked after it is fully read) — 38-41, 179-191.
- `tools/list` responses are filtered to the allowlist (JSON or event-stream) — 193-202.
- Every `tools/call` is reported with `server`, `tool`, `arguments` (JSON, first 4,000 chars), `ok`, `duration_ms` — 157-168, 204-209.
- Only `tools/call` and `tools/list` get special handling; other JSON-RPC methods are forwarded unchanged — 150-151, 171, 193.

Money limit enforcement: the check is before each call; cost is added after the call finishes — `src/task_ledger.py:136-153,162-168`. goal.md records the consequence: "a task can overshoot by the cost of one call. A task with $0.068 set aside ended at $0.083" — `goal.md:106`.

### Inferences
- The docstring says the gateway "routes by model name" (`llm_gateway/app.py:4`) but there is one upstream client, one key setting, an Anthropic-only path allowlist, Anthropic-specific header names and an Anthropic-specific usage parser. A second provider needs: per-provider settings and client, a model→provider map (today `PRICES` doubles as the model allowlist), a usage reader per wire format, and prices per provider.
- The overshoot can be larger than one call when the agent makes parallel calls (sub-agents are allowed; `CLAUDE_CODE_SUBAGENT_MODEL` is set), because `admit` does not reserve anything for in-flight calls.
- An exact stop needs the gateway to bound each call before sending it. The gateway already parses and can rewrite the request body (it does so for the default model), so clamping `max_tokens` to what the remaining money buys, plus an in-flight reservation in `_Entry`, fits in `proxy()` and `Ledger` without a protocol change.
- The gateway sees every prompt and completion in full and is outside the agent's control, so it is the only place where a tamper-proof, restart-proof session record can be captured today. It currently discards the content.
- The ledger is per process: two replicas of a gateway would each count separately and reconcile only at the 30-second re-check.
- If a streamed call is cut off by the client before `message_delta`, the recorded output tokens are whatever `message_start` carried, so cost can be under-recorded for aborted calls.
- Usage reports are dropped after five failed attempts (about 31 s of back-off), for example during an orchestrator restart; that spend is then missing from the database permanently.

### Gaps
- No file shows an egress firewall for the gateways; goal.md lists it as open ("The MCP gateway's outbound calls are limited by its settings, not by a firewall", `goal.md:279`).

---

## 6. Permissions, privacy, sign-in

### Takeaway
Identity is a signed cookie holding only `{"login": ...}`; authorisation is recomputed per request by `load_roles` into a `Roles` object and checked inline in each endpoint. "Numbers vs content" is enforced by two small predicates in `api.py`. There is no central policy layer, no audit trail, and no non-browser authentication.

### Cited Findings
- Session: Starlette `SessionMiddleware`, cookie `stagix_session`, `max_age` 7 days, `same_site="lax"`, `https_only` only when `public_url` starts with `https://`, signed with `stagix_session_secret` — `orch/app.py:39-46`.
- `current_user(request)` returns `request.session["user"]["login"]` or raises 401; it does not look the account up — `orch/auth.py:34-39`.
- Sign-in endpoints (`orch/auth.py`): `GET /auth/state` (public; `has_accounts`), `POST /auth/first-account` (only while `accounts` is empty), `POST /auth/sign-in`, `GET /auth/invite/{token}` (public), `POST /auth/invite` (accept invite or reset; one-time), `POST /auth/password`, `POST /auth/logout` — lines 66-156.
- Lockout: in-memory dict `_failures`, 5 wrong passwords lock that name for 60 s — `orch/auth.py:29-31,93-102`.
- Passwords: `hashlib.scrypt` with n=2^15, r=8, p=1, 16-byte salt, 32-byte key, stored as `scrypt$n$r$p$salt$digest`; minimum 10, maximum 200 characters; a dummy hash is computed for unknown accounts; comparison with `hmac.compare_digest` — `orch/accounts.py:19-56`.
- Invites: `secrets.token_urlsafe(32)`, only its SHA-256 stored, 7-day expiry; `ensure_account` creates a password-less account and returns a token only when the account is new; link format `<public_url>/#/invite/<token>` — `orch/accounts.py:59-83`, `orch/org_api.py:79-86`.
- Login format: `^[a-z0-9][a-z0-9._-]{1,39}$` — `orch/accounts.py:18`; API type `Login` with the same shape — `orch/org_api.py:41`.
- Roles: `load_roles` → `Roles(login, org, is_org_admin, bu_head_of, manager_of, member_of)`; the organisation is "the first organisation by `created_at`" (`get_org`); the admin check is `OrgAdmin.login == who` without an organisation filter — `orch/org.py:50-84`. Dependency `Me = Depends(get_roles)` — `orch/org_api.py:44-48`.
- Task visibility: `_sees_content` = creator or Project Manager of the task's project; `_sees_numbers` = organisation admin or head of the project's business unit; `_present` blanks `title`, `request`, `issue_number`, `document_name`, `error`, `branch`, `pr_url` when the viewer lacks content rights; `_task(..., content=True)` guards tool calls and artifacts — `orch/api.py:89-126,240-247,255-279`.
- `list_tasks` filter: own tasks, tasks of managed projects, tasks of headed BUs; admins see all — `orch/api.py:226-237`.
- Project visibility: `can_see_project` = admin, BU head, or member; members list only for manager/head/admin — `orch/org_api.py:105-106,398-406`.
- Self-dealing rules: `_may_set_limit` (a Project Manager cannot set their own limit; the BU head can set anyone's) — `orch/org_api.py:445-449`; `_can_decide` returns False for the requester — `orch/org_api.py:768-775`.
- Restrictions: `_may_restrict` — org scope by an admin, bu scope by its head, project scope by its manager, membership scope by the project's manager — `orch/org_api.py:669-681`.
- Requests routing: budget goes one level up; model/tool goes to the highest level that blocks it (`blocked_by`), defaulting to the project — `orch/org_api.py:720-747`; `_grant` raises limits (subject to hand-down checks) or deletes restrictions / adds a `member_grants` row — `orch/org_api.py:827-856`.
- CSRF: there is no CSRF token or Origin check anywhere in `src/` (the only defence named in code is the comment "the cookie is not sent on cross-site POSTs" on `same_site="lax"`, `orch/app.py:44`).
- Recovery tool: `tools/accounts.py` creates accounts or resets passwords directly in the database from the host — `tools/accounts.py:1-30`.

### Inferences
- Sessions are stateless: a password reset, a removed membership or a removed admin does not invalidate an existing cookie. Role changes still take effect immediately because roles are loaded per request, but there is no way to sign someone out, and no account can be disabled (no column for it).
- The only seam for company sign-in is `request.session["user"] = {"login": ...}` (set at `orch/auth.py:86,105,138`) plus `current_user`. An OIDC/AD callback can set the same key. The obstacle is the login format: an email address or UPN contains `@` and can exceed 40 characters, which `LOGIN_PATTERN`, the `Login` type and the String(100) columns' conventions do not allow. A mapping from directory identity to stagix login (or a relaxed pattern) is needed, and every table that stores a login string is affected because logins are not foreign keys.
- Machine callers (a board webhook, a chat bot, the security agent, CI) cannot authenticate at all: the only schemes are the browser cookie, the internal bearer secret (for `/internal/*`) and task tokens (for gateways).
- Authorisation is hand-written in about 30 endpoints; adding roles such as "reviewer", "business analyst" or "security lead" means touching `Roles`, `load_roles`, the `Literal["manager","member"]` types (`orch/org_api.py:434,440`) and each inline check. `memberships.designation` is free text and "controls nothing" (`goal.md:166`).

### Gaps
- The exact cookie attributes emitted at runtime were not observed (no requests were made).

---

## 7. Web UI and HTTP endpoints

### Takeaway
A build-less single-page app: `index.html` loads ES modules from `/static/js/`, using a vendored `htm`+Preact bundle, hash routing and `fetch` with the session cookie. All data comes from the JSON API below.

### Cited Findings
- Files: `orch/static/index.html` (16 lines, loads `/static/js/app.js` as a module); `js/app.js` (shell, sign-in, invite, routing; 174 lines); `js/lib.js` (`api`, `get`, `send`, `useLoad(loader, deps, refreshMs)`, `useAction`, `money`, `duration`, `statusText`, `Meter`, `Modal`, `EditAmount`, `Toggle`; 207 lines); `js/pages-tasks.js` (`TasksPage`, `TaskPage`, new-task form; 296 lines); `js/pages-org.js` (`SetupPage`, `OverviewPage`, `ProjectsPage`, `ProjectPage`, `SpendPage`, `RequestsPage`, `OrganisationPage`; 619 lines); `js/charts.js`; `style.css`; `vendor/htm-preact.js`, `vendor/plus-jakarta-sans.woff2`.
- Routes (hash): `#/` Overview, `#/tasks`, `#/tasks/<uuid>`, `#/projects`, `#/projects/<uuid>`, `#/spend`, `#/requests`, `#/organisation` (only when the user manages something), `#/invite/<token>` — `js/app.js:124,144-158`.
- `api()` wraps `fetch`, sends JSON when `json` is given, throws `SignedOut` on 401, and surfaces `detail` from error bodies — `js/lib.js:25-48`. The new-task form posts `FormData` to `/api/tasks` — `js/pages-tasks.js:88`.
- The task page loads `result`, `diff`, `tool-calls` and `transcript` in parallel and renders the transcript client-side — `js/pages-tasks.js:224-238`.
- `index.html`'s `<noscript>` text still says "Sign in with GitHub to use stagix" — `orch/static/index.html:12`.

HTTP endpoints of the orchestrator (who may call):

| Method and path | Who | Source |
|---|---|---|
| `GET /healthz`, `GET /`, `GET /static/*` | anyone | `orch/app.py:51-62` |
| `GET /auth/state`, `POST /auth/first-account`, `POST /auth/sign-in`, `GET /auth/invite/{token}`, `POST /auth/invite` | anyone (first-account only while no account exists) | `orch/auth.py:66-139` |
| `POST /auth/password`, `POST /auth/logout` | signed in | `orch/auth.py:142-156` |
| `GET /internal/tasks/{id}/gateway-state`, `POST /internal/usage`, `POST /internal/tool-calls` | bearer internal secret | `orch/internal.py:54-98` |
| `GET /api/me` | signed in | `orch/org_api.py:117` |
| `POST /api/setup` | any signed-in account while no organisation exists | `orch/org_api.py:136` |
| `GET /api/org` | signed in (full detail for org admin, name only otherwise) | `orch/org_api.py:152` |
| `PATCH /api/org`, `PUT`/`DELETE /api/org/admins/{login}` | org admin | `orch/org_api.py:176-214` |
| `POST /api/business-units`, `PATCH /api/business-units/{id}`, `PUT`/`DELETE /api/business-units/{id}/heads/{login}` | org admin | `orch/org_api.py:230-283` |
| `GET /api/business-units` | org admin (all) or BU head (own) | `orch/org_api.py:286` |
| `POST /api/business-units/{id}/projects`, `PATCH /api/projects/{id}` | head of that BU | `orch/org_api.py:333-367` |
| `GET /api/projects`, `GET /api/projects/{id}` | admin, BU head, or member (detail varies) | `orch/org_api.py:370-426` |
| `POST /api/projects/{id}/members`, `PATCH`/`DELETE /api/memberships/{id}` | Project Manager or BU head (manager appointments and removals: BU head only) | `orch/org_api.py:452-515` |
| `PATCH /api/memberships/{id}/choices` | that member only | `orch/org_api.py:523` |
| `POST /api/accounts/{login}/invite` | org admin for anyone; head/manager for a pending person they brought in | `orch/org_api.py:541-564` |
| `GET /api/sandbox-images` | signed in | `orch/org_api.py:605` |
| `POST /api/projects/{id}/repos`, `DELETE /api/repos/{id}` | Project Manager | `orch/org_api.py:617-655` |
| `PUT /api/restrictions` | the level that manages the scope | `orch/org_api.py:684` |
| `POST /api/requests`, `GET /api/requests`, `POST /api/requests/{id}/decision` | requester / the approving level | `orch/org_api.py:750-824` |
| `GET /api/spend?month=YYYY-MM` | signed in, rows filtered by role | `orch/org_api.py:862` |
| `GET /api/config` | signed in | `orch/api.py:129` |
| `POST /api/tasks` | member of the project | `orch/api.py:139` |
| `GET /api/tasks`, `GET /api/tasks/{id}` | per visibility rules (numbers or content) | `orch/api.py:226-252` |
| `GET /api/tasks/{id}/tool-calls`, `GET /api/tasks/{id}/{diff|transcript|result}` | creator or Project Manager | `orch/api.py:255-279` |

Gateway endpoints: LLM gateway `GET /healthz`, `POST /internal/revoke/{task_id}`, `GET|POST /v1/{path}` — `src/llm_gateway/app.py:89-103`; MCP gateway `GET /healthz`, `POST /internal/revoke/{task_id}`, `GET|DELETE /mcp/{name}` (405), `POST /mcp/{name}` — `src/mcp_gateway/app.py:104-122`.

There is no endpoint to cancel, retry, delete or archive a task, to delete a project/BU, to stream progress, or to receive a webhook.

### Inferences
- With no build step and about 1,300 lines of page code in two files, new sections (Specs, Proposals, Security, Audit) are additive: a new `pages-*.js` module, a nav entry at `app.js:144` and a route at `app.js:154-158`.
- Live progress needs either polling (the `refreshMs` parameter of `useLoad` exists for that) or a new streaming endpoint; nothing server-side produces incremental data today.

### Gaps
- Which pages actually pass a `refreshMs` to `useLoad` (that is, whether the task list or task page polls) was not confirmed; a grep for numeric intervals in the page files returned nothing conclusive.
- `pages-org.js`, `pages-tasks.js`, `charts.js` and `style.css` were only skimmed for API calls, not read in full.

---

## 8. Tests and checks

### Takeaway
About 120 pytest tests cover the rules (organisation, access, money), both gateways with fake upstreams, tokens, pricing, archive safety, PR text and outcome decisions. They need the compose Postgres on `127.0.0.1:54329`. The runner, worker, Docker driver and harness have no unit tests; they are exercised only by `checks/phase0_checks.py` against the live platform.

### Cited Findings
- `tests/conftest.py`: sets `POSTGRES_DB=stagix_test` before settings load; drops/creates the database and runs `alembic upgrade head`; truncates all 14 tables per test; overrides `current_user` to act as a named person (`act`), swaps `get_github_app` for `FakeGitHubApp`; fixture `world` builds org "Acme" → BU "Engineering" → project "Converter" with `ada` (admin), `bea` (head), `pam` (manager), `mo` (member, $20) and one repo; helper `start_task` — lines 1-145.
- Test files and what their test names cover: `test_auth.py` (first account, sign-in, lockout, invites, resets, password change — 12 tests), `test_org_structure.py` (roles, hand-down limits, repos, client consent, project visibility — 12), `test_org_access.py` (catalogue, restrictions, choices, requests and approvals — 12), `test_tasks.py` (starting tasks, reservation and release, each level stopping a task, monthly vs fixed, tools, model, issue and document sources, who sees what, spend — 16), `test_orchestrator_internal.py` (internal secret, gateway-state, usage idempotency, tool calls — 6), `test_llm_gateway.py` (token checks, key replacement, usage/cost, streaming, budgets, revoke, orchestrator down, model rules, path allowlist — 20+), `test_mcp_gateway.py` (token, allowlist, tool list filter, error logging, per-task server switch — 8), `test_tokens_and_pricing.py` (8), `test_sandbox_archive.py` (9), `test_pull_request.py` (5), `test_runner_outcome.py` (7, `decide_outcome` only), `test_github_app.py` (4, with a fake transport) — function names listed by `grep "def test_"`.
- `checks/phase0_checks.py` (474 lines): nine numbered live checks — tool servers used, no internet/no real keys from inside a sandbox (hashes of 32 real secrets compared), token refused after the task ends, limits, orchestrator killed mid-task, planted symlink and git hook, records for every task; it inserts tasks straight into the database (`insert_task`) and uses `DockerSandbox` directly — lines 39-110, 120-459.
- `checks/org_runthrough.py` (152 lines): the organisation model end to end with a temporary organisation; "Runs only before an organisation exists" — `goal.md:368`.
- How to run: `uv run pytest`, `uv run python checks/phase0_checks.py`, `uv run python checks/org_runthrough.py`, `uv run python tools/accounts.py` — `goal.md:366-369`.
- `tasks/phase0/` holds the ten issue texts used as the test backlog, a PR-prep note and `publish.sh`.

### Inferences
- Gaps in automated coverage: `run_task` (no test with a fake sandbox and fake GitHub), `collect_results`/`commit_changes` (real git), `worker.py` claim/recovery, `DockerSandbox`, the harness script, the UI, and concurrency (two tasks racing for the same remaining money).
- `run_task` constructs `GitHubApp` and `DockerSandbox` itself (`orch/runner.py:197,216`), so it cannot be tested without Docker and GitHub until those are injected. Any multi-step rework of the runner should introduce that seam first.
- There is no CI configuration in the repo (no workflow files in the tracked list).

### Gaps
- Tests were not executed; the "122 passing" figure is goal.md's claim (`goal.md:81`), not verified here.

---

## 9. Extension points for each planned capability

### Takeaway
Three things are reusable almost as they are: the task token (signed, scoped, stateless), the reservation/ledger money model, and the `restrictions`/`requests` scope-and-approval pattern. Three structural assumptions get in the way of nearly every new capability: `run_task` is one unpersisted coroutine that always clones a repo and at most opens one new PR; the harness and its instructions are baked into per-repo images; and there is no identity for non-human callers, no scheduler and no notification channel.

### Cited Findings (what exists that each capability attaches to)

**(1) Business-analyst work (requirements, stories, specs feeding tasks)**
- Nearest existing concept is the `document` source: one uploaded file per task, stored at `<data_dir>/tasks/<id>/input/<name>` and copied to `/task/input/` — `orch/api.py:186-196,217-220`, `orch/runner.py:229-230`.
- A task must have a repo: `tasks.repo` is NOT NULL (`src/models.py:35`), `repo_id` is a required form field (`orch/api.py:146`), and `run_task` always clones and needs a sandbox image (`orch/runner.py:199,216-223`).
- A task can already finish without a PR (empty diff) — `orch/runner.py:255`. Output other than a diff exists only as `result.json.summary` and whatever is in `/task/out` (capped at 50 MB, 64 MB tmpfs) — `orch/runner.py:109`, `src/sandbox/docker.py:64`.
- Content visibility is "creator and Project Manager only" (`orch/api.py:89-91`); members do not see each other's tasks (`goal.md:206`).
- Roles are only `manager`/`member`; `designation` is a label (`src/models.py:198-199`).

**(2) Developer-proposed agent optimisations, effective only after approval**
- Approval workflow to reuse: `requests` table and `create_request` → `_route` → `_can_decide` → `decide` → `_grant` (`orch/org_api.py:703-856`), including "nobody decides their own" and "approve for one person or the whole project" (`DecisionIn.for_whole_project`).
- Scope inheritance to reuse: `restrictions(scope, scope_id, kind, item)` with `_off` and `access_for_member` (`orch/org.py:217-276`).
- Constraints: `requests.kind` and `restrictions.kind` are String(10) and typed `Literal["budget","model","tool"]` / `Literal["model","tool"]` (`src/models.py:216,240`, `orch/org_api.py:664,704`); `item` is String(100); there is no column for content, versions or diffs.
- Where approved content would be applied: the env dict and `/task` files assembled in `run_task` (`orch/runner.py:200-211,227-231`) and read by the harness (`config.json` is read at `images/harness/run_task.py:149`; `INSTRUCTIONS`, `TOOLS`, `TOOL_NOTES` are constants at lines 22-26, 68-78; `setting_sources=["project"]` at line 110).
- Tool names are defined in four places that must agree: `CATALOG["tool"]` (`orch/org.py:33-36`), `GATEWAY_TOOL_SERVERS` (`orch/runner.py:45`), harness `TOOL_NOTES`/`mcp_servers()` (`run_task.py:23-58`), and `MCPGatewaySettings.servers` (`src/config.py:131-141`).

**(3) Durable telemetry of every session**
- Recorded independently of the sandbox today: `usage_events` (per model call: model, token counts, cost, provider request id) and `tool_calls` (gateway tools only) — `orch/internal.py:70-98`.
- Recorded only from inside the sandbox, after the run: `transcript.jsonl`, `result.json`; plus `harness.log` and `diff.patch` produced on the host — `orch/runner.py:109-126,234`.
- The reporting path to reuse: `OrchestratorLink` protocol, `HttpOrchestratorLink`, `Ledger._in_background` with retries — `src/task_ledger.py:61-114,174-190`.
- The sandbox image sets `DISABLE_TELEMETRY=1` and the sandbox can reach only the two gateways — `images/qualys-was-report-converter/Dockerfile:56-61`, `compose.yaml:63,92-99`.
- No retention, deletion or export code exists; `usage_events`/`tool_calls` cascade on task delete (`src/models.py:71,89`) but nothing deletes tasks. goal.md leaves retention open (`goal.md:332`).

**(4) Per-project standing security agent ("Bob")**
- There is no scheduler; the only background loop is `run_worker` polling the queue every 2 s — `orch/worker.py:54-63`.
- Task creation logic lives inside the HTTP handler `create_task` and requires a signed-in member with a `memberships` row and personal limit — `orch/api.py:139-223`.
- Outbound internet exists only in the orchestrator (GitHub API, `src/github_app.py:15`) and the gateways; sandboxes have "no internet access and no package registry" and the agent is told to stop if a new dependency is needed — `images/harness/run_task.py:73`.
- Branch and PR output already matches "fix on a branch": `stagix/task-<id8>` and a draft PR — `orch/pull_request.py:8-9`, `orch/runner.py:261-280`.
- There is no notification mechanism and no contact address on `accounts` — `src/models.py:98-118`.

**Platform-run verification with failures sent back to the agent**
- Hook point: between `run_harness` and the outcome decision, `orch/runner.py:233-254`; the container is still running and `DockerSandbox` already runs arbitrary `docker exec` commands (`src/sandbox/docker.py:71-78,101`).
- No per-repo definition of lint/build/test commands exists; `project_repos` has only `sandbox_image` (`src/models.py:173-186`). The agent is merely instructed to "run the project's tests before you finish" (`run_task.py:75`).

**Pull-request review feedback loop**
- `GitHubApp` has `repo_access`, `issue_text`, `bot_identity`, `open_draft_pr` only — `src/github_app.py:59-105`. Installation tokens already carry `pull_requests: write` (line 61).
- Stored about a PR: `tasks.branch`, `tasks.pr_url` only (no number, head SHA, base SHA, state) — `src/models.py:51-52`.
- `run_task` always clones the default branch and pushes to a branch name derived from the task id — `orch/runner.py:219-221,261,266`.

**Second-model reviewer**
- A model can be called only with a task token for a `running` task whose `models` claim lists it; `run_task` issues `models=[model]` (one model) — `orch/runner.py:194`, `src/llm_gateway/app.py:142-144`. The orchestrator holds no provider key (`src/config.py:4-5`).

**Stronger isolation**
- Single place: the `docker run` argument list in `DockerSandbox.start` — `src/sandbox/docker.py:58-69`. goal.md proposes gVisor (`goal.md:250`).

**Scanning what comes back**
- Existing example of a pre-publish gate: the task-token check on the diff and summary — `orch/runner.py:257-258`. Inputs available at that point: `work/diff.patch`, `work/tree/`, `result["summary"]`.

**Outcome tracking**
- `spend` counts `pull_requests` as `count(tasks.pr_url)` — `orch/org_api.py:881`. Nothing reads PR state back from GitHub.

**Automatic environments**
- `sandbox_images()` lists local images named `stagix-sandbox:*` via `docker images`; `connect_repo` requires the chosen tag to exist locally — `orch/org_api.py:570-584,633-634`. The one image Dockerfile is hand-written for one repo — `images/qualys-was-report-converter/Dockerfile`.

**Restart-safe execution, live progress, cancel**
- Covered in section 3: no persisted phase; `recover_after_restart` removes all sandboxes; `run_harness` uses `communicate()`; `TaskStatus.CANCELLED` unused; running tasks are held in a local `set` inside `run_worker` (`orch/worker.py:56-62`), not addressable by task id.

**More task sources (Azure DevOps, Jira, chat)**
- The plug: the `source` branch in `create_task` (`orch/api.py:175-198`) with `tasks.source` String(30); the issue fetcher is `GitHubApp.issue_text` (`src/github_app.py:78-85`). GitHub-specific fields: `tasks.issue_number` and `Closes #n` in `pr_body` (`orch/pull_request.py:31-32`).

**Notifications, company sign-in, secret store, admin audit log, exact money stop**
- Notifications: nothing exists (no mail/chat code or dependency).
- Sign-in seam: `request.session["user"]` and `current_user` — `orch/auth.py:34-39`.
- Secrets: all loaded in `src/config.py` from env files; key files read with `.read_text()` at use (`orch/runner.py:192,216`, `orch/api.py:40`, `src/llm_gateway/app.py:70`, `src/mcp_gateway/app.py:88`).
- Audit traces that exist: `restrictions.set_by`, `member_grants.granted_by`, `requests.decided_by/decided_at/decision_note`, `project_repos.consent_by/consent_at`, `accounts.invited_by`. Limit changes, role changes, removals and restriction removals leave no record (the row is updated or deleted) — `orch/org_api.py:184,256,361,495,499,513,695`.
- Money stop: `Ledger.admit`/`record` — `src/task_ledger.py:136-168`.

### Inferences (what would have to change, what can be reused, and what gets in the way)

**Cross-cutting prerequisites (most capabilities depend on these)**
1. *Split `run_task` into persisted steps.* Verification rounds, review rounds, second-model review, scanning, cancel, live progress and restart safety all need the task to have a recorded phase and to be resumable. Suggested shape: a `task_runs` (or `task_steps`) table under `tasks` (run number, kind such as agent/verify/review/revise, status, started/finished, exit data), with `run_task` becoming a small state machine. Introduce injected `sandbox` and `github` dependencies at the same time so the machine is testable (today constructed inline at `orch/runner.py:197,216`).
2. *Make task creation a function, not an endpoint.* Extract the body of `create_task` (`orch/api.py:153-223`) into something like `enqueue_task(session, settings, actor, project, repo, source, text, ...)`. Board sources, chat, the security agent, "revise this PR" and "spec → tasks" all need to create tasks without an HTTP form from a browser.
3. *Non-human actors.* `tasks.created_by` is a plain login string and money is checked per `memberships` row. The least invasive route for Bob and for board-triggered tasks is a service account: an `accounts` row with no password plus a `memberships` row with its own `limit_usd`. `committed(login=...)` and `levels_for` then work unchanged. Add an `accounts.kind` (person/service) so service accounts cannot sign in and are shown differently.
4. *Machine authentication.* Add API keys or signed webhooks for inbound calls; today only the browser cookie exists. Also note that all ports bind to localhost (`compose.yaml:12,41`), so inbound webhooks need a deployment change or the integration must poll.
5. *An event/audit table.* One append-only table (who, when, action, scope, scope id, before, after) written from the mutating endpoints in `org_api.py` and from task state changes serves the admin audit log, outcome tracking history and notification fan-out. There is no central write path today; each endpoint commits on its own, so this is either a helper called in ~25 places or a SQLAlchemy session event.
6. *Harness decoupled from repo images.* Put the harness and SDK in a shared base layer or copy the harness into the sandbox at start with `copy_in` (the mechanism already exists; `/opt/stagix` is on the read-only root filesystem, so it would have to go under `/task` or `/tmp`). Without this, every change to instructions or tools is an image rebuild for every repo.

**(1) BA work**
- New tables are needed (for example `specs` / `work_items` with `project_id`, type requirement/story/spec, title, body, status, author, version, parent) and a link column on `tasks` (for example `tasks.spec_id`) so a coding task records what it implements. The task request text can then be generated from the spec, exactly as the issue and document sources already turn external text into `tasks.request`: add a `source == "spec"` branch.
- If an agent is to draft or refine specs, that is a task kind with no code change: it needs a `tasks.kind` column (code / analysis / review / security), a way to return files other than a diff (define `/task/out/artifacts/` and store them under the task dir; raise the 64 MB `/task` tmpfs if needed), and either a repo-less mode in `run_task` (nullable `tasks.repo`, skip clone/commit/PR, generic image) or the rule that analysis always runs against a project repo read-only.
- Visibility conflict: specs are meant to be shared across the project, but task content is private to creator and PM. Spec objects need their own rule (project members can read) rather than reusing `_sees_content`. A spec's title can reveal client work, so the "numbers only above the PM" rule (`goal.md:205`) should be applied to spec lists too.
- A "business analyst" needs no new permission if specs are writable by any member; if only BAs may approve specs, `memberships.role` must gain values and `Roles` a new set, or `designation` must become meaningful.

**(2) Optimisation proposals with approval**
- Reuse the `requests` workflow logic (`_route`, `_can_decide`, `decide`) and the scope model from `restrictions`. Do not reuse the `requests` table as is: `kind` is String(10) (the word "instruction" is 11 characters) and there is nowhere to put content. A new pair of tables fits better: `agent_assets` (id, scope, scope_id, kind skill/instruction/tool-config, name, current approved version) and `agent_asset_versions` (content or file reference, proposed_by, status proposed/approved/declined/retired, decided_by, decided_at, note). Approval by the Project Manager maps to `approver_scope == "project"`; org-wide assets to `org`.
- Apply at run time in `run_task`: resolve the approved versions for org → BU → project → member (same walk as `_off`), then deliver them through `pack_files` into `/task` (for instructions: extend `config.json` and have the harness append to `INSTRUCTIONS`; for skills: files the harness places in the agent's config dir `/home/agent/.claude`, with `setting_sources` extended to include the user level). Do not write them into `/workspace`, or they will appear in the diff and the PR.
- Record on each task exactly which asset versions were applied (a JSON column or join table), otherwise telemetry cannot attribute an improvement or regression to a change.
- Hidden coupling: `setting_sources=["project"]` already lets repo content steer the agent without approval. If approval is to mean anything, decide whether repo-level `.claude/` content stays trusted (it is reviewed through normal PRs) and make sure an agent task cannot modify it unnoticed (a scan rule on returned paths such as `.claude/**` and `CLAUDE.md`).
- New tools (MCP servers) are a bigger change than skills or instructions: the catalogue is code in four places, and a gateway-side server needs credentials in `MCPGatewaySettings`. Moving the catalogue to a table that the orchestrator owns and the MCP gateway fetches (or receives in the token) is the prerequisite.

**(3) Durable telemetry**
- Tamper-proof and restart-proof capture belongs in the gateways, not the sandbox. In `proxy()` the LLM gateway has the full request body (`body`, line 126) and the full response stream (`relay`, lines 184-191): add a recorder beside `UsageReader` and ship records over a new `OrchestratorLink` method to a new `/internal/...` endpoint, or write straight to an object store. Add latency, stop reason, status code and error type to `usage_events` (or a sibling `model_calls` table); none are recorded now. Failed and non-200 calls are currently not recorded at all (`counts_usage`, line 164).
- For in-sandbox events (built-in tools, Playwright, turn boundaries) the transcript must leave the sandbox continuously. Two options that fit the current network policy: (a) the harness posts each message to a new token-authenticated ingest route on a gateway, which forwards it like a tool-call report; (b) the orchestrator tails `/task/out/transcript.jsonl` with periodic `docker exec`. Option (a) also gives live progress; option (b) needs no image change. Either way mark this stream as agent-supplied (forgeable) and the gateway stream as authoritative.
- Stream `harness.log` to disk while running instead of buffering in `communicate()` (`src/sandbox/docker.py:89`); on timeout the log is currently discarded (returns `b""`, line 95).
- Decide storage and retention: transcripts contain client code (`goal.md:332`); files live in a Docker volume with no backup, index or expiry. A `task_artifacts` table (task, run, kind, path/object key, size, hash, created) would make files discoverable and deletable by policy.
- For improvement analytics add to `tasks` (or the runs table): harness/SDK version, image digest, applied asset versions, `num_turns`, verification results, PR outcome. `result.json` already has `num_turns`, `duration_ms`, `stop_reason` but they are not stored in Postgres.
- Reports can be lost: `Ledger._send` drops after five attempts. For audit purposes add a durable outbox in the gateway or accept and document the gap.

**(4) Security agent "Bob"**
- Needs a scheduler (a second loop next to `run_worker`, or a `schedules` table polled by the worker) and a feed fetcher that runs outside the sandbox (orchestrator or a new service with controlled egress). Matching CVEs to a project needs a dependency inventory per repo: parse lockfiles from a host-side clone (data only, never execute), or have a sandboxed task emit an SBOM as an artifact.
- New tables: `advisories` (id, source, package, affected ranges, severity, published), `project_findings` (project/repo, advisory, status new/not-affected/fixing/fixed/dismissed, task id, decided by), plus the schedule state. Findings link to the fix task through the same `tasks` row, so cost and limits work unchanged via a service-account membership.
- Hard constraint: fixing a CVE usually means upgrading a dependency, and the sandbox has no package registry; dependencies are baked into the image (`goal.md:255`, `run_task.py:73`). Bob cannot install or test the upgraded version unless either a registry proxy is added as a third allowed destination (goal.md open question, `goal.md:334`), or the image is rebuilt with the candidate versions before the fix task runs (ties Bob to the automatic-environments work).
- "Notifies people" needs the notification capability and somewhere to send to (no email on `accounts`).
- Privacy: Bob's tasks are content. With the current rule only Bob (the service account) and the Project Manager can open them; a security lead role would need explicit rights.

**Verification with feedback**
- Add per-repo commands (for example `project_repos.verify_commands` JSON, or a file convention in the repo) and run them with `docker exec` after the harness, under platform control, capturing exit code and output to the task dir and Postgres. On failure, write the output to `/task/feedback-N.md` and run the harness again (the SDK session can be resumed if the harness records the session id; the transcript file already appends).
- Budget and time: each round consumes the same reservation and token; `ttl_seconds = max_seconds + 300` and the single `wait_for` timeout assume one round. Add a round limit and make the time limit cover the whole task.
- The verification commands run the repo's code in the sandbox, which is fine; their output is untrusted text when shown in the UI or PR.

**PR review feedback loop**
- Store `pr_number`, head and base SHA on the task; add `GitHubApp` methods to list review comments and PR state. A revision is a new run (or child task with `parent_task_id`) that clones the PR branch instead of the default branch and pushes to the same branch. `branch_name(task_id)` must then be stored and reused, not recomputed from a new task id. "Bring up to date" needs a non-shallow fetch and a merge or rebase on the host, where conflicts must go back to the agent.
- Trigger: polling from the orchestrator (works behind localhost) or a webhook (needs inbound reachability and signature verification). Review comments are attacker-influenced text and become prompt input.

**Second-model reviewer**
- Simplest fit with the token model: a reviewer run inside the same task while it is still `running`, with the token's `models` claim listing both models, the reviewer given the diff read-only in a fresh sandbox or the same one. The env block pins every model role to one model (`orch/runner.py:205-210`), so the reviewer needs its own harness invocation with a different `ANTHROPIC_MODEL`. If the second model is from another provider, the multi-provider gateway work comes first.

**Stronger isolation**
- Add `--runtime` (configurable) in `DockerSandbox.start` and keep the rest. Check that `docker exec` tar streaming, `kill -9 -1` and tmpfs options behave the same under gVisor; the live checks in `checks/phase0_checks.py` are the regression suite for this. Separately, the orchestrator's root + Docker socket position is unchanged by a sandbox runtime; a socket proxy or a dedicated sandbox host addresses that.

**Scanning returned changes**
- Insert a scan stage after `collect_results` and before `commit_changes`, alongside the token check: secret patterns, changed-path policy (CI workflows, `.claude/**`, lockfiles, binaries), size limits, and the `skipped` list from `safe_extract` (currently discarded). Results should be stored and shown, and should be able to block the PR or mark it. The service image has only `git` (`Dockerfile:9-11`), so scanners must be added to it or run in a throwaway container.

**Outcome tracking**
- Columns for PR state (open/merged/closed), merged_at, closed_at, review counts; a poller using the existing installation-token flow. The pilot metrics in goal.md (merge rate, cost per merged PR, `goal.md:318-320`) can then be computed in `spend`. Environment-caused failures need a failure category, which today is only free text in `tasks.error`.

**Automatic environments**
- A builder that generates a Dockerfile from the repo and runs `docker build` (the orchestrator has the socket). Building executes untrusted repo scripts on the host daemon with internet access, outside every sandbox control, so it needs its own isolation. Add image digest and build status to `project_repos`; today the tag is trusted to exist and is never pinned.

**Restart safety, live progress, cancel**
- Persist phase; start the harness detached and poll for `result.json`; on startup, re-attach to containers whose task is `running` instead of removing them. The token can simply be re-issued (it is stateless). Multi-replica orchestrators additionally need `recover_after_restart` to stop assuming it owns every sandbox.
- Cancel: endpoint sets a flag/status; the runner needs a registry of task id → run handle; `gateway-state` already turns the token off as soon as status is not `running` (30 s cache, or immediate with `revoke`). Take care that `finally` in `run_task` overwrites status unconditionally (`orch/runner.py:291`).

**More sources**
- One fetcher per source producing (title, body, attachments, external reference). Replace `issue_number` with generic `source_ref`/`source_url` columns and make the PR body's closing keyword source-aware. Board- or chat-initiated tasks need the requester mapped to a stagix login (for money and privacy) and machine authentication.

**Notifications**
- New module with pluggable channels, driven by the event table; add contact fields to `accounts`. Natural triggers already exist as state changes: task finished (`orch/runner.py:291-296`), request created/decided (`orch/org_api.py:763,819`), invite created (`orch/org_api.py:85`), limit exhausted (`orch/api.py:205`).

**Company sign-in**
- Add an OIDC flow that ends by setting `request.session["user"]`; keep invite-created roles keyed by login. Resolve the login-format constraint first (section 6). Consider server-side sessions at the same time so access can be revoked.

**Secret store**
- Contained in `src/config.py`: swap the env-file sources for a store client. The PEM files are read at call time, which already allows rotation without restart for the token and GitHub keys; the settings objects are `lru_cache`d, so env-based secrets need a restart.

**Exact money stop**
- In `proxy()`: before forwarding, compute remaining money, estimate the input cost (the gateway can call `messages/count_tokens` itself, or bound by body size), clamp `max_tokens` so the worst-case output fits, and reserve that worst case in the ledger entry until the call finishes. This also fixes the parallel-call overshoot.

**Assumptions in the current code that will resist change**
- Every task has exactly one repo, one image, one model, one run and at most one new PR (`tasks` columns; `orch/runner.py`).
- One repo maps to one hand-chosen image tag with no digest (`project_repos.sandbox_image`), and one repo belongs to one project (`full_name` unique).
- One organisation per deployment (`get_org`).
- One model provider and one git host (`src/config.py:100-101`, `src/github_app.py:15`, `orch/runner.py:221`).
- People are bare strings; nothing can be renamed, merged or disabled.
- Transcripts live in the sandbox until the end and are trusted to be what the harness wrote.
- Catalogue, prices and MCP servers are code, so adding a model or tool is a deploy of several services plus image rebuilds.

### Gaps
- No design decision in the repo says where BA artefacts should live (in stagix, or in the board tools that the "sources" plan points to); goal.md does not mention BA work at all.
- goal.md does not mention a security agent, skills or agent-optimisation proposals; these four capabilities are new relative to the repo's own plan, so there is no prior decision to align with.

---

## 10. Bugs, security weaknesses and fragile spots noticed

### Takeaway
No critical flaw was found in the isolation path that the code was designed around, but there are several concrete defects in failure handling, a few gaps in the gateway allowlist, and session/CSRF weaknesses that matter once more than one real person uses it.

### Cited Findings
1. **A task can be stuck in `running` forever.** In `run_task`, the task-token issue (reads the private key file) and the `DockerSandbox(...)` construction, including the lookup `settings.sandbox_images[task.repo]`, happen before the `try` block (`orch/runner.py:188-212`; `try` starts at 214). If the project repo was disconnected after the task was queued (`DELETE /api/repos/{id}` deletes the row, `orch/org_api.py:653`), `repo` is `None` and the lookup raises `KeyError` outside `try/finally`. The worker never awaits or inspects finished tasks (`orch/worker.py:59`), so the row stays `running`, keeps its reservation counted by `committed`, and is only cleared by the next orchestrator restart.
2. **Orchestrator restart loses running work** by design (`orch/worker.py:29-44`); acknowledged in `goal.md:273`.
3. **Harness output is lost on timeout:** `run_harness` returns `b""` on timeout (`src/sandbox/docker.py:91-95`), so `harness.log` is empty exactly when it is most needed.
4. **The time limit covers only the harness.** Clone, sandbox start, copy-in, result collection, push and PR creation have no overall timeout (`orch/runner.py:216-280`); the token outlives the harness by 300 s (`orch/runner.py:191`).
5. **Money overshoot:** pre-call check only (`src/task_ledger.py:150-153`); no accounting for in-flight parallel calls.
6. **Usage reports can be dropped** after five attempts (`src/task_ledger.py:182-190`); a report without a `request_id` is not de-duplicated because the unique column is nullable (`src/models.py:75`, `orch/internal.py:76`).
7. **MCP gateway forwards every JSON-RPC method except disallowed `tools/call`.** Only `tools/call` is checked against `allowed_tools` and only `tools/list` is filtered (`src/mcp_gateway/app.py:151,171,193`); `resources/*`, `prompts/*`, `completion/*` and others go to the upstream unlogged.
8. **MCP response size cap is applied after the full body is in memory** (`src/mcp_gateway/app.py:182,188-190`), and when it trips, the tool calls in that request are not reported at all (return before the reporting block at 204-209).
9. **MCP gateway reports budget exhaustion as "The task for this token has ended" with 401** (`src/mcp_gateway/app.py:140-141`), which is misleading in logs and to the agent.
10. **LLM gateway does not limit request body size** and reads it fully (`src/llm_gateway/app.py:126`); non-200 and non-`messages` calls leave no record (`line 164`).
11. **Token leak check is narrow:** exact byte match in the diff and summary only (`orch/runner.py:257`). `transcript.jsonl`, `result.json` and `harness.log` are stored and served without that check (`orch/api.py:262-279`), and an encoded token would not match. The token is revoked at task end, which limits the impact.
12. **`safe_extract`'s list of skipped entries is discarded** (`orch/runner.py:109,122`), so planted or unusual entries leave no trace for a reviewer.
13. **Files or directories named `.git` anywhere in the tree are dropped on the way in and out** (`src/sandbox/archive.py:15,26,63`), which includes submodule gitlink files; repos with submodules will not round-trip. `--depth 1` clone also does not fetch submodules.
14. **Agent-writable results:** `/task/out` is writable by the agent's user (`src/sandbox/docker.py:64`), so `result.json` (which drives `decide_outcome` and the PR description) and the transcript can be forged by a manipulated agent. The outcome still cannot produce anything but a draft PR.
15. **Sessions cannot be revoked** (signed cookie, 7 days, `orch/app.py:39-46`); `current_user` does not check that the account exists (`orch/auth.py:34-39`). A password reset does not end existing sessions.
16. **No CSRF token or Origin check;** protection rests on `SameSite=Lax` alone (`orch/app.py:44`). `POST /api/tasks` is a multipart form (`orch/api.py:139-152`), a content type browsers send cross-site without a preflight, so the Lax setting is the only barrier for it.
17. **Cookie is not `Secure` unless `public_url` is https** (`orch/app.py:45`); default is `http://localhost:8700` (`src/config.py:48`).
18. **Sign-in lockout is in memory, per process and per name** (`orch/auth.py:29-31`): it resets on restart, does not work across replicas, and lets anyone lock out a known name for 60 s at a time.
19. **`POST /auth/first-account` hashes the password on the event loop** (`orch/auth.py:81`, not via `asyncio.to_thread` as the other paths do) and has a check-then-insert race when two requests arrive on an empty system (lines 75-85).
20. **`POST /api/setup` can be called by any signed-in account while no organisation exists** (`orch/org_api.py:136-146`); accounts created with `tools/accounts.py` before setup could each claim the organisation.
21. **`GET /api/requests` loads the latest 300 requests and filters in Python** (`orch/org_api.py:801-803`); older open requests disappear from every approver's list.
22. **`restrictions.scope_id` is not a foreign key** (`src/models.py:215`): removing a member or (if deletion is added) a project leaves orphan rows; `requests.target_id` likewise (`_describe` handles a missing target, `orch/org_api.py:781-789`).
23. **Removing a member keeps their tasks but drops their limit row;** `tasks.created_by` then points at a login with no membership. Project spend still counts those tasks (project-level `committed`), but hand-out sums change.
24. **`spend`'s daily query omits the organisation filter** present in the row query (`orch/org_api.py:886` vs `897-905`); harmless with one organisation.
25. **Stale text and comments:** `tasks.created_by` comment "GitHub login" (`src/models.py:40`); `<noscript>` "Sign in with GitHub" (`orch/static/index.html:12`); `TaskStatus.SUCCEEDED` comment "finished and opened a draft PR" although a success with an empty diff opens none (`src/models.py:21`, `orch/runner.py:255`); LLM gateway docstring "routes by model name" (`src/llm_gateway/app.py:4`); a stale `tests/__pycache__/test_orchestrator_api...pyc` with no source file.
26. **Legacy path still in code:** tasks without a project use `settings.sandbox_images` (one hard-coded repo), get both tools, no money cap and no model restriction (`src/config.py:51-53`, `orch/runner.py:187,193-195`). The API can no longer create such tasks, but a direct database insert (as `checks/phase0_checks.py:62` does) still can.
27. **The orchestrator container runs as root with the host Docker socket** (`compose.yaml:23-33`), and the web/API process, the worker and the git operations on untrusted trees all share that process.
28. **Image tags are trusted by name:** `project_repos.sandbox_image` is any local tag starting `stagix-sandbox` at connect time (`orch/org_api.py:581,633`); it is not pinned to a digest and not re-checked at run time.

### Inferences
- Items 1, 3, 4 and 6 should be fixed as part of the runner restructuring rather than separately, since they all come from `run_task` being a single unsupervised coroutine.
- Items 7 and 8 matter more once internal tool servers with write access are connected (goal.md flags this at `goal.md:235`).
- Items 15 to 18 are acceptable for one user on localhost and should be closed together with company sign-in.

### Gaps
- None of these were reproduced by running code; they are read from the source. Item 1 in particular should be confirmed with a test before being scheduled.
- The UI code was not reviewed for injection issues (how transcript and diff text are rendered); `pages-tasks.js` renders the transcript client-side and was only skimmed.
