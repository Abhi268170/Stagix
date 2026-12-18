# Fact-check, part 1: lines 1-271 and 1062-1145 of "Stagix next build plan.md"

Checked against the code at /home/abhi/stagix (src/stagix, images/harness/run_task.py, compose.yaml, Dockerfile, uv.lock) and the notes in research_notes/Stagix next build plan/. "VRS" = verified_runtime_security_facts.md, "VCF" = verified_component_facts.md, "SCAN" = image_vulnerability_scan.md, "AUDIT" = stack_cve_audit.md, "ARCH" = current_architecture_and_extension_points.md.

## Errors (must fix)

1. **Line 1102** (fix 6, base image). Text: `Measured: the trixie base has about 42% fewer findings than the bookworm base (252 against 436 matches)`
   - Ground truth: SCAN line 313 and table rows 321-324. The 252 / 42% figure is for `python:3.13-slim-trixie`. The image the report pins in the same row, `python:3.12.16-slim-trixie`, measured 263 matches (129 unique), about 40% fewer than 436. "33 fixable high matches" is right for both.
   - Replace with: `Measured: the 3.12 trixie base has about 40% fewer findings than the bookworm base (263 against 436 matches; the 3.13 trixie base measured 252)`

2. **Line 88**. Text: `the \`spend\` daily query missing its organisation filter at \`orch/org_api.py:886\``
   - Ground truth: src/stagix/orchestrator/org_api.py line 886 is the `.where(BusinessUnit.org_id == org.id, ...)` of the row query, which HAS the organisation filter. The daily query that lacks it is at lines 897-904 (its `.where` is line 902). ARCH section 10 item 24 carries the same wrong line.
   - Replace with: `the \`spend\` daily query missing its organisation filter at \`orch/org_api.py:897-904\``

3. **Lines 52-54 and 88** (count does not add up). Text: `found 28 defects or fragile spots` together with `The table lists the ones to fix early` and `The remaining items (`
   - Ground truth: ARCH section 10 lists exactly 28 numbered items. The report's table has 29 rows. They cover 27 of the 28 ARCH items (items 19+20 share one row, items 22+23 share one row, item 24 is in the "remaining" sentence) plus four rows that are not among the 28: uploaded `.pdf`/`.docx` (line 82), streamed call cut off (line 83), migrations with service credentials (line 84), branch name / base commit (line 85). The "remaining items" sentence then names three things, of which only the `spend` query is one of the 28; `get_org` and the stale `.pyc` are extra. So the table is not a subset of the 28, as the wording says.
   - Replace line 54 sentence `The table lists the ones to fix early, with the phase that fixes them.` with: `The table lists all but one of them (some share a row), plus four further fragile spots noted in the same review, each with the phase that fixes it.`
   - Replace on line 88 `The remaining items (` with: `The remaining items, one of the 28 and two smaller notes (`

No other errors found in the vulnerability section's versions, floors, dates and CVE/GHSA ids: every one checked matches VRS / VCF (Docker 29.10.2 and floor 29.10.1; containerd 2.4.3 / 2.3.8 / 2.0.14 and floors; runc 1.6.1 / 1.5.4 / 1.4.5, CVE-2026-151720, CVE-2026-119101, the three 2025 CVEs; PostgreSQL 25 + 47 = 72; uv six advisories, 0.13.4, floor 0.13.10, 0.13.17, 0.14.0; Starlette CVE-2026-48710 in KEV; FastAPI floor 0.163.2; Claude Code floor 2.1.260, SDK 0.2.199 / CLI 2.1.352; Playwright 1.66.1 / 1.66.0, MCP 0.0.88; Debian LTS 11 June 2026, 13.8; Trivy 0.72.0 and 0.69.4-0.69.6; DHI 17 December 2025; pip-audit 2.10.1; Bandit 1.9.4; the advisory-count list on line 1125). No CVE id in my part lacks a "verified_" confirmation. Unverified / inference labels from the notes are kept (EOL date 13 May 2026, DirectFS bypass, DHI PostgreSQL, `--only-fixed` not exercised, Dependabot/Renovate).

All scan numbers on lines 1078-1080 and 1089 match SCAN (615/333, 59/40, 835/479, 62/42, 1,011/412, 350/149, 46%, a fifth, 487 of 615).

## Minor (optional)

4. **Line 248**. Text: `five more critical or high advisories published on 16 to 18 December 2026`
   - VRS section 11, row "New advisories, 16-18 December 2026": two critical and three high are named, "plus three on 2026-12-16" (severity not given). That is eight advisories in the window, five of them confirmed critical or high.
   - Replace with: `eight more advisories published on 16 to 18 December 2026, at least five of them critical or high`

5. **Line 9**. Text: `This plan is built from eleven research notes written on 18 December 2026. Two of them (the "verified" notes)`
   - The folder holds 13 note files: 11 topic notes plus the 2 verified notes. As worded, the two verified notes are counted inside the eleven.
   - Replace with: `This plan is built from thirteen research notes written on 18 December 2026. Two of them (the "verified" notes)`

6. **Line 122**. Text: `the roughly 25 changing endpoints of \`orch/org_api.py\``
   - Code: org_api.py has 20 routes declared with post/put/patch/delete (`grep -c "@router\.\(post\|put\|patch\|delete\)"` returns 20). No note gives 25.
   - Replace with: `the roughly 20 changing endpoints of \`orch/org_api.py\``

