# Fact-check, part 2: report lines 272-1061

Report: /home/abhi/stagix/reports/Stagix next build plan.md
Notes folder (abbreviated "notes/"): /home/abhi/stagix/research_notes/Stagix next build plan/
Code root: /home/abhi/stagix (report shorthand `orch/` = `src/stagix/orchestrator/`, `src/` = `src/stagix/`, defined at report line 54).

## Errors (must fix)

1. Lines 336, 372 vs 446. `eval_cases` is defined twice with different columns.
   - Telemetry (line 372): "`eval_cases` (new): `project_id`; `source_task_id`; `repo`; `base_sha`; `request_blob`; `manifest`; `accepted_diff_blob`; `verify_commands`; `promoted_by`; `active`."
   - Governance (line 446): "`eval_cases`: the fixed test set. `id`, `project_id`, `repo_id`, `base_commit`, `request`, `grader` (JSON: ...), `source_task_id`, `added_by_version_id`, `active`."
   - Conflicts: `repo` vs `repo_id`; `base_sha` vs `base_commit` (line 513 also uses `base_commit`, lines 336/372 use `tasks.base_sha`); `request_blob` vs `request`; `verify_commands` vs `grader`; `promoted_by` vs `added_by_version_id`; `manifest` and `accepted_diff_blob` only in one.
   - Proposed: keep one definition. Replace line 446 bullet with: "`eval_cases`: the fixed test set, defined in the telemetry section; this section adds `grader` (JSON: verification commands and expected exit codes, or file and regex checks) and `added_by_version_id`." and change "`base_commit`" to "`base_sha`" on line 513.

2. Lines 449, 569, 819, 918. Four different value lists for the same new column `tasks.kind`.
   - 449: "`kind` (adds "eval")"
   - 569: "A new column `tasks.kind` takes `code` (default), `analysis` and `verify`."
   - 819: "Task types need a `tasks.kind` column (code, analysis, review, security)."
   - 918: "`tasks` gains `kind` (`code`, `security_fix`)"
   - `security` (819) contradicts `security_fix` (918, 938, 1027); `review` (819) appears nowhere else; `verify` (569) and `eval` (449) are missing from 819.
   - Proposed line 819: "Task types need a `tasks.kind` column (`code`, `analysis`, `verify`, `eval`, `security_fix`)." Proposed line 569: "A new column `tasks.kind` (shared with the other sections) takes `code` (default), and this section adds `analysis` and `verify`." Proposed line 918: "`tasks` gains the `kind` value `security_fix` and the column `work_order_id`."

3. Lines 336 and 601. `session_id` means two different things.
   - 336: "`usage_events` and `tool_calls` ... gain `session_id`" (FK to telemetry `sessions`, one agent run).
   - 601: "`tasks` gains `kind`, `session_id`, `work_item_id`, `pr_number`, `head_sha`" (FK to `ba_sessions`).
   - Ground truth: neither exists today (src/stagix/models.py); this is an internal clash. Proposed line 601: "`tasks` gains `kind`, `ba_session_id`, `work_item_id`, `pr_number`, `head_sha`".

4. Lines 622, 938 vs 1025. `enqueue_task` is placed in two different files.
   - 622: "**`orch/api.py`:** the body of `create_task` (lines 153 to 223) is extracted into `enqueue_task(session, settings, actor, project, repo, source, text, ...)`"
   - 1025: "move the body of `create_task` into `enqueue_task` (new `orchestrator/tasks.py`)"
   - Line 719 gives a third signature with `source_ref`. Proposed line 1025: "`src/stagix/orchestrator/api.py`: reuse `enqueue_task`, already extracted from `create_task` for the BA and board sections." (or pick `orchestrator/tasks.py` in all three places).

