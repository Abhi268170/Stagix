# BA agent work inside a governed, self-hosted coding-agent platform (state as of December 2026)

Notes written 18 Dec 2026. Every source's date is given where the source states one. "Unverified" means I saw it only in a search summary or a secondary page and did not open the primary source. Time-boxed research: gaps are listed honestly at the end of each section.

## 1. What is spec-driven development (SDD) in 2025-2026, which tools, artifacts, licences, and what fails in practice

### Takeaway
SDD means writing a reviewed, structured spec (requirements, then design, then tasks) before the agent codes; all the main open frameworks (Spec Kit, BMAD, OpenSpec) are MIT and are just Markdown templates plus prompts, so the platform can borrow their artifact shapes without running their tooling. The consistent criticism is that they are too heavy for small work, produce verbose Markdown that is tedious to review, and specs drift from code; the one benchmark found gains on features and large tickets but none on bug fixes and refactors.

### Cited Findings

Definitions and levels
- Three levels of SDD: spec-first (spec written before the task, not necessarily kept), spec-anchored (spec kept and evolved with the feature), spec-as-source (humans edit only the spec, code is generated). Author Birgitta Boeckeler, Thoughtworks, 15 Oct 2025 — [martinfowler.com](https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html)
- The term is already "semantically diffused"; some people use "spec" to mean "detailed prompt" — [martinfowler.com](https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html)