7. **Line 76**. Text: `\`src/models.py:215\`, \`orch/org_api.py:781-789\``
   - org_api.py 781-789 is `_describe`, which shows the orphan handling for `requests.target_id` ("a removed project"). The member removal the row also describes is `await session.delete(member)` at org_api.py:513.
   - Replace with: `\`src/models.py:215\`, \`orch/org_api.py:513\`, \`orch/org_api.py:781-789\``

8. **Line 1087**. Text: `the cached PostgreSQL image, the uv build tool and the image contents, and every one of those has a fix available`
   - AUDIT line 143 (the "honest status line") names only the host container runtime, the cached PostgreSQL image and the uv build tool. "The image contents" comes from the later image scan, and SCAN line 55 says 487 of 615 service-image matches have no fix on Debian 12, so "every one of those has a fix available" does not hold for the image contents (the report itself says so on line 1089).
   - Replace with: `the cached PostgreSQL image and the uv build tool, and every one of those has a fix available. The later image scan adds the image contents, where only part of the findings have a fix`

9. **Line 1142**. Text: `is checked against public vulnerability databases. A release ships`
   - Presented as "the audit's own" wording in quotation marks, but AUDIT line 211 reads `...public vulnerability databases (OSV.dev, GitHub Advisory Database, CISA KEV). A release ships...`. The parenthesis was dropped from a direct quote.
   - Replace with: `is checked against public vulnerability databases (OSV.dev, GitHub Advisory Database, CISA KEV). A release ships`

10. **Lines 1079 and 1105** (mixed units, not a contradiction with the notes). Line 1079 says `34 in npm's own bundled packages` (unique ids, SCAN line 65); line 1105 says `Removes all 35 npm critical/high matches` (package matches, SCAN lines 40, 245, 289). Both are as the scan note has them. Optional clarification on line 1105: `Removes all 35 npm critical/high matches (34 unique ids)`.

11. **Line 1072**. Text: `(\`uv.lock\`, 46 packages, all hash-locked)`
   - uv.lock has 46 `name =` entries, one of which is the project itself; AUDIT line 14 says "45 third-party packages" and line 85 says "all 46 locked packages". Fine as is; optional: `(\`uv.lock\`, 46 entries: 45 third-party packages plus the project, all hash-locked)`.

12. **Line 1118**. Text: `\`uv audit\`, which is still marked experimental`
   - AUDIT line 165 says so, but VRS section 6 Gaps says "Whether `uv audit` is still preview/experimental in 0.14.0 was not checked." Optional: `\`uv audit\`, which the audit note describes as still experimental (not re-checked for the pinned version)`.

## Areas checked with nothing wrong

- Defects table (lines 58-86): every path:line reference and behaviour claim confirmed in code, apart from items 2, 3 and 7 above. Confirmed among others: runner.py 188-212 / try at 214, 191, 194, 197, 216, 219-221, 229-230, 257-258, 291; worker.py 29-44, 59; docker.py 56-69, 64, 68, 91-95; task_ledger.py 150-153, 182-190; mcp_gateway/app.py 140-141, 151, 171, 182, 188-190, 193, 204-209; llm_gateway/app.py 4, 126, 164; models.py 21, 40, 75, 215; internal.py 76; api.py 139-152, 153-223, 186-196, 262-279; app.py 39-46; auth.py 29-31, 34-39, 75-85; org_api.py 136-146, 581, 633, 653, 703-856, 801-803; config.py 48, 51-53, 131-141; archive.py 15, 26, 63; pull_request.py 8-9; compose.yaml 12, 23-33, 25, 41; run_task.py 22-26, 68-78, 75, 95-103, 110, 149; accounts.py 18; org.py 33-36; index.html 12; checks/phase0_checks.py 62.
- Six foundations and List B designs: `GitHubApp` four public methods, the `DockerSandbox` driver surface, `LABEL = "stagix.task"`, `--no-sandbox`, `kill -9 -1`, `sleep infinity`, `project_repos` columns, `CANCELLED` unused, no `.github` folder, `vendor/htm-preact.js` present, PyJWT 2.15.1 / FastAPI 0.166.0 / Starlette 1.10.0 in uv.lock, base image tags and uv 0.6.6 in the Dockerfiles: all confirmed.
- Component versions, licences and advisory counts in lines 100-256 (DBOS 3.8.0, Procrastinate 3.12.0, gitleaks v8.30.1, Betterleaks v2.0.3 / fix v1.10.0, Opengrep v2.2.0 / 1.30.2, osv-scanner v2.8.0, gVisor release numbers and dates, Kata 4.4.0 / fourteen, devcontainers/cli 0.93.0, Railpack v0.46.1, BuildKit v0.35.2 / 30, devpi 6.21.0 / 5.2.0 / 4.1.2, Verdaccio 6.10.1, Smokescreen v1.0.1, Squid 7.8 / nine in 2026 / 7.7, PyJWT 2.15.0 floor / 21, Authlib 1.9.12 / 31, Keycloak 26.8.3 / 18, SOPS v3.13.3 / 3.13.2, age v1.4.0, OpenBao v2.7.4 / 47, LiteLLM dates and versions, SDK v0.2.140): all match VCF / VRS / platform_hardening_components.md.
- Phase numbers in the defects table and in the vulnerability section agree with the mapping table at lines 15-37. No two different pins for the same component were found inside my part.
- Not checked (outside the ground-truth files, no web access): the content of external links, the Spotify / InfoQ / GitHub changelog claims beyond what platform_hardening_components.md records.