5. Line 805. A prior-knowledge item is stated as fact.
   - Text: "a work item link (Azure DevOps `ArtifactLink` with `vstfs:///Git/PullRequestId/{projectId}/{repositoryId}/{pullRequestId}`; a hyperlink when the code is on GitHub)"
   - Ground truth: notes/azure_devops_jira_integration.md line 139: "The ArtifactLink JSON shape for PR/branch/commit links is also from prior knowledge; only the PR `vstfs` URI template is verified."
   - Proposed: "a work item link (Azure DevOps `ArtifactLink` with `vstfs:///Git/PullRequestId/{projectId}/{repositoryId}/{pullRequestId}`; the URI template is verified, the link's JSON shape is from prior knowledge and not re-verified; a hyperlink when the code is on GitHub)"

6. Line 761. "Not re-verified" label dropped.
   - Text: "Basic is free for the first five users, and each application identity"
   - Ground truth: notes/azure_devops_jira_integration.md line 27 quotes it, but the Gaps list at line 40 says "Free Basic seat count and current Basic price were not re-verified today."
   - Proposed: "Basic is free for the first five users (seat count and price not re-verified), and each application identity"

7. Line 486. `strict_mcp_config=True` is presented as a confirmed SDK option.
   - Text: "`strict_mcp_config=True`; env `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`."
   - Ground truth: the only doc-cited spelling is `strictMcpConfig: true` (notes/agent_skills_governance.md line 62, Cited Findings). The Python spelling `strict_mcp_config=True` appears only under "### Inferences" (line 111).
   - Proposed: "`strict_mcp_config=True` (Python spelling inferred from the documented `strictMcpConfig`; confirm against the SDK); env `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`."

8. Line 432. An inference is cited as a documented fact.
   - Text: "A local plugin directory can carry skills, commands and agents in one folder, is namespaced, and does not need the `project` setting source"
   - Ground truth: namespacing and plugin contents are cited (agent_skills_governance.md lines 24, 83); "does not require the `project` setting source" is only in "### Inferences" (line 43).
   - Proposed: "... is namespaced, and (our inference, to be confirmed in the sandbox image) does not need the `project` setting source"

9. Line 899. Wording not supported by the notes.
   - Text: "In March 2026 the most used free scanner shipped a credential stealer"
   - Ground truth: notes/security_guard_cve_remediation.md line 17: "shipped a malicious release and had nearly all its GitHub Action tags repointed to malicious code on 19 March 2026"; verified_runtime_security_facts.md line 284 confirms "malicious v0.69.4 on 19 March 2026 and malicious Docker Hub images v0.69.5 and v0.69.6 on 22 March 2026". Neither file calls the Trivy payload a "credential stealer" (that phrase is used at verified_runtime line 268 for a different package).
   - Proposed: "In March 2026 the most used free scanner (Trivy) shipped a malicious release"

10. Line 1043. Test count stated as fact.
   - Text: "with all 122 existing tests still passing"
   - Ground truth: notes/current_architecture_and_extension_points.md line 348: "the "122 passing" figure is goal.md's claim (`goal.md:81`), not verified here." `grep -c "def test_" tests/` gives 119 test functions (parametrised cases may account for the difference; not run).
   - Proposed: "with all existing tests still passing (122 by goal.md's count)"

## Minor (optional)

11. Line 324. "Pin `postgres:17.12-trixie` by digest". verified_runtime_security_facts.md confirms 17.12 as the latest minor (line 131) and lists Docker Hub tags `17.12`, `17.11`, `17.11-trixie`, `17.11-bookworm` (line 136); the tag `17.12-trixie` itself is not listed. Proposed: "Pin `postgres:17.12` (trixie variant; confirm the `17.12-trixie` tag exists) by digest".

12. Line 315. "in its `http/json` form". `http/json` is a documented protocol value (session_telemetry.md line 18), but the note's design recommends `http/protobuf` (line 104). Not wrong; say it is a deliberate change, e.g. "in its `http/json` form (the note suggested `http/protobuf`; JSON is chosen so the gateway needs no protobuf parser)".