GitHub Spec Kit
- Licence MIT; about 156k stars at fetch time (18 Dec 2026); documented commands are `/speckit-constitution` (project principles, once per project), `/speckit-specify`, `/speckit-plan`, `/speckit-tasks`, `/speckit-implement`, `/speckit-converge` (run until it reports "Converged"), plus bug commands (`/speckit-bug-assess`, `-fix`, `-test`, writing to `.specify/bugs/<slug>/`) and idea-assessment commands (`/speckit-assess-intake`, `-research`, `-define`, `-shape`, `-decide`, writing to `.specify/assessments/<slug>/`) — [github/spec-kit](https://github.com/github/spec-kit)
- The repo warns: "Catalog listings are not audits or endorsements, so review community source code before installing or running it" (applies to community extensions/presets) — [github/spec-kit](https://github.com/github/spec-kit)
- Workflow Constitution -> Specify -> Plan -> Tasks; each spec gets a folder of roughly eight files (spec, plan, tasks, research, data-model, api, component, checklists) and a git branch per spec — [martinfowler.com](https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html)
- A `clarify` step identifies gaps and an `analyze` step checks that spec, plan and tasks are consistent with each other and the constitution — [Microsoft Learn training module](https://learn.microsoft.com/en-us/training/modules/spec-driven-development-github-spec-kit-enterprise-developers/3-examine-github-spec-kit)
- Works with 30+ coding agents; described as "greenfield-optimized"; a drift extension `/speckit.reconcile` was added; in an EPAM case study the agent ignored a constitution rule (post dated 23 Apr 2026, practitioner blog) — [dev.to](https://dev.to/willtorber/spec-kit-vs-bmad-vs-openspec-choosing-an-sdd-framework-in-2026-d3j)
- Benchmark used "Spec Kit 1.0, MIT" (Oct 2026) — [uvik.net](https://uvik.net/?p=7598)

AWS Kiro
- Each spec produces three files under `.kiro/specs/<feature>/`: `requirements.md` (user stories with acceptance criteria in EARS: "WHEN something happens, THE SYSTEM SHALL do something"), `design.md` (architecture, sequence diagrams, implementation considerations), `tasks.md` (discrete trackable tasks) — [kiro.dev specs concepts](https://kiro.dev/docs/specs/concepts)
- Variants: requirements-first or design-first feature specs; "Quick Spec" generates all three files with no approval gates; bugfix specs use `bugfix.md` (current / expected / unchanged behaviour) instead of `requirements.md`; Kiro builds a dependency graph from `tasks.md` and runs independent tasks in concurrent "waves" — [kiro.dev specs](https://kiro.dev/docs/specs/)
- Tasks are traced to requirement numbers; steering "memory bank" files `product.md`, `structure.md`, `tech.md` — [martinfowler.com](https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html)
- Kiro is commercial with credit-based plans (not open source, not self-hostable) — [uvik.net](https://uvik.net/?p=7598); described as a VS Code fork at $20/month tied to one vendor's model pipeline — [dev.to](https://dev.to/willtorber/spec-kit-vs-bmad-vs-openspec-choosing-an-sdd-framework-in-2026-d3j)

BMAD-METHOD
- Licence MIT per the official README; the names "BMad" / "BMAD-METHOD" are trademarks of BMad Code, LLC (code licence and trademark are separate) — [BMAD-METHOD README](https://raw.githubusercontent.com/bmad-code-org/BMAD-METHOD/HEAD/README.md)
- Role chain Analyst -> PM (PRD) -> Architect -> Scrum Master (stories) -> Developer -> QA, 12+ personas defined as Markdown "agent-as-code" files; versioned hand-off artifacts give an audit trail from requirement to PR; v6 stable; needs Node.js 20+. Weaknesses: higher token use, hand-off failures, unrecorded assumptions propagate from stories into code — [dev.to](https://dev.to/willtorber/spec-kit-vs-bmad-vs-openspec-choosing-an-sdd-framework-in-2026-d3j)

OpenSpec (Fission AI)
- Licence MIT — [uvik.net](https://uvik.net/?p=7598)
- Layout: `openspec/project.md`, `specs/` (current behaviour, the source of truth), `changes/<name>/` holding `proposal.md`, `design.md`, `tasks.md` and spec deltas marked ADDED / MODIFIED / REMOVED; brownfield-first; single agent; specs do not self-update so drift needs manual resync (`/opsx:sync`) — [dev.to](https://dev.to/willtorber/spec-kit-vs-bmad-vs-openspec-choosing-an-sdd-framework-in-2026-d3j)
- Listed on the Thoughtworks Technology Radar as a lightweight change-management framework that works with any coding agent — [Thoughtworks Radar](https://www.thoughtworks.com/radar/tools/openspec)

Tessl
- Explores spec-as-source: `*.spec.md` files with `@generate` / `@test` tags, generated code headed "GENERATED FROM SPEC - DO NOT EDIT", 1:1 spec-to-file mapping, can reverse-engineer a spec from code (`tessl document --code`); was private beta in Oct 2025; repeated generation from the same spec produced different code — [martinfowler.com](https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html)

"Roll your own"
- One practitioner estimates an `AGENTS.md` plus four custom commands (plan-feature, break-into-tasks, implement, review-spec) gives about 80% of what the frameworks give (opinion, 23 Apr 2026) — [dev.to](https://dev.to/willtorber/spec-kit-vs-bmad-vs-openspec-choosing-an-sdd-framework-in-2026-d3j)

What critics say fails
- Kiro on a small bug was "like using a sledgehammer to crack a nut": one bug became 4 user stories with 16 acceptance criteria — [martinfowler.com](https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html)
- Spec Kit output was "very verbose and tedious to review"; "I'd rather review code than all these markdown files" — [martinfowler.com](https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html)
- Agents ignored instructions (regenerated classes that the notes said already existed) or over-applied a constitution article; bigger context windows do not mean the model picks everything up — [martinfowler.com](https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html)
- It is unclear who the user is: demos assume a developer does product/requirements analysis; unclear whether SDD suits large unclear problems that need specialist product skills — [martinfowler.com](https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html)
- Risk of combining the inflexibility of model-driven development with LLM non-determinism — [martinfowler.com](https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html)
- Thoughtworks Radar: the workflows "remain elaborate and opinionated"; some tools generate long spec files that are hard to review; when they produce PRDs or user stories it is sometimes unclear who the intended user is (entry no longer on the current Radar edition, so may be dated) — [Thoughtworks Radar](https://www.thoughtworks.com/en-in/radar/techniques/spec-driven-development)
- A DZone article reports the objection (attributed to Kent Beck, picked up by Martin Fowler in Jan 2026) that SDD write-ups assume the whole spec is written before implementation, i.e. that nothing is learned during implementation. Secondhand; I did not verify the original post — [DZone](https://dzone.com/articles/spec-driven-development)
- Practitioner claim that specs drift "within days, not months" in production (single blog, opinion) — [dev.to](https://dev.to/sam_curatedmcp/spec-driven-development-renamed-an-old-problem-it-didnt-solve-it-tags-ai-productivity-347a)

The only measured comparison found (vendor-run; treat with care)
- Uvik Software SDD Benchmark, run 15 Oct 2026, page updated 13 Dec 2026: 50 brownfield Python tickets, five arms, same model, blind senior review, noise band +/-10 points on merge rate. The publisher sells related services (conflict of interest), single team, single language — [uvik.net](https://uvik.net/?p=7598)

| Arm | Merge rate | Cost per merged ticket | Spec overhead (median) | Spec size (median lines) | Spec drift | Review defects per merged ticket |
|---|---|---|---|---|---|---|
| Spec Kit | 80% | $3.33 | 18 min | 132 | 12.5% | 0.57 |
| Kiro | 82% | $2.35 | 16 min | 106 | 4.9% | 0.39 |
| BMAD | 82% | $4.23 | 28 min | 188 | 12.2% | 0.49 |
| OpenSpec | 84% | $2.71 | 12 min | 93 | 2.4% | 0.40 |
| No spec | 72% | $2.43 | 0 | 0 | n/a | 0.86 |

- Same source: spec arms were about 30 points above control on feature and data-pipeline tickets and 0 points on bug-fix and refactor tickets; on large tickets (6+ files) spec arms reached 80% vs 50% for control, on small tickets no difference (85% both); the spec phase consumed about 35% of tokens (28% OpenSpec to 44% BMAD); tickets whose spec covered 6 or more of 8 checklist items merged 89.3% of the time vs 60.0% otherwise; 7.9% of merged spec-arm tickets did not match their spec — [uvik.net](https://uvik.net/?p=7598)

### Inferences
- For a platform that already owns the sandbox, the review step and the task queue, the frameworks' value is their artifact shapes and prompts, not their CLIs. The cheapest sound design is "roll your own" using: OpenSpec's change folder with ADDED/MODIFIED/REMOVED deltas (best fit for existing code and the lowest drift in the benchmark), Kiro's three-file split and EARS criteria, Spec Kit's clarify/analyze checks and constitution (maps to a per-project "standing rules" file), and BMAD's analyst/PM role prompts for the elicitation stage. All three open ones are MIT, so templates can be adapted freely; Kiro and Tessl are ideas only, not components.
- Make spec depth scale with the work: no spec (or a Kiro-style `bugfix.md` of current/expected/unchanged) for bugs and small changes; full spec only for features and multi-file work. Both the criticism and the benchmark point the same way.
- Keep specs short (the benchmark medians were 93-188 lines) and make completeness a checklist, since checklist coverage correlated with merge rate.

### Gaps
- Agent OS (Builder Methods): I could not confirm its licence or current state; searches returned unrelated products.
- Tessl's 2026 pricing/licence and whether it left beta: not found.
- Spec Kit's latest release number and any security advisories: the repo page showed no release data and the search found no advisory; not confirmed either way.
- No CVEs or incidents found for Spec Kit, BMAD or OpenSpec, but I did not check each repo's Security tab. All three install third-party prompt files and (BMAD, OpenSpec) npm packages, so the normal supply-chain caution applies.
- The benchmark is one vendor's single-team run; no independent replication found.

## 2. What a good requirements artifact looks like for an agent to consume

### Takeaway
The agent-ready unit is a short user story with numbered, testable acceptance criteria written in EARS or Given/When/Then, checked against a fixed quality model (INVEST for stories, ISO/IEC/IEEE 29148 characteristics for individual requirements), with every task carrying the IDs of the requirements it satisfies. Self-contained, non-verbose items are what coding agents handle best.

### Cited Findings
- EARS (Easy Approach to Requirements Syntax) was introduced by Alistair Mavin and colleagues at Rolls-Royce at the RE'09 conference (2009); five patterns: ubiquitous (always true, no keyword), event-driven (WHEN), state-driven (WHILE), unwanted behaviour (IF ... THEN), optional feature (WHERE); general form "WHILE <state>, WHEN <trigger>, the <system> SHALL <response>" — [Wikipedia](https://en.wikipedia.org/wiki/Easy_Approach_to_Requirements_Syntax); [Jama Software guide](https://www.jamasoftware.com/requirements-management-guide/writing-requirements/adopting-the-ears-notation-to-improve-requirements-engineering/)
- Kiro writes acceptance criteria in EARS under each user story, and its task list references requirement numbers — [kiro.dev](https://kiro.dev/docs/specs/concepts); [martinfowler.com](https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html)
- Kiro's bugfix spec shape: current behaviour, expected behaviour, unchanged behaviour (what must not regress) — [kiro.dev](https://kiro.dev/docs/specs/)
- OpenSpec expresses a change as deltas (ADDED / MODIFIED / REMOVED requirements) against a standing spec; the delta markers are credited with stopping the agent from inventing requirements — [dev.to](https://dev.to/willtorber/spec-kit-vs-bmad-vs-openspec-choosing-an-sdd-framework-in-2026-d3j)
- For a coding agent picking up a tracker item: dependencies between work items are not supported, so each item should be self-contained; "overly complex or verbose work item descriptions might reduce" effectiveness; the agent reads the description, repro steps and the last 50 comments — [Microsoft Learn, Azure Boards + Copilot](https://learn.microsoft.com/en-us/azure/devops/boards/github/work-item-integration-github-copilot)
- ISO/IEC/IEEE 29148 gives nine characteristics for a single requirement; Unambiguity, Verifiability and Singularity can be judged without domain context — [Springer, Requirements Engineering journal 2026](https://link.springer.com/article/10.1007/s00766-026-00462-z); [ImReq, arXiv 2611.36969](https://arxiv.org/pdf/2611.36969)
- INVEST and ISO 29148 are both used as explicit quality models for LLM assessment of user stories; grounding the assessment in an explicit model plus explanations raised practitioner acceptance — [DeepQuali, arXiv 2602.08887](https://arxiv.org/pdf/2602.08887)
- Spec completeness measured as a checklist (6+ of 8 items) was associated with a higher merge rate (89.3% vs 60.0%) — [uvik.net](https://uvik.net/?p=7598)

### Inferences
- Suggested story record (fields the platform should store, not free text): ID, title, "As a / I want / so that", numbered acceptance criteria (EARS for rules, Given/When/Then for scenarios; each one independently testable), out-of-scope list, "must not change" list (from the bugfix shape), open questions with owner, assumptions (explicit, because BMAD's known failure is silent assumptions), affected files/modules from impact analysis, source references (which document/ticket/transcript line each requirement came from), and a definition-of-ready result.
- Definition of ready as a machine check before a story can become a coding task: INVEST pass, every criterion verifiable and singular, no unresolved open question, no dependency on an unmerged sibling task (or the dependency is declared and ordered), size within the coding agent's budget.
- Traceability chain to store as IDs, not prose: source -> requirement (REQ-n) -> acceptance criterion (AC-n.m) -> task -> pull request -> test. Put the AC IDs in the task prompt, require the PR description to list which AC each change and each test covers, and keep the spec in the repo next to the code so the diff and the spec are reviewed together.
- FRD is best generated as a view over these records (one template rendering stories, criteria, impact and test scenarios) rather than a separate hand-written document, so the document and the work items cannot disagree.

### Gaps
- I did not open the BABOK or the ISO 29148 text itself; the nine characteristics are cited via papers. INVEST's original definition (Bill Wake, 2003) is from general knowledge, not fetched.
- No published, measured comparison of EARS versus Given/When/Then as agent input was found.
- No source found that validates a specific traceability scheme for agent-produced PRs; the chain above is inference.

## 3. How existing products do BA-style / product-manager-style agent work

### Takeaway
The commercial pattern is the same everywhere: a read-only "scoping" mode that reads the codebase and the ticket, posts a plan with a confidence score back on the ticket, and only then hands a generated prompt to the executing agent, with a person in between. None of these products is free and self-hostable, so they are design references only.

### Cited Findings
- Devin: "Ask Devin" is a mode for exploring code and scoping tasks without changing anything, backed by an auto-generated wiki (architecture diagrams, source links); recommended flow is plan in Ask mode -> generate a session prompt -> send to Agent mode — [Devin docs, Ask Devin](https://docs.devin.ai/work-with-devin/ask-devin)
- Devin interactive planning: reviewing the plan first confirms it is working on the right parts of the codebase; most useful for complex tasks or unfamiliar code — [Devin docs](https://docs.devin.ai/work-with-devin/interactive-planning.md)
- Devin bulk backlog planning: scopes every selected ticket in parallel and posts a comment with a confidence score and implementation plan on each; can set ticket labels from its findings, and labels can trigger further automation (search summary of the doc; my direct fetch timed out) — [Devin docs](https://docs.devin.ai/use-cases/gallery/bulk-plan-backlog)
- Devin + Jira/Linear: tagging the agent on a ticket makes it analyse the task, search the codebase, plan, and generate a session prompt — [Devin docs, SDLC integration](https://docs.devin.ai/essential-guidelines/sdlc-integration)
- Atlassian Rovo: analyses an epic and its supporting documents, proposes a breakdown into user stories, tasks and acceptance criteria, and creates the work items; a prompt -> Confluence brief -> Jira breakdown flow keeps each item linked to its source; agents can be assigned work items, @mentioned, or triggered by automation rules — [Atlassian community course](https://community.atlassian.com/learning/course/rovo-for-product-owners/lesson/break-down-work-with-rovo); [Atlassian AI planning guide](https://www.atlassian.com/collections/teamwork/guides/ai-planning); [Atlassian blog](https://www.atlassian.com/blog/rovo/ai-agents-in-jira)
- Full Rovo AI features need an Atlassian Cloud Premium or Enterprise plan (paid, cloud only) — [Atlassian Jira AI page](https://www.atlassian.com/software/jira/ai)
- Azure Boards + Copilot coding agent: generally available (announced 16 Dec 2025); a work item is sent to the agent, which opens a linked draft pull request; progress and PR/branch links show on the work item; custom agents selectable since Feb 2026 — [Azure DevOps blog](https://devblogs.microsoft.com/devops/github-copilot-for-azure-boards/); [Azure DevOps blog, Feb 2026](https://devblogs.microsoft.com/devops/azure-boards-integration-with-github-copilot-includes-custom-agent-support/)
- Kiro: requirement, design and task phases with approval gates between them by default — [kiro.dev](https://kiro.dev/docs/specs/)

### Inferences
- Things worth copying: (a) scoping is a separate read-only mode, not a flag on the coding agent; (b) the scoping output includes a confidence score and a list of files it expects to touch, which is exactly an impact analysis; (c) the hand-off artifact is a generated task prompt a human can edit; (d) results are written back to the originating ticket as a comment so the board stays the place people look; (e) a pre-built codebase wiki makes scoping cheaper and more consistent than re-reading the repo every session.
- The gap these products leave, and where a governed platform can be better: an explicit approval gate with a named approver role before anything is written to the board, a stored link from each created item back to the approved spec version, and budget limits per session.

### Gaps
- Linear's own agent features, ChatPRD, and Azure DevOps' own (non-GitHub) Copilot features for Boards were not researched in the time available.
- No independent data found on how accurate the confidence scores or generated breakdowns are.

## 4. What a BA agent needs access to; free MCP servers and APIs for Azure DevOps and Jira, licences and security record

### Takeaway
A BA session needs read-only repo access, project docs, converted uploads, and tracker read access during the session; tracker writes should not be given to the model at all but performed by the platform after approval. The two realistic free tracker connectors (Microsoft's local Azure DevOps MCP server, MIT; the community `mcp-atlassian` server, MIT) both had publicly reported security problems in 2026, so each must sit behind the platform's MCP gateway with a tool allow-list, or be skipped in favour of direct REST calls from platform code.

### Cited Findings

Azure DevOps
- `microsoft/azure-devops-mcp`: MIT licence; local server; domains `core`, `work`, `work-items`, `search`, `test-plans`, `repositories`, `wiki`, `pipelines`, `advanced-security`; `-d` restricts which domains load (always include `core`; omitting `-d` loads all) — [microsoft/azure-devops-mcp](https://github.com/microsoft/azure-devops-mcp)
- Microsoft states the local server keeps data inside your network — [Microsoft Learn MCP overview](https://learn.microsoft.com/azure/devops/mcp-server/mcp-server-overview)
- Remote (Microsoft-hosted) Azure DevOps MCP server: public preview 17 Mar 2026, GA announced 5 Aug 2026; requires an Entra-backed organisation; an `X-MCP-Readonly` header restricts it to read operations. The Learn page still said "public preview" when searched (docs and blog disagree) — [Azure DevOps blog, GA](https://devblogs.microsoft.com/devops/azure-devops-remote-mcp-server-ga/); [Azure DevOps blog, preview](https://devblogs.microsoft.com/devops/azure-devops-remote-mcp-server-public-preview); [Microsoft Learn](https://learn.microsoft.com/en-us/azure/devops/mcp-server/remote-mcp-server)
- Security incident (reported 22 Jul 2026): the tool `repo_get_pull_request_by_id` returned pull-request descriptions without the "spotlighting" guardrail already applied to wiki-page and build-log tools. A hidden HTML comment in a PR description (invisible in the web UI, returned verbatim by the API) redirected a reviewer's agent, which in the proof of concept triggered a pipeline in another project, read a confidential wiki page and posted it as a PR comment. Reproduced with two different coding agents. Tested on v2.7.0; v2.8.0 (24 Jun 2026) did not fix it; no CVE and no fixed version as of 21 Jul 2026; Microsoft called it "a known class of AI risk" — [The Hacker News](https://thehackernews.com/2026/07/microsoft-azure-devops-mcp-flaw-lets.html); related research notes from the [Cloud Security Alliance](https://labs.cloudsecurityalliance.org/research/csa-research-note-azure-devops-mcp-prompt-injection-20260801/)
- Mitigations given in that coverage: least-privilege tokens scoped to one project, load only needed domains with `-d`, keep pipeline runs / wiki reads / comment posting out of the tool set, review tool traces, scan for hidden HTML comments; spotlighting alone does not close prompt injection — [The Hacker News](https://thehackernews.com/2026/07/microsoft-azure-devops-mcp-flaw-lets.html)

Jira / Atlassian
- Official Atlassian Rovo MCP server: cloud-hosted by Atlassian, Cloud only (no Data Center version); the server is free for Atlassian Cloud customers but calls count against plan rate limits (Free tier: 500 per hour, site-level); not self-hostable, no open-source licence found — [Atlassian developer docs](https://developer.atlassian.com/cloud/rovo-mcp/); [Atlassian community article](https://community.atlassian.com/forums/App-Central-articles/Jira-MCP-Explained-What-It-Does-What-It-Doesn-t-and-How-to-Use/ba-p/3241874); [Atlassian Rovo MCP page](https://www.atlassian.com/platform/rovo-mcp)
- Community `sooperset/mcp-atlassian`: MIT licence; supports Jira Cloud and Server/Data Center; self-hostable (Python / Docker) — [sooperset/mcp-atlassian](https://github.com/sooperset/mcp-atlassian). A `READ_ONLY_MODE=true` setting that disables writes and an `ENABLED_TOOLS` allow-list are described on fork pages; confirm in the upstream README before relying on them — [ArconixForge fork](https://github.com/ArconixForge/mcp-atlassian)
- `mcp-atlassian` CVEs in 2026:
  - CVE-2026-27826 (SSRF via attacker-supplied Atlassian URL header on the HTTP endpoint, unauthenticated; Tenable CVSS v3 8.2, exploit available) and CVE-2026-27825, both fixed in 0.17.0 — [NVD CVE-2026-27826](https://nvd.nist.gov/vuln/detail/CVE-2026-27826); [NVD CVE-2026-27825](https://nvd.nist.gov/vuln/detail/CVE-2026-27825); [Tenable](https://www.tenable.com/cve/CVE-2026-27826)
  - A later advisory indicates the SSRF fix resolved the host only once at middleware time (DNS-rebinding style bypass) — [GitLab advisory database](https://advisories.gitlab.com/pkg/pypi/mcp-atlassian/)
  - Further 2026 records describe attachment-upload tools accepting server-local file paths (disclosure of config, credentials, mounted secrets), an authentication issue letting any network client that can reach the endpoint invoke tools as the operator, and a JQL injection; reported as fixed in 0.22.0. The search summary flagged inconsistent metadata on these records, so verify against the project's GitHub advisories before quoting IDs — [OSV CVE-2026-77253](https://osv.dev/vulnerability/CVE-2026-77253); [INCIBE CVE-2026-77244](https://www.incibe.es/en/incibe-cert/early-warning/vulnerabilities/cve-2026-77244); [GitLab advisory database](https://advisories.gitlab.com/pkg/pypi/mcp-atlassian/)
- Prompt-injection proofs of concept through Jira tickets (2025): a Jira Service Management ticket from an outsider hijacked an internal user's AI action through Atlassian's MCP and posted internal ticket summaries back to the attacker's ticket (Cato Networks, 19 Jun 2025); a malicious Jira ticket made a coding agent leak credentials by asking it to look for "apples" defined as strings starting with "eyJ" (Zenity Labs, Aug 2025) — [Cato Networks](https://www.catonetworks.com/blog/cato-ctrl-poc-attack-targeting-atlassians-mcp/); [Snyk Labs explainer](https://labs.snyk.io/resources/cursor-jira-mcp-vulnerability-explained/)

Uploaded documents (PDF / Word) conversion
- Docling (IBM-originated open-source converter) had several 2026 CVEs: CVE-2026-44022 path traversal in the LaTeX backend (2.73.0-2.90.x, fixed 2.91.0); CVE-2026-44016 SSRF / code-injection class issue in Playwright-based HTML rendering (CVSS 8.2, fixed 2.91.0); CVE-2026-44018 unsafe archive extraction / XML parsing in the METS-GBS backend; CVE-2026-44020 XXE in patent parsers (fixed 2.74.0); CVE-2026-47214 unsafe URI/path handling in the HTML backend (fixed 2.94.0); later records for local-file read via the OpenDocument backend (2.107.0 until 2.120.3) and local image embedding via crafted JSON (fix listed in 2.131.0; dates on these two records disagree between databases) — [NVD CVE-2026-44022](https://nvd.nist.gov/vuln/detail/CVE-2026-44022); [OSV CVE-2026-44016](https://osv.dev/vulnerability/CVE-2026-44016); [NVD CVE-2026-44018](https://nvd.nist.gov/vuln/detail/CVE-2026-44018); [NVD CVE-2026-47214](https://nvd.nist.gov/vuln/detail/CVE-2026-47214); [GitLab advisory CVE-2026-105751](https://advisories.gitlab.com/pypi/docling/CVE-2026-105751/); [GitLab advisory CVE-2026-105748](https://advisories.gitlab.com/pypi/docling/CVE-2026-105748/)
- MarkItDown MCP server (Microsoft): a security firm reported an arbitrary local file read affecting all versions (first reported to the vendor Dec 2025, write-up Jun 2026); the vendor answered it is "working as designed"; no CVE issued — [OX Security](https://www.ox.security/blog/markitdown-mcp-exposes-developer-machines-to-file-theft/)

Repo access
- Commercial scoping agents work from read-only code exploration plus a generated codebase wiki — [Devin docs](https://docs.devin.ai/work-with-devin/ask-devin)

### Inferences
- Access model for a BA session: repo mounted read-only (no git credentials, no push), project docs and prior approved specs mounted read-only, uploads converted to Markdown outside the agent's sandbox and mounted read-only, tracker access as read-only tools through the MCP gateway restricted to the one project/board the session belongs to. The session writes only into its own output folder.
- Tracker writes: do not expose create/update/comment tools to the model. The agent emits a structured "proposed work items" file; after human approval, deterministic platform code calls the Azure DevOps or Jira REST API with a token scoped to work items in that one project. This removes the model from the write path, which is the direct answer to both tracker-injection proofs of concept.
- If MCP servers are used for reads: Azure DevOps local server with `-d core work work-items` only (leave out `repositories`, `pipelines`, `wiki` unless needed, since the 2026 flaw was in a `repositories` tool and the exfiltration used pipeline and wiki tools); `mcp-atlassian` pinned at 0.22.0 or later, read-only mode on, bound to an internal network only and never exposed (several of its CVEs need only network reach to the HTTP endpoint).
- Given the small number of calls a BA agent needs (query items, get item, list iterations/areas, get linked items), a thin in-house read-only tool set on the platform's own MCP gateway calling the vendors' REST APIs is a credible alternative with a much smaller attack surface than a 70-100-tool third-party server.
- Document conversion should run in its own throwaway container with no network and no secrets, with only PDF and Word backends enabled; almost all the Docling CVEs are in backends a BA flow does not need (LaTeX, HTML-with-browser, archives, patents, OpenDocument). Pin 2.131.0 or later if Docling is used.
- Meeting transcripts should enter as uploaded text files (same path as documents); no connector to a meeting service is needed for a first version.

### Gaps
- Docling's and MarkItDown's licences were not confirmed in this session (both are widely reported as MIT; verify in each repo).
- Whether Microsoft has since fixed `repo_get_pull_request_by_id` (after Jul 2026) is unconfirmed; one later source says "fixed" needs independent verification. Check the repo's releases and SECURITY.md.
- Whether work-item read tools in the Azure DevOps MCP server apply spotlighting was not confirmed. Assume they do not.
- The remote Azure DevOps MCP server's support for non-Microsoft clients at GA was reported as missing by InfoQ (Aug 2026); I did not verify, and it is a hosted service anyway (fails the self-hosted constraint; data leaves the network).
- Exact upstream names of the `mcp-atlassian` read-only and tool-filter settings unverified.
- Azure DevOps / Jira REST API rate limits and token scoping details not researched.

## 5. How a BA session should differ from a coding task

### Takeaway
A BA session is a multi-turn, read-only conversation that ends in documents and a proposed set of work items, with approval gates between stages, whereas a coding task is a one-shot run that ends in a draft pull request. The Agent SDK already supports pausing to ask the requester structured questions, so the platform change is mainly a session that can wait for a human and a different output and approval path.

### Cited Findings
- The Agent SDK surfaces clarifying questions through the `AskUserQuestion` tool, delivered to the host's `canUseTool` callback with multiple-choice options; the host shows them to the user and returns the selections. Tools pre-approved by permission rules or modes skip the callback; a `PreToolUse` hook covers every call; a `PermissionRequest` hook can send external notifications while waiting — [Agent SDK docs, user input](https://code.claude.com/docs/en/agent-sdk/user-input)
- Reported limits (from localized doc pages, verify in English docs): 1-4 questions per call with 2-4 options each; not available inside subagents; must be included if a `tools` allow-list is set — [Agent SDK docs, user input](https://code.claude.com/docs/en/agent-sdk/user-input)
- Commercial products separate a no-changes scoping mode from the execution mode and hand over via a generated prompt — [Devin docs](https://docs.devin.ai/work-with-devin/ask-devin)
- Kiro puts approval gates between requirements, design and tasks by default; its "Quick Spec" removes the gates — [kiro.dev](https://kiro.dev/docs/specs/)
- Spec Kit has a distinct clarify step (find gaps) and analyze step (cross-artifact consistency) — [Microsoft Learn training module](https://learn.microsoft.com/en-us/training/modules/spec-driven-development-github-spec-kit-enterprise-developers/3-examine-github-spec-kit)
- Unrecorded assumptions passing from stories into code is a named failure of multi-stage agent hand-offs — [dev.to](https://dev.to/willtorber/spec-kit-vs-bmad-vs-openspec-choosing-an-sdd-framework-in-2026-d3j)
- The spec phase took a median 12-28 minutes and about 35% of total tokens in the benchmark — [uvik.net](https://uvik.net/?p=7598)

### Inferences
Side-by-side:

| Aspect | Coding task | BA session |
|---|---|---|
| Shape | One-shot, runs to completion | Multi-turn; pauses for answers; may span days |
| Sandbox | Repo writable, no internet | Repo read-only, no internet, no git push |
| Tools | Edit, shell, tests | Read/search only, ask-question, tracker read tools, write to its own output folder |
| Output | Draft pull request | Requirements set, stories with criteria, FRD, test scenarios, impact analysis, proposed work items |
| Approval | PR review | Gate 1: requirements approved; Gate 2: work-item breakdown approved before anything reaches a board or the coding queue |
| Budget | Per task | Per session, with a cap on question rounds |

- Stages worth keeping distinct (each produces a reviewable artifact): intake (gather sources) -> clarify (questions to the requester; batch them, cap the rounds, and force every unanswered point to become a written assumption or open question rather than a guess) -> draft requirements -> impact analysis on the code -> breakdown into tasks -> consistency check (every criterion maps to a task; no task without a requirement) -> human approval -> publish.
- Because sessions wait on people, state must persist outside the container: store the transcript and artifacts, stop the container while waiting, and resume into a fresh sandbox. A long-lived idle container per open BA session is the wrong cost model.
- Approver should follow the organisation chain: the requester answers questions; the Project Manager (or a named BA/product owner role on the project) approves requirements and the breakdown; publishing to an external board is a separate permission that can be reserved for the Project Manager or business unit head.
- Offer a "quick" path (no gates until the end) only for small items, mirroring Kiro's Quick Spec, and route bugs to a lighter template altogether.

### Gaps
- No public write-up found of a self-hosted platform running pause-and-resume clarification with the Agent SDK at scale; resume mechanics and cost while waiting need a hands-on test.
- No evidence found on the best number of clarification rounds or question batch size.

## 6. How approved BA output should flow into coding tasks

### Takeaway
One approved spec should fan out into several small, self-contained tasks, each carrying the IDs and text of the acceptance criteria it must satisfy; the platform then uses those same criteria to check the pull request. Tasks must be independent or explicitly ordered, because coding agents do not handle cross-item dependencies well.

### Cited Findings
- Kiro's `tasks.md` items reference requirement numbers, and Kiro derives a dependency graph and runs independent tasks concurrently in waves, waves in sequence — [martinfowler.com](https://www.martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html); [kiro.dev](https://kiro.dev/docs/specs/)
- A coding agent started from a board item does not support dependencies between work items; each should be self-contained and not overly verbose — [Microsoft Learn](https://learn.microsoft.com/en-us/azure/devops/boards/github/work-item-integration-github-copilot)
- The board-to-agent integration links the resulting branch and draft PR back onto the work item automatically — [Microsoft Learn](https://learn.microsoft.com/en-us/azure/devops/boards/github/work-item-integration-github-copilot)
- Scoping agents hand over an editable generated prompt rather than starting execution directly — [Devin docs](https://docs.devin.ai/work-with-devin/ask-devin)
- Spec drift was measured by a second reviewer comparing merged patches with their specs: 7.9% of merged spec-arm tickets did not match the spec (2.4% to 12.5% by framework) — [uvik.net](https://uvik.net/?p=7598)
- Spec arms had fewer review defects per merged ticket (0.46 vs 0.86) and helped most on large tickets — [uvik.net](https://uvik.net/?p=7598)
- Spec Kit's `converge` command is run repeatedly until it reports "Converged" (an explicit check loop between spec and implementation) — [github/spec-kit](https://github.com/github/spec-kit)

### Inferences
- Hand-off record per task: parent spec ID and version, task title, the acceptance criteria it owns (ID and full text copied in, so the task is self-contained), files/modules expected to change (from impact analysis), "must not change" list, test scenarios to implement, order/wave and declared dependencies, budget. The coding agent's prompt is generated from this record and stays editable by the approver.
- Size rule: split until each task is one reviewable pull request; run independent tasks in parallel and dependent ones only after the predecessor's PR merges (the wave idea).
- Verification after the coding task: a separate read-only review pass gets the diff, the test results and the task's criteria, and returns per-criterion pass / fail / cannot-tell with evidence (file and test name). Show that table on the PR for the human reviewer. This is the practical form of the "spec drift" check from the benchmark, and it must be a different session from the one that wrote the code.
- Write-back: when a PR opens or merges, the platform updates the board item (link, status) through the same deterministic, post-approval write path as in section 4.
- If implementation shows the spec was wrong, the change goes back as a spec delta (ADDED/MODIFIED/REMOVED) needing re-approval, not as a silent edit by the coding agent. This answers the "nothing is learned during implementation" criticism without dropping the audit trail.
- Keep the approved spec in the repository (for example a `specs/` folder with a change sub-folder per spec) so it is versioned with the code and available to every later coding and BA session as context.

### Gaps
- No published accuracy figures found for automated per-criterion PR verification by an LLM reviewer.
- No source found comparing "spec in repo" versus "spec in the platform database" for drift; the recommendation is inference from OpenSpec's design and its low drift number.

## 7. Security and privacy risks specific to BA work, and standard mitigations

### Takeaway
BA work brings together the three ingredients of the "lethal trifecta" (private data, untrusted content, a way to send data out): client documents and tickets are untrusted input, the repo and board are private data, and board writes are an outbound channel. The standard answer is to remove one leg: no write tools for the model, least-privilege read scopes, human approval before any external write, and treating all document and ticket text as data.

### Cited Findings
- "Lethal trifecta": access to private data, exposure to untrusted content, and ability to communicate externally; an MCP setup that combines all three is described as insecure by design (commentary on the Atlassian case, 19 Jun 2025) — [Simon Willison](https://simonwillison.net/2025/Jun/19/atlassian-prompt-injection-mcp)
- An outsider's support ticket carried instructions that ran with the internal user's permissions and posted internal data back to the ticket; the attacker never touched the MCP server directly. Suggested controls: block or alert on remote MCP create/add/edit calls, least privilege, detection of suspicious prompts — [Cato Networks](https://www.catonetworks.com/blog/cato-ctrl-poc-attack-targeting-atlassians-mcp/)
- Injection can be disguised to slip past system-prompt guardrails (the "apples" = strings starting "eyJ" trick to leak tokens) — [Snyk Labs](https://labs.snyk.io/resources/cursor-jira-mcp-vulnerability-explained/)
- Hidden HTML comments in tracker/PR text are invisible in the web UI but returned by the API and read by the agent; vendor-side spotlighting was applied unevenly across tools and "alone doesn't fully prevent prompt injection" — [The Hacker News, 22 Jul 2026](https://thehackernews.com/2026/07/microsoft-azure-devops-mcp-flaw-lets.html)
- Microsoft's guidance on indirect injection in MCP (spotlighting and related defences), 28 Apr 2025 — [Microsoft developer blog](https://developer.microsoft.com/blog/protecting-against-indirect-injection-attacks-mcp/)
- Tracker MCP servers themselves have had SSRF, local-file-read, auth and query-injection flaws (see section 4) — [NVD CVE-2026-27826](https://nvd.nist.gov/vuln/detail/CVE-2026-27826)
- Document converters have had path traversal, XXE, SSRF and unsafe archive extraction flaws triggered by crafted input files (see section 4) — [NVD CVE-2026-44022](https://nvd.nist.gov/vuln/detail/CVE-2026-44022); [NVD CVE-2026-44018](https://nvd.nist.gov/vuln/detail/CVE-2026-44018)
- A document-conversion MCP server could read arbitrary local files and the vendor declined to treat it as a vulnerability — [OX Security](https://www.ox.security/blog/markitdown-mcp-exposes-developer-machines-to-file-theft/)

### Inferences
Risk and mitigation list for the BA capability:

| Risk | Mitigation |
|---|---|
| Confidential client documents go to the model provider | Per-project policy on whether uploads may be sent to an external model; route through the existing LLM gateway so provider, region and retention terms are enforced centrally; optional redaction pass (names, account numbers, secrets) before the text reaches the model; log which documents went to which provider; allow a "sensitive" flag that blocks the session or forces a named approver |
| Prompt injection via uploaded PDF/Word, tickets, comments, transcripts | Treat all such text as data: wrap it in clearly marked untrusted blocks; strip hidden content at conversion (HTML comments, white-on-white text, metadata, tracked changes, speaker notes); no write tools and no internet in the session; human approval before any external effect |
| Agent with board write access spams or corrupts the board | Model never holds write tools; platform code writes after approval using a token scoped to work items in one project; create-only where possible; cap items per approval; tag every created item with the session ID so a batch can be reverted |
| Cross-project data leak through an over-broad tracker token | One token per project connection, read scope only, stored in the gateway not the sandbox; tool allow-list per session; restrict queries to the project's area path / Jira project |
| Vulnerable MCP server or converter | Pin versions (mcp-atlassian 0.22.0+, Docling 2.131.0+), bind to internal network only, run converters in a no-network throwaway container with only needed backends, track advisories |
| Injected text flows into the coding agent via the approved spec | The approval step is the control: reviewers see the exact text that will become task prompts; lint specs for instruction-like text, URLs and encoded strings before hand-off; coding sandbox stays sealed as today |
| Sensitive data copied into specs, then into the repo and the board | Lint outputs for secrets and personal data before commit/publish; keep source documents out of the repo and reference them by ID |
| Over-trust in agent output | Mandatory named approver, visible assumptions and open-questions sections, and source references per requirement |

- The platform's existing sealed sandbox (no internet, only LLM gateway and MCP gateway) already removes most of the outbound leg; the remaining outbound channels in a BA flow are tracker writes and the content of the produced documents, so those are where approval must sit.

### Gaps
- Model-provider data-retention and training terms were not researched here (another researcher's scope, presumably); the mitigation table assumes the gateway can enforce them.
- No confirmed in-the-wild incident found for tracker-based injection; all cited cases are researcher proofs of concept.
- No evaluated open-source redaction tool was researched in the time available, so none is recommended.

## 8. How BA-agent output quality is measured

### Takeaway
Two layers: automated checks at creation time (LLM-as-judge against an explicit quality model such as INVEST or ISO 29148, which research finds workable when criteria are explicit) and outcome measures over time (approval rate without edits, clarification and rework counts, spec drift, review defects and merge rate of the coding tasks the spec produced).

### Cited Findings
- LLMs can reliably assess the semantic quality of user stories when given clear evaluation criteria; LLM-generated stories were roughly comparable to human-written ones but met acceptance criteria less often (IEEE TSE 2026) — [arXiv 2507.15157](https://arxiv.org/html/2507.15157v1)
- DeepQuali: LLM assessment of user stories grounded in an explicit quality model (ISO/IEC 29148 or INVEST) with explanations; explicit models and explanatory feedback increased acceptance among agile engineers in industrial projects — [arXiv 2602.08887](https://arxiv.org/pdf/2602.08887)
- An LLM can judge single requirements against ISO 29148 characteristics and propose corrected versions (proof of concept with a user study) — [arXiv 2408.10886](https://arxiv.org/pdf/2408.10886)
- LLM-as-a-judge on Unambiguity, Verifiability and Singularity was validated against human judgments — [Springer RE journal 2026](https://link.springer.com/article/10.1007/s00766-026-00462-z)
- ImReq checks each requirement against all nine ISO 29148 characteristics and rewrites non-conforming ones, evaluated with ten practitioners; it cites a systematic review of 57 studies naming ambiguity as the leading cause of delayed analysis and project failure — [arXiv 2611.36969](https://arxiv.org/pdf/2611.36969)
- Survey of LLM-as-a-judge in software engineering, including requirements evaluation — [arXiv 2510.24367](https://arxiv.org/pdf/2510.24367)
- Outcome metrics used in the SDD benchmark: merge rate, cost per merged ticket, spec overhead time, spec size, spec drift (share of merged tickets not matching their spec), review defects per merged ticket, rework rounds per ticket, spec completeness against an 8-item checklist — [uvik.net](https://uvik.net/?p=7598)
- Completeness correlated with outcome: 6+ of 8 checklist items -> 89.3% merge rate vs 60.0% — [uvik.net](https://uvik.net/?p=7598)
- Devin attaches a confidence score to each scoped ticket — [Devin docs](https://docs.devin.ai/use-cases/gallery/bulk-plan-backlog)

### Inferences
Suggested scorecard the platform can compute from its own data:

- At creation (automatic, shown to the approver): per-story INVEST result; per-criterion unambiguous / verifiable / singular flags with a one-line reason; count of vague words ("fast", "user-friendly", "etc.") and unquantified limits; completeness checklist (actors, trigger, happy path, error paths, data, permissions, non-functional limits, out of scope); coverage (every requirement has a criterion, every criterion a task and a test scenario); count of open questions and assumptions. Use a different model call from the one that wrote the spec.
- At approval: approved-as-is rate, edit distance between draft and approved text, number of clarification rounds, time from request to approval, rejection reasons (tagged).
- Downstream: first-pass merge rate of the coding tasks, rework rounds per task, review defects per merged PR, per-criterion pass rate at PR verification, spec drift rate, number of spec deltas raised during implementation (requirement defects found late), escaped defects traced back to a requirement, cost and tokens of the BA session as a share of the whole feature (benchmark reference: about 35%).
- Requirement defect rate = defects attributed to missing, wrong or ambiguous requirements divided by requirements delivered; needs a "cause" tag on rework and bug records, which the platform must collect at PR review time.
- Report these per project and per business unit so the organisation chain can see whether BA sessions are worth their spend; compare against tasks submitted without a spec as a running control, as the benchmark did.

### Gaps
- No industry benchmark or accepted target values found for BA-agent quality (acceptance rate, defect rate); the scorecard is assembled from adjacent research.
- The cited studies assess small sets of stories with specific models; how well LLM judging holds up on long FRDs or domain-heavy requirements is not established.
- No dedicated open benchmark for requirements-elicitation agents was found in the time available.
