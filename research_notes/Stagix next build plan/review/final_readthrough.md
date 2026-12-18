# Final read-through of "Stagix next build plan.md"

Whole document read once, lines 1-1809. Line numbers are from the file as it stood at 15:42 IST. Most important first.

## Real contradictions (fix these)

1. **Line 166** (defects table, migrations row). Stale: `Blocks the append-only audit and event tables | Phase 2 |`
   Why: line 1525 says "from Phase 1b on they run under a separate owner role", and roadmap row 1b (line 1535) builds `audit_log`, whose insert-only grant needs it.
   Replace with: `Blocks the append-only audit and event tables | Phase 1b |`

2. **Line 366** (company sign-in). Stale: `add a CSRF token and an Origin check on every changing request, use a`
   Why: the Origin check is Phase 0 (defects table line 153 "Phase 0 (an Origin check), full fix in Phase 6a"; roadmap row 0, line 1533).
   Replace with: `add a CSRF token on every changing request (the Origin check is already there from Phase 0), use a`

3. **Line 1086** (Bob fix strategies). Stale: `(6) no fixed version: no task, only a finding and a notification that quotes the advisory's remediation text;`
   Why: reads as "no fixed version means no task", which line 91 changed; line 1090 says strategy 7 runs a task for exactly this case when switched on.
   Replace with: `(6) no fixed version and strategy 7 not switched on: no task, only a finding and a notification that quotes the advisory's remediation text;`

4. **Line 1323** (decision table, base image row). Stale: `Debian 13 is current stable; about 42% fewer findings measured`
   Why: line 1254 says "about 40% fewer findings" and gives 263 against 436, which is 40%.
   Replace with: `Debian 13 is current stable; about 40% fewer findings measured`

5. **Line 1741** (tests, BA). Stale: `given the spec is committed to the repo with the code.`
   Why: line 88 and line 755: committing the spec is a per-project setting (`spec_in_repo`), off by default for client repos.
   Replace with: `where `spec_in_repo` is on and the spec is committed to the repo with the code.`
   Same problem at **line 828**: `given they reach the repo anyway?` -> `where `spec_in_repo` puts them in the repo anyway?`

6. **Line 1747** (tests, BA). Stale: `- Open: later waves need pull-request state from GitHub; until that poller exists, dependent work items are started by hand.`
   Why: line 759 says later waves use the pull-request poller "built in the telemetry section (Phase 2)"; BA work is Phase 5, so the poller already exists.
   Replace with: `- Decided: later waves use the pull-request poller built in Phase 2 (telemetry), so dependent work items start when their predecessors merge.`

7. **Line 1571** (risks). Stale: `unsealed sessions are marked `incomplete` and reconciled`
   Why: line 69 and line 434: after a hard kill the reconcile has nothing to copy (tmpfs). The next risk row (1572) already says so.
   Replace with: `unsealed sessions are marked `incomplete` (after a hard kill nothing is left to reconcile; see the next row)`

8. **Line 221** (Foundation 5, built in Phase 1b). Stale: `a daily job checks the chain and writes the latest hash somewhere outside the database.`
   Why: line 108 and roadmap rows 2 and 4 move the daily external anchor to Phase 4; here it reads as part of the Phase 1b foundation.
   Replace with: `a daily job checks the chain, and from Phase 4 it also writes the latest hash somewhere outside the database.`

9. **Line 737** (BA approval flow, step 1). Stale: `A member opens a session on a project and repo.`
   Why: line 83 and line 700: a BA session may have no repo.
   Replace with: `A member opens a session on a project and, where there is one, a repo.`

10. **Line 325** (sandbox section). Stale: `so this changes to `setting_sources=[]` or `["user"]` with a platform-written user config.`
    Why: everywhere else the decision is `setting_sources=[]` only (roadmap row 0 line 1533, line 625, line 615, decision table 1363).
    Replace with: `so this changes to `setting_sources=[]`.`

11. **Line 1731** (tests, BA). Stale: `and whether `setting_sources=["project"]` content in the repo can re-enable other tools.`
    Why: `setting_sources=[]` is set in Phase 0, long before BA work (Phase 5).
    Replace with: `and that with `setting_sources=[]` nothing in the repo can re-enable other tools.`

12. **Line 619** (agent optimisations, delivery). Stale: `The harness itself should be copied in at start, not baked into each repo image, so a harness change is not a rebuild of every image`
    Why: Foundation 6 (line 225) and roadmap row 1b pick "a shared base layer", with copy-in only "equally acceptable".
    Replace with: `The harness itself lives in the shared base layer of Foundation 6 (or is copied in at start), not in each repo image, so a harness change is not a rebuild of every image`

## Tables