13. Line 349. "moved to their own repository in 2026 ([Source](...semantic-conventions-genai))". The move date and Development status of every attribute are search summaries in session_telemetry.md lines 65-66; only the repo's existence and `-dev` schema suffix were read (line 64). Proposed: add "(status per search summaries)".

14. Line 1056. "Sources argue for 1 to 21 days." security_guard_cve_remediation.md line 290 says "for example 3-7 days; pnpm's default is 1 day" and line 296 says "some 2026 write-ups argue for 7-21 days ... seen only in secondary blog examples". Proposed: "Secondary sources argue for 7 to 21 days; tool defaults start at 1 day."

15. Line 462. "the same walk as `_off` in `orch/org.py:217-276`". `_off` is lines 217-228; 230-276 are `access_for_project` and `access_for_member`. Proposed: "`_off` and `access_for_member` in `orch/org.py:217-276`".

16. Lines 628 and 626 vs 370. BA (Phase 5) says "Until pull-request state polling exists, later waves are started by hand" and adds "one new method to read a pull request's state" to `src/github_app.py`, but the telemetry section (Phase 2, line 370) already builds the PR poller and "new `GitHubApp` methods (PR state, commits, reviews)". Proposed line 628: "Later waves use the pull-request poller from the telemetry section." and line 626: "reuses the pull-request state method added for the outcome poller".

17. Lines 370 and 601. PR identity is stored twice: `pull_requests` (`task_id`, `pr_number`, `agent_head_sha`) and `tasks` gains `pr_number`, `head_sha`. Pick one home.

18. Lines 809 and 915. `notifications` is introduced in the boards section with no columns (task events) and in Bob with `finding_id`, `priority`, `thread_key` (finding events). State once that it is one shared table and that `finding_id` is nullable. Same for the Teams channel: line 810 stores the workflow URL "like other secrets"; line 916 `project_channels.target_ref` is the per-project form.

19. Lines 434/449 vs 601/616. Two separate approver flags on `memberships` (`can_review`, `spec_approver`) plus `sees_security` (918). Not contradictory, but worth one cross-reference so they are not merged or duplicated by mistake.

20. Line 949. "The mirrors are devpi for Python and Verdaccio for npm." No pins given, while verified_component_facts.md gives floors: devpi-server >= 6.21.0, devpi-web >= 5.2.0, devpi-common >= 4.1.2 (line 29); Verdaccio >= 6.10.1 (line 30). Same for the scanners named on lines 889-897 with no version: Syft >= 1.52.0 (latest v1.58.0), osv-scanner v2.8.0, Grype v0.124.0 (>= 0.104.1). Add the floors unless another part of the report already does.

21. Line 506. Example "`@playwright/mcp@0.0.86`" is the current image pin (architecture note line 166); the verified latest is v0.0.88 (verified_component_facts.md line 117). Fine as an example; do not read it as the recommended pin.

22. Line 757. "pin 2.15.0 or later" matches verified_component_facts.md line 50, but pyproject.toml already requires `pyjwt[crypto]>=2.15.1`. Optional: "already pinned at 2.15.1 or later".

## Areas checked with nothing wrong

