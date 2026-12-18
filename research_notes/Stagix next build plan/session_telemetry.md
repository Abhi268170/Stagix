# Durable session telemetry and audit for sandboxed AI coding-agent sessions (state as of 18 Dec 2026)

Reading notes for the report writer:
- Research was time-boxed (hard deadline). Primary sources were read in full for the Claude Code / Agent SDK docs (monitoring, observability, sessions, session-storage, hooks). Most CVE and licence facts for third-party components come from search-result summaries of NVD/OSV/vendor pages, not from reading each advisory; they are marked "(search summary)" and should be re-checked against the vendor advisory before being stated as fact in a plan.
- Two fetches of langfuse.com timed out; Langfuse licence facts come from its GitHub LICENSE file plus search summaries of its docs.
- The recommended architecture is in the Inferences of question 3 ("survives sandbox death"); component picks are in questions 4, 5 and 9.

## 1. What the Claude Agent SDK / Claude Code can emit natively (late 2026), and what it cannot

### Takeaway
The Agent SDK has four native capture channels: OpenTelemetry (metrics, log events, beta traces) exported directly by the bundled CLI; the session JSONL transcript; a `SessionStore` adapter that mirrors every transcript batch to external storage while the run is in progress; and hooks plus the SDK message stream. The `SessionStore` adapter (Python and TypeScript) is the purpose-built answer to "transcript lost when the container dies", but its writes are best-effort (3 attempts, then dropped), so it cannot be the only path.

### Cited Findings

OpenTelemetry
- "The Agent SDK runs the Claude Code CLI as a child process ... The SDK does not produce telemetry of its own. Instead, it passes configuration through to the CLI process, and the CLI exports directly to your collector." Configuration is by environment variables, either process env or `ClaudeAgentOptions.env` (in Python `env` is merged on top of the inherited environment). — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)
- Three independent signals: Metrics (`OTEL_METRICS_EXPORTER`), Log events (`OTEL_LOGS_EXPORTER`), Traces (`OTEL_TRACES_EXPORTER` plus `CLAUDE_CODE_ENHANCED_TELEMETRY_BETA=1`). "Telemetry is off until you set `CLAUDE_CODE_ENABLE_TELEMETRY=1` and choose at least one exporter." — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)
- Exporter values: metrics `console|otlp|prometheus|none`; logs and traces `console|otlp|none`. Protocol `grpc|http/json|http/protobuf`. Per-signal endpoints and headers exist (`OTEL_EXPORTER_OTLP_{METRICS,LOGS,TRACES}_ENDPOINT/_HEADERS`). Defaults: metrics export every 60000 ms, logs 5000 ms, traces 5000 ms. — [Claude Code monitoring](https://code.claude.com/docs/en/monitoring-usage)
- Do not use the `console` exporter under the SDK: it "writes telemetry to standard output, which the SDK uses as its message channel." — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)
- Metrics: `claude_code.session.count`, `claude_code.lines_of_code.count`, `claude_code.pull_request.count`, `claude_code.commit.count`, `claude_code.cost.usage` (USD), `claude_code.token.usage`, `claude_code.code_edit_tool.decision`, `claude_code.active_time.total` (s). — [Claude Code monitoring](https://code.claude.com/docs/en/monitoring-usage)
- Log events (prefix `claude_code.`): `user_prompt` (prompt_length; prompt redacted by default), `assistant_response` (redacted to `<REDACTED>` by default), `tool_result` (tool_name, tool_use_id, success, duration_ms, error_type, tool_input_size_bytes, tool_result_size_bytes; tool_input only with `OTEL_LOG_TOOL_DETAILS=1`), `api_request` (model, cost_usd, duration_ms, ttft_ms, input/output/cache tokens, request_id, effort), `api_error`, `api_refusal`; also referenced: `tool_decision`, `safety_event`, `managed_settings_resolved`, `plugin_loaded`, `mcp_server_connection`, `subagent_completed`, `api_request_body`/`api_response_body`, `system_prompt`, `permission_mode_changed`. The page was only read to the 100,000-character mark of ~193,000, so the event list is incomplete. — [Claude Code monitoring](https://code.claude.com/docs/en/monitoring-usage); [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)
- Trace spans (beta): `claude_code.interaction` (root per prompt), `claude_code.llm_request`, `claude_code.tool` with children `claude_code.tool.blocked_on_user` and `claude_code.tool.execution`, and `claude_code.hook` (only with `ENABLE_BETA_TRACING_DETAILED=1` + `BETA_TRACING_ENDPOINT`, which the docs say to use "only for debugging, not in production"). Subagent spans nest under the parent tool call's `tool.execution` span. "Tracing is in beta. Span names and attributes may change between releases." — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability); [Claude Code monitoring](https://code.claude.com/docs/en/monitoring-usage)
- Trace linking: the SDK injects W3C `TRACEPARENT`/`TRACESTATE` into the CLI subprocess when a span is active in the calling app; only Agent SDK and `claude -p` runs honour it. With `TRACEPARENT` set, every OTLP log record carries `trace_id`/`span_id` "even when the traces exporter isn't configured" (from v2.1.212). The CLI also forwards `TRACEPARENT` to every Bash command it runs. — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)
- Content flags (all off by default; "Telemetry is structural by default"): `OTEL_LOG_USER_PROMPTS=1` (prompt text), `OTEL_LOG_ASSISTANT_RESPONSES` (falls back to the user-prompt flag), `OTEL_LOG_TOOL_DETAILS=1` (tool input args: file paths, shell commands, search patterns; real agent/skill/plugin/MCP server names), `OTEL_LOG_TOOL_CONTENT=1` (a `tool.output` span event with file contents, Bash output, MCP/WebFetch/WebSearch results; truncated at 60 KB by default via `CLAUDE_CODE_OTEL_CONTENT_MAX_LENGTH`; requires tracing; MCP/WebFetch/WebSearch results need CLI v2.1.283+), `OTEL_LOG_RAW_API_BODIES` (`1` = inline bodies truncated at 60 KB; `file:<dir>` = untruncated bodies on disk with a `body_ref` path in the event; "Bodies can include the entire conversation history, with extended-thinking content redacted"). — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)
- Loss windows: "The CLI batches telemetry and exports on an interval. On a clean process exit it attempts to flush pending data, but the flush is bounded by a short timeout ... If your process is killed before the CLI shuts down, anything still in the batch buffer is lost. Lowering the export intervals reduces both windows." The docs' example sets all three intervals to 1000 ms. — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)
- Silent failure: "The CLI fails silently on export errors by default: if the endpoint is unreachable or rejects the data, the agent still runs normally and the CLI drops the telemetry". `CLAUDE_CODE_OTEL_DIAG_STDERR=1` (CLI v2.1.179+) surfaces exporter errors through the SDK `stderr` callback. — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)
- Attribution: `OTEL_SERVICE_NAME` and `OTEL_RESOURCE_ATTRIBUTES` (percent-encode values) tag every span, metric and event, e.g. `enduser.id`, `tenant.id`; the docs describe `tool_decision`, `tool_result`, `mcp_server_connection`, `permission_mode_changed` as "a per-user audit trail you can forward to a ... SIEM". — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)