13. **`pull_requests` is defined three times with different columns.** Line 275: `(`id`, `task_id` of the first task, `repo_id`, `number`, `branch`, `base_sha`, `head_sha`, `state`, `merged_at`, `closed_at`, `checked_at`, `rounds_used`, `outcome`)`; line 498: `pull_requests` (new): `task_id`; `repo_id`; `number`; `agent_head_sha`; ... (no `branch`, `head_sha`, `rounds_used`); line 1441 is the merged one. Line 1429 says the merged list wins, so this is tolerable, but to remove the disagreement add to each of lines 275 and 498, right after the column list: ` (a subset; the full merged column list is in "New and changed database tables")`.

14. **Line 1448**. Stale: `New (replaces `project_channels` in the Bob section)`
    Why: the Bob section no longer has a `project_channels` table (line 1062 already calls it "The shared table").
    Replace with: `New (shared by every feature)`

15. **Line 635** (example pin). Stale: `for example `@playwright/mcp@0.0.86``. Fix 10 (line 1258) pins `@playwright/mcp` **0.0.88**. Replace with: `for example `@playwright/mcp@0.0.88``

16. **Per-project switches used in the body but missing from the `projects` row (line 1454)** or any other table: the judge switch (line 245, "a per-project switch that is off by default"); the flagged-paths list with a per-path action (line 259); the model ladder (line 358); "plan first" per task kind (line 384); the sandbox runtime as a per-project setting (line 1558); the BA default round cap "configurable per project" (line 706). Also line 563 says the second approver can be switched on by "an organisation or a project", but only `projects.second_approver` exists. Suggested addition to the `projects` Key columns cell at line 1454, after `second_approver` bool: `, `judge_enabled` bool, `flagged_paths` JSON, `model_ladder` JSON, `plan_first_kinds` JSON, `ba_max_rounds``; and either add an organisation-level `second_approver` or change line 563 `an organisation or a project can switch on` to `a project can switch on`.

17. **Section "Changed tables" lists that lag the merged list** (not wrong, only incomplete): line 578 (agent section) does not mention `projects.second_approver`; line 1064 (Bob section) does not mention `projects.bob_mitigation`. Suggested: at line 1064 append ` `projects` gains `bob_mitigation` bool (strategy 7).`; at line 578 append ` `projects` gains `second_approver` (bool).`
    All other tables compared (task_steps, verify_runs, judge_reviews, scan_findings, sessions, session_events, session_blobs and the three blob tables, eval_cases, agent_* tables, tool_*, all BA tables, all Bob tables, notifications, repo_images, api_keys, task_questions) agree between body and the database section, apart from an `id`/`created_at` left out in the short body forms (lines 456, 458, 492).

## Minor

18. **Line 13** (document order sentence). Stale: `the List B designs, the four List A designs, the vulnerability section`
    Why: the boards section ("Meeting people where they work", List B items 10 and 16, line 836) sits between the BA section and Bob, inside the List A run.
    Replace with: `the List B designs, the four List A designs (with the boards and chat design between BA work and Bob), the vulnerability section`

19. **Line 1535** (roadmap 1b, Covers). `B11 (change log, sessions)` against the mapping table line 31 `1b (change log, sessions, account disable)`. Replace with: `B11 (change log, sessions, account disable)`.

20. **Line 1537** (roadmap 2b, Covers). `A4 (watcher), B10 (email)` omits what mapping line 37 puts here ("2b (Bob's watcher on the Stagix repo)"). Replace with: `A4 (watcher), B10 (email), CVE requirement (watcher on the Stagix repo)`.

## Areas checked and found consistent

- Phase numbers and names: no bare "Phase 1" or "Phase 6" outside the challenge table (lines 105-109, which describe the first draft). Section headers at 388, 541, 686, 838, 989 agree with the mapping table and the roadmap rows. Every "Fixed in" cell agrees with the roadmap except item 1 above.
- Mapping table (15-37) against roadmap Covers cells: agree for A1-A4 and B1-B16, apart from items 19 and 20.
- Removed picks: Railpack, pip-audit and `uv audit`, Authlib, `rollout_percent` and pass-rate rollback, blocking Tier A evaluation, two approvers for Tier B, skill-scanner hard fail, `trace_links`, three rounds of multiple choice, mandatory second person at BA gates, required `tasks.repo`, one file per blob, bumps only, target-only waiver, npm deleted everywhere, hand-installed runc, two-flag-only gate: every remaining mention is either "the first draft said" or the new wording. gVisor and DBOS are conditional everywhere, including the services count (line 1551), risks (1557, 1558, 1564) and the conclusion.
- Counts: twelve phases (12 build rows plus the pilot gate), twelve fixes (12 rows), ten rules (10), six rules, six foundations, eleven steps (line 184 against line 201), four parts of the gate, "four services ... between seven and ten" (line 1551), 112 decision rows (29 + 41 + 42): all add up.
- Markdown: every table row has the same number of cells as its header; no unclosed backticks or bold (the two odd `**` counts at lines 627 and 901 are glob patterns inside code spans); heading levels are in order.