- Versions, floors, licences, advisory counts, CVE/GHSA ids: gitleaks v8.30.1 MIT; Betterleaks MIT 1.10.0 / 2.0.3, one high advisory; SeaweedFS 58 advisories, 4.58, Apache-2.0; Garage AGPL-3.0, no versioning; MinIO archived (AVOID, and rejected); Langfuse v4.101.0; Phoenix ELv2, 23.0.0, two advisories; OTel Collector v0.167.0; skill-scanner 2.3.3, Apache-2.0/NOASSERTION, CVE-2026-26057 fixed 1.0.2; Snyk agent-scan Apache-2.0 v0.7.4; SDK 0.2.199 / CLI 2.1.352 / floor 2.1.260 / image pin 0.2.190; pypdf 7.4.1, 83 advisories, 6.20.0 wrong; python-docx 1.2.0; Docling 2.159.1, floor 2.154.0; mcp-atlassian 0.24.9 / 0.24.10, 74 advisories (both mentions agree); azure-devops-mcp MIT v2.11.1, injection flaw kept "unconfirmed"; Apprise BSD-2-Clause 2.4.0 / 2.3.0; Dependency-Track Apache-2.0 5.2.3; cdxgen 48 advisories in 2026; Trivy GHSA-69fq-xp46-6x23, 19 and 22 March; Docker MCP Gateway archived and avoided; Spec Kit / OpenSpec / BMAD MIT; OSV source licences incl. Chainguard/Wolfi drop; KEV CC0; EPSS caveat kept; NVD 15 April 2026. No CVE id in this part lacks confirmation, and no AVOID component is adopted.
- SDK / Claude Code names: `SessionStore`, `append(key, entries)`, `mirror_error`, `entry.uuid`, three attempts, `CLAUDE_CODE_ENABLE_TELEMETRY=1`, `OTEL_LOGS_EXPORTER`, `OTEL_LOG_TOOL_DETAILS=1`, `CLAUDE_CODE_OTEL_DIAG_STDERR=1`, `TRACEPARENT`, 1000/5000 ms, 60 KB, `setting_sources`, `plugins=[{"type":"local",...}]`, `skills=`, `AgentDefinition`, `plugin_errors`, `slash_commands`, `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`, `strictPluginOnlyCustomization`, `allowManagedHooksOnly`, `allowManagedPermissionRulesOnly`, `allowManagedMcpServersOnly`, `disableSkillShellExecution`, `permissions.disableBypassPermissionsMode`, `requiredMinimumVersion`, `claude plugin validate/details/eval`, 1,536 characters, `AskUserQuestion`: all spelled as in the notes; the managed-settings path and the lock behaviour keep their "inferred / unverified" labels (only items 7 and 8 above lose a label).
- Code references: `orch/worker.py:29-44`, `src/sandbox/docker.py:64` and `:89`, `src/task_ledger.py:61-114` and `:182-190`, `orch/runner.py:102-127`, `:257`, `:197,216`, `:218-223`, `orch/api.py:89-91`, `:153-223`, `:175-198`, `orch/org_api.py:768-775`, `:881` (inside `spend`, which starts at 863), `compose.yaml:25`, `images/harness/run_task.py:110`, `src/stagix/github_app.py:59-105` and `:78-85`, `orchestrator/pull_request.py:31-32`, `goal.md:332`: all correct. Behaviour claims confirmed: non-200 model calls leave no usage record; MCP arguments cut at 4,000 and only `tools/call` logged; `/task` tmpfs 64 MB; `requests.kind` String(10) and `item` String(100); `tasks.source` String(30); the four catalogue locations; `--depth 1` clone; `DISABLE_TELEMETRY=1` in the image; all ports on 127.0.0.1; `useLoad(loader, deps, refreshMs)` in `js/lib.js`.
- Azure DevOps and Jira: service principal, about one-hour tokens, scope `https://app.vssps.visualstudio.com/.default`, `api-version=7.1`, PAT stop date 27 January 2027, Stakeholder/Basic rules, the licence quote, unsigned service hooks, probation, 503, 200 TSTU, `isDraft`, `workItemRefs`, JSON Patch `test /rev`, Jira five free service accounts, `X-Hub-Signature`, `X-Atlassian-Webhook-Identifier`, 60-minute token "translated page" label, 3LO 5-per-user/30-day limit, Teams May 2026 retirement and 28 KB: all match azure_devops_jira_integration.md, with labels kept except items 5 and 6.
- Cool-down days agree (7 days at lines 899, 952, 1056); gitleaks and SDK pins agree across sections.