Session transcripts and the SessionStore mirror
- A session "contains your prompt, every tool call the agent made, every tool result, and every response. The SDK writes it to disk automatically". Stored at `~/.claude/projects/<encoded-cwd>/<session-id>.jsonl` (or under `$CLAUDE_CONFIG_DIR/projects/`). "Sessions persist the conversation, not the filesystem." — [Work with sessions](https://code.claude.com/docs/en/agent-sdk/sessions.md)
- "Session files are local to the machine that created them. To resume a session on a different host (CI workers, ephemeral containers, serverless), pass a session store or move the session file." — [Work with sessions](https://code.claude.com/docs/en/agent-sdk/sessions.md)
- `SessionStore`: two required async methods, `append(key, entries)` and `load(key)`, plus optional `list_sessions`, `list_session_summaries`, `delete`, `list_subkeys`. Python: `ClaudeAgentOptions(session_store=store)`. Listed reasons include "Durability. Local containers are ephemeral" and "Compliance and audit. Keep transcripts in storage you already govern, with your own retention rules, encryption, and access controls." — [Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage.md)
- `append` is called "After each batch of transcript entries is written locally. Entries are JSON-safe objects, one per line in the local JSONL." "The Claude Code subprocess always writes each batch of transcript entries to local disk first, and the SDK then forwards the same batch to your store's `append()`, so the store is a mirror". — [Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage.md)
- "Mirror writes are best-effort": on rejection the SDK retries "up to two more times with a short backoff, for at most three attempts in total. A call that times out isn't retried ... deduplicate by `entry.uuid` in your `append()` implementation, and keep every entry that has no `uuid`." If it still fails the SDK "emits a `{ type: "system", subtype: "mirror_error" }` message into the iterator, drops the batch, and continues the query." — [Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage.md)
- Subagent transcripts are mirrored under `subpath: "subagents/agent-<id>"`. If `delete` is undefined, "deletion is a no-op, which suits append-only backends." "The SDK never deletes from your store on its own. Retention is the adapter's responsibility". — [Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage.md)
- Reference adapters (not packaged; copy and adapt) for S3 (one part file per `append()`), Redis (list per transcript) and Postgres (one row per entry as JSON) are in `examples/session_stores/` of the Python SDK repo, and a conformance suite ships as `claude_agent_sdk.testing.run_session_store_conformance`. — [Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage.md)
- Conflicts: "File checkpointing ... writes its file backups straight to local disk, and the SDK doesn't mirror them to the store" and the SDK throws at startup if file checkpointing is combined with a store. — [Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage.md)
- `getSessionMessages` (store-backed) returns the post-compaction chain ("a session whose store holds 503 raw entries may return 18 messages"); "For the full raw history, including pre-compaction turns and metadata entries, call `store.load(key)` directly." — [Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage.md)
- Version markers seen in docs: CLI v2.1.326 (host resource attrs), Python Agent SDK v0.2.140, TypeScript Agent SDK v0.3.345 (conformance suite). — [Claude Code monitoring](https://code.claude.com/docs/en/monitoring-usage); [Work with sessions](https://code.claude.com/docs/en/agent-sdk/sessions.md); [Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage.md)

Hooks and message stream
- Hooks are callbacks for, among other things, "Log and audit tool calls for compliance, debugging, or analytics". Python-available events: `PreToolUse`, `PostToolUse` ("Log file changes to an audit trail"), `PostToolUseFailure`, `UserPromptSubmit`, `Stop`, `SubagentStart`, `SubagentStop`, `PreCompact` ("Archive full transcript before summarizing"), `PermissionRequest`, `Notification`. TypeScript-only (not in Python SDK callbacks): `SessionStart`, `SessionEnd`, `StopFailure`, `PostToolBatch`, `PostCompact`, `InstructionsLoaded` ("Audit which instruction files load"), `PermissionDenied`, `ConfigChange`, `Setup`, `TaskCompleted`, and others. — [Agent SDK hooks](https://code.claude.com/docs/en/agent-sdk/hooks.md)
- The hooks page says shell-command hooks from settings files also run when the corresponding `settingSources` are loaded. — [Agent SDK hooks](https://code.claude.com/docs/en/agent-sdk/hooks.md)
- Every `ResultMessage` carries `session_id`, `subtype` (e.g. `success`, `error_max_turns`, `error_max_budget_usd`) and `total_cost_usd`; "connection or process failures yield no result message". — [Work with sessions](https://code.claude.com/docs/en/agent-sdk/sessions.md)

### Inferences
- Not captured natively: (a) the filesystem state and diffs ("Sessions persist the conversation, not the filesystem"; file-checkpoint backups are local only and cannot be combined with a store), so final diff, commits and artifacts must be shipped by the platform; (b) anything in the CLI's export buffer or the last un-mirrored transcript batch at the moment of a kill; (c) extended-thinking content in raw API bodies (redacted by the CLI); (d) outcome data that lives outside the session (pull-request result, review verdict); (e) `SessionEnd` / `InstructionsLoaded` as Python callbacks.
- Because the SDK process itself runs inside the sandbox, anything it emits (OTel, SessionStore appends, hook posts) is produced by code the agent could in principle interfere with. Only gateway-side capture is outside the agent's reach.
- OTel content capture truncates at 60 KB inline; the `file:<dir>` mode writes to sandbox disk, which defeats the purpose. Full request/response bodies are better taken at the LLM gateway.
- Setting `TRACEPARENT` per task from the orchestrator gives one trace id that joins orchestrator spans, CLI events, and spans emitted by commands the agent runs.

### Gaps
- The second half of the monitoring page (remaining events, full span attribute tables, "Audit security events", "Security and privacy" sections) was not read.
- No official documentation of the transcript JSONL schema was found; the SessionStore docs say to treat entries as opaque JSON.
- Not verified: whether Python `HookMatcher` hook inputs still include `transcript_path` (only seen in third-party mirrors), and whether settings-file `http`-type hooks exist for posting events directly.

## 2. OpenTelemetry GenAI semantic conventions: content and stability in 2026

### Takeaway
The `gen_ai.*` conventions are still at "Development" status in late 2026 and were moved to their own repository in mid-2026; they are worth adopting as the naming scheme for the platform's own events, but the platform should not depend on any backend or on the Claude CLI emitting them, because the CLI emits its own `claude_code.*` names.

### Cited Findings
- The former spec page states that the GenAI semantic conventions "have moved" to a dedicated repository and "This page has moved and is no longer maintained in this repository." — [OpenTelemetry semconv gen-ai](https://opentelemetry.io/docs/specs/semconv/gen-ai/)
- The new repository covers "spans, metrics, and events for GenAI clients, MCP (Model Context Protocol)" and provider-specific conventions; its schema URL uses a `-dev` suffix; no releases were listed when fetched. — [open-telemetry/semantic-conventions-genai](https://github.com/open-telemetry/semantic-conventions-genai)
- (search summary) Core semconv v1.42.0 (12 Jun 2026) moved GenAI out of the main repo; as of Aug–Sep 2026 the new repo had no official release and every `gen_ai.*` span, metric and attribute was at Development. — [Dash0 explainer, updated 14 Sep 2026](https://www.dash0.com/knowledge/opentelemetry-genai-semantic-conventions-explained); [dev.to analysis](https://dev.to/azena-ai/opentelemetrys-genai-semantic-conventions-are-not-stable-yet-heres-what-actually-shipped-in-2026-3mke)
- (search summary) The client-span spec is marked "Status: Development" and says the transition plan will be updated before the conventions are marked stable; dual emission is controlled through `OTEL_SEMCONV_STABILITY_OPT_IN`. — [GenAI client spans spec](https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-spans/index.md)
- (search summary, third-party) Chat and embeddings conventions are described as mature in practice, while agent and tool-orchestration conventions change more often. — [OpenObserve guide](https://openobserve.ai/blog/opentelemetry-genai-semantic-conventions.md)
- Claude Code's own telemetry uses `claude_code.*` metric, event and span names, and its tracing is beta: "Span names and attributes may change between releases." — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)

### Inferences
- Adopt `gen_ai.*` attribute names (operation name, model, token usage, tool name, conversation id, agent name) for records the platform creates itself at the LLM gateway and MCP gateway; store the semconv version with each record so later renames can be mapped. Keep the canonical store in the platform's own schema, with `gen_ai.*` as an export view.
- Neither side is stable (CLI traces are beta, `gen_ai.*` is Development), so the durable record should be raw payloads plus a thin normalised index, not a vendor trace format.

### Gaps
- The individual spec pages (agent spans, events, metrics, MCP) in the new repo were not read; the exact attribute list for agent/tool spans and for message content capture is not confirmed here.
- No confirmation of whether a first tagged release of the GenAI repo happened between Sep and Dec 2026.

## 3. Design for "survives sandbox death": where to capture, prior art, append-only and resumable ingestion

### Takeaway
Capture in three layers, in order of trust: gateways (authoritative, outside the sandbox), a live stream out of the sandbox (SessionStore mirror plus OTLP, both through an ingest endpoint on the already-allowed gateway), and an end-of-run reconcile copy. Other agent systems persist an append-only event log as the system of record; the same shape fits here with Postgres as the log.

### Cited Findings
- The SDK's mirror is a live stream by design: `append` is called after each transcript batch; retried batches can duplicate, so the receiver must "deduplicate by `entry.uuid`"; failures surface as a `mirror_error` system message; "A store outage doesn't interrupt the agent, since the subprocess writes locally first." — [Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage.md)
- OTel export is interval-batched and lossy on kill; the docs recommend lowering intervals to 1000 ms for short-lived runs. — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)
- The docs also suggest: "Don't rely on session resume. Capture the results you need (analysis output, decisions, file diffs) as application state". — [Work with sessions](https://code.claude.com/docs/en/agent-sdk/sessions.md)
- Temporal: Event History is an append-only log of events for a workflow execution, durably persisted by the service, and doubles as an audit log; warnings start at 10,240 events and execution may be terminated past 51,200 events. — [Temporal: Events and Event History](https://docs.temporal.io/workflow-execution/event)
- OpenHands (search summary of code mirrors, low confidence): an `EventStore` reads events by id range from a `FileStore`, keyed by conversation directory, with an abstract base exposing latest-event lookups. — [OpenHands SDK events docs](https://docs.openhands.dev/sdk/arch/events)
- Event-sourcing guidance: append-only event storage gives an audit trail; current state is rebuilt by replay, so materialised views are normally kept alongside. — [Microsoft: Event Sourcing pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/event-sourcing)

### Inferences

Recommended architecture (smallest set of parts; Postgres already present):

1. System of record = one append-only `session_event` table in Postgres plus a content-addressed blob store for large bodies.
   - Row: `session_id`, `seq` (per-session monotonic), `event_uuid` (unique; from `entry.uuid` or gateway request id), `source` (llm_gateway | mcp_gateway | sdk_transcript | otel | hook | orchestrator | review), `type`, `ts_source`, `ts_ingest`, small JSONB metadata (tokens, cost, duration, tool name, exit status, model), `blob_sha256` pointer(s) to content, `prev_hash`, `row_hash`.
   - Numbers live in the row; content lives only in blobs. This split is what makes "numbers up the chain, content only to owner and Project Manager" enforceable (see question 7).
2. Layer A, gateway capture (authoritative):
   - LLM gateway writes the full request body and full response (assembled from the stream) for every call, before returning the final bytes to the sandbox. Each request body contains the conversation so far, including the results of in-sandbox built-in tools (Bash, Edit, Read) from the previous turn, so the gateway sees almost everything the model saw even if the sandbox dies. De-duplicate by storing message blocks content-addressed; consecutive requests share most of their prefix.
   - MCP gateway already logs each tool call; write those into the same event table with the same `session_id`.
   - What Layer A misses: the result of the very last tool calls if the sandbox dies before the next model request; tool timing and exit detail; output the CLI truncated before sending; file contents before/after; which instruction files and skills were loaded; subagent structure (visible only as separate request streams).
3. Layer B, live stream from the sandbox (fills the gaps):
   - Implement a `SessionStore` whose `append()` POSTs each batch to an ingest route on the gateway the sandbox can already reach (`POST /ingest/sessions/{id}/entries`, authenticated by the per-task token). The sandbox holds no database or object-store credentials. The ingest route upserts on `event_uuid`, so SDK retries and replays are idempotent. Treat any `mirror_error` message as an alert and a trigger for the reconcile step.
   - Point the CLI's OTLP exporter (`http/protobuf`) at an OTLP-receiving route on the same allowed host (either an OpenTelemetry Collector on the allowed network or a small OTLP/HTTP receiver in the gateway), with all three export intervals at 1000 ms, `OTEL_LOG_TOOL_DETAILS=1`, and `OTEL_RESOURCE_ATTRIBUTES` carrying task, project and owner ids. Use it for timing, per-tool duration, success/error and decisions; leave raw bodies to Layer A.
   - Python hooks (`PostToolUse`, `PostToolUseFailure`, `SubagentStart/Stop`, `PreCompact`, `Stop`) post structured events for things the transcript does not hold: a `git diff --stat` or patch after each Edit/Write, and a workspace snapshot at `Stop`.
   - Set `TRACEPARENT` per task so orchestrator, CLI and in-sandbox command telemetry share one trace id.
4. Layer C, end-of-run reconcile (belt and braces): the orchestrator (not the sandbox) copies the transcript JSONL, final diff/patch, and test output out via the container runtime API, also on abnormal exit where the filesystem still exists, and replays them through the same idempotent ingest. Entries already present are ignored; anything Layer B dropped is filled in. A mounted per-task volume for `CLAUDE_CONFIG_DIR` makes this work even after the container process is dead (not available in the same way for microVMs unless a host-side disk is attached).
5. Orchestrator and review events (task created, sandbox started/killed, outcome, pull-request opened, review verdict, merge/reject) are appended to the same table by the orchestrator, keyed by `session_id`, so a session is complete without joining other systems.
6. Resumable ingestion: client keeps a small on-disk spool and sends `(session_id, last_seq_acked)`; server is idempotent on `event_uuid`; a session is "sealed" by an orchestrator event that records the final count and head hash. An unsealed session after sandbox death is detectable and can be reconciled or marked incomplete.

Trade-offs between the options asked about:
- Gateway-only capture: zero trust in the sandbox and no extra sandbox egress, but misses timing, last tool results and file state.
- Stream-only (SessionStore/OTel/hooks): richest, but best-effort and produced inside the sandbox, so it is not sufficient for audit on its own.
- Copy-at-end only (today): simplest, loses everything on sandbox or orchestrator death.
- Combining A+B+C costs one ingest route and one SessionStore class; no new infrastructure.

Alternative considered: put a queue (NATS, Redis Streams, Kafka) between sandbox and store. Not needed at this scale; Postgres with idempotent inserts is enough, and a queue is one more thing that can lose data.

### Gaps
- No reliable primary source was found in the time available for how commercial agent products implement session replay, or for LangGraph checkpointer internals; these are not cited.
- OpenHands persistence details are from code mirrors seen only in search snippets and should be confirmed against the project's repository.
- Not tested: actual batch frequency of `append()` (per message or grouped) and the size of the loss window on SIGKILL.

## 4. Free self-hosted backends compared

### Takeaway
None of the free LLM-observability backends enforces the required privacy rule (content only to task owner and Project Manager) in its free tier, so the platform must own the system of record and the access checks either way. The lowest-risk choice is Postgres plus blob storage with the platform's own session viewer; an LLM-trace UI (Langfuse MIT core or Phoenix) is an optional, admin-only add-on, and ClickHouse is a later scaling step, not a starting requirement.

### Cited Findings

Langfuse
- Licence: repository content is "MIT Expat" except directories `ee/`, `web/src/ee/`, `worker/src/ee/`, `packages/shared/src/server/ee/`, which are under `ee/LICENSE`. — [Langfuse LICENSE](https://github.com/langfuse/langfuse/blob/main/LICENSE)
- (search summary) Features needing a self-hosted enterprise licence key (`LANGFUSE_EE_LICENSE_KEY`): project-level RBAC roles, protected prompt labels, data retention policies, server-side data masking, audit logs (including read-access logs), UI customisation, organisation-creation restrictions; other pages also list SCIM and management APIs. Core tracing features and APIs work without a key. Lists differ between Langfuse pages. — [Langfuse licence keys](https://langfuse.com/self-hosting/license-key); [Langfuse open source](https://langfuse.com/open-source); [Langfuse self-host pricing](https://langfuse.com/pricing-self-host)
- (search summary) CVE-2026-41487: access-control flaw in the LLM-connection update flow, affects 3.68.0 up to before 3.167.0, fixed in 3.167.0 (GHSA-2524-j966-gfgh). CVE-2026-24055: fixed in 3.147.0. CVE-2025-9799: patched in self-hosted v2.95.11 and v3.124.1. — [NVD CVE-2026-41487](https://nvd.nist.gov/vuln/detail/CVE-2026-41487); [Feedly Langfuse CVE list](https://feedly.com/cve/vendors/langfuse)
- (search summary) Site banners indicate a "Langfuse v4" generation exists in 2026. — [Langfuse audit logs docs](https://langfuse.com/docs/administration/audit-logs)

Arize Phoenix
- Licence: Elastic License 2.0 (source-available, not OSI open source); self-hosting is free and permitted. — [Phoenix licence docs](https://arize.com/docs/phoenix/self-hosting/license)
- (search summary) CVE-2026-53998 (GHSA-gfv3-m769-5xm3): format-string injection in the `applyChatTemplate` GraphQL query exposes `PHOENIX_SECRET`, allowing admin session-token forgery; reachable unauthenticated on default installs; affected >= 13.0.0, < 15.7.0; fixed in 15.7.0 (13 May 2026). One source gives a narrower vulnerable range. — [OSV CVE-2026-53998](https://osv.dev/vulnerability/CVE-2026-53998); [Corgea advisory](https://corgea.com/advisories/vulnerabilities/CVE-2026-53998)
- (search summary) An unauthenticated denial-of-service advisory for Phoenix also exists; details not read. — [GitLab advisories for arize-phoenix](https://advisories.gitlab.com/pkg/pypi/arize-phoenix/)

SigNoz, OpenObserve, Helicone
- (search summary) SigNoz: code outside `ee/` and `cmd/enterprise/` is MIT; those directories are under an enterprise licence (open core). — [SigNoz repo mirror licence text](https://github.com/mu-l/signoz)
- (search summary) OpenObserve: core is AGPL-3.0; enterprise tier is not open source. — [OpenObserve vs SigNoz](https://openobserve.ai/blog/openobserve-vs-signoz.md)
- (search summary) Helicone: Apache-2.0, but in maintenance mode after being acquired in March 2026; sources disagree on whether fixes continue. — [Agent observability tools compared](https://www.morphllm.com/ai-agent-observability-tools); [Helicone alternatives](https://dev.to/deeptishuklatfy/best-helicone-alternatives-in-2026-3l7h)

ClickHouse
- (search summary) CVE-2026-116366: critical unauthenticated remote code execution in ClickHouse Server (CVSS 9.5), disclosed 30 Oct 2026, listed as fixed in v26.10.3.7. Treat the id and fixed build as unverified: the vendor changelog text was garbled in results, and the third-party write-up carried embedded instructions aimed at automated readers, which lowers trust in that page. — [ClickHouse security changelog](https://clickhouse.com/docs/en/whats-new/security-changelog); [Debian tracker](https://security-tracker.debian.org/tracker/CVE-2026-116366)
- (search summary) CVE-2026-51992: SQL injection in dictionary creation, affects up to 26.3.9.8; no confirmed fixed version found. — [SentinelOne CVE-2026-51992](https://www.sentinelone.com/vulnerability-database/cve-2026-51992/)

Postgres (recommended system of record)
- (search summary) 2026 security releases: Feb (18.2/17.8/16.12/15.16/14.21; includes CVE-2026-2005 pgcrypto heap overflow, CVSS 8.8), May (18.4/17.10/16.14/15.18/14.23; 11 fixes incl. CVE-2026-6479, CVE-2026-6476), Aug (18.6/17.11/16.15/15.19/14.24; 28 fixes incl. CVE-2026-16239; 18.5 was skipped), Nov 12 (18.7/17.12/16.16/15.20/14.25; reported as 52 fixes; final release of 14). — [PostgreSQL security page](https://www.postgresql.org/support/security/); [oss-security 12 Nov 2026](https://www.openwall.com/lists/oss-security/2026/11/12/4)
- (search summary) pgvector 0.8.2 fixed a security vulnerability (relevant only if embeddings for failure clustering are stored in Postgres). — [pgvector 0.8.2 release](https://www.postgresql.org/about/news/pgvector-082-released-fixes-security-vulnerability-3235/)

### Inferences

Comparison for this use (licence | weight | LLM-trace fit | can it enforce per-project content privacy?):
- Plain Postgres + blob store, own viewer | PostgreSQL licence (permissive) | nothing new to run | fits if the platform builds a session timeline page; full control of schema | Yes: enforced in the platform's own API (and optionally row-level security). Recommended as system of record.
- Langfuse (MIT core) | MIT core, enterprise dirs separate | heavy (web + worker + Postgres + ClickHouse + Redis/Valkey + S3-compatible store, per the task brief) | strong trace/eval/dataset UI, OTLP ingest | Not in the free tier: project-level roles, retention, masking and audit logs are key-gated. Would have to sit behind the platform as an admin/analysis tool, with one Langfuse project per client project at best.
- Arize Phoenix | ELv2 (source-available; flag) | light (single service + Postgres) | good trace and eval UI, OpenTelemetry-based | Limited; treat as an internal analysis tool behind the platform. The May 2026 secret-disclosure flaw shows it should never be exposed beyond the internal network.
- SigNoz | MIT + enterprise dirs | heavy (ClickHouse-based) | general APM first, LLM views second | Platform must front it.
- Grafana Tempo/Loki/Mimir | AGPL-3.0 (flag) | medium to heavy | generic traces/logs/metrics; weak for prompt/response review | Org/folder-level only; not content-level.
- OpenObserve | AGPL-3.0 (flag), enterprise extras | light single binary | generic logs/traces | Platform must front it.
- Jaeger | permissive | light | generic traces only; no prompt/response or cost views | No.
- Helicone | Apache-2.0 but maintenance mode | medium | proxy-style LLM logging duplicates the existing gateway | Not recommended.
- ClickHouse (raw) | permissive | one more stateful service; needs prompt patching given the Oct 2026 critical flaw | excellent for analytics over hundreds of millions of events | No built-in notion of project privacy; platform-fronted. Add only when Postgres analytics become slow.

Recommendation: start with Postgres + blobs and a built-in session viewer. If a ready-made trace/eval UI is wanted for the agent-improvement loop, feed a copy to Phoenix (lightest) or Langfuse (richest, heaviest) via OTLP from the ingest service, restricted to the platform operators, with content redacted or omitted for projects whose contract forbids it. Do not make either one the audit store.

### Gaps
- langfuse.com fetches timed out: the exact current (v4) infrastructure requirements, and the definitive list of key-gated features, were not read first-hand.
- OpenLIT licence, Jaeger licence, ClickHouse licence and Grafana-stack licences were not confirmed from primary sources in this session (commonly cited as Apache-2.0 for OpenLIT, Jaeger and ClickHouse; AGPL-3.0 for Grafana, Tempo, Loki, Mimir, as the brief states). Verify LICENSE files.
- No CVE search was done for SigNoz, OpenLIT, OpenObserve, Jaeger, Tempo, Loki or Mimir.
- Phoenix's current access-control model (roles, per-project permissions) was not confirmed; a July 2026 release note title mentions an OAuth2 authorisation server.

## 5. Object storage for transcripts and artifacts

### Takeaway
MinIO community edition is no longer a sound choice (source-only since Oct 2025, maintenance mode Dec 2025, repository archived in 2026 with unpatched CVEs). Start with no object store at all (content-addressed compressed blobs on a filesystem volume or in Postgres behind an S3-shaped interface); when a real S3 service is needed, SeaweedFS (Apache-2.0, supports object lock) is the best-fitting free option, pinned to 4.34 or later.

### Cited Findings
- MinIO: stopped publishing community Docker images and binaries in Oct 2025; README declared maintenance mode in early Dec 2025 (no new features or pull requests; security fixes case by case); repository archived Feb 2026, briefly unarchived, archived again 25 Apr 2026 and read-only. Some CVEs in the final community release are unpatched upstream; a community fork (pgsty/minio) exists. — [minio/minio repository](https://github.com/minio/minio); [It's FOSS report](https://itsfoss.com/news/minio-moves-away-from-open-source/); [InfoQ, Dec 2025](https://www.infoq.com/news/2025/12/minio-s3-api-alternatives); [fork announcement](https://blog.vonng.com/en/db/minio-resurrect/)
- (search summary) Licences: SeaweedFS and RustFS are Apache-2.0; Garage is AGPL-3.0. — [Elestio comparison](https://blog.elest.io/rustfs-vs-seaweedfs-vs-garage-which-minio-alternative-should-you-pick/)
- Garage: "Garage does not (yet) support object versioning"; missing APIs return 501 Not Implemented; third-party matrix lists object lock/WORM as not supported. — [Garage S3 compatibility](https://garagehq.deuxfleurs.fr/documentation/reference-manual/s3-compatibility/); [Garage vs MinIO vs S3](https://glukhov.org/data-infrastructure/object-storage/garage-vs-minio-vs-s3/)
- (search summary) SeaweedFS documents object lock, versioning and lifecycle rules. — [MinIO alternatives 2026](https://blog.blazingcdn.com/en-us/minio-alternatives-in-2026-seaweedfs-garage-ceph-and-rustfs)
- (search summary) SeaweedFS 2026 advisories: CVE-2026-58372 (S3 gateway path traversal, tenant can delete other tenants' objects; fixed 4.34), CVE-2026-55874 (`X-Amz-Copy-Source` dot-dot segments; fixed 4.34), CVE-2026-55873 (table-bucket listing; 4.34), CVE-2026-54917 (cross-bucket path traversal, CVSS 7.8; fixed version unclear), CVE-2026-72920 (filer IAM gRPC without authentication; fixed 4.24), CVE-2026-72921 (filer JWT prefix matching, cross-tenant read/write; 4.24), CVE-2026-73080 (unauthenticated SSRF in volume server; 4.24). — [NVD CVE-2026-58372](https://nvd.nist.gov/vuln/detail/CVE-2026-58372); [NVD CVE-2026-54917](https://nvd.nist.gov/vuln/detail/CVE-2026-54917); [GitLab advisory CVE-2026-72920](https://advisories.gitlab.com/golang/github.com/seaweedfs/seaweedfs/CVE-2026-72920/)
- (search summary, unverified id) RustFS had a 2026 security incident; users on 1.0.3 or earlier were told to upgrade. — [MinIO alternatives overview](https://tech-insider.org/minio-alternatives-rustfs-seaweedfs-garage-ceph-self-hosted-s3/)
- The SDK's S3 reference adapter stores "One part file per `append()`", i.e. many small objects per session. — [Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage.md)

### Inferences
- Phase 1 (single host, Docker): no object store. Write blobs as zstd-compressed, sha256-named files on a dedicated volume (or `bytea` rows in a separate Postgres table/database), behind a small `put(sha256, bytes)` / `get(sha256)` interface that mirrors S3 semantics. Content addressing gives de-duplication across the repeated prefixes of LLM requests and makes hash-chain verification cheap. Backups: filesystem snapshot plus Postgres base backup.
- Phase 2 (Kubernetes or more than one node): SeaweedFS 4.34+ with the S3 gateway reachable only from the ingest service (never from sandboxes), one bucket per project, object lock enabled for the audit bucket. The cluster of 2026 advisories is concentrated in multi-tenant S3 gateway authorisation; using a single internal service credential and network isolation removes most of that exposure, but version pinning and patch tracking are required.
- Garage is operationally the lightest but lacks versioning and object lock and is AGPL; acceptable for non-audit artifacts only. Ceph RGW has the complete S3 feature set but is far too heavy for this size. The archived MinIO or its forks should not be adopted for new builds.
- Do not store one object per transcript batch in a real object store; aggregate per session (append in Postgres, compact to one object when the session is sealed).

### Gaps
- No primary-source check of SeaweedFS object-lock behaviour (compliance versus governance mode) or of the fixed version for CVE-2026-54917.
- Ceph RGW and RustFS licence, maturity and 2026 CVEs were not researched from primary sources.
- Viability of the MinIO community fork in late 2026 is unknown.

## 6. Audit-grade properties and what SOC 2 / ISO 27001 expect in practice

### Takeaway
Auditors look for evidence that logs are produced, protected from alteration, reviewed, time-synchronised and retained under a stated policy; none of this requires special products. A hash-chained, insert-only Postgres table with a restricted writer role, periodic externally anchored checkpoints, and a documented retention and deletion procedure covers the expectation.

### Cited Findings
- (search summary) ISO 27001:2022 Annex A 8.15 requires that logs recording activities, exceptions, faults and other relevant events are produced, stored, protected and analysed. — [UpGuard: ISO 27001 control 8.15](https://www.upguard.com/compliance/iso-27001/8-15)
- (search summary) Implementation guidance recommends integrity mechanisms such as hashing or write-once storage, and alerting on tampering signals: audit logging disabled, logs cleared, retention settings changed, a source falling silent. — [ISMS.online: implementing A 8.15](https://www.isms.online/iso-27001/annex-a-2022/how-to-implement-iso-27001-2022-annex-a-control-8-15-logging/)
- (search summary) Typical audit evidence: logging policy, log samples, retention settings, access controls, time-synchronisation records, alert and incident records, review reports. — [UpGuard: ISO 27001 control 8.15](https://www.upguard.com/compliance/iso-27001/8-15)
- (search summary) Retention: the standard does not appear to fix a period; one vendor claims a one-year minimum (unverified), another notes retention must respect privacy rules that set maximum holding periods. — [Sprinto: logging and monitoring policy](https://sprinto.com/blog/iso-27001-logging-and-monitoring-policy); [ISMS.online: A 8.15 retention](https://www.isms.online/managed-service-providers/a-8-15-logging-msp-log-architecture-and-retention-requirements/)
- Temporal treats its append-only event history as an audit log. — [Temporal: Events and Event History](https://docs.temporal.io/workflow-execution/event)
- The SDK's store contract supports append-only backends: if `delete` is undefined, "deletion is a no-op, which suits append-only backends." — [Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage.md)

### Inferences
- Append-only: the ingest service's database role gets INSERT and SELECT only on `session_event`; UPDATE/DELETE/TRUNCATE revoked and additionally blocked by trigger; table owner is a separate role not used by any running service.
- Tamper evidence: `row_hash = sha256(prev_hash || canonical(row metadata) || blob_sha256)` per session; on seal, write the head hash to a separate `session_seal` table. A daily job computes a Merkle root over that day's seals, signs it with a key held outside the application (or simply commits it to an external git repository or an object-lock bucket). This detects after-the-fact edits, including by a database administrator, without extra infrastructure.
- Separation of duties: deleting content requires a distinct "retention officer" action in the application, itself logged to an access/audit table; operators who run the database are not application administrators where staffing allows. Record every content read (who, which session, when) since content is restricted.
- Retention and legal hold: per-project retention period for content, a longer period for metadata, and a hold flag that suspends deletion jobs for a project.
- Encryption at rest: disk-level encryption for Postgres and the blob volume, plus per-project envelope keys for content blobs (see question 7).
- Time: store both source and ingest timestamps; run NTP/chrony on hosts; the ingest timestamp from a single trusted service is the ordering authority, not the sandbox clock.
- Reconciliation as a control: each sealed session should have gateway request count equal to transcript `llm_request` count; mismatches are flagged. This is also the check that the in-sandbox stream was not suppressed.

### Gaps
- SOC 2 criteria (CC7.2 and related) were not covered by any source retrieved; no citation is available for SOC 2 specifics.
- The standards' own text was not consulted (paywalled); all ISO statements are from vendor commentary.
- Postgres-specific tamper-evidence tooling (for example audit extensions) and their licences were not researched.

## 7. Privacy and safety of stored telemetry

### Takeaway
Keep numbers and content physically separate, redact secrets at ingest before anything is written, encrypt content per project so that ending a project can be honoured by destroying its key, and enforce access in the platform's own API because the free tiers of the candidate backends do not provide project-level content controls.

### Cited Findings
- Native telemetry is content-free by default: "The content your agent reads and writes is not recorded by default"; the docs advise "Leave these unset unless your observability pipeline is approved to store the data your agent handles." — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)
- Raw API bodies "can include the entire conversation history"; enabling them "implies consent to everything the three variables above would reveal". — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)
- Identity can be attached per run through `OTEL_RESOURCE_ATTRIBUTES` (`enduser.id`, `tenant.id`). — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)
- Langfuse self-hosted: server-side data masking, data-retention policies, project-level roles and audit logs require an enterprise key (search summary). — [Langfuse licence keys](https://langfuse.com/self-hosting/license-key)
- (search summary) gitleaks is MIT-licensed; its maintainer describes it as feature complete and is moving focus to a successor project, so expect security patches only. detect-secrets is Apache-2.0, baseline-file oriented, and does not verify credentials. Both are built for scanning code and commits, not log streams. — [gitleaks repository](https://github.com/gitleaks/gitleaks); [gitleaks 2026 overview](https://dev.to/pickuma/gitleaks-open-source-secret-scanning-for-git-repos-in-2026-4ceb); [secret-scanning tools comparison](https://www.safeguard.sh/resources/blog/best-secrets-scanning-tools-for-git-repos-and-pre-commit)
- Retention is the adapter owner's job: "The SDK never deletes from your store on its own." — [Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage.md)

### Inferences
- Two-tier data model: Tier 1 metadata (tokens, cost, durations, tool names, counts, outcome, review verdict) in Postgres rows, visible up the management chain; Tier 2 content (prompts, responses, tool inputs/outputs, diffs) only in blobs, served by one API route that checks "caller is task owner or Project Manager of this project" and logs the read. Tool names and file paths can themselves leak; treat file paths and command lines as content, not metadata.
- Redaction at ingest, in this order: (1) exact-match masking of every secret the platform itself knows (gateway tokens, injected credentials) — cheap and the highest-value rule; (2) pattern rules (the gitleaks rule set can be loaded as regexes in the ingest service, or run `gitleaks` in stdin mode per blob); (3) optional entropy check on long tokens. Replace with a typed placeholder plus a salted hash so repeated leaks of the same secret can be counted without storing it. A detected secret should also raise an alert so the credential is rotated; redaction of the log does not undo the exposure to the model provider.
- Personal-data detection with an NLP tool (Presidio) is slow and noisy on source code; run it asynchronously to flag sessions rather than as a blocking redactor, and only for projects that require it.
- Hash chains versus deletion: chain over metadata plus the hash of the (redacted, encrypted) blob, never over plaintext. Deleting a project's content then means deleting blobs and destroying the project key; the chain and the numbers remain verifiable, and the audit trail records the deletion event.
- Redact before hashing and before any copy is forwarded to an optional trace UI; otherwise the same secret lives in two systems.
- Extended thinking is absent from CLI raw-body exports but present in what the LLM gateway relays; decide explicitly whether to store it (useful for improvement, more sensitive).
- An optional Langfuse/Phoenix copy should either receive metadata only, or be limited to operators who are already entitled to content for that project.

### Gaps
- Presidio's licence and current maintenance state were not confirmed in this session (commonly cited as MIT; verify).
- No measured false-positive/false-negative rates for secret scanners on agent transcripts were found.
- No source was found on legal requirements for deleting client data at project end in the owner's jurisdiction; this needs contract and legal input.

## 8. Using telemetry to improve the agent

### Takeaway
The join that matters is session to outcome: every session row should end with a pull-request result (merged unchanged, merged after edits, rejected), review comments and human rework, alongside turns, cost, tool errors and the configuration that was active. With raw transcripts retained in a store, past sessions can be replayed or forked directly with the SDK.

### Cited Findings
- Native counters useful as outcome proxies: `claude_code.pull_request.count`, `claude_code.commit.count`, `claude_code.lines_of_code.count`, `claude_code.code_edit_tool.decision`, `claude_code.active_time.total`, plus per-request `cost_usd`, `duration_ms`, `ttft_ms`, tokens and cache tokens on `api_request` events and `success`, `duration_ms`, `error_type` on `tool_result` events. — [Claude Code monitoring](https://code.claude.com/docs/en/monitoring-usage)
- With `OTEL_LOG_TOOL_DETAILS=1`, cost and token metrics carry real agent, skill, plugin and MCP-server names. — [Agent SDK observability](https://code.claude.com/docs/en/agent-sdk/observability)
- `ResultMessage.subtype` distinguishes `success`, `error_max_turns`, `error_max_budget_usd`; `total_cost_usd` is on every result. — [Work with sessions](https://code.claude.com/docs/en/agent-sdk/sessions.md)
- Replay primitives: `resume` continues a stored session; `fork_session=True` "creates a new session that starts with a copy of the original's history but diverges from that point"; both work from a `SessionStore` on another host, keyed by a matching working directory. Forking "branches the conversation history, not the filesystem." — [Work with sessions](https://code.claude.com/docs/en/agent-sdk/sessions.md); [Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage.md)
- Raw history including pre-compaction turns is available through `store.load(key)`; subagent transcripts are separate sub-keys. — [Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage.md)
- `InstructionsLoaded` ("Audit which instruction files load") exists as a hook event but only as a TypeScript SDK callback; `PreCompact` is available in Python. — [Agent SDK hooks](https://code.claude.com/docs/en/agent-sdk/hooks.md)
- Langfuse and Phoenix both offer dataset and evaluation features on top of traces (search summary). — [Langfuse vs Phoenix comparison](https://langfuse.com/compare/arize-phoenix.md)

### Inferences
- Record a "run manifest" per session at start (orchestrator event): agent/SDK/CLI versions, model and effort, system prompt hash, list and hash of instruction files, skills, MCP servers and allowed tools, repository commit, task type. Since the Python SDK lacks the `InstructionsLoaded` callback, the orchestrator should compute this itself. Without the manifest, changes in outcome cannot be attributed to changes in configuration.
- Analyses to build as SQL views first: cost, turns and wall-time per outcome class; tool error rate by tool and by error type; time split between model latency, tool execution and waiting; sessions ending in `error_max_turns` or budget errors; repeated-command loops; compaction count; cache-read ratio; rework ratio (lines changed by humans after the agent's pull request, from the code host); reviewer-comment categories.
- Failure clustering: label failed or heavily edited sessions with a small taxonomy using an LLM pass over the transcript, store labels as events; embeddings in Postgres are optional and add a dependency.
- Evaluation datasets: for each good candidate session keep (repository commit, task text, run manifest, accepted final diff, tests). That tuple is a regression case that can be re-run in a fresh sandbox under a new prompt or model. Conversation fork-replay is useful for "what if the instruction had been different at turn N" but needs the workspace restored to the matching state, which the SDK does not do for you.
- A merged-unchanged pull request is the strongest free label; reviewer edits are the next best. Capture them through the code host's webhooks into the same event table.

### Gaps
- No peer-reviewed or vendor-neutral source was retrieved on which coding-agent metrics best predict merge outcome; the list above is engineering judgement.
- Langfuse/Phoenix dataset and experiment features were not examined first-hand.

## 9. Platform-level metrics, logs and alerting for operating the system itself

### Takeaway
One OpenTelemetry Collector on the allowed network plus Prometheus and Grafana is sufficient and conventional; keep this operational stack separate from the session audit store, expose Grafana only internally, and track its frequent security releases.

### Cited Findings
- Claude Code metrics can be exported as `otlp` or `prometheus`; default metrics temporality preference is `delta` (`OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE`). — [Claude Code monitoring](https://code.claude.com/docs/en/monitoring-usage)
- Grafana 2026 advisories (search summary): CVE-2026-27876 (CVSS 9.1, remote code execution via sqlExpressions; fixed in 12.4.2 and related lines, March 2026) and CVE-2026-27880; CVE-2026-28381 (9.6, Snowflake data-source file read/write); CVE-2026-19516 (9.1, Grafana MCP server SSRF); CVE-2026-106472 (6.3, SSRF in Prometheus data-source resource API; fixed in 12.4.15, 13.0.13, 13.1.10, and Prometheus data-source plugin 13.2.6 for Grafana 13.2+); CVE-2026-89039 (6.5, unbounded allocation in rule-conversion API; fix version not found). — [Grafana security advisories](https://grafana.com/security/security-advisories/); [Grafana March 2026 security release](https://grafana.com/blog/grafana-security-release-critical-and-high-severity-security-fixes-for-cve-2026-27876-and-cve-2026-27880); [CVE-2026-106472 advisory](https://grafana.com/security/security-advisories/cve-2026-106472)
- Prometheus 2026 (search summary): CVE-2026-42154 (denial of service via remote-read endpoint) and CVE-2026-42151 (Azure OAuth client-secret exposure via config API) tracked by a distributor; fixed versions not found. — [Red Hat Bugzilla 2488940](https://bugzilla.redhat.com/show_bug.cgi?id=2488940)
- OpenTelemetry Collector 2026 (search summary, distributor advisories only): CVE-2026-41178 (baggage-header denial of service in the Go library) and a batch including CVE-2026-33818, -39820, -42499, -42504, -56853, -56858 to -56862 addressed in distributor builds of collector 0.152.1; an earlier batch (CVE-2026-25679, CVE-2026-32280 to -32283) in 0.144.0. No upstream collector advisory was found by the search. — [RHSA-2026:65116](https://access.redhat.com/errata/RHSA-2026:65116); [RHSA-2026:67974](https://access.redhat.com/errata/RHSA-2026:67974); [RHSA-2026:19135](https://access.redhat.com/errata/RHSA-2026:19135)
- A Grafana ClickHouse data-source issue (CVE-2026-19854, TLS silently dropped over private data-source connect, CVSS 6.1) exists; relevant only if both are adopted. — [Grafana advisory CVE-2026-19854](https://grafana.com/security/security-advisories/cve-2026-19854)

### Inferences
- Minimal operational stack: OpenTelemetry Collector (receives OTLP from the sandbox-facing route and from platform services; fans out metrics to Prometheus and forwards agent log events to the ingest service), Prometheus for metrics and alert rules, Alertmanager for routing, Grafana for dashboards. Container logs can go to Postgres or plain files at first; add Loki only if log search becomes a need.
- Because the CLI emits delta temporality by default and Prometheus expects cumulative counters, set the temporality preference to cumulative or convert in the Collector.
- Alerts worth having from day one: ingest errors or `mirror_error` count above zero; sessions unsealed for longer than N minutes after sandbox exit; gateway/transcript reconciliation mismatch; redactor hits (secret seen); hash-chain verification failure; cost per task or per hour above budget; gateway 5xx and model-API error rate; disk usage on Postgres and the blob volume; audit source silent.
- Licence position: the Collector and Prometheus are permissively licensed and Grafana is AGPL-3.0 (per the brief); running unmodified Grafana as an internal tool does not affect the platform's own code, but modified versions offered over a network carry source-sharing duties. If AGPL is unwanted, Prometheus's built-in UI plus a few SQL-backed pages in the platform's own interface can substitute.
- The collector endpoint reachable from sandboxes is an attack surface: accept OTLP/HTTP only, require the per-task token, cap body size and rate, and never let it relay to arbitrary destinations.

### Gaps
- Licences of Prometheus, Alertmanager and the OpenTelemetry Collector were not confirmed from primary sources in this session (commonly cited as Apache-2.0).
- Upstream fixed versions for the Prometheus and Collector CVEs above were not confirmed; current stable versions of Prometheus, Grafana and the Collector as of Dec 2026 were not looked up.
- Loki, Tempo, Mimir and Alertmanager 2026 advisories were not searched.
