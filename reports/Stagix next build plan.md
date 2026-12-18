# Stagix must prove, record and patch before it grows

Dec 18, 2026 · build plan for the next phases of Stagix

## Start here: the plan on one page

**What to build, in order.** Each line is one phase. The details, the reasons and the test for "done" are in "The build order" near the end.

| Phase | In plain words |
|---|---|
| 0. Patch and gate | Upgrade the host's Docker, containerd and runc. Pin PostgreSQL, uv, the base images and the agent runtime to fixed versions. Add a build check and a daily re-check for known vulnerabilities. Stop the repo's own `.claude` folder from steering the agent. Review the seven open pull requests. |
| 1a. Stronger isolation | Turn on two extra container protections that work today. Test gVisor (an extra isolation layer that sits between a container and the host) on the real machine and adopt it only if the tests pass. |
| 1b. Restartable tasks | Split a task into saved steps so a restart loses nothing. Add cancel, a change log, service accounts for non-human actors, and an in-app inbox. |
| 2. Keep everything, count exactly | Telemetry: every session is recorded outside the sandbox while it runs. The money limit becomes exact. |
| 2b. Bob's watcher | Bob starts watching public vulnerability feeds and reporting what affects each project. No AI and no fixes yet. |
| 3. Proof before the pull request | The platform runs lint, build and tests itself and sends failures back to the agent. It scans what comes back. Review comments go back to the agent. |
| 3b. Ready for a real team | A tool that builds a repo's sandbox image. A shared machine with backups. |
| Pilot gate | A real team starts using it. |
| 4. A narrower door | The orchestrator loses control of Docker. Repo environments are built automatically. Package mirrors (local copies of the public package stores) are added. |
| 5. Changes by approval | Developers propose skills and other agent improvements; a reviewer approves. Then BA work inside the app. |
| 6a and 6b | Company sign-in and a secret store. Then Azure DevOps, Jira and chat. |
| 7. Bob's fixer | Bob fixes what it finds on a branch, proves the fix, opens a draft pull request and notifies. |

**The four things asked for, in one line each.**

- **BA work:** a read-only agent turns a rough need or a document into requirements, user stories and acceptance criteria. A person confirms them. They become coding tasks, and every pull request shows which requirement it serves.
- **Agent optimisations with approval:** a developer proposes a skill or instruction. The platform checks it automatically. One reviewer who is not the author, such as the Project Manager, approves it. Only then does the next task use it. Rollback is one click.
- **Telemetry:** the two gateways record every model call and tool call as it happens, so the record does not depend on the sandbox staying alive. The numbers can be seen at every level up the chain. The content can be seen only by the task owner and the Project Manager.
- **Bob:** a watcher with no AI matches public vulnerability reports against each project's packages. A sandboxed agent then makes the fix on a branch, the platform re-scans to prove it, and the Project Manager is notified. Bob never merges.

**On CVEs.** Stagix's Python packages have no known vulnerabilities today. The host's container runtime, the PostgreSQL image, uv and the built images do, and all of them have fixes. Phase 0 applies those fixes. Nobody can promise that no CVE will ever affect a system. What this plan lets you promise is that nothing ships with a known fixable serious vulnerability, that deployed versions are re-checked every day, and that every exception is written down with an expiry date.

**Decisions the owner made on 18 December 2026.** The five open decisions were answered. Each answer and what it changes is in "Owner decisions" just below.

**How sure is this plan.** After it was written, every decision was argued against by independent reviewers. About half held as they were. The rest were changed or made to depend on a named test. The section "How the decisions were challenged" lists each one.

## Owner decisions, 18 December 2026

After the plan was written, the owner answered the five decisions it had left open. Where a line elsewhere in this document still reads as an open question on one of these five points, this section wins.

| # | Question | Decision | What it changes in the plan |
|---|---|---|---|
| 1 | Which severity is patched, and how fast? | **Every confirmed vulnerability is fixed at once and a pull request is raised.** No severity cut-off and no waiting period. | "Confirmed" means a scanner match that a fixed version removes and that is not a false match. The daily re-check opens the fix pull request itself the same day (from Phase 2b this is Bob's watcher plus the model-free bump on the Stagix repo; before that, the daily script). The release gate blocks on any fixable finding, not only high and critical. A finding with no fix goes in the exception register with an expiry date. The release cool-down does not delay a security fix: the fixed version named by a reviewed advisory is taken at once. |
| 2 | How long is session content kept, and is thinking stored? | **Keep everything: every model call, tool call and the model's thinking, for later verification.** The owner asked for the best way to do this; it is set out under the table. | Thinking is stored. Content is kept by default with no automatic deletion; `content_days` is empty unless a project or a client contract sets a period. Deletion happens only by an explicit, logged decision (for example a client project ending), by destroying the project's key. |
| 3 | May client documents reach the model provider before the contract has zero data retention? | **Opt-in, decided in the BA step, and the ticket then holds every detail needed.** | A client document is sent to the model only when the requester switches that on for the BA session, and the choice is recorded with who made it. The BA agent must write work items that are complete on their own: every detail a coding task needs is in the ticket. The coding task then receives the ticket and never the original document. Without the opt-in, the document stays in Stagix and the requester types the need. |
| 4 | Is a second approver ever required? | **It is configurable.** | One approver who is not the author stays the default. A second approver is a setting at organisation, business unit or project level, separately for agent changes and for BA gates. A lower level can add the requirement but cannot remove one set above it (rule 1). |
| 5 | May Bob attempt fixes that are not version bumps? | **Yes.** | Strategy 7 (a fix guided by the advisory's remediation text) is on by default. A project, business unit or organisation can switch it off. Its safeguards stay: always a draft pull request titled "proposed mitigation, not verified", the diff policy applies, and it never closes the finding by itself. |

**The best way to keep every session detail (decision 2).** Three sources are recorded, in this order of trust.

1. **The LLM gateway keeps every model call in full.** It stores each request and each response as it passes: the system prompt, every message, every tool request the model made, every tool result sent back to the model, and the model's thinking as the provider returns it. This is the main record, because the agent cannot reach the gateway and the record does not depend on the sandbox staying alive.
2. **The MCP gateway keeps every outside tool call**, with full arguments and results.
3. **The harness sends each in-sandbox tool result out the moment it happens.** This closes the gap the review found (after a hard kill, tool results since the last model call were lost). The Agent SDK's `PostToolUse` hook posts each tool call and its result to the ingest route on the gateway as soon as the tool finishes, and the `SessionStore` stream carries the transcript. Only a tool that was still running at the moment of the kill has no result to keep. As a second safety net, test first: put `/task/out` and the SDK's session folder on a small per-task disk volume with a size limit instead of memory, so the launcher can still collect the transcript after the container dies. What comes from inside the sandbox stays marked `trust=sandbox`.

Two limits to know about thinking **(from Anthropic's thinking documents, read on 18 December 2026; confirm the default for each model in use)**. First, the provider does not return the model's raw reasoning. It returns a summary of the thinking, or nothing, depending on a request setting, plus an encrypted block that only the provider can read. So "keep the thinking" means keeping that summary. Second, on newer models the default is to return nothing. The gateway therefore sets the thinking display to "summarized" on every request it forwards (it already rewrites the request body), so that a summary always comes back and is stored. This must be tested with each model on the allowed list.

Who may read the kept content for verification (owner decision, 18 December 2026): the task owner and the Project Manager as today, plus a named auditor under a logged, time-limited grant from an organisation admin, with every read written to `content_reads`.

**The short answer.** Build in this order:

1. Patch the stack and close the known holes.
2. Turn the single unsaved `run_task` coroutine into saved steps inside a stronger sandbox.
3. Keep every session on durable storage and make the money stop exact.
4. Make the platform (not the agent) prove that a change works.
5. Only then add the capabilities that act on approval or without a person watching: approved agent optimisations, the BA agent, boards and company sign-in, and the fixer half of Bob the security guard.

Bob's watcher, which has no AI in it and only reports, comes earlier, before the pilot.

The reason for this order is simple. Today the only proof that a change works is the agent saying so. A restart loses the running task and its transcript. **All five container images would fail a "no known fixable high or critical vulnerability" release gate**. And the host runs an end-of-life Docker line with known container-escape advisories.

Almost everything can be built with what Stagix already has: Postgres, the two small in-house gateways, the signed task token, the money model and the request-and-approval pattern. The plan adds only a handful of new free components: gVisor and DBOS Transact (each only if its named test passes), a secret scanner, an SBOM tool and a vulnerability matcher, an egress proxy and two package mirrors. It rejects several popular ones on evidence: LiteLLM, Docker MCP Gateway, MinIO community edition and heavy observability stacks.

Nobody can promise that no CVE will ever affect Stagix. What this plan lets the owner promise, and prove, is that nothing ships with a known fixable vulnerability of any severity (the owner's decision of 18 December 2026), that deployed versions are re-checked daily, and that every exception is written down with an expiry date.

Several points still need a test on the real system before they are relied on. They are listed near the end. After this plan was written, every decision in it was challenged by three independent reviewers. What changed, and what is still unknown until a test is run, is in "How the decisions were challenged".

A note on terms. A **CVE** is a publicly numbered report of a security flaw. A **sandbox** is the sealed container in which the agent's commands run. A **gateway** is a small proxy that stands between the sandbox and the outside (one for model calls, one for tools). A **harness** is the script inside the sandbox that starts the agent. **MCP** (Model Context Protocol) is the way an agent talks to outside tools. An **SBOM** (software bill of materials) is a list of every package inside an image. A **draft pull request** is a proposed code change that a person must review before it can be merged.

A note on evidence. This plan is built from thirteen research notes written on 18 December 2026. Two of them (the "verified" notes) were checked against primary sources later than the others, so where notes disagree the verified ones win. Anything marked **(inference)** is reasoning by the researchers, not something read from a source. Anything marked **(unverified)** or **(unsourced)** was not confirmed against a primary source. Those labels are kept here on purpose.

## Where each requested item is designed

The document runs in this order. First come how the decisions were challenged, rules, defects and foundations. Next come the List B designs and the four List A designs (with the boards and chat design between BA work and Bob). Then come the vulnerability section, the decision table, the database tables, the roadmap, risks, tests and a conclusion. The table below maps every requested item to its section and its roadmap phase.

| Item | Section | Phase |
|---|---|---|
| A1 BA work inside the app | "BA work inside the app" | 5 (board read and publish in 6b) |
| A2 Agent optimisations with approval | "Agent optimisations take effect only after approval" | 0 (hole), 5 |
| A3 Telemetry | "Telemetry that outlives the sandbox" | 2 |
| A4 Bob | "Bob, a security guard for each project" | 2b (watcher and basic notices), 7 (fixer) |
| B1 Platform-run checks | "The platform, not the agent, proves a change works" | 3 |
| B2 Feedback loop on pull requests | same | 3 |
| B3 Second-model review | same | 5 (after the pilot gate) |
| B4 Stronger sandbox isolation | "A stronger box, a narrower door and an exact money stop" | 0 (host patches), 1a, 4 (egress proxy) |
| B5 Close the CI path | "The platform, not the agent, proves a change works" | 3 |
| B6 Scan what comes back, screen what goes in | same | 3 |
| B7 Outcome tracking and a fixed test set | Telemetry (outcomes); Agent optimisations (test set) | 2, 5 |
| B8 Automatic environments with fast start | "A stronger box, a narrower door and an exact money stop" | 3b (hand-run image tool), 4 (automatic) |
| B9 Survive failures and show progress | Foundation 1; Telemetry (live progress) | 1b, 2 |
| B10 Boards, chat triggers, notifications | "Meeting people where they work" | 1b (in-app inbox), 2b (email), 6b |
| B11 Company basics | "Company basics without new servers"; Foundation 5; Telemetry (retention); launcher | 1b (change log, sessions, account disable), 3b (shared host, backups), 4 (launcher, retention), 6a (sign-in, secrets) |
| B12 Tighter money control | "A stronger box, a narrower door and an exact money stop" | 2, 5 |
| B13 Help for reviewers | "The platform, not the agent, proves a change works" | 3 (proof, risk labels), 5 (overlap warnings) |
| B14 Memory, recipes, pause | "Memory, recipes and a way to pause" | 5 |
| B15 Tool safety | Agent optimisations ("Tool safety") | 5 |
| B16 More git hosts, model providers, task types | "Meeting people where they work"; money section (providers); Foundation 2 (task kinds) | 1b (task kinds), 6b |
| No known CVE in Stagix itself | "Keeping Stagix free of known vulnerabilities" | 0, then continuous; 2b (Bob's watcher on the Stagix repo) |

## How the decisions were challenged

After the plan was written, every decision in it (112 rows across three reviews) was given to three independent reviewers. Each reviewer had one job: argue against the decision as hard as possible, name the best alternative, and then give a verdict. The verdicts were KEEP (the pick stands), CHANGE (the plan was wrong or heavier than needed) and TEST FIRST (the pick may be right, but nobody knows until a named test is run).

The counts:

| Review | Keep | Change | Test first | Mixed |
|---|---|---|---|---|
| Platform, security and operations | 22 | 3 | 4 | 0 |
| Features (telemetry, agent optimisations, BA work) | 16 | 18 | 7 | 0 |
| Bob, boards, the vulnerability process and the roadmap | 17 | 18 | 5 | 2 |

The table below lists every CHANGE and TEST FIRST item. The body of this document has been edited to match the last column. Where a row says "test first", the test is also in "What must be tested on the real system before it is relied on".

| Decision | What the first draft said | What the plan says now, and why |
|---|---|---|
| Saved task steps | DBOS Transact 3.8.0, adopted | Still the pick, but **test first**. DBOS's own documents say an interrupted step starts over, so `agent_run` still needs hand-written re-attach logic. Cancel waits for the next step unless the step is async and preemptible (able to be stopped part-way). Workflows must be deterministic (the same inputs must always lead to the same steps in the same order). A two-day spike (a short trial build) builds the first four steps twice (DBOS, and the existing worker made restart-safe by hand) and the measurements decide. |
| Sandbox isolation | gVisor `runsc` as the runtime in Phase 1 | **Test first**, in two steps. Step 1, now: `userns-remap` (a Docker setting that maps the root user inside a container to an unprivileged user on the host) plus a custom seccomp profile (a list of the kernel calls a container is allowed to make) on the patched runc (works today, no new part). Step 2: test `runsc` on the real host (WSL2 kernel, Chromium, `userns-remap`, and with `--directfs=false`). gVisor is adopted only when the tests pass. Kata under WSL2 stays rejected. |
| Environment builds | `devcontainer.json`, then Railpack, then a hand-written script | **Changed.** Railpack is removed from the first version (pre-1.0, frequent changes in build behaviour). Order is `devcontainer.json`, otherwise a default base image plus a setup script from the Project Manager. Dev Container Features are refused in the first version unless they come from a registry on a named allowlist, because they are pulled from OCI registries. |
| Package mirrors and the cool-down | devpi and Verdaccio "refuse versions younger than N days" | **Test first.** Verdaccio can do this through its package-filter plugin; no such feature was found for devpi; whether the mirrors pass upload times through is unknown. If the test fails, the in-house package gateway filters by age itself as a caching proxy. |
| Lockfile audit in the build gate | `uv audit` plus pip-audit | **Changed.** osv-scanner v2.8.0 only: it is already in the plan and supports `uv.lock`. pip-audit and `uv audit` are optional cross-checks, not gate tools. |
| Base image for the three services | `python:3.12.16-slim-trixie`, final | **Test first.** Trixie slim stays for the sandbox image. For the services, Docker Hardened Images and distroless are scanned with the same tools and thresholds before trixie is called final. |
| Company sign-in | Direct OIDC to Entra ID; PyJWT; "Authlib if used" | **Changed (narrow).** Direct OIDC (OpenID Connect, a standard sign-in protocol) with PyJWT only. Authlib is ruled out (31 advisories in 2026). The required checks are listed: state, nonce, PKCE, explicit algorithm list, issuer, audience, tenant id. |
| Fix 3 of the twelve (runc) | Hand-install a runc released the same day | **Changed.** Take runc from the Docker packages: 1.5.4 or later when packaged, 1.5.3 with a dated exception until then. This follows the plan's own cool-down rule. |
| Fix 9 of the twelve (npm) | Delete npm from the sandbox image | **Changed.** Upgrade npm to a fixed version. Remove npm and corepack only from images of repos that do not use Node, because Node repos and Bob's npm fixes need npm. |
| Release gate | `--only-fixed --fail-on high` | **Changed.** That flag pair plus three rules. Any match on the CISA KEV list (Known Exploited Vulnerabilities, a public list of flaws that attackers are already using) blocks, fixed or not. Every critical or high finding with no fix must be in the exception register. A fixable medium older than 30 days blocks. |
| Where blobs are stored | One encrypted file per blob on a volume | **Changed.** Small blobs go in a Postgres `bytea` table; at seal one packed, compressed, encrypted file per session is written to the volume. Far fewer files, and the row and the blob commit together. |
| Retention of shared blobs | Delete blobs by age | **Changed.** Blobs are reference-counted, so retention never deletes a blob that a newer session still uses. The first draft had a correctness bug here. |
| Compression | zlib | Kept, with a **change**: a `codec` column is added now (zlib now, zstd later). |
| De-duplication by block | Assumed to work | **Test first.** Blocks must be canonicalised (put into one standard form) before hashing (cache markers move, compaction rewrites history). Hashing means turning a block into a short fingerprint. A per-request manifest (a list of the blocks that made up the request) is also needed to rebuild a request. De-duplication is a saving, not a necessity. |
| What survives a hard kill | Three layers, the end-of-run reconcile as backstop | **Changed.** `/task` and `/home/agent` are tmpfs (storage held in memory, not on disk) and are gone after a kill, so reconcile has nothing to copy. What survives is the gateway record plus every batch already mirrored. Tool results after the last model call can be lost. The section and its "done" tests now say so. |
| Spool safety | Spool retries without limit | **Changed.** If the spool write fails the gateway refuses the model call. A disk high-water mark raises an alert. The spool is encrypted or tightly permissioned. |
| Project keys | One key for blob ids and for encryption | **Changed (small).** Two sub-keys are derived with HKDF (a standard method for deriving several keys from one). Erasure completes only when the last backup holding the key expires. |
| Who may read content for audit | Owner and Project Manager only | **Owner decision added.** Proposed: a named "auditor" role granted by an organisation admin for a stated purpose and period, every read logged; and a minimum `content_days` so a project cannot delete what the organisation must keep. |
| OTLP (OpenTelemetry Protocol, a standard format for sending telemetry) log route | Built in Phase 2 | **Test first.** If transcript timestamps give tool duration within one second, the route is not built in Phase 2. |
| Redaction rules as Python regexes | gitleaks rules loaded into `re` | **Test first.** The rules were written for a linear-time engine. Run them over 50 MB of real transcripts; if any rule is slow or fails to compile, use `google-re2`. |
| Approval of agent optimisations | Tier B needs the Project Manager plus a second approver | **Changed.** One approver who is not the author is the default for Tier A and Tier B, and it can be the Project Manager (this is what the owner asked for). A second approver is an optional setting. Tier C stays with an organisation admin. |
| When the Project Manager is the author | The business unit head assigns a reviewer | **Changed (small).** The business unit head, or a member the head names, approves. Nobody approves their own proposal. |
| Evaluation before approval | Three cases required on every proposal, blocking | **Changed.** The fixed test set stays. For Tier A it is optional and for information only, and it does not block approval. Three runs per arm (each of the two versions being compared) is a smoke test (a quick check that nothing is plainly broken), not a measurement. |
| Gradual rollout | `rollout_percent` and automatic rollback on pass rate | **Changed.** Both are dropped from the first version. Manual rollback and rollback on an `init` mismatch stay. |
| Cisco skill-scanner | Advisory, plus a hard fail on high findings | **Test first**, advisory only. Kept only if it finds something the in-house checks miss. |
| Managed-settings locks | Tested after release delivery is built | **Test first** (already in the plan); the test now runs before delivery is built. |
| Tool pinning wording | Every method except `tools/list` and `tools/call` refused | **Changed.** The handshake and housekeeping methods (`initialize`, `ping` and notifications) are allowed too; everything else is refused and logged. |
| BA conversation | At most three rounds of multiple-choice questions | **Changed.** A fresh sandbox per round stays, but the same SDK session is resumed from the session store, free-text replies are accepted, and the cap is the session's money limit, with a default of 10 rounds (configurable). |
| BA work without a repo | `tasks.repo` required for every task | **Changed.** `tasks.repo` is nullable for `analysis` tasks, so pure requirements work is allowed. |
| Export of a spec | None | **Changed.** `.docx` export through python-docx (already picked) and PDF through a print view. |
| BA approval gates | A second person at both gates | **Changed.** The requester confirms the requirements and the breakdown themselves. A second person is required for publishing to an outside board, and is a per-project setting for "before coding tasks start". This removes the one-person deadlock. |
| Spec output | Agent writes `spec.json`; a bad file fails the round | **Changed.** The SDK's structured output (`output_format`) is the primary route, with the schema check kept. The exact option is to be confirmed against the SDK. |
| Traceability | A free-form `trace_links` table | **Changed.** A view over existing foreign keys plus one join table for the criterion-to-requirement link. |
| Spec committed to the repo | Always | **Changed (small).** A per-project setting, off by default for client repos. |
| pypdf for documents | pypdf, Docling off by default | **Test first.** Ten real requirement documents; if pypdf loses more than 5% of table cells, Docling is on by default. |
| Separate verify task | One extra read-only run per coding task | **Test first.** Kept only at 90% agreement with a person on 20 criteria. |
| What Bob fixes | Version bumps only | **Changed.** Strategy 7 is added, on by default after the owner's decision of 18 December 2026 (a project can switch it off): advisory-guided mitigation from the advisory's remediation text. Always a draft titled "proposed mitigation, not verified"; it never closes the finding. This meets the owner's request that Bob fixes "based on the remediation step suggestions of the CVE". |
| What Bob covers | Implied "anything"; strategy 5 contradicted "Python and npm only" | **Changed.** A find/fix coverage table says exactly what Bob finds, fixes and only notifies about. The contradiction is resolved: a base image bump is a later step. |
| Model use for a bump | Always an agent task (an open question) | **Changed.** A lockfile-only bump runs without a model first. The agent starts only when the resolver, build or tests fail. |
| Cool-down waiver | The target version only | **Changed.** It also covers the minimum set of transitive versions the resolver needs, each with no malicious-package record. |
| Priority rules | Had contradictions | **Changed.** A critical flaw without a network vector no longer falls to P3; a malicious-package record is P0 everywhere, including dev dependencies. |
| Open-branch cap | Five open branches, no exemption | **Changed.** P0 and P1 work orders do not count against the cap. |
| Bob's first build | Included VEX export (VEX is a standard file that states which known vulnerabilities do not affect a product) and a weekly second engine | **Changed.** Both move to a later step. The in-house matcher stays as "good enough", with Dependency-Track 5.2.3 as the fallback if the in-house work grows. |
| Bob's git access | `GitHubApp` methods | **Changed.** Bob calls the `GitHost` interface. |
| Notification content | No remediation text | **Changed.** A quoted-remediation field is added. |
| osv-scanner offline on SBOMs | Assumed | **Test first** on five repos: SBOM against lockfile. |
| Syft in Bob's path | Used for all SBOMs | **Test first**: it may be needed only for image SBOMs. |
| EPSS and cvelistV5 terms | "Do not redistribute until confirmed" | **Test first**: read and record both terms before the mirror is built. |
| Fix ecosystems | Python and npm | **Test first**: run the watcher on the pilot repos and confirm these are the two with the most findings. |
| Azure DevOps seat | Tested in Phase 6 | Kept and **test first**: the test starts in Phase 0 because of lead time. |
| When Bob's watcher ships | Phase 7, "can start after Phase 1" | **Changed.** A named Phase 2b before the pilot gate, with in-app and email notices. The fixer stays last. |
| When notifications ship | Phase 6 | **Changed.** The in-app inbox is built in Phase 1b and email with the watcher. Slack and Teams Workflows stay in Phase 6b. |
| Phase 1 | One phase | **Changed.** Split into 1a (stronger isolation) and 1b (restartable tasks and shared foundations). Server-side sessions and account disable move into 1b. |
| What sits before the pilot gate | Phases 0 to 3 complete | **Changed.** Slimmed to what `goal.md` requires. Four things move after the gate: the daily external anchor of the hash chain (a record in which each entry carries a fingerprint of the entry before it, so a later change can be detected), the retention job, the judge step and overlap warnings. The repo image tool moves before it. A minimum shared host with backups is added. |
| Phase 6 | One phase | **Changed.** Split into 6a (a proper home and company sign-in) and 6b (boards, hosts and chat). |
| Wording of the promise | Covered fixable issues only | **Changed (small).** One sentence on unfixed and exploited issues is added, to match the new gate. |

**Decisions that held up but are only "good enough".** A KEEP verdict does not always mean "best". The reviewers marked these as acceptable but not shown to be the best: the in-house vulnerability matcher (Dependency-Track 5.2.3 is the fallback); SOPS + age (it protects only if the age key is kept off the machine); Opengrep (it finds nothing until a rule set is named); the weekly Grype second opinion; the EPSS threshold of 0.1 (EPSS is a public score from 0 to 1 for how likely a flaw is to be exploited; the threshold is a setting, not a sourced number); the notification channel list (Slack was not researched); the hand-written Entra token call with PyJWT; and the use of both EARS and Given/When/Then for requirements.

**The limits of this review, stated plainly.**

- The review of Bob, boards, the vulnerability process and the roadmap used the research notes only. It made no new web requests and ran no tool.
- Eight rows of the platform review were judged from the verified notes only, with no page fetched again.
- The size estimates (for example bytes per task) are arithmetic, not measurements.
- For anything marked TEST FIRST, the "best" choice is not known until the named test is run. The plan names the result that would flip each decision.

## The six rules every new part must follow

Stagix already has six design rules. Every design in this document says how it keeps them. They are repeated here once so the later sections can refer to them by number.

| # | Rule | What it means for new work |
|---|------|----------------------------|
| 1 | A level can only narrow what it was given | Limits, models, tools, skills, alert thresholds and retention periods are handed down the chain organisation → business unit → project → member. A lower level can switch off or tighten. It can never widen. |
| 2 | Anything more is a request to the level above | New skills, new tools, more money, a longer retention period, a wider network allowlist: each is a request that someone higher up approves. Nobody approves their own request. |
| 3 | Numbers and content are different rights | Counts, cost, time and status roll up the chain. The request text, transcript, code, requirement text and vulnerability detail stay with the task owner and the Project Manager. |
| 4 | A rule that matters is enforced by the platform | Never by the agent's instructions. If a check matters (tests pass, no secret in the diff, no CI file changed), platform code outside the sandbox does it. |
| 5 | Everything coming back from a sandbox is hostile | Files, summaries, transcripts, test output and "result" files written inside the sandbox are untrusted input. Only what the gateways and the orchestrator record themselves is treated as true. |
| 6 | Each source of work is a plug | Typed text, a GitHub issue, a document, a board item, an approved story, a vulnerability finding and a review comment all become the same task request inside Stagix. |

## Twenty-eight defects in today's code, and the ones to fix first

A read-through of the code at commit `77e435c` found 28 defects or fragile spots. None breaks the isolation path the design was built around. None was reproduced by running code, so each should be confirmed with a test before it is scheduled (item 1 in particular). The table lists all but one of them (some share a row), plus four further fragile spots noted in the same review, each with the phase that fixes it. Paths are shortened: `orch/` means `src/stagix/orchestrator/` and `src/` means `src/stagix/`.

| Defect | Where | Why it matters | Fixed in |
|--------|-------|----------------|----------|
| A task can stay `running` for ever. The token issue and the sandbox object are built before the `try` block, so an error there (for example a repo disconnected after the task was queued) is never caught, and the worker never looks at finished coroutines. The task keeps its money set aside until the next restart. | `orch/runner.py:188-212` (the `try` starts at 214), `orch/worker.py:59`, `orch/org_api.py:653` | Money is blocked and the task never ends | Phase 1b (saved steps) |
| A restart of the orchestrator fails every running task and loses its transcript. | `orch/worker.py:29-44` | Known gap in `goal.md` | Phase 1b |
| Harness output is thrown away on timeout (`run_harness` returns empty bytes), so `harness.log` is empty exactly when it is needed. | `src/sandbox/docker.py:91-95` | No evidence for the hardest failures | Phase 1b |
| The time limit covers only the harness. Clone, copy-in, collection, push and pull request creation have no overall limit. The token outlives the harness by 300 seconds. | `orch/runner.py:216-280`, `orch/runner.py:191` | A stuck git or network call hangs the task | Phase 1b |
| Money can overshoot. The check happens before each model call and nothing is set aside for calls in flight, so parallel calls can overshoot by more than one call **(inference for the parallel case)**. | `src/task_ledger.py:150-153` | Limits are not exact | Phase 2 |
| Usage reports are dropped after five failed attempts, and a report without a `request_id` is not de-duplicated because the unique column allows empty values. | `src/task_ledger.py:182-190`, `src/models.py:75`, `orch/internal.py:76` | Spend can go missing from the database | Phase 2 |
| The MCP gateway forwards every JSON-RPC method except a disallowed `tools/call`. `resources/*`, `prompts/*` and others pass through with no check and no log. | `src/mcp_gateway/app.py:151,171,193` | Matters as soon as an internal tool with write access is connected | Phase 2 |
| The MCP response size cap is applied after the whole body is in memory, and when it trips the tool calls in that request are not logged at all. | `src/mcp_gateway/app.py:182,188-190,204-209` | Memory risk and a hole in the call log | Phase 2 |
| The LLM gateway does not limit request size, and calls that fail or are not `messages` leave no record. | `src/llm_gateway/app.py:126,164` | Hole in the session record | Phase 2 |
| The token leak check is narrow: an exact byte match in the diff and summary only. The transcript, `result.json` and `harness.log` are stored and served without it. | `orch/runner.py:257`, `orch/api.py:262-279` | Limited by the token being revoked at task end, but still a gap | Phase 3 (scan stage) |
| The list of entries that `safe_extract` skipped is thrown away. | `orch/runner.py:109,122` | Planted files leave no trace for a reviewer | Phase 3 |
| `result.json` and the transcript are writable by the agent's own user, yet `result.json` drives the outcome and the pull request text. | `src/sandbox/docker.py:64` | A manipulated agent can forge "success" | Phase 3 (platform checks decide the outcome) and Phase 2 (gateway-side record) |
| Sessions cannot be revoked. The cookie lasts 7 days and `current_user` does not check that the account still exists. A password reset does not end old sessions. | `orch/app.py:39-46`, `orch/auth.py:34-39` | Cannot sign a leaver out | Phase 1b (server-side sessions and account disable); company sign-in in Phase 6a |
| No CSRF token and no Origin check. Protection rests on `SameSite=Lax` alone, and `POST /api/tasks` is a multipart form that browsers send across sites without a pre-check. | `orch/app.py:44`, `orch/api.py:139-152` | One setting is the only barrier | Phase 0 (an Origin check), full fix in Phase 6a |
| The cookie is not marked `Secure` unless `public_url` is https, and the default is http. | `orch/app.py:45`, `src/config.py:48` | Fine on localhost only | Phase 3b (the shared host is https) |
| Sign-in lockout is in memory, per process and per name. It resets on restart and lets anyone lock a known name out for 60 seconds at a time. | `orch/auth.py:29-31` | Breaks with more than one copy of the service | Phase 6a |
| `POST /auth/first-account` hashes the password on the event loop and has a check-then-insert race. `POST /api/setup` can be called by any signed-in account while no organisation exists. | `orch/auth.py:75-85`, `orch/org_api.py:136-146` | First-run takeover on a shared machine | Phase 0 |
| `GET /api/requests` loads the newest 300 requests and filters in Python, so older open requests vanish from every approver's list. | `orch/org_api.py:801-803` | Approvals get lost; this matters more once proposals and findings also need approval | Phase 1b |
| `restrictions.scope_id` and `requests.target_id` are not foreign keys, so removing a member leaves orphan rows. Removing a member also drops their limit row while their tasks remain. | `src/models.py:215`, `orch/org_api.py:513`, `orch/org_api.py:781-789` | Data drift | Phase 1b |
| The orchestrator container runs as root with the host Docker socket, and the web process, the worker and git work on untrusted trees all share that process. | `compose.yaml:23-33` | Highest-value target on the machine | Phase 4 (launcher) |
| Image tags are trusted by name. `project_repos.sandbox_image` is any local tag that starts with `stagix-sandbox`. It is not pinned to a digest and not re-checked at run time. | `orch/org_api.py:581,633` | An image can change under a project | Phase 3b (the image tool pins by digest); enforced by the launcher in Phase 4 |
| The legacy path for tasks without a project still exists: both tools, no money cap, no model restriction. The API cannot create such tasks, but a direct database insert can. | `src/config.py:51-53`, `orch/runner.py:187,193-195`, `checks/phase0_checks.py:62` | A back door around every limit | Phase 0 (delete it; make `tasks.project_id` required) |
| Files or folders named `.git` anywhere in the tree are dropped both ways, so repos with submodules do not survive the round trip. The clone is `--depth 1`. | `src/sandbox/archive.py:15,26,63` | Limits which repos can be onboarded | Phase 3 (full fetch is needed for pull request refresh anyway) |
| The MCP gateway reports "budget used up" as "the task has ended" with a 401. | `src/mcp_gateway/app.py:140-141` | Misleading to the agent and in logs | Phase 2 |
| Uploaded `.pdf` and `.docx` files are handed raw to the agent with no conversion or screening on the host. | `orch/api.py:186-196`, `orch/runner.py:229-230` | A document is a route for hidden instructions and parser faults | Phase 5 (converter container) |
| A streamed model call cut off before its final usage event records only the first token count, so cost can be under-recorded **(inference)**. | `src/llm_gateway/sse.py:21-71` | Spend can be understated | Phase 2 |
| Migrations run with the service's own database credentials at start, so the running service owns its tables and an insert-only grant cannot hold. | `compose.yaml:25` | Blocks the append-only audit and event tables | Phase 1b |
| The branch name is derived from the task id, so a retry or a revision would create a second branch; the base commit of a task is recorded nowhere. | `orch/pull_request.py:8-9`, `orch/runner.py:219-221` | Blocks pull request updates, Bob's retries and re-running a task as a test case | Phase 3 |
| Stale text: `tasks.created_by` comment says "GitHub login"; the `<noscript>` text says "Sign in with GitHub"; the `SUCCEEDED` comment says a pull request was opened when an empty diff opens none; the LLM gateway docstring says it "routes by model name". | `src/models.py:40,21`, `orch/static/index.html:12`, `src/llm_gateway/app.py:4` | Misleads the next reader | Phase 1b |

The remaining items are one of the 28 and two smaller notes. They are the `spend` daily query missing its organisation filter at `orch/org_api.py:897-904`, the single-organisation assumption in `get_org`, and a stale `.pyc` file under `tests/`. They are harmless today and can be cleaned up in passing.

Two gaps in the test suite also belong here. `run_task` builds `GitHubApp` and `DockerSandbox` itself (`orch/runner.py:197,216`), so the runner, the worker, the Docker driver and the harness have no unit tests and are exercised only by the live checks in `checks/phase0_checks.py`. And there is no CI at all: no workflow files exist in the repo. The gate scripts arrive in Phase 0 and the runner tests in Phase 1b.

## Six foundations that almost every feature needs

The architecture review found that three things are reusable nearly as they are: the signed task token, the money model with `committed` and `levels_for`, and the request-and-approval pattern in `orch/org_api.py:703-856`. It also found that three assumptions get in the way of nearly every new capability. First, `run_task` is one unsaved coroutine (a single running function whose progress is held only in memory). Second, the harness is baked into each repo's image. Third, there is no identity for non-human callers, no scheduler and no notification channel. The six foundations below remove those obstacles once, so each later feature is small.

### Foundation 1: a task becomes a list of saved steps

**What changes.** `run_task` in `orch/runner.py:175-298` becomes a workflow: a function made of named steps where the result of each finished step is saved in Postgres. After a crash the workflow carries on from the last finished step. The step list mirrors what Stripe calls a blueprint, where each node is either fixed code ("run configured linters", "push changes") or an agent loop ("implement task", "fix CI failures") ([Stripe Minions part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)).

**Chosen component.** DBOS Transact for Python, MIT licence, pin 3.8.0 (released 15 December 2026, no advisories in the repo or in OSV) ([dbos-inc/dbos-transact-py](https://github.com/dbos-inc/dbos-transact-py)). It runs as a library inside the existing FastAPI process and uses only Postgres, so it adds no new service. It gives saved steps, automatic recovery on restart, queues with a concurrency limit, cancel, and resume from the last finished step ([DBOS workflow management](https://docs.dbos.dev/python/tutorials/workflow-management)). The runner-up is Procrastinate (MIT, 3.12.0), a plain Postgres job queue: simpler, but it saves whole jobs, not steps, and the project itself says it is looking for more maintainers ([Procrastinate docs](https://procrastinate.readthedocs.io/)). Temporal was rejected because it is a second stateful system to run. Run one executor.

**DBOS is the pick, but it is tested first.** The decision review found that DBOS does not solve the hard part by itself, and that whether it removes more code than it adds for an eleven-step flow with one unsafe step is unproven. Three facts from DBOS's own documents:

- An interrupted step starts over. So `agent_run`, which spends money and runs in a sandbox that is not durable, still needs hand-written re-attach logic.
- Cancel takes effect at the next step, unless the step is async and marked preemptible. A running `agent_run` is not stopped by cancel alone.
- Workflows must be deterministic, and recovery is tied to the application version, so a deploy while a task is pending is a risk.

On DBOS Conductor, the answer is now known: a single executor recovers its own pending workflows at start without Conductor. A second executor needs a stable executor id and an explicit `DBOS.recover_workflows` call. Conductor is paid (the vendor's pricing page lists hosted plans from $99 a month and self-hosting only under Enterprise at custom pricing), so the plan must never depend on it.

**The two-day spike.** Before adopting DBOS, build `prepare → start_sandbox → agent_run → verify` twice: once on DBOS, once on the existing worker with a `task_steps` table and a `SELECT ... FOR UPDATE SKIP LOCKED` claim loop. Measure:

- (a) `kill -9` the orchestrator during `agent_run`: the task must resume without a second model spend and without a second sandbox;
- (b) deploy a changed workflow while a task is pending: the task must still finish;
- (c) time from cancel to container stopped, target under 10 seconds;
- (d) lines of Stagix code in each version.

Adopt DBOS only if it passes (a) to (c) with fewer lines than the hand-written version and without a second step table beside its own. The result that flips the decision: if DBOS fails any of (a) to (c), or needs more code, use the existing worker made restart-safe by hand. The step list, the `task_steps` shape and every rule below are the same in both cases, so nothing else in this plan depends on the outcome.

**The steps.** `prepare` (issue token, clone on the host) → `start_sandbox` → `agent_run` → `verify` (platform checks) → `agent_fix` (bounded loop) → `collect` → `scan` → `judge` → `commit_push` → `open_or_update_pr` → `cleanup`. Each step writes a row to a new table `task_steps` (`task_id`, `seq`, `kind`, `round`, `status`, `started_at`, `finished_at`, `exit_data` JSON). The sandbox is the one part that is not durable. On recovery a step first looks for a container with label `stagix.task=<id>` and re-attaches; if it is gone, the step restarts from the saved workspace and a resumed agent session. `recover_after_restart` in `orch/worker.py:29-44` stops deleting every sandbox it finds.

**Rules it enforces.** One overall time limit for the whole task, not only the harness. A step that already spent money is resumed, never blindly re-run. Cancel is a new endpoint `POST /api/tasks/{id}/cancel` that cancels the workflow, stops the container and calls the existing `_revoke_token`; the unused `TaskStatus.CANCELLED` finally gets used. The `finally` block that overwrites status without checking (`orch/runner.py:291`) is replaced by step results.

**Testability.** At the same time, `GitHubApp` and `DockerSandbox` become injected dependencies behind two small interfaces (`GitHost` and `SandboxDriver`), so the workflow can be tested with fakes. The driver surface is already small: `start`, `copy_in`, `copy_out`, `run_harness`, `stop_processes`, `destroy`, `destroy_leftover_sandboxes`.

### Foundation 2: creating a task is a function, not a web form

The body of `create_task` (`orch/api.py:153-223`) moves into `enqueue_task(session, settings, actor, project, repo, kind, source, text, attachments, parent_task_id, source_ref)`. The HTTP handler becomes a thin wrapper. Board plugs, chat, Bob, "revise this pull request" and "approved story → coding task" all call the same function, so every one of them passes the same membership, model, tool and money checks. `tasks` gains `kind` (`code`, `revise`, `analysis`, `verify`, `security_fix`, `eval`), `parent_task_id`, `source_ref`, `source_url` and `base_sha`. `tasks.repo` becomes nullable for `analysis` tasks only, so that pure requirements work with no repo is allowed (see the BA section); a check keeps it required for every other kind. This is rule 6 made concrete.

### Foundation 3: service accounts for non-human actors

Bob, board-triggered tasks and the BA agent need an identity that money and privacy rules understand. The least invasive route is a service account: an `accounts` row with no password and a new column `accounts.kind` (`person` or `service`), plus a normal `memberships` row with its own `limit_usd`. `committed(login=...)` and `levels_for` in `orch/org.py` then work unchanged. A service account cannot sign in. Its limit is handed down by the Project Manager like any member's (rule 1), and raising it is a normal budget request (rule 2).

### Foundation 4: machine sign-in for inbound calls

Today the only ways to authenticate are the browser cookie, the shared internal secret and task tokens. Webhooks and bots need a fourth: a table `api_keys` (`id`, `owner_login`, `scope`, `key_hash`, `created_by`, `expires_at`, `last_used_at`) for callers that Stagix issues a key to, and signature checks for callers that sign their deliveries. GitHub signs each delivery with HMAC-SHA256 in the `X-Hub-Signature-256` header, to be compared in constant time ([GitHub: validating webhook deliveries](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries)). Because every published port binds to `127.0.0.1` (`compose.yaml:12,41`), the first version polls instead of receiving webhooks; webhooks arrive with the move to a shared machine.

### Foundation 5: one append-only event table

One table, `audit_log`, records who did what: `id`, `at`, `actor`, `action`, `scope`, `scope_id`, `before` JSON, `after` JSON, `request_id`, `prev_hash`, `row_hash`. Each row's hash covers the previous row's hash, so a deleted or edited row breaks the chain. The application's database role may only insert and select; a trigger rejects update and delete; a daily job checks the chain, and from Phase 4 it also writes the latest hash somewhere outside the database. This design is the researchers' recommendation and a standard pattern **(unsourced)**. It is written from one helper called in the roughly 20 changing endpoints of `orch/org_api.py` and from every task state change. It serves three needs at once: the admin change log that `goal.md` lists as missing, the history behind outcome tracking, and the trigger for notifications.

### Foundation 6: the harness leaves the repo image

Today `images/harness/run_task.py` and the Agent SDK are copied into each repo's image, so any change to instructions, tools or the SDK means rebuilding every image. The harness and SDK move to a shared base layer that every repo image builds on (copying the harness in at task start with the existing `copy_in` is an equally acceptable route; the point is that a harness change no longer rebuilds every repo image), and per-task settings travel in `/task/config.json`, which the harness already reads (`run_task.py:149`). The hard-coded `INSTRUCTIONS`, `TOOLS` and `TOOL_NOTES` constants (`run_task.py:22-26,68-78`) become defaults that an approved release can extend. The tool catalogue, which today is defined in four places that must agree (`CATALOG["tool"]` in `orch/org.py:33-36`, `GATEWAY_TOOL_SERVERS` in `orch/runner.py:45`, `TOOL_NOTES` and `mcp_servers()` in the harness, and `MCPGatewaySettings.servers` in `src/config.py:131-141`), moves to one table that the orchestrator owns.

## The platform, not the agent, proves a change works

This part covers the agreed priorities that make a pull request trustworthy before a person opens it. They are platform-run checks, a second model as reviewer, scanning what comes back, screening what goes in, the feedback loop on pull requests, and help for the reviewer. They all become steps in the workflow from Foundation 1.

### Platform-run checks with failures sent back (List B item 1)

**Today.** The agent is told to "run the project's tests before you finish" (`images/harness/run_task.py:75`). Nothing checks that it did. `project_repos` has only `sandbox_image`; no per-repo commands exist.

**Design.** Add `project_repos.verify_commands`, a JSON list of named commands, for example `[{"name": "lint", "cmd": "ruff check ."}, {"name": "test", "cmd": "pytest -q", "timeout_s": 600}]`. The Project Manager sets it when connecting the repo. The `verify` step runs each command with `docker exec` in the still-running sandbox (the sandbox's main process is `sleep infinity`, so it stays alive after the harness exits, `src/sandbox/docker.py:68`). The platform captures the exit code and output itself, stores them in a new table `verify_runs` (`task_id`, `round`, `name`, `exit_code`, `duration_ms`, `output_ref`), and decides pass or fail from the exit code. If a command fails, the platform writes the failing output to `/task/feedback-N.md` and runs the harness again with the agent session resumed. `resume` is an option on `ClaudeAgentOptions`; resuming from any working folder needs Python SDK v0.2.140 or later ([Agent SDK sessions](https://code.claude.com/docs/en/agent-sdk/sessions.md)). The loop stops after a fixed number of rounds (default two) or when money or time runs out.

**Changes to existing code.** `decide_outcome` (`orch/runner.py:56-78`) no longer trusts `result.json` alone: a task whose required checks fail cannot end `succeeded`. `make_baseline_commit` (`run_task.py:95-103`) must run only on the first round, or the agent's own `git diff` will hide round-one changes **(inference from the code review)**. The token lifetime (`max_seconds + 300`, `orch/runner.py:191`) is replaced by re-issuing the stateless token per step.

**Rules.** The check output is untrusted text (rule 5): it is shown as plain text, capped in size, and never rendered as HTML. The commands run the repo's own code, which is fine because they run inside the sandbox. The verdict comes from the platform (rule 4).

**Done when.** A task whose tests fail is sent back once with the failure text and ends `failed` (not `succeeded`) if they still fail; the pull request body shows each check with its result; a forged `result.json` claiming success cannot open a pull request when a required check failed.

### A second model reviews the change against the request (List B item 3)

**When.** The judge is a per-project switch that is off by default. It is not needed for a pilot, so it is built after the pilot gate, in Phase 5, once the fixed test set exists to measure whether it helps. Until then the `judge` step in the workflow is skipped.

**Design.** A `judge` step runs outside the sandbox, in the orchestrator, through the LLM gateway. It is given the original request, the acceptance criteria if the task came from an approved story, the diff, the check results and the list of flagged paths from the scan. It is **not** given the implementing agent's transcript. That keeps it independent and removes one route for hidden instructions. It returns a structured answer: `approve` or `veto`, with reasons. A veto goes back to the agent as a new turn, at most two rounds. After that the draft pull request opens anyway with the unresolved veto shown to the reviewer. The order (fixed checks first, then a model judge) and the "no transcript" rule are the researchers' recommendation **(inference)**, drawn from Spotify's and Stripe's published designs.

**Evidence, both ways.** Spotify reported that its judge vetoed about 25% of proposed changes and that the agent corrected course about half the time after a veto, without formal evaluations of the judge ([Spotify engineering, part 3](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3)). Later coverage says the team found the judge no longer necessary as models improved ([InfoQ, March 2026](https://www.infoq.com/news/2026/03/spotify-honk-rewrite)). So the judge is a per-project switch, and Stagix records veto and override rates in `judge_reviews` (`task_id`, `round`, `model`, `verdict`, `reasons`, `cost_usd`, `human_override`) so its value can be measured on the fixed test set instead of assumed.

**Changes.** The token's `models` claim already takes a list (`src/tokens.py`); `run_task` passes one model today (`orch/runner.py:194`) and will pass the implementer and the judge. The orchestrator holds no provider key and keeps it that way: it calls the LLM gateway with the task's own token, so the judge's cost is counted against the same task and the same limits.

### Scan what comes back (List B item 6, first half)

A `scan` step runs on the host after `collect_results` and before `commit_changes`, next to the existing task-token check (`orch/runner.py:257-258`). Its inputs are `work/diff.patch`, `work/tree/` and the summary. It applies five checks and stores each finding in `scan_findings` (`task_id`, `round`, `scanner`, `rule`, `path`, `line`, `severity`, `action`).

1. **Secrets.** gitleaks v8.30.1 (MIT, no advisories; stable but slow-moving). The runner-up is Betterleaks v2.0.3 (MIT, by the same author, reads the same `.gitleaks.toml`), which is younger and had one high-severity advisory about running repository-local git helpers, fixed in v1.10.0 ([gitleaks](https://github.com/gitleaks/gitleaks), [Betterleaks](https://github.com/betterleaks/betterleaks)). TruffleHog was rejected because its command-line tool is AGPL-3.0.
2. **Risky code patterns.** Opengrep v2.2.0 (LGPL-2.1 engine) with rules Stagix writes itself or that carry a permissive licence. The honest caveat (from the decision review): an engine with no rules finds nothing, and the first draft named no rule set and no owner. So this check counts for nothing until a named starting rule set exists. Stagix must write that set, or choose rules under a permissive licence, name an owner for it, and list the first rules before this check is called done. Until then, the flagged paths below and human review carry the first version. Opengrep is a "good enough" pick, the best free engine without a rules-licence condition, not a proven best. Pin at 1.30.2 or later, or any 2.x: three November 2026 advisories affect older builds, one of which runs Python modules from the current folder, so never run a 1.x binary with the scanned repo as the working folder ([Opengrep](https://github.com/opengrep/opengrep)). The runner-up is Semgrep CE; its engine is LGPL-2.1 but Semgrep's own rules are under a licence that allows internal use only and bars offering them to others as a service ([Semgrep Rules License](https://semgrep.dev/legal/rules-license/)).
3. **Flagged paths.** A project-level list, with a platform default the project can only extend (rule 1): `.github/workflows/**` and other CI files, `CODEOWNERS`, dependency manifests and lockfiles, `Dockerfile` and compose files, `.claude/**`, `.mcp.json`, `CLAUDE.md`, `AGENTS.md`, git hooks, binaries, links, mode changes. Each path has an action: `block`, `needs_review` or `label`.
4. **Hidden characters.** A small in-house check of added lines for bidirectional control characters, zero-width characters, tag characters and variation selectors, with an allowlist for real emoji and right-to-left files. Hidden Unicode in code is an active technique ([Palo Alto Networks on GlassWorm](https://www.paloaltonetworks.com/blog/security-operations/glassworm-first-self-propagating-worm-using-invisible-code-hits-openvsx-marketplace/)).
5. **What `safe_extract` skipped.** The skipped-entries list that is thrown away today is stored and shown.

New dependencies in the diff are checked against OSV for known-vulnerable or malicious versions with osv-scanner v2.8.0 (Apache-2.0) ([osv-scanner](https://github.com/google/osv-scanner)). All scanners are pinned by version and checksum and run with no network, because a scanner is itself a supply-chain risk: the March 2026 Trivy compromise is confirmed in the project's own advisory ([GHSA-69fq-xp46-6x23](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23)). The widened token check covers the transcript, `result.json` and `harness.log` too.

### Screen what goes in (List B item 6, second half)

No classifier reliably stops hidden instructions in 2026. Meta's own model card for Prompt Guard 2 reports attack prevention of about 81%, and independent researchers bypassed an earlier version ([Hugging Face model card](https://huggingface.co/meta-llama/Llama-Prompt-Guard-2-22M), [SpecterOps](https://specterops.io/blog/2025/06/03/tokenization-confusion/)). Prompt Guard 2 is also under Meta's community licence, which is not an open-source licence, so it is rejected here. The controls that work are structural. Meta's "Rule of Two" says an agent session should have at most two of three properties: reading untrusted input, access to sensitive systems or private data, and the power to change state or talk to the outside ([Meta: practical AI agent security](https://ai.meta.com/blog/practical-ai-agent-security/)). A coding agent must read untrusted text and must change code, so the third property stays off: no secrets and no open network in the sandbox. Stagix already does this. Every new tool and every allowlisted domain must be judged against that rule per project.

The practical screen is an `intake` function called by `enqueue_task` for every source: accept work only from allowlisted authors (project members; for review comments, people with write access or the task requester); record where each piece of text came from; strip HTML comments and hidden characters; cap sizes; wrap outside text in clearly marked data blocks and never place it in the system prompt; and show the reviewer the exact text the agent received. These controls are the researchers' recommendation **(inference)**.

### The feedback loop on pull requests (List B item 2)

**Today.** A reviewer cannot send comments back, and seven pull requests cut from the same commit collide. Only `tasks.branch` and `tasks.pr_url` are stored. `GitHubApp` has four methods (`repo_access`, `issue_text`, `bot_identity`, `open_draft_pr`).

**Design.** A new table `pull_requests` (`id`, `task_id` of the first task, `repo_id`, `number`, `branch`, `base_sha`, `head_sha`, `state`, `merged_at`, `closed_at`, `checked_at`, `rounds_used`, `outcome`). `GitHubApp` gains `list_review_comments`, `pr_state`, `check_runs` and `update_branch_from_base`. A follow-up is a new task of kind `revise` with `parent_task_id` set. It clones the pull request's branch (a full fetch, not `--depth 1`), resumes the saved agent session, and pushes a new commit to the same stored branch name; `branch_name(task_id)` is no longer recomputed from a new id.

Flow, step by step:

1. A poller in the orchestrator reads review comments, review state and check results for each open pull request every few minutes. Polling works behind localhost; webhooks replace it once the service is reachable.
2. Comments from allowlisted authors only become input. Comment text and CI logs are untrusted (rule 5): quoted as data, capped, and CI logs cut down to the failing step.
3. The reviewer chooses "send to agent" in Stagix, or writes a comment that starts with a fixed keyword. The requester's budget pays, through `enqueue_task`.
4. "Bring up to date" merges the base branch into the pull request branch in the sandbox, so the agent resolves conflicts and reviewer comments keep their place. Merging rather than rebasing is the researchers' preference **(unsourced)**.
5. Rounds and money per pull request are capped (`rounds_used`), and each round goes through `verify`, `scan` and `judge` again.

Agent sessions live on local disk inside the container, so resuming after the sandbox is destroyed needs the transcript mirrored out through a `SessionStore` adapter ([Anthropic hosting](https://code.claude.com/docs/en/agent-sdk/hosting.md)). The telemetry design later in this document provides that store.

### Close the CI path (List B item 5)

Once a pull request opens, the repo's own CI may run the agent's code with secrets and internet access. That is outside every sandbox control, so it needs its own rules.

1. The GitHub App should not hold the `workflows` permission, so it cannot push changes under `.github/workflows/` **(unsourced: from the researchers' memory of GitHub App permissions; confirm the permission name)**.
2. The scan step blocks or flags CI files, `CODEOWNERS` and dependency manifests before the push (see flagged paths above). This is the control Stagix fully owns.
3. Repos onboarded to Stagix must validate pull requests with the `pull_request` event and a read-only token, never `pull_request_target` with secrets. With `pull_request_target` the workflow gets a read/write token and secrets ([GitHub: securely using pull_request_target](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target.md)). This becomes an item on the repo onboarding checklist and an automatic check when a repo is connected: Stagix reads the workflow files and warns the Project Manager.
4. Keep "approve and run workflows" on for bot pull requests. GitHub documents this hold for Copilot's agent and, since 21 May 2026, for `github-actions[bot]` ([GitHub changelog 2026-05-21](https://github.blog/changelog/2026-05-21-bot-created-pull-requests-can-run-workflows-if-approved)). Whether GitHub holds workflow runs for pull requests opened by an arbitrary third-party GitHub App such as Stagix's was **not found documented and must be tested on a real repo**. A read-only check on 18 December 2026 showed that the test repo has no workflow files and no workflow runs at all, so its seven agent pull requests ran no CI. The CI path is therefore not a live risk on the test repo today, and this test needs a workflow added there (or a second repo that has one) before it can be observed.
5. No self-hosted CI runners with reach into the internal network for these repos.

### Help for reviewers (List B item 13)

Three small additions, all built from data the steps above already produce. They are design proposals; the notes hold no outside research on them beyond `goal.md`'s own lesson that agents starting from the same point collide.

- **Proof attached.** The pull request body lists each platform check with its exit code and a link to the stored output. Screenshots the agent takes with Playwright are written to `/task/out/artifacts/`, copied out through `safe_extract`, stored as task artifacts and linked. They are agent-supplied, so they are labelled as such (rule 5).
- **Risk labels.** The scan's flagged paths, new dependencies, diff size and judge verdict produce a label (`low`, `needs care`, `high`) applied to the pull request. The label is computed by the platform.
- **Overlap warnings (built after the pilot gate, in Phase 5).** A table `task_files` (`task_id`, `path`) is filled from the diff. When a new task's diff touches a file that another open Stagix pull request on the same repo also touches, both pull requests get a note, and the "bring up to date" action is offered.

## A stronger box, a narrower door and an exact money stop

### Stronger sandbox isolation (List B item 4)

**Pick, in two steps.** The decision review marked this one "test first". gVisor is still the best extra layer without hardware virtualisation (running each sandbox in its own small virtual machine). But no source confirms that `runsc` works on the WSL2 kernel, or with Chromium, or with `userns-remap`. So it must not be scheduled as if it were certain to work.

*Step 1, now, no new component.* Keep every flag in `DockerSandbox.start` (`src/sandbox/docker.py:56-69`) and add daemon `userns-remap` and a custom seccomp profile on the patched runc. This works today.

*Step 2, a test, then adoption only if it passes.* Run `checks/phase0_checks.py` and one real task under `runsc` (systrap platform) on the real host. Measure: every check passes, including the `docker exec` tar streams, `kill -9 -1` and the tmpfs options; Chromium and Playwright start; `userns-remap` works together with `runsc`; task wall time is at most 1.5 times runc. Run the same test with `--directfs=false` as well (DirectFS is on by default; gVisor's documents say turning it off "increases security but comes with a performance trade-off"), because the DirectFS fix is reported incomplete; if the slowdown is acceptable, run that way until gVisor makes a statement. If any item fails, stay on step 1 for the single machine and choose between gVisor and Kata at the Kubernetes step, on nodes with real hardware virtualisation.

What gVisor is, for when the test passes: a `--runtime=runsc` flag, set from a new setting. gVisor places a second kernel-like layer, written in a memory-safe language, between the container and the host kernel. It needs no hardware virtualisation, which is why it fits one Linux machine (and WSL2) today, and the same runtime becomes a Kubernetes RuntimeClass later. Pin `release-20261214.0`, the newest release ([gVisor releases](https://github.com/google/gvisor/releases)). Its licence is Apache-2.0 according to the researchers' general knowledge **(unsourced; confirm against the LICENSE file)**.

**Why the newest release, and why it is not the only wall.** In December 2026 researchers published a chain of four gVisor flaws that reached host root in the default configuration, affecting `release-20261019.0` through `release-20261109.0` ([Xint write-up](https://xint.io/blog/4-vulnerabilities-that-enabled-a-gvisor-escape)). The three "systrap" fixes are in `release-20261130.0` and a "DirectFS" fix is in `release-20261116.0`, both confirmed in gVisor's own release notes. But the write-up says the DirectFS patch was incomplete and a bypass was reported on 2 December; gVisor has made no statement on it, so its status is **unconfirmed**. gVisor has published no advisory or CVE for the chain. The lesson is the researchers' own: "A sandbox is only the first line of defense." So the existing layers stay (not root, no capabilities, read-only system files, no network beyond the gateways), and Anthropic's guide adds two cheap ones: a custom seccomp profile (a list of allowed kernel calls) and `--userns-remap`, which maps the container's root to an unprivileged host user ([Anthropic secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment.md)).

**Runner-up.** Kata Containers 4.4.0, which runs each sandbox in a small virtual machine. It needs hardware virtualisation, which is awkward on WSL2 and many cloud machines (Kata under WSL2, and gVisor's KVM platform there, stay rejected: gVisor's documents call nested virtualisation not recommended for production), and it is not exempt from escapes: Kata had fourteen advisories in 2026, several critical ([Kata advisories](https://github.com/kata-containers/kata-containers/security/advisories)). Anthropic's guide makes the same point: virtual machines "aren't automatically 'more secure' than alternatives like gVisor".

**What must be tested.** gVisor slows file-heavy work: Anthropic's guide quotes simple system calls about 2 times slower and file open/close patterns "up to 10-200x slower". No measurement exists for Chromium and Playwright under gVisor. The `docker exec` tar streams, `kill -9 -1` and the tmpfs options must also be re-checked. `checks/phase0_checks.py` is the regression suite for this.

**The browser inside the sandbox.** The harness starts Chromium with `--no-sandbox`, so the browser's own sandbox is off. Playwright's Docker guide does not present that as the practice for untrusted pages: it recommends a separate non-root user and its `seccomp_profile.json`, which "is needed to run Chromium with sandbox" ([Playwright Docker docs](https://playwright.dev/docs/docker)). That profile allows user namespaces, which conflicts with a strict custom profile and may not work under gVisor. This is a test to run, not an assumption **(inference)**.

**Close the unapproved settings channel now.** The harness passes `setting_sources=["project"]` (`run_task.py:110`). Anthropic's guide states that with `project` included, a session loads the repo's `.claude/settings.json`, runs its `SessionStart` hooks and can start `.mcp.json` servers with no trust dialog. A cloned repo is attacker-influenced input, so this changes to `setting_sources=[]`. The full design, including how the repo's `CLAUDE.md` is still honoured, is in the section on agent optimisations.

### Sandbox starting moves out of the orchestrator (List B item 11, part)

The orchestrator runs as root and holds the Docker socket, the database password, the token signing key, the GitHub App key and the session secret in one process. A filtering socket proxy is better than a raw socket but is still too broad: allowing "create container" still lets the caller ask for a privileged container or a host folder, because the dangerous part is in the request body **(unsourced; follows from how the Docker API works)**.

**Pick: a tiny in-house launcher service.** It alone mounts the Docker socket. It accepts only `{task_id, image_digest, limits}` over the internal network with the internal secret, and builds the whole container specification itself from a fixed template: runtime, user, capabilities, mounts and network are hard-coded. It exposes `start`, `exec`, `copy_in`, `copy_out`, `stop`, `destroy` and `list` and nothing else, which is exactly the `SandboxDriver` interface from Foundation 1. The orchestrator then drops root and the socket (`compose.yaml:23-33` gains a `user:` line and loses the socket mount). The launcher takes an image **digest**, never a tag, which also fixes the "tags trusted by name" defect; `project_repos` gains `image_digest` and `image_built_at`. The runner-up, as an interim step only, is wollomatic/socket-proxy (MIT per a secondary source) ([wollomatic/socket-proxy](https://github.com/wollomatic/socket-proxy)). On Kubernetes the launcher becomes the only component allowed to create sandbox objects.

### Automatic environments with fast start (List B item 8)

`goal.md` found that getting a repo ready is most of the work of onboarding it. The contract per repo becomes the Dev Container specification, a standard file many repos already have.

1. If the repo has a `devcontainer.json`, build it with `devcontainer build` (devcontainers/cli, MIT, pin 0.93.0, no advisories), which writes a lock file for its features and supports `--frozen-lockfile` ([VS Code Dev Container CLI docs](https://code.visualstudio.com/docs/devcontainers/devcontainer-cli)).
2. If not, use a default base image plus a setup script from the Project Manager.

Railpack (MIT, v0.46.1), which detects the stack and builds with BuildKit ([railwayapp/railpack](https://github.com/railwayapp/railpack)), was the second step in the first draft. It is now "considered, rejected for now": it is still before version 1.0 and its build behaviour changes often (ten releases in eleven weeks, and three of the last four minor releases changed how images are built), so each bump could silently change every auto-built image. Stagix records how many onboarded repos needed a hand-written script, and reconsiders Railpack when it reaches 1.0 or when more than a third of repos needed one.

**Dev Container Features: a gap the review found.** Features are extra pieces that a `devcontainer.json` can name, and the build pulls them from OCI registries. That contradicts "network only to the package mirrors" below. In the first version a build that names a Feature is refused with a clear message, unless the Feature comes from a registry on a named allowlist; only mirrored Features are allowed. The `devcontainer` CLI is itself a Node program, so it is installed from a lockfile like every other tool.

BuildKit (Apache-2.0) must be pinned at v0.35.2 or later: it had 30 advisories in 2026, and the batch of 10 December 2026 includes two high-severity escapes from its state folder ([moby/buildkit](https://github.com/moby/buildkit)). Kaniko (archived by Google in June 2025) and Nixpacks (maintenance mode) are rejected.

**Rules.** A build runs the repo's own scripts, so it is untrusted code with network access. It runs in its own sandbox through the launcher, never in the orchestrator, with network only to the package mirrors. From the repo's `devcontainer.json` Stagix uses only the image, build and features parts and ignores `mounts`, `runArgs`, `privileged` and `initializeCommand`; the run-time specification always comes from the launcher's template (rules 4 and 5). Every built image gets an SBOM and a vulnerability scan before first use (the same gate as Stagix's own images), is tagged by a hash of its inputs (devcontainer files, lockfiles, base digest), and is stored by digest in a new table `repo_images` (`repo_id`, `digest`, `input_hash`, `status`, `built_at`, `sbom_ref`, `scan_summary`). An unchanged input hash means no rebuild, which is the cache.

**Network during setup.** OpenAI's Codex cloud and GitHub's Copilot agent both split the run into a setup phase with network and an agent phase without ([Codex agent internet access](https://developers.openai.com/codex/cloud/agent-internet)). Stagix adopts the same split. Setup reaches only two caching mirrors: devpi-server for Python (MIT, pin 6.21.0 or later with devpi-web 5.2.0 and devpi-common 4.1.2, which fix three 2026 advisories) and Verdaccio for npm (MIT, pin 6.10.1 or later, which fixes an access-rule bypass) ([devpi](https://github.com/devpi/devpi), [Verdaccio](https://github.com/verdaccio/verdaccio)). The plan needs versions younger than a set number of days to be refused (the cool-down). Whether the mirrors can do this themselves is a test to run before they are deployed, not a fact: Verdaccio can through its package-filter plugin (`minAgeDays`; older documents call filter plugins experimental), but no such feature was found for devpi, and it is not known whether each mirror passes upload times through. The test: publish a test package version, then confirm each mirror refuses it until it is N days old and serves the previous version, including when the repo's own configuration tries to override the index settings. If a mirror cannot do it, the in-house package gateway does the filtering itself from the public index's upload time, as a caching proxy, and that mirror is only a cache behind it or is dropped. The cool-down matters because the malicious axios and LiteLLM releases of 2026 were each live for about two to three hours, so even a short delay would have avoided them. Nexus Community Edition is rejected because of its usage caps. If a project truly needs an outside host during the agent phase, that is a request to the level above (rule 2) and goes through a deny-by-default egress proxy: Smokescreen (MIT, pin v1.0.1, no 2025-2026 advisories), runner-up Squid 7.8 (GPL-2.0, nine advisories in 2026, run at 7.7 or later) ([stripe/smokescreen](https://github.com/stripe/smokescreen), [squid-cache/squid](https://github.com/squid-cache/squid)). The same two mirrors sit behind the small in-house package gateway that Bob's fix tasks use (see the Bob section), so they are built once and serve both jobs. The egress proxy is added only when the first project needs an outside host.

**Before the pilot: a hand-run image tool.** `goal.md` lists the repo image tool as step 4 of its road to a pilot, so a first form of the above is built before the pilot gate (Phase 3b): a tool that an operator runs by hand, which builds a repo's sandbox image with `devcontainer build` or from the default base image plus a setup script, scans it, and records it by digest in `repo_images`, together with the onboarding checklist. The automatic version, in a build sandbox behind the launcher and the mirrors, stays in Phase 4. Until the launcher exists, the operator runs the tool only on repos that have been accepted for the pilot.

**Fast start.** On one machine, the cache above plus keeping one stopped, pre-created sandbox per active repo is enough. Warm pools proper belong to the Kubernetes step, where the SIG Apps agent-sandbox project offers `SandboxWarmPool` ([agent-sandbox docs](https://agent-sandbox.sigs.k8s.io/docs/)). Its version and licence were not verified in the notes.

### An exact money stop and a cheaper model first (List B item 12)

**Exact stop.** In `proxy()` in `src/llm_gateway/app.py`, before forwarding each call: work out the money left for the task; estimate the input cost (the gateway can call `messages/count_tokens` itself, which Anthropic says is free but "should be considered an estimate" ([Anthropic token counting](https://platform.claude.com/docs/en/build-with-claude/token-counting.md)), or bound it by body size); lower `max_tokens` so the worst-case output still fits; and set that worst case aside in the ledger entry (`_Entry` in `src/task_ledger.py`) until the call finishes. Then settle to the real usage and release the rest. The gateway already parses and rewrites the request body (it fills in a missing model), so no protocol change is needed. A small safety margin covers the estimate. This also fixes the overshoot from parallel calls. The ledger lives in one process, so run one LLM gateway copy until the ledger moves to shared storage. The claim that `max_tokens` also bounds extended thinking and tool-use overhead is **unsourced** and must be checked against the current API documents for the models in use. Also fix the dropped usage reports: a small durable outbox on disk in the gateway, replayed on start.

**Cheaper model first.** This is a design proposal; the notes hold no outside research on it, only `goal.md`'s measurement that the same kind of task cost about 25 cents, 7 cents or 1 cent depending on the model. A project sets a model ladder (for example Haiku, then Sonnet, then Opus) from the models open to it. A task starts on the first rung. If the platform checks fail after the allowed fix rounds, or the judge vetoes twice, the workflow restarts the agent step one rung up, inside the same money set aside. The token's `models` claim lists the rungs. Whether this saves money without lowering the merge rate is exactly what the fixed test set is for; it stays off until that comparison exists.

**More model providers (List B item 16, part).** Keep the small in-house gateway. The honest caveat: own code that holds the real key gets no outside review. The decision review weighed Envoy AI Gateway as the alternative and kept the in-house gateway, because Envoy's token limits are rate limits that answer after the fact and cannot do a per-task set-aside checked against the signed task token (from the decision review); it can be looked at again at the Kubernetes step as an upstream router only. LiteLLM, the usual alternative, had malicious releases on PyPI on 24 March 2026 (1.82.7, 1.82.8) and 21 October 2026 (1.107.0), a critical SQL injection that is in the CISA list of exploited vulnerabilities, and eight more advisories published on 16 to 18 December 2026, at least five of them critical or high ([OSV MAL-2026-2144](https://api.osv.dev/v1/vulns/MAL-2026-2144), [litellm advisories](https://github.com/BerriAI/litellm/security/advisories)). A gateway that holds the real model key is the wrong place for that risk. To add a provider, the gateway needs what the code review listed: per-provider settings and client, a model-to-provider map (today `PRICES` in `src/pricing.py` doubles as the allowlist), a usage reader per wire format beside `UsageReader`, and prices per provider. Keep the Anthropic Messages format toward the agent and add thin adapters. Whether the Agent SDK works well with other providers' models is an open question in `goal.md` and stays open.

## Company basics without new servers

**Company sign-in (List B item 11).** Go direct from the FastAPI app to Microsoft Entra ID (the company directory) with OpenID Connect, with no broker in between while there is one identity provider. The callback ends by setting `request.session["user"]`, the one seam the code already has (`orch/auth.py:34-39`). Use the authorisation-code flow with PKCE (an extra check that stops a stolen sign-in code from being used), as a confidential client (an app that keeps its own secret on the server), with `httpx2` (the HTTP client already in the lockfile) for the token exchange. Validate the identity token with PyJWT, which is already in the lockfile at 2.15.1 (MIT; pin 2.15.0 or later, since 21 advisories in 2026 include a critical one fixed in 2.14.0), always with an explicit algorithm list ([jpadilla/pyjwt](https://github.com/jpadilla/pyjwt)). Authlib is ruled out: it had 31 advisories in 2026 ([authlib/authlib](https://github.com/authlib/authlib)), and leaving it as "if used" kept the riskiest choice open. Hand-written sign-in flows are where checks get missed, so the required checks are listed here, each with its own test: `state`; `nonce`; PKCE; an explicit algorithm list; signing keys taken only from the tenant's published key set; exact issuer (`iss`); exact audience (`aud`); the tenant id (`tid`) equal to the configured tenant; and expiry (`exp`). The runner-up is Keycloak 26.8.3 (Apache-2.0), only if several identity providers are ever needed; it is a heavy service with 18 advisories in 2026 including a critical account takeover.

One obstacle must be solved first: the login format `^[a-z0-9][a-z0-9._-]{1,39}$` (`orch/accounts.py:18`) cannot hold an email address. Add `accounts.external_id` and `accounts.email` and map the directory identity to a Stagix login, so roles, projects and history stay keyed by login. Two parts of this do not wait for company sign-in, because they need nothing from outside: server-side sessions in a `web_sessions` table so access can be revoked, and `accounts.disabled_at`. They are built in Phase 1b. At the sign-in step (Phase 6a): add a CSRF token on every changing request (the Origin check is already there from Phase 0), use a `__Host-` cookie that is `Secure` and `HttpOnly`, and move the sign-in lockout into Postgres. Local passwords stay only as a break-glass path (an emergency way in). The existing scrypt hashing is kept.

**Secret store.** Today secrets are files under `~/.config/stagix/`. For one machine the pick is SOPS (MPL-2.0, pin v3.13.3, at least 3.13.2) with age (BSD-3-Clause, pin v1.4.0): secrets are encrypted files, decrypted at deploy time into Compose secrets, with no extra service ([getsops/sops](https://github.com/getsops/sops), [FiloSottile/age](https://github.com/FiloSottile/age)). SOPS has one unpatched high-severity advisory about token theft when decrypting untrusted SOPS files with a Vault or OpenBao token present; Stagix only decrypts its own files, so the rule is simply never to decrypt a file from anyone else. The honest caveat (from the decision review): on one machine, SOPS + age protects only if the age key is kept off that machine (for example the encrypted files are in git and the key is supplied at deploy time). If the key sits beside the files it protects, this adds nothing over files with strict permissions against someone who has the host. It is a "good enough" pick, not the best. The next step, when there is a second machine or a need for short-lived credentials, is OpenBao (MPL-2.0, pin v2.7.4 or later). It had 47 advisories in 2026, so it is adopted only with monthly tracking. HashiCorp Vault is rejected: its licence has not been open source since 2023 **(unsourced)**. The change is contained in `src/config.py`. The highest-value move regardless of tool: the GitHub App private key lives only in the component that mints one-hour tokens, not in the web process.

**A minimum shared host before the pilot.** A real team cannot use a service whose ports all bind to `127.0.0.1` on one developer's machine. So before the pilot gate (Phase 3b) Stagix moves to one machine the team can reach, behind TLS, with a backup of Postgres and the blob volume that has been restored once as a test. This is the minimum only; the hardened home, company sign-in, the secret store and on-call stay in Phase 6a.

**Admin change log and retention.** The `audit_log` table from Foundation 5 is the admin change log. Retention rules for transcripts are designed in the telemetry section.

**Permissions stay in code.** A dozen roles do not justify a policy engine. One function `can(user, action, resource)` with table-driven tests replaces the roughly 30 hand-written checks in the endpoints. Cedar is the runner-up if administrators ever need to edit policy without a deploy.

**The web interface stays build-less.** The vendored Preact and htm bundle has no server-side rendering surface and no install-time npm dependency tree, so the npm worms of 2025 and 2026 do not apply to it. Record the source URL, version and SHA-256 of `vendor/htm-preact.js` (its version is unknown today), add a strict Content-Security-Policy header, and render all agent output as text only.

## Memory, recipes and a way to pause (List B item 14)

The notes contain little outside research on this item, so these are design proposals that reuse parts designed elsewhere in this plan.

- **Recipes per task type.** A recipe is a named workflow variant: which steps run, which checks are required, which instructions and skills are loaded, how many rounds are allowed. `tasks.kind` picks the recipe. This is Stripe's blueprint idea. Recipes are versioned and approved through the same release mechanism as skills (see agent optimisations), so a recipe change is also "effective only after approval".
- **Memory.** Project memory is an approved instruction file per project and per repo, delivered through the same release mechanism. The agent may *propose* a memory entry at the end of a task (written to `/task/out/proposals/`), which becomes a normal proposal that a person approves. The agent never writes memory directly (rules 4 and 5), because an instruction file is a way for a manipulated agent to persist into later runs.
- **Pause with a question or a plan.** A new status `waiting` and a table `task_questions` (`task_id`, `seq`, `kind` question or plan, `text`, `asked_at`, `answer`, `answered_by`, `answered_at`). The agent gets one in-sandbox tool, `ask_requester`, which writes the question to `/task/out/` and ends the turn. The workflow saves the session, destroys the sandbox, notifies the requester and waits. The answer starts a new step that resumes the session. A project can require "plan first" for chosen task kinds: the first agent step may only produce a plan, and code starts after the requester approves it. Money set aside is released while waiting and set aside again on resume.

## Telemetry that outlives the sandbox

*Roadmap: Phase 2; the retention job and the daily external anchor are Phase 4. Covers List A item 3 and List B items 7 (outcomes) and 9 (live progress).*

### What this section delivers

Today a task leaves behind `usage_events` rows, `tool_calls` rows for gateway tools only, and four files copied out at the end (`transcript.jsonl`, `result.json`, `harness.log`, `diff.patch`). If the orchestrator restarts mid-task, the transcript is gone (`orch/worker.py:29-44`). The transcript is also written by the same user the agent runs as, so the agent can rewrite it (`src/sandbox/docker.py:64`). It is not a record anyone can audit.

The goal: every model request and response, tool call, command, file change, timing, cost, outcome and review result is stored outside the sandbox while the task runs. Destroying the sandbox or restarting any service loses nothing that was already sent. To be exact about the limit: what a killed sandbox had not yet sent is lost, and that can include the results of tools that ran after the last model call (see "What survives a hard kill" below). The record serves three uses: improving the agent, audit, and later review. The privacy rule stays as it is: numbers roll up the chain, content is visible only to the task owner and the Project Manager.

The design adds no new service. It uses Postgres, the two existing gateways, the orchestrator and one disk volume.

### The core idea: one event log, two kinds of data, two levels of trust

1. **One append-only event log.** A new table `session_events` in Postgres is the system of record. "Append-only" means rows are only ever added, never changed. Each agent run is a **session**. Every part of the platform writes its events into the same log with the same `session_id`.
2. **Numbers in rows, content in blobs.** A row holds only numbers and labels: tokens, cost, duration, tool name, status. Prompts, responses, tool inputs and outputs, commands, file paths and diffs go into **blobs** (stored chunks of bytes), and the row holds only a pointer. File paths and command lines count as content, because they can give away client work. This physical split is what makes the privacy rule enforceable.
3. **Two trust levels.** Each row carries `trust`: `platform` (captured outside the sandbox) or `sandbox` (sent from inside). Code inside the sandbox runs next to the agent, so a manipulated agent can forge or suppress what it sends. Sandbox data is useful detail, never proof.

### Where each kind of event is captured

| Capture point | Trust | What it records | Why here |
|---|---|---|---|
| LLM gateway (`src/llm_gateway/app.py`, `proxy()`) | platform | Full request body and full response of every model call, status code, latency, time to first byte, stop reason, error type, tokens, cost. Also non-200 calls, which leave no record today. | The agent cannot reach it. Each request contains the conversation so far, including the results of the in-sandbox tools (Bash, Edit, Read) from the previous turn. So the gateway sees almost everything the model saw. |
| MCP gateway (`src/mcp_gateway/app.py`) | platform | Every JSON-RPC call (not only `tools/call`), full arguments and result, duration, ok or error, refusals. | Same reason. Today arguments are cut at 4,000 characters and results are not kept. |
| In-sandbox runner (`images/harness/run_task.py`) | sandbox | Transcript entries as they are written, per-tool timing and success from the CLI's log events, sub-agent structure. | Only the sandbox knows tool timing, the last tool results before a crash, and which files changed. |
| Orchestrator (`orch/runner.py`, `orch/worker.py`) | platform | Run manifest, sandbox started and destroyed, limits hit, outcome, diff, scan and verification results, pull request opened, review verdict, seal. | It decides these things itself. |

What the gateways miss (stated in the note as an inference): the result of the last tool calls if the sandbox dies before the next model call, tool timing, and file contents. The sandbox stream fills those gaps for as long as the sandbox is alive; after a hard kill, the batch that was not yet sent is gone.

### How events leave the sandbox while the task runs

The sandbox can reach only the two gateways and holds only its task token. That does not change. It gets no database or storage credentials.

**Layer A: gateway capture (the authoritative record).**
1. The LLM gateway redacts its own provider key from the request body, then writes the request to a local **spool** (a small on-disk queue of files on a new volume) and flushes it before forwarding upstream. **If the spool write fails, the gateway returns 503 and the model call is not made** (fail closed): for an audit record, an unrecorded call is worse than a refused one.
2. It relays the stream as now. A recorder beside `UsageReader` (`src/llm_gateway/sse.py`) assembles the response. In the same `finally` block where `record()` runs today, it spools the response, marked `partial` if the client disconnected. A response lost to a gateway crash mid-stream is recorded as `partial` from the request alone.
3. A background sender posts spooled records to the orchestrator at a new route `POST /internal/session-events`, using a new method on `OrchestratorLink` (`src/task_ledger.py:61-114`). It retries without limit and deletes a file only after the orchestrator confirms. Unlimited retry must not fill the disk unseen, so the spool has a high-water mark: at 80% spool disk use no new tasks are admitted, at 95% model calls are refused, and both raise an alert. The spool holds content before it reaches the project's encryption, so spool files are encrypted with a gateway-held key, or at the least kept on a volume that only the gateway user can read. This replaces "five attempts, then drop" (`src/task_ledger.py:182-190`) for usage reports too.
4. The MCP gateway does the same for tool calls.

**Layer B: live stream from inside (detail, untrusted).**
1. The harness passes a `SessionStore` to the SDK. This is the SDK's own hook for copying the transcript out: `append(key, entries)` is called "after each batch of transcript entries is written locally" ([Source](https://code.claude.com/docs/en/agent-sdk/session-storage.md)). Our `append()` posts the batch to `POST /ingest/v1/sessions/{task_id}/entries` on the LLM gateway, with the task token.
2. The gateway checks the token, caps body size and rate, tags the batch `trust=sandbox`, and spools it like its own records.
3. The SDK's mirror is best-effort: three attempts, then the batch is dropped and a `mirror_error` message is emitted; the receiver must "deduplicate by `entry.uuid`" ([Source](https://code.claude.com/docs/en/agent-sdk/session-storage.md)). So the orchestrator inserts with `ON CONFLICT (session_id, event_uuid) DO NOTHING`. The harness reports any `mirror_error`, which flags the session for reconcile.
4. The CLI's own log events (`claude_code.tool_result`, `api_request`, `tool_decision`) are exported over OTLP, the OpenTelemetry wire format, in its `http/json` form (the note suggested `http/protobuf`; JSON is chosen so the gateway needs no protobuf parser) to `POST /ingest/otlp/v1/logs` on the same gateway. Settings added to the sandbox env in `run_task`: `CLAUDE_CODE_ENABLE_TELEMETRY=1`, `OTEL_LOGS_EXPORTER=otlp`, protocol `http/json`, the logs endpoint and an auth header carrying the task token, logs export interval 1000 ms (default 5000 ms), `OTEL_LOG_TOOL_DETAILS=1`, `CLAUDE_CODE_OTEL_DIAG_STDERR=1`, and `TRACEPARENT` so all events of a task share one trace id ([Source](https://code.claude.com/docs/en/agent-sdk/observability)). Metrics and traces stay off: traces are beta and "span names and attributes may change between releases". Raw API bodies stay off: the gateway already has them in full, without the 60 KB cut.
5. `harness.log` is streamed to disk line by line instead of being buffered by `communicate()` (`src/sandbox/docker.py:89`).

**Layer C: end-of-run reconcile (for normal and failed exits only).** The orchestrator, not the sandbox, copies `/task/out/transcript.jsonl` out as it does today (`collect_results`, `orch/runner.py:102-127`) and replays it through the same insert. Entries already present are ignored. Then it writes the diff, the `skipped` list from `safe_extract` (discarded today), and the outcome as events, and **seals** the session.

**What survives a hard kill.** The first draft called Layer C a backstop for every case. It is not. `/task` and `/home/agent` are tmpfs mounts (`src/sandbox/docker.py:63-66,107`), and a tmpfs is gone when the container stops. So after a hard kill (`docker kill`, an out-of-memory kill, a host crash) the reconcile has nothing to copy. What survives is the gateway record (Layer A: everything up to the last model call) plus every transcript batch already mirrored (Layer B). Results of tools that ran after the last model call can be lost, in any design described here. Such a session is marked `incomplete`. Backing `/task/out` with a per-task host volume would close the gap and is left as an option, not built in the first version.

**Sealing and the cross-check.** The seal records the event count and the head of a hash chain. Before sealing, the orchestrator compares the number of model calls the gateway saw with the number the transcript claims. A mismatch is stored on the session and shown. This is also the test that the sandbox stream was not suppressed. A session whose sandbox is gone but which has no seal is detectable and is marked `incomplete`, not silently lost.

### Storage

**Postgres.** Pin `postgres:17.12` (trixie variant; confirm the `17.12-trixie` tag exists) by digest instead of the floating `postgres:17` ([Source](https://www.postgresql.org/docs/release/)). Licence: PostgreSQL licence (permissive).

`sessions` (new): `id` uuid PK; `task_id` FK; `run_no`; `trace_id`; `manifest` JSONB (SDK and CLI versions, image digest, model, system prompt hash, hashes of instruction files and skills, tool servers, `base_sha`, task kind); `started_at`; `ended_at`; `next_seq`; `sealed_at`; `event_count`; `head_hash`; `gateway_calls`; `transcript_calls`; `state` (`open`, `sealed`, `incomplete`, `mismatch`).

`session_events` (new, append-only): `session_id`; `seq` (per-session counter, assigned by the orchestrator); `event_uuid` (transcript `entry.uuid`, provider request id, or a gateway-made id); `source` (`llm_gateway`, `mcp_gateway`, `sdk_transcript`, `otel`, `orchestrator`, `review`, `code_host`); `trust`; `type`; `ts_source`; `ts_ingest`; `attrs` JSONB (numbers and labels only); `blob_ids` (list); `redactions` int; `semconv_version`; `prev_hash`; `row_hash`. Unique on (`session_id`, `event_uuid`) and (`session_id`, `seq`). `ts_ingest` from the orchestrator's clock is the ordering authority, never the sandbox clock.

`session_blobs` (new): `blob_id` PK; `project_id`; `size`; `stored_size`; `codec` (`zlib` now; zstd later); `key_version`; `ref_count`; `last_referenced_at`; `pack_ref` (which packed file holds it, once sealed); `created_at`; `deleted_at`.

`session_blob_data` (new): `blob_id` PK; `data` `bytea` (compressed, encrypted). This is where small blobs (under about 8 KB) live, and where every blob of an open session lives until the seal.

`session_blob_refs` (new): `session_id`; `blob_id`. One row per session that uses a blob; this is the per-session ownership that retention needs.

**Where the bytes live.** The first draft wrote one file per blob. The decision review's estimate (arithmetic, not a measurement) is that a 60-turn task makes 150 to 300 tiny files, which at 200 tasks a day is millions of files a year and slow backups. So: small blobs go in the Postgres `bytea` table, where the row and the blob commit in one transaction and a crash leaves no orphan pointer. When a session is sealed, its larger blobs are written to a new volume, `telemetrydata`, as one packed, compressed, encrypted file per session. A blob shared with another session stays readable through its own row or its first pack. All of this sits behind the same two-function interface `put(blob_id, bytes)` / `get(blob_id)`.

`session_requests` (new): `session_id`; `event_uuid`; `manifest` JSONB. The per-request manifest: the ordered list of blob ids that made up one model request, plus the per-request fields that were removed before hashing. Without it a request cannot be rebuilt from its blocks.

`project_content_keys` (new): `project_id`; `key_version`; `wrapped_key`; `destroyed_at`.

`content_reads` (new, append-only): `login`; `task_id`; `session_id`; `what`; `at`.

`pull_requests`, `eval_cases`, `retention_policies` (new): see below. `tasks` gains `base_sha`. `usage_events` and `tool_calls` stay as the fast numbers tables that money checks already read; they gain `session_id`, and `usage_events` gains `status_code`, `duration_ms`, `ttft_ms`, `stop_reason`, `error_type`.

**Blob rules.**
- `blob_id = HMAC-SHA256(project key, redacted bytes)`. Same content in the same project is stored once. This matters because each model request repeats the whole conversation: the gateway record is split into blocks (system prompt, tool list, each message) and each block is its own blob, so a 60-turn task stores each message once, not 60 times. **This is test first, not a given.** The high share of cache reads shows that the prefix repeats, not that the block bytes are identical: the `cache_control` marker moves to the newest block on each turn, compaction rewrites history, and the system prompt may carry a date (from the decision review; inference). So before hashing, a block is canonicalised: `cache_control` and other per-request fields are removed and kept in the per-request manifest. The test, on 20 recorded tasks: stored bytes must be under 15% of naive bytes; if not, store one compressed file per request instead.
- **How much is at stake (an estimate from the decision review, not a measurement).** Stored naively, a task is about 2 to 15 MB raw. At 200 tasks a day that is roughly 5 to 25 GB a year de-duplicated, against roughly 100 to 500 GB naive. Either is affordable on one host. De-duplication is a saving, not a necessity, so a failed test changes the disk bill and nothing else.
- **Reference counting.** A shared blob (a system prompt, a tool list) created by an old session is still used by new ones. Every `put` that finds an existing blob adds a `session_blob_refs` row and updates `ref_count` and `last_referenced_at`. Retention never deletes a blob that a newer, unexpired session still uses.
- Each blob is encrypted with a per-project key (AES-256-GCM from the `cryptography` package that `pyjwt[crypto]` already brings in). The project key is wrapped by a master key file that only the orchestrator mounts. Two sub-keys are derived from the project key with HKDF: one for blob ids, one for encryption, so one key is never used for two jobs. Destroying a project's key makes its content unreadable while rows, numbers and hash chain stay valid. Destruction completes only when the last backup holding the key expires; backup retention is therefore part of the deletion promise.
- Compression uses Python's built-in `zlib`, so no dependency is added. The note suggests zstd; that is a later optimisation: the orchestrator image is Python 3.12 and `compression.zstd` is in the standard library only from 3.14. The `codec` column is stored from the start so the switch needs no migration of old blobs. Packing a whole session into one file at seal closes most of the gap, because a whole session compresses well under zlib (from the decision review).

**No object store now.** MinIO community edition is rejected: the repository is archived, the README says "THIS REPOSITORY IS NO LONGER MAINTAINED", and 2026 advisories are fixed only in builds after the last community release ([Source](https://github.com/minio/minio)). SeaweedFS (Apache-2.0) is the later option when more than one node needs the blobs, with the corrected verdict: 58 advisories in 2026, "4.34+" is not a safe floor, use only the newest release (4.58 or later), configure IAM explicitly, keep every port private to the orchestrator, and do not rely on its object lock as the only audit control until tested ([Source](https://github.com/seaweedfs/seaweedfs/security/advisories)). Garage (AGPL-3.0) has no object versioning, so it is not suitable for audit data ([Source](https://garagehq.deuxfleurs.fr/documentation/reference-manual/s3-compatibility/)). The `put`/`get` interface means the switch needs no schema change.

**Tamper evidence.** `row_hash = sha256(prev_hash, row fields, blob_ids)`. The chain covers blob ids, never plaintext, so deleting content later does not break it. A daily job hashes that day's seals into one value and commits it to a git repository outside the application. This shows after-the-fact edits, including by a database administrator. The chain and the seal are built in Phase 2; this daily external anchor is not needed for a pilot and is built in Phase 4. Seal rows are kept when `numbers_days` expires the event rows. The application's database role gets INSERT and SELECT only on `session_events` and `content_reads`, and a trigger blocks UPDATE and DELETE. This needs migrations to run under a separate owner role; today `alembic upgrade head` runs with the service's own credentials (`compose.yaml:25`).

### Naming standard

The platform's own schema is the record. For `attrs` the gateways use OpenTelemetry `gen_ai.*` names for operation, model, token usage and tool name, and store the convention version per row. These conventions are still at "Development" status and moved to their own repository in 2026 ([Source](https://github.com/open-telemetry/semantic-conventions-genai)), and the CLI emits its own `claude_code.*` names. Neither is stable, so raw payloads plus a thin index is the durable form. The exact attribute names must be read from the spec before coding; the note did not confirm them.

### Redaction of secrets

Redaction happens before anything is hashed or written, in this order:
1. **Exact match on secrets the platform knows.** Each service masks what it holds: the LLM gateway its provider key, the MCP gateway its upstream credentials, the orchestrator the task token and the GitHub installation token. This keeps the existing separation (the orchestrator never sees the model key).
2. **Pattern rules.** The gitleaks rule set (MIT, v8.30.1, slow-moving but stable ([Source](https://github.com/gitleaks/gitleaks))) is loaded as regular expressions in the orchestrator's ingest code. Test first: the rules were written for a linear-time engine, and Python's `re` can backtrack on input that an attacker influences (inference; not web-checked). Run the rule set over 50 MB of real transcripts in Python `re`; if any rule fails to compile or takes over 1 second, use `google-re2`. Runner-up: Betterleaks (MIT, 1.10.0 or later, current 2.0.3), younger and with one high advisory fixed in 1.10.0.
3. A match is replaced by a typed placeholder plus a salted hash, so repeats can be counted without storing the secret. The row's `redactions` count goes up and an alert event is written, because the credential has already reached the model provider and must be rotated.

This also closes the gap where the token-leak check covers only the diff and summary (`orch/runner.py:257`) while transcript and log are served unchecked.

### Access control in the API

One function, `content_access(roles, task)`, built on the existing `_sees_content` (`orch/api.py:89-91`), guards the single route that decrypts blobs: `GET /api/tasks/{id}/events/{seq}/content`. Each successful call writes a `content_reads` row. `GET /api/tasks/{id}/events?after=<seq>` returns rows: for a content viewer, all `attrs`; for a numbers-only viewer (`_sees_numbers`), counts, durations and cost with tool names removed. Analytics are SQL views over rows only, so they cannot leak content by construction. No trace viewer product sits beside this, because none of the free ones enforces the rule (see "Rejected").

### Retention

`retention_policies` (per project, set by the Project Manager within limits the organisation sets): `content_days`, `numbers_days`, `legal_hold`. A daily job `tools/retention.py`, run under its own database role, deletes expired blobs and marks `deleted_at`; rows and numbers stay for the longer period. It deletes a blob only when no unexpired session still references it (`session_blob_refs`), so a shared system prompt is never deleted under a newer session. The organisation sets a minimum `content_days` as well as a maximum, so a project cannot delete what the organisation must keep; the proposed default is "until the project ends". The job is built in Phase 4, after the pilot gate. `legal_hold` suspends deletion. Ending a project destroys its key. Every deletion is itself an event. The actual periods are an open question (`goal.md:332`); ISO 27001 commentary found no fixed period (search summary, not the standard's text).

**An owner decision: who may read content for audit.** The owner asked that all details are kept "to review" and for "audit". As designed, content is readable only by the task owner and the Project Manager, which leaves an auditor who is not the Project Manager with nothing to read. The proposal: a named `auditor` role, granted by an organisation admin for a stated purpose and a stated period, with every read logged in `content_reads`. The grant itself is an `audit_log` row and ends by itself. Without this decision, audit of content is done only by the Project Manager. This needs the owner's explicit answer.

### Outcome tracking and the fixed test set

`pull_requests` (new): `task_id`; `repo_id`; `number`; `agent_head_sha`; `base_sha`; `state`; `merged_at`; `closed_at`; `outcome`; `human_commits`; `human_lines_changed`; `review_comments`; `checked_at`. A poller in the orchestrator uses new `GitHubApp` methods (PR state, commits, reviews) with the existing installation-token flow. Polling is used because every port binds to localhost, so webhooks cannot arrive. Rules: merged with head equal to `agent_head_sha` is `merged_unchanged`; merged with later human commits is `merged_edited`; closed without merge is `rejected`. Each change is also appended to the session's events with source `code_host`. Review comment text is content and goes to blobs. `spend` (`orch/org_api.py:881`) can then report merge rate and cost per merged pull request.

`eval_cases` (new): `project_id`; `source_task_id`; `repo_id`; `base_sha`; `request_blob`; `manifest`; `accepted_diff_blob`; `grader` (the commands that decide pass or fail); `promoted_by`; `active`. A Project Manager promotes a merged session into the fixed test set; nothing is promoted automatically, since that would move content. A case is re-run as a normal task in a fresh sandbox at `base_sha` under a new prompt, skill or model, and only pass or fail, cost and turns roll up. This needs `tasks.base_sha`, which is not recorded today, and a clone at that commit instead of `--depth 1` of the default branch.

### Live progress

The task page polls `GET /api/tasks/{id}/events?after=<seq>` every 2 seconds through the existing `useLoad(loader, deps, refreshMs)` in `js/lib.js`. Events arrive within about a second of happening, so no extra mechanism is needed. A streaming endpoint is a later refinement.

### What was rejected and why

- **Langfuse** (MIT core, v4.101.0): project-level roles, retention, masking and audit logs need a paid key, and it needs ClickHouse, Redis and an S3 store ([Source](https://github.com/langfuse/langfuse/blob/main/LICENSE)).
- **Arize Phoenix** (Elastic License 2.0, not open source; 23.0.0 or later): cannot enforce per-project content privacy; two 2026 advisories ([Source](https://arize.com/docs/phoenix/self-hosting/license)).
- **SigNoz, Grafana Tempo/Loki, OpenObserve, Jaeger, ClickHouse:** generic or heavy, with no notion of "content only to owner and Project Manager".
- **A queue (Kafka, NATS, Redis Streams):** idempotent inserts into Postgres are enough at this scale.
- **OpenTelemetry Collector** (Apache-2.0, v0.167.0): sound, but only needed once platform metrics go to Prometheus; a single JSON route in the gateway covers the one signal used here.
- **Trusting the copied-out transcript alone:** it is agent-writable and lost on restart.

### Build steps

1. **Schema and blob store.** Tables above, the `bytea` table, `telemetrydata` volume, key wrapping, append-only role and trigger. Before it: the de-duplication test on 20 recorded tasks. *Done:* an UPDATE on `session_events` fails; a small blob and a packed blob both round-trip; a request is rebuilt byte for byte from its manifest; a destroyed key makes `get` fail.
2. **Ingest route and redaction** in a new `orch/telemetry.py`, with `POST /internal/session-events`. *Done:* a replayed batch adds no rows; a planted token is stored masked.
3. **LLM gateway recorder and spool.** *Done:* with the orchestrator stopped for ten minutes during a task, every call appears after it returns; non-200 calls are recorded; with the spool volume made read-only, the model call is refused with 503 and nothing is forwarded; filling the spool past the high-water mark raises the alert.
4. **MCP gateway recorder.** *Done:* every method is logged with full arguments and result as blobs.
5. **Harness stream:** `SessionStore`, the OTLP logs route (only if the test shows transcript timestamps do not give tool duration within one second; otherwise the route is not built in Phase 2), SDK pinned to 0.2.199 ([Source](https://pypi.org/project/claude-agent-sdk/)). *Done:* `docker kill` of a sandbox mid-task leaves the gateway record complete up to the last model call and the transcript in Postgres up to the last mirrored batch; the session is marked `incomplete`; the test also writes down what was lost (tool results after the last model call), so the limit is measured, not assumed.
6. **Reconcile, seal and cross-check.** (The daily anchor is built in Phase 4.) *Done:* on a normal exit and on a failed exit the reconcile adds the missing entries; a forged transcript in `/task/out` produces `mismatch`; an edited row fails chain verification.
7. **API, access log and live task page.** *Done:* a business unit head gets numbers and a 403 on content; each content read is logged.
8. **Outcome poller and `pull_requests`.** *Done:* the seven open pull requests show a state, and merging one updates it within one poll.
9. **Retention job (Phase 4), the daily anchor (Phase 4) and `eval_cases` (Phase 5).** *Done:* an expired blob is gone while its row verifies; a blob shared with a newer session is still there after the older session expires; a promoted case re-runs and reports pass or fail.

### Open questions

- Decided (owner, 18 December 2026): content is kept by default with no automatic deletion. Who may read it after a project ends is still open and needs contract and legal input.
- Decided (owner, 18 December 2026): a named auditor may read content under a logged, time-limited grant from an organisation admin.
- Decided (owner, 18 December 2026): thinking is stored, as the summary the provider returns; the gateway asks for it on every request. See "Owner decisions".
- Does the image's `DISABLE_TELEMETRY=1` switch off the CLI's OTLP export? Untested.
- How often does the SDK call `append()`, and how much is lost on a hard kill? Untested.

### How this follows the design principles

(1) and (2): retention is set per project inside the organisation's bounds; a longer period or a legal hold is a request upward. (3): numbers live in rows and roll up; content lives in encrypted blobs behind one checked route. (4): capture, redaction, sealing and access checks are platform code; nothing depends on the agent choosing to log. (5): everything sent from the sandbox is marked `trust=sandbox`, size-capped, redacted and cross-checked against the gateway record. (6): each capture point is a source writing the same event shape, so a new gateway, code host or review tool adds a `source` value, not a new store.

## Agent optimisations take effect only after approval

*Roadmap: the repo-settings hole is closed in Phase 0; the rest is Phase 5. Covers List A item 2 and List B items 7 (test set) and 15.*

### What this section builds

Developers on a project can propose changes that make the coding agent work better. A change can be a skill (a folder with a `SKILL.md` file of instructions that the agent loads only when it is relevant), extra instructions, a subagent (a helper agent with its own prompt and tool list), a hook (code that runs on agent events), a tool, or a model setting. No proposal has any effect until a reviewer approves it. For a project, the reviewer is that project's Project Manager (or, when the Project Manager is the author, someone else; see the tiers below). Approved changes are packed into a numbered, hashed release. The platform puts that exact release into the sandbox, records it on every task, measures whether it helped, and can roll it back in one step.

Today the only way to steer the agent is the repo's own `.claude` folder, which loads with no approval at all (`images/harness/run_task.py:110`, `setting_sources=["project"]`). This section closes that hole first, because approval means nothing while it is open.

### Design choices in one view

| Lever | How an approved change reaches the agent | Risk tier |
|---|---|---|
| Instructions | Text appended to the system prompt by the harness | A |
| Skill, Markdown only | Local plugin folder, `plugins=[{"type":"local","path":...}]`, plus `skills=[exact names]` and `"Skill"` in `tools` | A |
| Skill with scripts | Same, scripts shown in full to reviewers | B |
| Subagent | `AgentDefinition` objects built by the harness from the approved record; `"Agent"` added to `tools` | B |
| Model, effort, turn settings | Plain values in `/task/config.json`, checked against the level's allowed set | B if it raises anything, A if it lowers |
| Tool (MCP server) | Catalogue row plus pinned tool definitions at the MCP gateway | C |
| Hook | Not offered to project developers. Only platform-owned programmatic hooks run | C (organisation only) |

The Agent SDK has no programmatic way to register a skill; skills are files on disk. A local plugin directory can carry skills, commands and agents in one folder, is namespaced, and (our inference, to be confirmed in the sandbox image) does not need the `project` setting source ([Source](https://code.claude.com/docs/en/agent-sdk/skills), [Source](https://code.claude.com/docs/en/agent-sdk/plugins)). That is why the plugin folder is the delivery vehicle.

Tiers set who must approve. Tier A and Tier B: one approver who is not the author. That approver can be the Project Manager, which is what the owner asked for ("a reviewer, which can also be the manager of that project"), or a member who holds `memberships.can_review = true` on the project. A second approver is configurable (owner decision, 18 December 2026): a setting at organisation, business unit or project level, off by default; a lower level can add it but cannot remove one set above. The first draft required two approvers for Tier B; the decision review found that this failed the literal request, blocked a project with one technical person, and added little security, because the sandbox, not the review, is the boundary. Tier C: an organisation admin, and only for the tool catalogue and platform hooks. The author can never approve their own proposal. When the Project Manager is the author, the business unit head, or a member the head names, approves. This reuses the existing "nobody decides their own" rule in `_can_decide` (`orch/org_api.py:768-775`).

### Data model

All tables are new, in the existing Postgres. No new service is added: the approval logic is about 300 lines next to `orch/org_api.py`, and a registry product would bring its own accounts and its own trust problem. The existing `requests` table is not reused because `requests.kind` is `String(10)`, `item` is `String(100)`, and there is no column for content or versions.

- `agent_assets`: one row per named thing. `id`, `scope` ("org", "bu", "project"), `scope_id`, `kind` ("instruction", "skill", "subagent", "setting", "tool", "hook"), `name` (unique per scope and kind), `required` (bool, org-level items that lower levels cannot drop), `created_by`, `created_at`.
- `agent_asset_versions`: one row per submitted revision. It is the proposal. `id`, `asset_id`, `number`, `files` (JSON list of path, size, SHA-256; file bytes stored under `<data_dir>/agent_assets/<sha256>`), `content_hash` (SHA-256 over the sorted file manifest), `intent` (text: what should improve), `tier` ("A", "B", "C", set by the platform, never by the author), `capability_diff` (JSON), `token_cost` (always-on and on-invoke estimates), `status` ("draft", "checking", "check_failed", "in_review", "approved", "declined", "withdrawn", "retired"), `proposed_by`, `proposed_at`. A submitted row is never updated except for `status`; an edit is a new version.
- `agent_asset_checks`: `id`, `version_id`, `check` (name), `result` ("pass", "fail", "advisory"), `detail` (JSON findings), `tool_version`, `ran_at`.
- `agent_asset_approvals`: `id`, `version_id`, `approver`, `role_at_time`, `decision` ("approve", "decline"), `note`, `decided_at`. Append only.
- `agent_releases`: an immutable bundle for one scope. `id`, `scope`, `scope_id`, `number`, `bundle_hash` (SHA-256 over the canonical manifest of all included versions), `manifest` (JSON: asset version ids, skill names, subagent names, settings, appended instruction text hash), `sdk_version`, `cli_version`, `model`, `effort`, `created_by`, `created_at`, `status` ("candidate", "active", "superseded", "rolled_back").
- `agent_release_pointers`: `scope`, `scope_id`, `release_id`, `previous_release_id`, `moved_by`, `moved_at`, `reason`. One live row per scope; every move is also written to the audit event table.
- `eval_cases`: the fixed test set, defined in the telemetry section; this section adds `grader` (JSON: verification commands and expected exit codes, or file and regex checks) and `added_by_version_id`.
- `eval_runs`: `id`, `release_id`, `baseline_release_id`, `case_id`, `arm` ("baseline", "candidate"), `attempt`, `task_id`, `passed`, `turns`, `cost_usd`, `duration_ms`, `skill_invoked`.
- `tool_servers` and `tool_definitions`: described under tool safety.
- Changed: `tasks` gains `agent_releases` (JSON: scope to `bundle_hash`), `sdk_version`, `cli_version`, `kind` (adds "eval"). `memberships` gains `can_review` (bool). `project_repos` gains `agent_config_policy` ("ignore", "context_only").

### Proposal-to-release flow

1. A project member opens "Agent" on the project page and creates a proposal: asset kind, files, the intent, and eval cases that show the behaviour to change. Anthropic's stated minimum is three ([Source](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)). They are required for Tier B and optional for Tier A, so a wording fix to an instruction does not need the same ceremony as a script. `POST /api/projects/{id}/agent-assets` stores an `agent_asset_versions` row with status `draft`.
2. The member submits. The row becomes `checking` and is frozen. Later edits by the author never reach reviewers or tasks; they create a new version.
3. The automatic checks run (next sub-section). Any hard failure sets `check_failed` and the proposal cannot go to review until a new version is submitted. Otherwise the platform computes the tier and sets `in_review`.
4. A candidate release is built: the project's active release plus this version. Where eval cases exist, the eval runs baseline against candidate (see measuring). Its result informs the reviewer; it does not block the decision.
5. The reviewer sees every file in the bundle, not only `SKILL.md`; invisible characters drawn as visible marks; the capability diff; scanner findings; token cost; and the eval table. `POST /api/agent-asset-versions/{id}/decision` records the decision in `agent_asset_approvals`. `_can_decide` rules apply.
6. When the approvals required by the tier are present, the candidate release becomes approved. Its `bundle_hash` is fixed.
7. The reviewer promotes it: `agent_release_pointers` moves to the new release for all new tasks. A percentage rollout is not built in the first version (see measuring).
8. The next task picks it up. Running tasks are not changed.

Scope and narrowing: the effective configuration for a task is the organisation release, then the business unit release, then the project release, resolved with the same walk as `_off` in `orch/org.py:217-276`. A lower level may add instructions and skills only inside what the parent allows, and may only lower caps (tools, models, effort, turns, budget). Organisation items marked `required` cannot be removed lower down. Each scope is its own plugin, named `org`, `bu` and `proj`, so skill names never collide.

### Automatic checks before review

Checks run in a throwaway container with no network and no credentials. Deterministic checks come first because they cannot be talked out of a verdict.

1. Schema and file-type allowlist (in-house, hard fail). Frontmatter must parse, `---` must be line 1, unknown keys are refused. Allowed files: `.md`, `.txt`, `.json`, `.yaml`, and for Tier B `.py`, `.sh`, `.js` source. Refused: binaries, `.pyc` bytecode, archives, office documents, images, symlinks, hidden files, oversized files, and any file not referenced from `SKILL.md`. These are the exact hiding places Trail of Bits used to get past every scanner it tested ([Source](https://blog.trailofbits.com/2026/06/03/the-sorry-state-of-skill-distribution/)).
2. Capability diff (in-house). Named flags: adds scripts; uses the `` !`command` `` shell-injection syntax (hard fail, and `disableSkillShellExecution` is set anyway); sets `allowed-tools`, `hooks`, `context: fork`, `model` or `effort` in frontmatter (hard fail for `hooks` and `allowed-tools`); widens a tool list; raises a cap. The flags decide the tier.
3. Text hygiene (in-house, hard fail on zero-width, bidirectional-control and tag-block characters; advisory on base64 blobs, HTML comments, very long lines and long whitespace runs).
4. Static patterns on scripts and Markdown (in-house, advisory): URLs and IP addresses, registry redirection such as `npm config set registry` or `pip --index-url`, environment and credential reads, `curl | sh`, `eval`, writes to `.claude/`, `.git/hooks`, `~/.ssh`, CI files.
5. Secrets scan: gitleaks, MIT licence, pin v8.30.1 ([Source](https://github.com/gitleaks/gitleaks)). Hard fail on a finding.
6. Cisco skill-scanner, Apache-2.0 (the LICENSE text; GitHub's detector says NOASSERTION), pin 2.3.3, core analyzers only, offline ([Source](https://github.com/cisco-ai-defense/skill-scanner)). Advisory only: it never blocks, because research bypassed it and a false positive would block with no override. It is also test first: run skill-scanner 2.3.3 and the in-house checks on 20 real skills and the published bypass samples, and keep the scanner only if it reports a true finding the in-house checks miss. If it does not, it is dropped. Its one known CVE (CVE-2026-26057) is fixed in 1.0.2. The vendor says a clean scan "does not guarantee that a skill is free of all threats", so a pass never replaces the human review.
7. `claude plugin validate` and `claude plugin details` from the pinned Claude Code CLI, for syntax and for always-on token cost ([Source](https://code.claude.com/docs/en/plugins/measure#measure-what-a-plugin-costs)).
8. Budget check (hard fail): the stacked total of skills, always-on description tokens and appended-instruction tokens across org, business unit and project must stay under a per-scope cap. A skill listing is cut at 1,536 characters ([Source](https://code.claude.com/docs/en/skills)).

Versions to pin for the runtime: `claude-agent-sdk` 0.2.199, which bundles Claude Code CLI 2.1.352; the floor is CLI 2.1.260, the highest fixed version among the vendor's advisories ([Source](https://github.com/anthropics/claude-code/security/advisories)). The current image pins 0.2.190.

### Delivering a release into the sandbox

Files and functions that change:

- `orch/runner.py`, `run_task`: before the sandbox starts, call a new `resolve_agent_config(session, task)` in a new module `orch/agent_config.py`. It returns the releases for the three scopes, builds one plugin folder per scope from the stored files, verifies each file's SHA-256 against `agent_asset_versions.files`, and writes the hashes to `tasks.agent_releases`.
- `src/sandbox/docker.py`, `DockerSandbox.start`: add `--tmpfs /opt/stagix-bundle:uid=0,gid=0,mode=0755,size=16m`. A new `copy_in_as_root` runs `docker exec --user 0 ... tar -x` into that path, so uid 1000 (the agent) can read but not write it. Whether root with all capabilities dropped can still write its own tmpfs here must be tested; the fallback is a read-only named volume per bundle hash. The bundle is never written to `/workspace`, so it cannot appear in the diff.
- `/task/config.json` gains `plugins` (paths), `skills` (exact names such as `proj:run-migrations`), `agents`, `instructions_append`, `effort`, and `expected_manifest`.
- `images/harness/run_task.py`: `setting_sources=[]`; `plugins=` from config; `skills=` from config; `tools` gains `"Skill"` and, when subagents exist, `"Agent"`; `agents=` built as `AgentDefinition` objects (programmatic agents win over filesystem ones with the same name); `strict_mcp_config=True` (Python spelling inferred from the documented `strictMcpConfig`; confirm against the SDK); env `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`. `INSTRUCTIONS` gets the approved text appended. The harness reads the SDK `system`/`init` message, which lists `skills`, `slash_commands`, `plugins` and `plugin_errors`, and writes it to `/task/out/init.json`.
- `orch/runner.py`, `collect_results`: compare `init.json` with `expected_manifest`. On any mismatch the task fails and the release is flagged. Because `/task/out` is agent-writable, this check catches mistakes, not a determined attacker; the real boundary is what is physically in the sandbox. The `skills` allowlist is a visibility control, not a security boundary: unlisted skill files stay readable through Read and Bash ([Source](https://code.claude.com/docs/en/agent-sdk/skills)).
- Sandbox image: bake a root-owned `managed-settings.json` (path inferred as `/etc/claude-code/managed-settings.json`, to be verified) with `strictPluginOnlyCustomization: true`, `allowManagedHooksOnly`, `allowManagedPermissionRulesOnly`, `allowManagedMcpServersOnly`, `disableSkillShellExecution`, `permissions.disableBypassPermissionsMode` and `requiredMinimumVersion`. Unverified: whether these locks also block SDK-supplied `plugins=[local]` entries and programmatic hook callbacks. This must be tested in the sandbox image before the file is relied on; if a lock blocks our own plugin, that key is dropped and the other controls carry the rule.

The harness itself lives in the shared base layer of Foundation 6 (or is copied in at start), not in each repo image, so a harness change is not a rebuild of every image (cross-cutting prerequisite 6 in the architecture note).

### Closing the repo `.claude` hole

In an SDK run there is no trust dialog. With the `project` source, the repo's `.claude/settings.json`, its `SessionStart` hooks and `.mcp.json` servers load automatically, and settings are reloaded mid-session ([Source](https://code.claude.com/docs/en/agent-sdk/secure-deployment), [Source](https://code.claude.com/docs/en/settings)). The agent holds Write, Edit and Bash, so it can plant such a file during a task; if it lands in the PR it steers every later task. Controls, each enforced by the platform:

1. `setting_sources=[]`. Nothing in the repo's `.claude` loads.
2. The harness reads the repo's `CLAUDE.md` itself, caps its size, strips invisible characters, and passes it as clearly marked untrusted project context. This applies when `project_repos.agent_config_policy` is `context_only`; with `ignore` it is not read.
3. A platform-owned programmatic `PreToolUse` hook denies Write, Edit and Bash aimed at `.claude/**`, `.mcp.json`, `CLAUDE.md`, `CLAUDE.local.md` and `/opt/stagix-bundle`. A hook `deny` outranks `allow` ([Source](https://code.claude.com/docs/en/agent-sdk/hooks)). Bash can be worded to slip past a path match, so this is a first line only.
4. In the scan stage after `collect_results` and before `commit_changes`, any diff path matching those names blocks the PR and raises an "agent configuration change" item that needs the same approval as a proposal.
5. Existing useful content in a repo's `.claude/skills` is brought in through an "import as proposal" button, so it goes through the same checks.

### Tool safety: pin every tool definition (List B item 15)

A tool's description is read by the model, so a server that quietly changes a description can steer the agent. Today the catalogue is code in four places (`CATALOG["tool"]`, `GATEWAY_TOOL_SERVERS`, harness `TOOL_NOTES`, `MCPGatewaySettings.servers`).

- `tool_servers`: `id`, `name`, `kind` ("gateway", "in_sandbox"), `url`, `pinned_ref` (container digest or package version, for example `@playwright/mcp@0.0.88`), `status`, `approved_by`, `approved_at`.
- `tool_definitions`: `id`, `server_id`, `tool_name`, `definition_hash` (SHA-256 over canonical JSON of name, description, input schema, output schema and annotations), `definition` (JSON as approved), `status` ("approved", "pending", "blocked"), `approved_by`, `approved_at`, `first_seen_at`.

The MCP gateway (`src/mcp_gateway/app.py`) fetches the approved set from a new `GET /internal/tool-catalogue`. On every `tools/list` response it hashes each tool. A match is passed through. A new or changed tool is removed from the list, its `tools/call` is refused, and a `pending` row raises a Tier C review item for an organisation admin, who sees the old and new definition side by side. The gateway allows the protocol handshake and housekeeping methods (`initialize`, `ping` and notifications) plus `tools/list` and `tools/call`. Everything else is refused and logged, which also closes defect 7 in the code review. (The first draft refused everything but the two tool methods, which would have broken the handshake.) The hash also covers the output schema and annotations, where a tool has them. The small in-house gateway is kept; Docker MCP Gateway is avoided per the verified notes. In-sandbox servers are pinned by image digest and checked against the `init` message.

### Measuring whether a change helped

Before release: each project has a fixed test set in `eval_cases`, drawn from past tasks (request, repo, `base_sha`) with the platform's own verification commands as the grader. Deterministic graders are preferred; a judge model adds cost and noise. Each case runs three times per arm (the agent is not deterministic), with the same pinned model and effort, as ordinary Stagix tasks of `kind = "eval"` under an eval service account with its own limit. They use the normal sandbox and gateways and open no PR. The first draft had a pass rule here ("no drop beyond noise"). It is removed: three runs per arm is a smoke test, not a measurement, and cannot separate a real change from noise. The reviewer sees raw pass counts per case and decides. For Tier A the eval is optional and informative; for Tier B the cases are required, and the result still informs the decision without blocking it. The baseline arm is reused while release, model and versions are unchanged, so it is not paid for twice. The proposal's own cases join the permanent set.

After release: every task carries `tasks.agent_releases`, so outcome figures can be grouped by bundle hash: verification pass on first attempt, PR merge rate, rework or revert rate, turns, cost, duration, and whether the skill was invoked when expected. `rollout_percent` (a random split between old and new) is not built in the first version: at 10 to 50 tasks a week per project a split never reaches a readable result (an estimate from the decision review), and it adds random assignment and a statistics rule. It can be added when a project has the volume.

The approved unit is (bundle hash, model, effort, SDK and CLI version). A change to any of them re-runs the test set for all active releases before the new combination is used.

### Rollback

The active release is a pointer. `POST /api/agent-releases/{scope}/{scope_id}/rollback` moves it to `previous_release_id`, needs no re-review, is open to the reviewer role at that scope, takes effect on the next task, and is written to the audit table. Automatic rollback fires only on an `init` mismatch. Automatic rollback on a falling pass rate is dropped from the first version, for the same reason as the percentage rollout: the numbers are too small to trust. Manual rollback stays one click.

### Rejected

- Using the repo as the governance store. A merge to `.claude/` reviewed as ordinary code skips the capability diff and tiers, and the agent can write there.
- Public skill marketplaces. Research found large shares of malicious skills (search summaries, pages not opened) and scanners are bypassable; curate internally.
- Snyk agent-scan (Apache-2.0, v0.7.4). It needs a `SNYK_TOKEN`, has a daily limit, and sends data to a vendor backend ([Source](https://github.com/snyk/agent-scan)).
- Anthropic's hosted skill scanning and Plugins API. Enterprise hosted plan only, not self-hostable.
- `claude plugin eval` as the main gate. It is free and fits the method, but whether it works through a self-hosted model gateway is unconfirmed, and it uses its own OS sandbox, not ours. It stays an optional local tool for authors.
- Developer-proposed shell hooks. Arbitrary code that runs before any model turn; not offered.
- Signing bundles. The store is internal; content hashes plus an append-only audit log give the same tamper evidence.

### Build steps

1. Close the hole: `setting_sources=[]`, the env flags, `CLAUDE.md` as context, the `PreToolUse` deny hook, the diff path rule. Done when a repo with a planted `SessionStart` hook and `.mcp.json` runs a task and neither loads, and a diff touching `.claude/` is blocked.
2. Upgrade SDK to 0.2.199 and move the harness out of repo images. Done when a harness change needs no image rebuild.
3. Tables, proposal API, UI page (`js/pages-agent.js`). Done when a member can submit and a manager can decide, and self-approval is refused in a test.
4. Automatic checks. Done when each Trail of Bits trick (padding, `.pyc`, hidden file, `.docx`) and a zero-width character sample is refused.
5. Managed settings test. It runs before release delivery is built, because delivery depends on the answer. Done when each key's effect on SDK plugins and hooks is written down from a real run.
6. Releases and delivery. Done when a task runs an approved Markdown skill, `tasks.agent_releases` holds the hash, and the agent cannot write to the bundle path.
7. Tool catalogue table and definition pinning. Done when a changed upstream description hides the tool and raises a review item, the handshake (`initialize`, `ping` and notifications) still works, and a `resources/list` call is refused and logged.
8. Eval set, runs, manual rollback. Done when a deliberately harmful instruction shows a drop in the pass counts that the reviewer sees, a release with an `init` mismatch is rolled back automatically, and a manual rollback changes the hash on the next task.

### Open questions

- May all project members read proposal content, or only author and reviewers? This design shows it to the author, the reviewers and the Project Manager, and shows counts only above the project.
- Does the organisation want the optional second approver switched on for Tier B? It is off by default, so a project with one technical person is no longer blocked.
- Is the repo's `CLAUDE.md` kept as untrusted context by default, or ignored?
- How many eval cases can a small project afford per proposal, given each is three paid runs per arm?

### How this follows the principles

A lower scope can add only inside what its parent allows and can only lower caps (1). Anything more, including every proposal, is a request to the level above (2). Eval and outcome numbers roll up by bundle hash, while proposal content and eval transcripts stay with the author, reviewers and Project Manager (3). Nothing depends on telling the agent to behave: loading is controlled by `setting_sources=[]`, a root-owned bundle, managed settings, the gateway hash check and the PR path rule (4). The `init` report, the diff and the returned bundle are treated as hostile and only compared against stored hashes (5). Each lever is a plug with one delivery path, so a new asset kind is a new row type, not a new mechanism (6).

## BA work inside the app: from a rough need to a traceable pull request

*Roadmap: Phase 5, after agent optimisations. Covers List A item 1.*

### What this adds

Today a member must already know what they want built. This section adds a business-analyst (BA) agent. It turns a rough need, an uploaded document or a board item into requirements, user stories, acceptance criteria and work items. A person approves them. Only then do they become coding tasks. Every pull request can be traced back to the requirement it serves.

Three ideas shape the design. The agent only reads and proposes. People confirm at two gates (by default the requester; a second person where it matters). Platform code, not the model, writes anything outside the sandbox.

The artifact shapes are borrowed from open spec-driven frameworks, not their tooling. Spec Kit, OpenSpec and BMAD-METHOD are all MIT and are Markdown templates plus prompts ([Source](https://github.com/github/spec-kit), [Source](https://github.com/Fission-AI/OpenSpec), [Source](https://github.com/bmad-code-org/BMAD-METHOD)). The one measured comparison found (vendor-run, single team, treat with care) showed spec arms about 30 points above no-spec on feature tickets and no gain on bug fixes and refactors ([Source](https://uvik.net/?p=7598)). So spec depth must scale with the work.

### How a BA session runs

**It is a task type in the same sealed sandbox.** The column `tasks.kind` (shared with the other sections; the full list is in Foundation 2) takes `code` by default, and this section uses `analysis` and `verify`. Each BA round is one `tasks` row with `kind = 'analysis'`. This reuses the queue (`orch/worker.py`), the task token, the money reservation and `committed()` in `orch/org.py` without change. Cost rolls up the chain exactly as for coding tasks.

**The repo is read-only in effect.** `run_task` in `orch/runner.py` branches on `task.kind`. For `analysis` it still clones on the host and copies the tree into `/workspace`, so the agent can do impact analysis (which files a change will touch). It then skips the workspace copy-out, `commit_changes`, the push and `open_draft_pr`. Nothing the agent does to `/workspace` can leave the sandbox. **A session may have no repo.** The owner asked for "BA work", not only impact analysis, and requirements for a new product, or for a project with no repo connected yet, need no code. So `tasks.repo` becomes nullable for `kind = 'analysis'` (it stays required for every other kind, enforced by a check), and `ba_sessions.repo_id` may be empty. The analysis task then skips the clone and the impact analysis, `/workspace` is empty, and `expected_files` is empty. Analysis already skips commit and push, so the cost is one nullable column and its null checks.

**Tools.** The harness (`images/harness/run_task.py`) reads a new `mode` field from `/task/config.json`. In `analysis` mode `TOOLS` is `Read, Glob, Grep` plus `Write` limited to `/task/out/artifacts/`. `Bash` and `Edit` are off. `WebSearch` and `WebFetch` stay off. Playwright is off. Context7 is off by default, because its service receives the agent's questions. The limit on `Write` is not trusted to the agent: the platform ignores every returned file except the named output files.

**Output is data, not prose.** The primary route is the SDK's documented structured output: the spec is returned through `output_format`, with a JSON Schema (draft-07) made from the Pydantic model, so the SDK re-prompts on a mismatch and a bad answer no longer costs a whole paid round. The exact option name and its behaviour are to be confirmed against the pinned SDK before this is relied on; the file route below is the fallback. The server-side schema check is kept in both cases, because anything from the sandbox is untrusted. In the file route the agent must write three JSON files: `spec.json` (requirements, stories, criteria, work items, assumptions, open questions, affected files, a confidence score per work item), `questions.json` (up to 4 questions per round; each may offer 2 to 4 options, and a free-text answer is always allowed) and `notes.md`. The orchestrator reads them through the existing `copy_out("/task/out")` and `safe_extract`, validates them against a strict schema (a Pydantic model: types, lengths, id formats, counts), and stores rows. A file that fails the schema fails the round. The `/task` scratch space is 64 MB today, which is enough for JSON.

**A session spans many rounds and waits on people.** The Agent SDK can pause for a person through its `AskUserQuestion` tool ([Source](https://code.claude.com/docs/en/agent-sdk/user-input)), but that keeps a container alive while someone is at lunch. The session state lives in Postgres instead. A round ends, the sandbox is destroyed, the token dies. When the requester answers, the orchestrator queues a new round into a fresh sandbox, with the current `spec.json`, the answers and the converted sources in `/task/input/`. The round resumes the same SDK session from the session store that telemetry builds, so the agent has the full conversation and does not start cold or re-read the repo. The requester may pick an option, answer in free text, or send an instruction such as "split story 2" or "revise this". The first draft allowed three rounds of multiple-choice questions only; the decision review called that a form, not analysis work. A session is now capped by money (the session's money limit) and by a round count, both configurable per project; the default round cap is 10. To be tested: a round returns in under two minutes. Any point still unanswered must be written as an assumption or an open question, never guessed.

**Model.** The session uses the model open to the requester, chosen the same way as in `create_task`. The quality check and the criterion check (below) run as separate rounds, and should use a different model from the drafting round where the project has one open. Which model drafts best is not known; it must be measured.

**Three depths.** `bugfix` writes only current, expected and unchanged behaviour, with one gate. `quick` writes one story with one gate. `full` uses both gates. The requester picks; the Project Manager can force `full` per project.

### Data model

All new tables hold content. They are read through one new predicate, `_sees_spec` (session owner, Project Manager, named approver), and blanked for others by the same pattern as `_present` in `orch/api.py`.

| Table | Key columns |
|---|---|
| `ba_sessions` | `id`, `project_id` FK, `repo_id` FK (may be empty), `sdk_session_id`, `max_cost_usd`, `created_by`, `title`, `depth` (bugfix/quick/full), `status` (drafting, waiting_answers, in_review_requirements, in_review_breakdown, approved, published, rejected, closed), `current_version`, `rounds_used`, `max_rounds`, `created_at` |
| `ba_sources` | `id`, `session_id` FK, `kind` (typed, document, github_issue, board_item), `name`, `external_ref`, `sha256`, `converted_path`, `converter`, `converter_version`, `screen_flags` JSON, `sensitive` bool |
| `ba_questions` | `id`, `session_id`, `round`, `text`, `options` JSON (may be empty), `answer` (an option or free text), `answered_by`, `answered_at` |
| `spec_versions` | `id`, `session_id`, `version`, `content` JSONB (the validated `spec.json`), `sha256`, `task_id` (the round that produced it), `edited_by`, `created_at`. Rows are never updated. |
| `requirements` | `id`, `session_id`, `version`, `key` (`REQ-3`), `text`, `kind` (functional, limit, rule), `change` (added, modified, removed), `source_id` FK `ba_sources`, `source_locator` (page or line), `quality` JSON |
| `stories` | `id`, `session_id`, `version`, `key` (`ST-2`), `title`, `as_a`, `i_want`, `so_that`, `out_of_scope` JSON, `must_not_change` JSON, `assumptions` JSON, `invest` JSON |
| `acceptance_criteria` | `id`, `story_id` FK, `key` (`AC-2.1`), `form` (ears, gwt), `text`, `flags` JSON (unambiguous, verifiable, singular, each with a reason) |
| `work_items` | `id`, `session_id`, `version`, `key` (`WI-4`), `title`, `prompt` (editable), `expected_files` JSON, `test_scenarios` JSON, `wave`, `depends_on` JSON, `confidence`, `status` (proposed, approved, queued, in_progress, pr_open, merged, dropped), `task_id` FK `tasks`, `external_ref` |
| `criterion_requirements` | `criterion_id` FK `acceptance_criteria`, `requirement_id` FK `requirements`; unique on the pair. The one link that no foreign key held |
| `trace_view` (a SQL view, not a table) | Built over existing foreign keys: `requirements.source_id`, `criterion_requirements`, `acceptance_criteria.story_id`, `work_items.task_id`, `tasks.work_item_id`, `pull_requests.task_id`, `criterion_results` |
| `spec_approvals` | `id`, `session_id`, `version`, `sha256`, `gate` (requirements, breakdown, publish), `decided_by`, `decision` (approved, changes_requested, rejected), `note`, `decided_at` |
| `criterion_results` | `id`, `task_id`, `criterion_id`, `result` (pass, fail, cannot_tell), `evidence` (file and test name), `checked_by_task_id` |

Changed tables: `tasks` gains `kind`, `ba_session_id`, `work_item_id` (pull request number and head commit live in `pull_requests`); `tasks.source` gains the value `spec`. `memberships` gains `spec_approver` (bool), set by the Project Manager. `projects` gains `spec_approval` (`requester` by default, or `approver`) and `spec_in_repo` (bool).

Acceptance criteria use EARS for rules ("WHEN something happens, THE SYSTEM SHALL do something") and Given/When/Then for scenarios ([Source](https://kiro.dev/docs/specs/)). The `change` column carries OpenSpec's added, modified and removed markers, so a later change to an approved spec is a small delta.

### Approval flow

1. A member opens a session on a project and, where there is one, a repo. They type the need, upload documents, or pick a GitHub issue or board item.
2. The orchestrator checks membership, model access and money, as `create_task` does. Sources are converted and screened (see below).
3. Round 1 runs. The agent returns a draft and questions. Status becomes `waiting_answers`.
4. The requester answers in the web page, by option or in free text. A new round runs and resumes the same SDK session. This repeats up to `max_rounds` or the session's money limit, whichever comes first.
5. The platform runs a quality round on a different model call. It scores each story against INVEST and each criterion as unambiguous, verifiable and singular, with a one-line reason. Research finds such judging workable when the criteria are explicit ([Source](https://arxiv.org/pdf/2602.08887)). The platform also runs fixed checks in plain code: every requirement has a criterion, every criterion has a work item and a test scenario, no work item lacks a requirement, no open question is left.
6. **Gate 1, requirements.** The person confirming (by default the requester) sees requirements, stories, criteria, assumptions, source references and the quality flags. They approve, edit (which creates a new `spec_versions` row with `edited_by`), or send back with a note.
7. **Gate 2, breakdown.** The person confirming sees the work items and the exact prompt text each coding task will receive. They can edit, reorder or drop items. Approval records the `sha256` of the version, so what was approved is what runs.
8. **Publish.** Approved work items become coding tasks (next part). Writing items to an outside board is a separate `publish` approval, and that one always needs a second person.
9. **Export.** An approved spec version can be exported as Word (`.docx`, through python-docx 1.2.0, MIT, already picked for the converter) and as PDF through the browser's print view. The file carries the version, hash, approver and date. Export is platform code, uses `_sees_spec`, and is logged in `content_reads`. Without it analysts would copy and paste out of the app.

**Who confirms.** By default the requester confirms the requirements and the breakdown themselves, for tasks paid from their own limit. The reason: today a member starts a coding task with no approval at all, and every pull request is still reviewed by a person. Requiring a second person before the same member starts tasks from a spec they refined would be stricter than the product is today, and it would deadlock a one-person project. The owner asked for approval on agent optimisations, not on BA output. A second person (the Project Manager, or a member the Project Manager has marked `spec_approver`) is required in two cases: always for `publish` to an outside board, and for "before coding tasks start" where the Project Manager sets the per-project setting `spec_approval = approver`. Where a second person is required, the requester cannot be that person; this reuses the rule in `_can_decide` in `orch/org_api.py`. Gates are enforced in the endpoints, not in the agent's instructions. Any edit after approval makes a new version and clears the approval.

### From approved items to coding tasks

Changes to existing code:

- **`orch/api.py`:** the body of `create_task` (lines 153 to 223) is extracted into `enqueue_task(session, settings, actor, project, repo, source, text, ...)`. The HTTP handler calls it. So does the new `start_work_item` endpoint. A new `source == "spec"` branch sets `tasks.work_item_id` and builds `tasks.request` with `render_work_item(work_item)`.
- **`render_work_item` (new, `orch/specs.py`):** produces a self-contained request: title, the owned criteria with ids and full text, the must-not-change list, expected files, test scenarios, and the rule "name the criterion id each test covers". Items must be self-contained because coding agents handle cross-item dependencies poorly ([Source](https://learn.microsoft.com/en-us/azure/devops/boards/github/work-item-integration-github-copilot)).
- **`orch/runner.py`:** the `kind` branch described above. For `code` tasks with a `work_item_id`, the runner writes the approved spec to `specs/<session key>/spec.md` in `work/tree` before `commit_changes`, so the spec is versioned with the code. This is a per-project setting (`spec_in_repo`), off by default for client repos, because spec text, assumptions and source references would otherwise be visible to everyone with repo access; with it off, the pull request body keeps keys only. The pull request number and head commit are stored in `pull_requests`, and the task's `work_item_id` is set; these foreign keys are the trace, so no separate link rows are written.
- **`orch/pull_request.py`:** `pr_body` gains a "Traceability" block listing the work item, requirement and criterion keys. It is built by the platform from the database, not from the agent's summary.
- **`src/github_app.py`:** reuses the pull-request state method added for the outcome poller (telemetry section), so a dependent wave can wait for its predecessor to merge.

The member who presses "Start" is the task's `created_by` and pays from their own limit, through the unchanged `levels_for` check. Wave 1 items can start at once. A later wave starts only when its `depends_on` items are `merged`. Later waves use the pull-request poller built in the telemetry section (Phase 2).

**Checking the result.** After a coding task succeeds, the platform queues a `verify` task. It runs in a fresh read-only sandbox with the diff, the test output and the criteria. It returns pass, fail or cannot-tell for each criterion, with evidence. Rows go to `criterion_results` and a table is added to the pull request. It must be a different run from the one that wrote the code. Its accuracy is unproven; it informs the reviewer and blocks nothing. It is test first, because it doubles the runs for an unproven signal: the verify task stays only if it agrees with a person on at least 90% of 20 criteria. Otherwise it is not built, and criterion results come from tests named with criterion ids, reported from the existing verification step. It is off for `bugfix` and `quick` in either case.

**If the spec was wrong.** The coding agent cannot edit the spec. A change is a new delta in the session and needs approval again.

### How traceability is stored and shown

The chain is ids, not prose: source, requirement, criterion, work item, task, pull request, test. The first draft stored each hop as a row in a free-form `trace_links` table. That duplicated links already held as foreign keys, had no referential integrity, and could disagree with them. Now traceability is a SQL view (`trace_view`) over the existing foreign keys, plus one real join table, `criterion_requirements`, for the one link no column held: criterion to requirement. Test links come from `criterion_results.evidence`. This scheme is our own inference; no published source validates one for agent pull requests.

A new page `#/specs/<id>` (new module `js/pages-specs.js`, nav entry and route in `js/app.js`) shows a matrix: one row per criterion, with its requirement, source reference, work item, task status, pull request link and check result. Gaps show as empty cells. A functional requirements document is rendered as a view over these rows, so the document and the work items cannot disagree. People above the Project Manager see counts only.

### Parsing documents

Today the raw upload is copied into `/task/input/` and the agent reads it. That changes: conversion happens outside the agent's sandbox, in its own throwaway container.

- **Converter container:** the same hardened `docker run` flags as `DockerSandbox.start`, plus `--network none`, no secrets, 1 GB memory, 60 seconds, output capped at 2 MB of Markdown.
- **PDF:** pypdf, BSD-style licence, pin 7.4.1. It had 83 advisories in 2026, nearly all memory or infinite-loop faults, and the earlier floor of 6.20.0 is wrong ([Source](https://github.com/py-pdf/pypdf/security/advisories)). Hence the memory and time limits.
- **Word:** python-docx, MIT, pin 1.2.0, no advisories found ([Source](https://pypi.org/pypi/python-docx/json)).
- **Complex layouts (tables, scans):** Docling, MIT, pin 2.159.1, floor 2.154.0. The earlier floor of 2.131.0 is wrong, and limiting it to PDF and Word backends does not avoid the later faults ([Source](https://github.com/docling-project/docling/security/advisories)). It is optional and off by default because it is large and its pinned version goes stale within weeks. That default is test first: pypdf loses tables and columns, which is where requirement documents keep their content. Convert 10 real requirement documents with pypdf, with Docling and by letting the model read the file directly, and count lost table cells. If pypdf loses more than 5% of table cells, Docling is on by default. Spreadsheet input (`.xlsx`, through openpyxl, MIT) is added in either case.

Meeting transcripts enter as uploaded text files. The original file is kept under the session folder and is never sent to the repo or a board; specs refer to it by id.

### Screening input for hidden instructions

Documents, issues, board items and comments can carry text aimed at the agent. A hidden HTML comment is invisible in a web page yet returned by an API. Screening runs in plain code after conversion:

1. Strip HTML comments, zero-width and bidirectional control characters, document metadata, tracked changes and speaker notes.
2. Flag instruction-like phrases, URLs, long encoded strings and token-shaped strings (for example text starting `eyJ`). Flags are stored in `ba_sources.screen_flags` and shown to the requester and approver. A flag warns; it does not block, because such a filter can be fooled.
3. Wrap each source in a marked block that says it is data, not instructions.
4. Run the same checks, plus a secrets and personal-data check, on the approved spec before it becomes task prompts, repo files or board items.

The real protection is structure. The BA sandbox has no internet, no write tools and no credentials. The only ways out are the produced documents and the board writes, and both pass a human gate that shows the exact text.

**Trackers.** Reads go through a small in-house read-only tool set on the existing MCP gateway (get item, query items, linked items), with the token held in the gateway and scoped to one project. Writes are never a model tool: after the `publish` approval, platform code calls the tracker with create-only rights, a cap of 25 items per approval, and the session id on each item so a batch can be reverted. The community `mcp-atlassian` server (MIT, floor 0.24.9, latest 0.24.10) had 74 advisories in 2026 and is a runner-up only, on stdio transport ([Source](https://github.com/sooperset/mcp-atlassian/security/advisories)). Microsoft's `azure-devops-mcp` (MIT, v2.11.1) marks its text as untrusted; a specific reported injection flaw in it is unconfirmed ([Source](https://github.com/microsoft/azure-devops-mcp)).

### Privacy: content and numbers

- **Numbers:** each round is a `tasks` row, so cost, time and counts roll up with no new code. New numbers also roll up: sessions, rounds, approved-as-is rate, time to approval, criterion pass rate, merge rate of spec-born tasks against tasks without a spec.
- **Content:** session title, sources, questions, spec text and work-item prompts are visible to the session owner, the Project Manager and a named approver. A member who starts a work item sees that item's text, as owner of the new task. Other members and everyone above the Project Manager see none of it, titles included.
- **Model provider:** converted text goes to the provider through the LLM gateway. A client document is sent to the model only when the requester opts in for that BA session (owner decision, 18 December 2026); the choice and who made it are recorded. Work items must then hold every detail a coding task needs, and the coding task receives the work item, never the original document. Client repos keep the existing consent rule in `project_repos`. No redaction tool was evaluated, so none is chosen.

### Rejected

- **Running Spec Kit, BMAD or OpenSpec tooling in the sandbox.** They add Node packages and third-party prompt files. The platform already owns the queue, sandbox and review. Their shapes are copied.
- **Kiro, Tessl, Devin, Atlassian Rovo.** Commercial or cloud-only. Ideas only.
- **Tracker write tools for the model.** This is the path used in the published tracker injection demonstrations ([Source](https://www.catonetworks.com/blog/cato-ctrl-poc-attack-targeting-atlassians-mcp/)).
- **Docker MCP Gateway.** Archived upstream; avoid ([Source](https://github.com/docker/mcp-gateway)).
- **A document-conversion MCP server inside the sandbox.** Conversion is platform work on hostile files and belongs in its own container.
- **A live paused container per session.** Wrong cost model, and lost on an orchestrator restart.
- **Reusing the `requests` table for approvals.** `kind` is String(10) and there is no content or version column.
- **Spec only in the repo, or only in the database.** The database is the record and holds approvals; the repo copy travels with the code where the project allows it.
- **A free-form `trace_links` table.** Replaced by a view over foreign keys plus one join table (see traceability).
- **A fixed three rounds of multiple-choice questions.** Replaced by a resumed session with free-text replies, capped by money and rounds.

### Build steps

1. **Schema.** One Alembic migration for the new tables and columns. Done: migration applies on a copy of the live database; old tasks read as `kind = 'code'`.
2. **`enqueue_task`.** Extract it and move the pre-`try` setup in `run_task` inside the `try`. Done: all existing tests pass; a test proves a task whose repo was disconnected ends `failed`, not stuck `running`.
3. **Analysis mode.** `kind` branch in `run_task`, `mode` in the harness, the spec through `output_format` with schema validation on the server. Done: a live check shows a file written to `/workspace` in an analysis task never reaches the host and no branch is pushed; an analysis task with no repo runs and a `code` task with no repo is refused.
4. **Converter and screening.** Done: a PDF built to exhaust memory is killed by the limits; a document with a hidden comment yields a flag and the comment is absent from the converted text.
5. **Sessions, questions, rounds and the Specs page.** Done: a session survives an orchestrator restart between rounds; a second round resumes the same SDK session and answers a free-text reply without re-reading the sources; a session stops at its money limit.
6. **Quality round and both gates.** Done: tests prove that by default the requester can confirm both gates, that with `spec_approval = approver` the requester cannot, that `publish` always needs a second person, that an edit clears approval, and that a non-approved version cannot start a task.
7. **Hand-off, traceability and export.** Done: one approved spec yields two tasks; each pull request body lists its criterion keys; the matrix shows every hop; a `.docx` export opens in Word with the version, hash and approver on it, and the export is in `content_reads`.
8. **Verify task (only if its test passes).** Done: `criterion_results` rows exist for a real pull request, a person has compared 20 of them by hand, and agreement is 90% or better; below that, the task is not kept.
9. **Board read and publish.** After the board source plug exists (Phase 6b).

### Open questions

- Should all project members read approved specs, where `spec_in_repo` puts them in the repo anyway?
- Is ten rounds the right default cap, next to the money limit? No evidence was found.
- Decided (owner, 18 December 2026): opt-in per BA session; the ticket holds every detail needed. See "Owner decisions".

### How this follows the principles

(1) A session can only use the model, tools and money its requester was given, and analysis mode narrows the tools further. (2) Anything more, such as publishing to a board, using a sensitive document, or (where the project requires it) approving a spec, is a request to the Project Manager. (3) Cost and counts roll up through ordinary `tasks` rows; spec text stays with the owner, the Project Manager and a named approver. (4) Read-only work, the gates, the schema, the trace block and board writes are enforced by platform code. (5) Everything from the sandbox is parsed against a strict schema, screened and shown to a person before it has any effect. (6) Typed text, documents, issues and board items all become `ba_sources` rows, and an approved work item is one more task source, `spec`.

## Meeting people where they work: boards, chat, notifications, and more hosts

*Roadmap: Phase 6b; the in-app inbox is built in Phase 1b and email delivery in Phase 2b. Covers List B items 10 and 16.*

Today Stagix takes work from three places (a typed request, a GitHub issue, an uploaded document), pushes to one git host (GitHub) and tells nobody when a task ends. This section adds Azure DevOps and Jira as sources of work, Azure Repos as a second git host, tasks started by a tag on a board, status written back to the work item, and notifications. All of it is platform code in the orchestrator. Nothing here is given to the agent as a tool.

### What exists and what must be pulled apart first

- The source plug today is an `if` branch in `create_task` (`src/stagix/orchestrator/api.py:175-198`), with `tasks.source` (String(30)) and the GitHub-only column `tasks.issue_number`. The only fetcher is `GitHubApp.issue_text` (`src/stagix/github_app.py:78-85`).
- The git host is hard-wired: `GitHubApp` has `repo_access`, `issue_text`, `bot_identity` and `open_draft_pr` (`src/stagix/github_app.py:59-105`); `run_task` builds the clone URL `https://github.com/<repo>.git` itself (`orchestrator/runner.py:218-223`); `pr_body` writes `Closes #n` (`orchestrator/pull_request.py:31-32`).
- No machine can call Stagix. The only sign-in is the browser cookie. All ports bind to `127.0.0.1` (`compose.yaml`), so no webhook can reach it without a deployment change.
- There is no notification code and no contact field on `accounts`.

Three small refactors come first. They are shared with other sections:

1. Extract the body of `create_task` into a function `enqueue_task(session, settings, actor, project, repo, source, text, source_ref, ...)`, so code other than a browser form can start a task.
2. Add `accounts.kind` (`person` or `service`). A service account has no password and cannot sign in.
3. Inject the git host and sandbox into `run_task` instead of building `GitHubApp` inline (`runner.py:197,216`).

### Two interfaces: a work source and a git host

A "plug" here means a Python class behind a small interface (a `Protocol`), chosen by a `kind` string stored on a connection row. New folder `src/stagix/sources/` and `src/stagix/githosts/`.

**`WorkSource`** (files `sources/base.py`, `sources/github_issue.py`, `sources/azure_boards.py`, `sources/jira.py`). A new plug must implement:

| Method | What it does |
|---|---|
| `fetch(ref) -> WorkItem` | Returns title, body as cleaned plain text, type, state, tags, external id, web URL, revision number, and the comments allowed in. |
| `changes_since(cursor) -> list[ItemRef], cursor` | Polling: items changed since the last check. |
| `verify_webhook(headers, raw_body) -> ItemRef or None` | Checks the delivery is genuine and returns only ids. |
| `last_actor(ref, field) -> ExternalIdentity` | Who made the triggering change, read from revision history with the platform's own token. |
| `write_status(ref, status, text, pr_url)` | Comment, tag swap and link on the work item. |
| `discover(project)` | Work item types, states and fields for that board, cached per connection. |

The existing GitHub issue code moves behind the same interface, so `create_task` calls `source.fetch(ref)` for every kind.

**`GitHost`** (files `githosts/base.py`, `githosts/github.py` moved from `github_app.py`, `githosts/azure_repos.py`):

| Method | Extracted from |
|---|---|
| `repo_access(repo) -> RepoAccess(clone_url, auth_header, default_branch, expires_at)` | `GitHubApp.repo_access`; the clone URL now comes from the host, not from `runner.py`. |
| `bot_identity() -> (name, email)` | `GitHubApp.bot_identity` |
| `open_draft_pr(repo, branch, base, title, body, work_item_refs) -> PullRequest(number, url)` | `GitHubApp.open_draft_pr` |
| `closing_text(source_ref) -> str` | the `Closes #n` line in `pr_body` |
| `ci_paths() -> list[str]` | new: paths that define CI on this host |

`run_task` asks `project_repos.host` which class to use. The host git safety settings (`GIT_ENV`, `GIT_SAFE`) and the `http.extraheader` token passing stay exactly as they are.

### Azure DevOps

**Identity.** Use a Microsoft Entra service principal (an application identity, not a person) added as a user of the Azure DevOps organisation. It gets short-lived bearer tokens of about one hour and is Microsoft's recommended replacement for personal access tokens (PATs) ([Source](https://learn.microsoft.com/en-us/azure/devops/integrate/get-started/authentication/service-principal-managed-identity?view=azure-devops)). Global PATs stop working on 27 January 2027 ([Source](https://devblogs.microsoft.com/devops/reduce-pat-usage-in-azure-devops-2026-refresh/)).

- Credential: a certificate, which Microsoft prefers over a client secret. It is stored like the GitHub App key: a file under `~/.config/stagix/` mounted only into the orchestrator. The `connections` row stores the file name, never the secret.
- Token: the orchestrator requests a token for scope `https://app.vssps.visualstudio.com/.default` and sends it as `Authorization: Bearer`, with `api-version=7.1`. The token request is a signed client assertion; build it with PyJWT (already a dependency, MIT, pin 2.15.0 or later, explicit `algorithms` list) and `httpx2`. The runner-up is the `azure-identity` package (MIT by prior knowledge, not re-verified).
- Important difference from GitHub: the Entra token cannot be narrowed to one repo. It carries every right the identity has. Scoping is done in Azure DevOps itself: a project group such as "Coding Agents" that holds only the service principal, with Allow on the named repos (read, contribute, create branch, contribute to pull requests) and no membership of Contributors or Project Administrators. The permission names are from prior knowledge and not re-verified. Rule: one service principal per Stagix project, so a leak in one project cannot reach another.
- Second implementation: `PatCredential`, for Azure DevOps Server (on-premises), where Entra sign-in is not available. Both sit behind one `AdoCredential` interface.

**Cost.** Service hooks are free. A Stakeholder-level identity is free but has no access to Azure Repos, so it can only serve Boards. Repos access needs the Basic access level. Basic is free for the first five users (seat count and price not re-verified), and each application identity "consumes a license in every organization where it's assigned a paid access level" ([Source](https://learn.microsoft.com/azure/devops/organizations/billing/buy-basic-access-add-users)). The notes could not confirm whether a service principal may use one of the five free seats. This is the one possible licence cost in this section: one Basic seat per service principal per organisation. It needs a real test on the target organisation before it is relied on.

**Reading a work item.** `fetch` reads the item with the platform token, takes title, description, acceptance criteria, repro steps, state, tags, area path and revision, then cleans it: HTML is reduced to visible text; HTML comments, hidden elements and data URIs are removed; only comments written by allow-listed people are kept; attachments are off by default and URLs in the text are never followed. The cleaned text is stored in `tasks.request`, so the task owner sees exactly what the model saw. Types, states and required fields differ per process (Agile, Scrum, CMMI, Basic), so `discover` reads them at connection time. The get, batch and comments endpoint details are from prior knowledge; the update and WIQL (the Boards query language) endpoints are verified ([Source](https://learn.microsoft.com/en-us/rest/api/azure/devops/wit/work-items/update?view=azure-devops-rest-7.1)).

**Azure Repos as a git host.** `AzureRepos.repo_access` returns clone URL `https://dev.azure.com/{org}/{project}/_git/{repo}` and the header `Authorization: Bearer <token>` for the existing `http.extraheader` path. Microsoft shows this header form for pipeline tokens; that a service principal token is accepted the same way is an inference to test. `open_draft_pr` is `POST .../_apis/git/repositories/{repositoryId}/pullrequests?api-version=7.1` with `sourceRefName`, `targetRefName`, `title`, `description`, `"isDraft": true` and `workItemRefs` set to the source work item ([Source](https://learn.microsoft.com/en-us/rest/api/azure/devops/git/pull-requests/create?view=azure-devops-rest-7.1)). Stagix never sets auto-complete. A person publishes and completes the pull request.

**Pipelines.** A branch pushed by the agent is a same-repo branch, so fork protections do not apply and build validation runs pipeline YAML that the branch can change. Two controls:

- Platform side, enforced in the scan stage before commit: a diff that touches `GitHost.ci_paths()` (`azure-pipelines*.yml`, pipeline templates, `.github/workflows/**`) is blocked or needs human approval.
- Customer side, a checklist shown when a repo is connected: no "open access" on protected resources, a branch-control check on production service connections and variable groups, both job-scope limits on, and no bypass, force push or "Edit policies" right for the agent group ([Source](https://learn.microsoft.com/en-us/azure/devops/pipelines/security/resources?view=azure-devops)).

### Jira

- Identity: an Atlassian service account added only to the target projects. Up to five service accounts per organisation are free ([Source](https://support.atlassian.com/user-management/docs/manage-api-tokens-for-service-accounts/)). Whether a service account uses a paid Jira seat when given product access is not verified.
- Credential: OAuth 2.0 client credentials, giving a token of about 60 minutes (seen only on a translated page; confirm). Fallback: a scoped API token with an expiry. Scopes `read:jira-work` and `write:jira-work`. All calls go to `https://api.atlassian.com/ex/jira/{cloudId}/rest/api/3/...`.
- Webhook: an admin-registered webhook with a secret. Deliveries carry `X-Hub-Signature: sha256=<HMAC of raw body>`; check it in constant time and remove duplicates by `X-Atlassian-Webhook-Identifier` ([Source](https://developer.atlassian.com/cloud/jira/platform/webhooks/)).
- Write-back: a comment, a remote link to the pull request, and an optional transition. Transition ids differ per workflow and are read per issue. These endpoint details are from prior knowledge.
- Jira Data Center: a second, token-based adapter later. Its details were not read from primary pages.

### Webhooks or polling

Polling is the base, because Stagix is not reachable from outside today. Webhooks are an optional speed-up for deployments that publish one HTTPS route.

1. A poll loop next to `run_worker` (`orchestrator/worker.py`) calls `changes_since` for each connection every two minutes. For Azure DevOps this is a WIQL query on `System.ChangedDate` plus a batch read. It backs off on `Retry-After`; the limit is 200 TSTU (Azure DevOps throughput units) per identity per sliding five minutes ([Source](https://learn.microsoft.com/en-us/azure/devops/integrate/concepts/rate-limits?view=azure-devops)).
2. Optional route `POST /hooks/{connection_id}` in a new `orchestrator/hooks.py`. Azure DevOps service hooks are not signed; the only built-in check is basic-auth credentials or a custom header. So each subscription gets its own random secret of 32 bytes or more, compared with `hmac.compare_digest`, and is set to send "Minimal" resource details.
3. In both cases the payload is only a hint. Stagix takes the id, writes a `source_events` row (unique on the external event id), returns 200 at once, and re-reads the item with its own token before acting.
4. The route never answers 4xx or 500 for an event it does not care about. Azure DevOps puts a failing subscription on probation and events during probation are lost ([Source](https://learn.microsoft.com/en-us/azure/devops/service-hooks/troubleshoot?view=azure-devops)). During planned maintenance it answers 503, which is retried quickly. The poll loop stays on as the safety net.

The MCP gateway is not involved. Microsoft's remote Azure DevOps MCP server uses delegated user sign-in, so it does not fit an unattended identity.

### Tasks started from the board without a person at the keyboard

A Project Manager creates a trigger rule on a connection: a reserved tag (default `agent:ready`), allowed work item types, allowed states, a map from area path (or Jira project) to one connected repo, and who may trigger. Flow:

1. A change arrives by poll or webhook and is stored in `source_events`.
2. Stagix re-reads the item and its revision history. It takes the person who added the tag from the revision (`System.ChangedBy`), never from the webhook body. A tag alone proves nothing, because anyone who can edit the item can add it.
3. Gate, all enforced in code: type, state and area path match the rule; the actor maps to a Stagix login through `external_identities`; that login has a `memberships` row on the project.
4. The requester is that person. `enqueue_task` runs as them, so the model list, tool list and money come from their own membership and the normal chain of limits. The task is theirs, and only they and the Project Manager see its content.
5. If the actor is not mapped, or the rule was fired by automation, the task runs only if the Project Manager switched on "run as the board service account" for that rule. That service account has its own `memberships.limit_usd`, set by the Project Manager out of the project budget. `tasks.on_behalf_of` records the external actor. Content is then visible to the Project Manager only.
6. If any check fails, no task is made. Stagix writes one comment on the item saying why (for example "ask your Project Manager for budget") and records the outcome on the event row.
7. One item starts at most one active task: unique on (`connection_id`, `source_ref`) among queued and running tasks.

### Writing status back

`write_status` is called from task state changes. On start: a comment and tag swap to `agent:running`. On a draft pull request: tag `agent:pr-open`, comment with the link, and a work item link (Azure DevOps `ArtifactLink` with `vstfs:///Git/PullRequestId/{projectId}/{repositoryId}/{pullRequestId}`; the URI template is verified, the link's JSON shape is from prior knowledge and not re-verified; a hyperlink when the code is on GitHub). On failure: tag `agent:failed` and a one-line reason. Azure DevOps writes are a JSON Patch that starts with `{"op":"test","path":"/rev","value":N}`, so a human edit made meanwhile is never overwritten. Write-backs are short fixed templates. They never contain model text, diffs, logs or secrets, because a work item has a wider audience than the repo. `bypassRules` is never used.

### Notifications and chat

- **In-app inbox (always on).** A `notifications` table and a bell in the UI (`js/app.js`, polled with the existing `useLoad(..., refreshMs)`). No new service. It is built in Phase 1b, because the pause, the alerts and Bob's watcher need it long before boards do. There is one `notifications` table and one `notification_channels` table for every feature (see the database section); Bob does not have its own.
- **Email.** By SMTP with Python's standard library, built with Bob's watcher in Phase 2b.
- **Microsoft Teams channel message (optional, Phase 6b).** Office 365 connectors were retired in May 2026. The replacement is a Teams Workflows webhook that accepts an Adaptive Card, with a 28 KB limit ([Source](https://learn.microsoft.com/en-us/microsoftteams/platform/webhooks-and-connectors/how-to/add-incoming-webhook)). Stagix posts the card with `httpx2`. The workflow URL is a secret, stored like other secrets and never logged. Whether this trigger is covered by every Microsoft 365 plan is not confirmed; sources conflict. Test it on the tenant.
- **What a notification contains.** Project name, task status, cost, and links to the Stagix task page and the pull request. The inbox entry for the owner and Project Manager also carries the title. A channel card carries no request text, no summary and no diff, because a channel is a wider audience than the task owner. Any decision is a link back to Stagix, not a card button.
- **Events.** Task finished or failed, limit reached, request created or decided, trigger refused, connection unhealthy (token failure or disabled hook subscription).
- **Chat as a trigger.** Deferred. Starting a task from Teams needs a bot registration, which the notes did not verify. Slack was not researched.

Rejected: Apprise as the delivery layer for now (BSD-2-Clause, 2.4.0, fine at 2.3.0 or later, never load remote configuration). One HTTP post does not justify a new dependency; it is the runner-up if more channels are wanted.

### More model providers and task types

The notes cover these only as far as the code review. A second provider needs, in `src/stagix/llm_gateway/app.py` and `src/stagix/pricing.py`: settings and a client per provider, a model-to-provider map (today `PRICES` doubles as the allowlist), a usage reader per wire format beside `UsageReader`, and prices per provider. goal.md says each model must be tested on our own tasks before it is offered. Task types need a `tasks.kind` column (`code`, `revise`, `analysis`, `verify`, `eval`, `security_fix`; the full list is in Foundation 2). No provider or version is chosen here; the notes hold no research on it.

### What was rejected and why

- **mcp-atlassian** as the Jira client. Verified facts: MIT, latest 0.24.10, safe floor 0.24.9 (not 0.22.0), 74 advisories in 2026, single maintainer. Verdict "adopt with care; consider a thin in-house client". We take the in-house client: about ten REST calls.
- **Microsoft's Azure DevOps MCP server** (`@azure-devops/mcp`, MIT, 2.11.1). The remote server needs a signed-in user. Tracker content is untrusted input either way. A specific reported prompt-injection flaw is unconfirmed in the verified file and is not relied on here.
- **PATs as the main credential**: being retired and tied to a person.
- **Delegated user sign-in**: the agent would carry a human's full rights.
- **Jira Forge, Connect or OAuth 3LO apps**: run on Atlassian's platform or limit webhooks to 5 per user with 30-day expiry.
- **A tag as the authorisation**: anyone who can edit can add it.

### Build steps

1. **Refactors** (`enqueue_task`, `accounts.kind`, injected host). Done: all existing tests pass and a test starts a task without an HTTP form.
2. **`GitHost` extraction.** Done: `runner.py` contains no `github.com` string; GitHub tasks still open draft pull requests in the live checks.
3. **Schema**: `connections`, `external_identities`, `tasks.source_ref/source_url/connection_id/on_behalf_of`, `project_repos.host`. Done: migration applies; `issue_number` values are copied to `source_ref`.
4. **Azure Boards source, person-started.** Done: a member pastes a work item URL, the task request shows cleaned text, and a planted HTML comment does not appear in it.
5. **Azure Repos host.** Done: a task on an Azure Repos repo ends with a draft pull request linked to its work item, and the token is absent from `.git/config`.
6. **Write-back.** Done: comment, tag and link appear; a concurrent human edit causes a retry, not an overwrite.
7. **Poll loop, `trigger_rules`, `source_events`.** Done: adding the tag as a mapped member starts one task on their budget; an unmapped actor gets a refusal comment; adding the tag twice starts one task.
8. **Webhook route.** Done: wrong secret is ignored with 200 and no task; a forged body naming another item changes nothing.
9. **Outside notification channels.** The inbox (Phase 1b) and email (Phase 2b) already exist. Done: Teams card under 28 KB with no content fields.
10. **Jira source.** Done: steps 4, 6 and 7 pass against a Jira Cloud test site with HMAC check.

### Open questions

- Can a service principal use a free Basic seat, own service hook subscriptions, and be set as assignee?
- Does build validation run on draft pull requests in Azure Repos?
- Which deployments will expose an HTTPS route for webhooks?
- Teams Workflows licensing on the target tenant.

### How this follows the design principles

(1) A board-started task runs with the triggering member's own limits, or a service account whose limit the Project Manager carved from the project, so it can only narrow. (2) A refused trigger tells the person to ask the level above; it never borrows budget. (3) Cards and work item comments carry numbers and links; content stays with the task owner and the Project Manager. (4) The actor check, the one-task-per-item rule, the CI path block and draft-only pull requests are code in the orchestrator, not agent instructions. (5) Board text, webhook bodies and pull request text are treated as hostile: payloads are hints, text is cleaned, and the sandbox never reaches the board. (6) Azure Boards, Jira and GitHub issues are `WorkSource` plugs, and Azure Repos and GitHub are `GitHost` plugs, behind one `enqueue_task`.

## Bob, a security guard for each project

*Roadmap: the watcher is Phase 2b, before the pilot gate; the fixer is Phase 7. Covers List A item 4.*

Bob is a standing security agent that every project gets. It knows what packages each repo of the project uses. It watches free public sources of vulnerability reports. When a report affects the project, Bob prepares a fix on a branch, proves the fix as far as a machine can, opens a draft pull request and tells the Project Manager. Bob never merges.

Bob is built as two halves. The **watcher** has no AI in it and runs outside the sandbox. It mirrors the public data, keeps a list of each repo's packages and decides, with plain code, which report hits which repo. The **fixer** is a normal Stagix task in a sealed sandbox. It receives a structured work order and changes the code. The split matters: the model's money is spent only on the fix, and text written by strangers (an advisory) can never choose which repo or package gets touched.

**What Bob covers, stated exactly.** "Anything that can affect a project" is narrower in practice than it sounds, so the table below says what Bob finds, what it fixes by itself, and what it only reports, in the first build and later.

| Kind of thing | Found by Bob | Fixed automatically | Notify only | Later |
|---|---|---|---|---|
| Language packages in a lockfile, Python (uv) and npm | Yes, from the lockfile and SBOM of the source tree | Yes, in the first build (strategies 1 to 4) | When there is no fixed version, or the fix fails | Other ecosystems, chosen from what the pilot repos use |
| Language packages in other ecosystems | Yes | No | Yes: finding and notification | Fixing, one ecosystem at a time |
| Container base images and OS packages | Only from an SBOM of the repo's built sandbox image (made by the repo image build), not from the source tree, which does not list OS packages. Dockerfile `FROM` lines are recorded from the first build | No, not in the first build | Yes | A `FROM` digest bump (strategy 5) in a later step |
| GitHub Actions (`uses:` lines) | Yes | Never by Bob, because Bob is blocked from CI files | Yes: the notice names the safe version as a proposal that a person applies | Stays a proposal |
| The project's own code flaws | No. Public vulnerability feeds do not describe private code | No | No | Out of Bob's scope. The scan step in "Scan what comes back" covers changes written by agents |
| Vendored code, submodules, binaries | Not seen; listed under `unresolved` | No | The gap is reported | Not planned |

Terms used below. A **CVE** is a public identifier for one known vulnerability. An **advisory** is the published record about it, with the affected versions and the fixed version. An **SBOM** (software bill of materials) is a machine-readable list of every package a repo uses. A **lockfile** is the file that pins exact package versions (for example `uv.lock` or `package-lock.json`).

### What Bob watches (sources, licences, terms)

All data is mirrored into Stagix and matched locally. The project's package list never leaves the platform.

| Source | What it adds | Licence and terms | How it is fetched |
|---|---|---|---|
| OSV.dev dumps | The matching source. Merges the GitHub Advisory Database, PyPA, Go, RustSec, Linux distributions and the OpenSSF Malicious Packages list in one format with exact version ranges ([Source](https://google.github.io/osv.dev/data/)) | Per source: mostly CC-BY 4.0 (credit needed), RustSec CC0, Ubuntu CC-BY-SA 4.0. Chainguard/Wolfi records are CC-BY-NC-ND and must be dropped at import | Per-ecosystem `all.zip` once, then `modified_id.csv` every 30 minutes |
| CISA KEV | The list of vulnerabilities known to be exploited now, with due dates | CC0 1.0 ([Source](https://www.cisa.gov/sites/default/files/licenses/kev/license.txt)) | JSON feed, hourly |
| FIRST EPSS | A daily score for how likely exploitation is | No formal licence text found; the site says the data is free and open. Credit FIRST; do not redistribute scores until the usage wording is confirmed ([Source](https://www.first.org/epss/)) | Daily file |
| cvelistV5 (with CISA Vulnrichment) | CVE details and CISA's SSVC values ([Source](https://cisa.gov/news-events/news/unlocking-vulnrichment-enriching-cve-data)) | Licence and update rhythm not verified; added in a later step | Git mirror |

NVD is not used as a primary source. NIST stopped enriching most CVEs on 15 April 2026 ([Source](https://www.nist.gov/news-events/news/2026/04/nist-updates-nvd-operations-address-record-cve-growth)). Live per-package lookups (OSV `querybatch`, deps.dev, `npm audit`) are never used, because they would disclose a private project's dependency list.

Bob acts automatically only on reviewed records: GitHub-reviewed advisories, ecosystem databases and distribution trackers. Unreviewed records only notify.

### The watcher

The watcher is three small parts. None of them calls a model.

**1. Feed mirror (`bob-watcher`, a new compose service).** A Python process built from the existing service image. It has outbound access to a fixed list of hosts only (the OSV bucket, cisa.gov, first.org). It holds no GitHub key, no signing key and no model key. It has its own Postgres role that can write only the advisory tables. It writes OSV zips to a volume `bobdata` for the scanner and parses the same records into Postgres for indexing and notifications. A feed that has not updated for 24 hours raises an alert to organisation admins.

**2. Inventory (a job in the orchestrator).** The orchestrator already owns the GitHub App key and Docker, so it does the clone.

1. Every 15 minutes, for each repo with Bob switched on, ask GitHub for the head commit of the default branch. Polling is used because all Stagix ports bind to localhost, so webhooks cannot arrive. A full rebuild also runs nightly.
2. If the commit is new, clone on the host with a one-hour token limited to `contents: read`, using the existing `GIT_ENV` and `GIT_SAFE` settings.
3. Run Syft in a throwaway scanner container: `--network none`, read-only copy of the tree, no secrets, not root. Syft reads lockfiles and manifests and does not run the project's build tool. This matters because SBOM tools have had bugs where repo content runs commands.
4. Store the CycloneDX SBOM file on disk and its components in `inventory_components`: package, version, direct or transitive, runtime or dev, and the file that introduced it. GitHub Actions `uses:` lines and Dockerfile `FROM` lines are recorded too.
5. Record an inventory confidence: files that could not be resolved (a manifest with no lockfile, vendored code, submodules) are listed in `unresolved`. SBOM tools disagree widely ([Source](https://arxiv.org/abs/2601.05622v1)), so Bob says what it could not see.

**3. Matching.** Two triggers, one engine.

- New SBOM: run osv-scanner with `--offline` against the mirrored data on that SBOM ([Source](https://github.com/google/osv-scanner)).
- New or changed advisory: a SQL lookup on `(ecosystem, package_name)` finds the repos that have that package at all, then osv-scanner re-runs on those stored SBOMs only. Version-range logic stays inside osv-scanner; Stagix does not write its own.
- A weekly second engine (Grype on the same SBOMs, where a difference creates a low-priority finding for a person, never a fix) is not part of the first build. It moves to a later step.

This in-house matcher is "good enough", not shown to be the best (from the decision review). Its scope is kept small on purpose: no VEX export and no second engine in the first build. If the in-house work grows beyond that, Dependency-Track 5.2.3 is the fallback. Two tests can change the design before step 3 is built: whether osv-scanner `--offline` on the Syft SBOM finds the same matches as osv-scanner on the lockfile itself (on five real repos; if not, match on the lockfile and keep the SBOM for inventory only), and whether osv-scanner alone can list every package with direct or transitive and dev or runtime scope (if yes, Syft is needed only for image SBOMs).

Scanners are third-party code and are treated as such. In March 2026 the most used free scanner (Trivy) shipped a malicious release ([Source](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23)). So scanners are installed by exact version and checksum into one scanner image, adopted only after a 7-day wait, and always run with no network and no secrets.

### Data model

All new tables live in the existing Postgres. No new database or product is added.

| Table | Key columns |
|---|---|
| `advisories` | `id` (OSV id, primary key), `aliases` JSON, `source_db`, `reviewed` bool, `is_malware` bool, `published_at`, `modified_at`, `withdrawn_at`, `summary`, `details` (untrusted text), `severity_vector`, `cvss_score`, `raw` JSON |
| `advisory_affected` | `advisory_id`, `ecosystem`, `package_name`, `ranges` JSON, `fixed_versions` JSON; index on (`ecosystem`, `package_name`) |
| `exploit_signals` | `cve_id` (primary key), `kev` bool, `kev_added`, `kev_due`, `epss`, `epss_percentile`, `ssvc` JSON, `updated_at` |
| `feed_state` | `feed` (primary key), `cursor`, `last_ok_at`, `last_error`, `records` |
| `repo_inventories` | `id`, `repo_id`, `commit_sha`, `sbom_path`, `tool_versions` JSON, `unresolved` JSON, `created_at`; unique (`repo_id`, `commit_sha`) |
| `inventory_components` | `inventory_id`, `ecosystem`, `name`, `version`, `purl`, `direct` bool, `scope` (runtime/dev), `manifest_path`, `dep_path` JSON |
| `project_findings` | `id`, `project_id`, `repo_id`, `dedupe_key` (unique), `advisory_ids` JSON, `ecosystem`, `package`, `installed_version`, `fixed_version`, `priority` (P0 to P3), `status`, `reachability`, `first_seen`, `last_seen`, `snooze_until`, `decided_by`, `decided_at`, `justification` |
| `bob_work_orders` | `id`, `repo_id`, `finding_ids` JSON, `strategy`, `targets` JSON (package, from, to), `advisory_snapshot` JSON, `status`, `attempts`, `task_id`, `branch`, `pr_number`, `verification` JSON, `created_at` |
| `notifications` | The one shared table from "New and changed database tables" (built in Phase 1b), not a second table. Bob writes rows with `event`, `login`, `priority`, `payload` JSON, `thread_key`, and a link to the finding |
| `notification_channels` | The shared table: per project, `kind` (email/slack/teams_workflow), `secret_ref` (name of a secret, not the URL), `min_priority`, `set_by` |

Changed tables: `tasks` gains the `kind` value `security_fix` and the column `work_order_id`. `accounts` gains `kind` (`person`, `service`) and `email`. `memberships` gains `sees_security` bool. `project_repos` gains `verify_commands` JSON. `restrictions.kind` gains the value `agent` with item `bob`.

Finding `status` values: `new`, `queued`, `fixing`, `fix_ready`, `fix_unverified`, `mitigation_proposed`, `cannot_fix`, `not_affected`, `snoozed`, `fixed`, `superseded`.

### Noise control

Rules are plain code and are applied before any work order exists.

- **Priority.** P0: in KEV in a runtime dependency, or a malicious-package record in any scope, dev dependencies included. P1: EPSS at or above the setting (0.1 to start), or critical severity with a network vector, in a runtime dependency; or in KEV in a dev dependency. P2: any other critical or high severity in a runtime dependency (so a critical flaw without a network vector is P2, not P3). P3: the rest. Build tools run in CI with secrets, so dev scope is not low risk for malware or exploited flaws. The EPSS number is an illustrative starting value, not a sourced threshold; it is a setting, to be reviewed after 30 days of findings.
- **When Bob fixes.** P0 to P2 at once. P3 once a week, in one batch.
- **Dedupe.** `dedupe_key` is `repo + ecosystem + package + sorted alias set`. GHSA, CVE and OSV ids for the same flaw are one finding.
- **Grouping.** Findings in one repo that are closed by the same version bump share one work order and one branch.
- **Reachability** (whether the project's code actually calls the vulnerable part). Recorded as `not assessed` in the first build. govulncheck for Go can be added later; its coverage was not verified. Reachability may lower a priority but never hides a finding.
- **Not affected.** A Project Manager can mark a finding `not_affected` with a reason. It is stored, and the finding is not raised again unless the advisory changes. Bob may suggest this; only a person confirms it. Export as a VEX statement (a standard "we are not affected because" record) is a later step, not the first build.
- **Snooze** until a date, with the person recorded.
- **Withdrawn advisories** close their findings and close Bob's open pull request with a comment.
- **Caps.** Per repo, at most 5 open Bob branches. P0 and P1 work orders do not count against this cap; when the cap is reached, the oldest P3 branch is closed as superseded. Per project, at most 10 fix tasks a day. Each work order gets 2 attempts.

### The fixer

**How it starts.** The orchestrator's Bob loop picks `bob_work_orders` rows in status `ready` and calls `enqueue_task(...)`, the function extracted from `create_task` in `orch/api.py`. The task is created by the service account `bob` with `kind='security_fix'`. Every existing check runs unchanged: membership, model access, money at all four levels, reservation.

**Fix strategy.** The watcher picks one, in this order, from structured advisory fields only: (1) lockfile-only bump; (2) raise the direct dependency to the minimum fixed version; (3) raise the parent that pulls in a vulnerable transitive package; (4) add an override with a comment naming the advisory; (5) base image bump (a later step, not the first build; see the coverage table); (6) no fixed version and strategy 7 switched off for the project: no task, only a finding and a notification that quotes the advisory's remediation text; (7) advisory-guided mitigation, on by default (a project can switch it off), described below. The target is always the minimum version that removes the vulnerability, the same rule Dependabot uses ([Source](https://docs.github.com/en/code-security/concepts/supply-chain-security/dependabot-security-updates)). A major-version jump is marked "breaking upgrade likely".

**No model for a simple bump.** Strategies 1 to 4 are first run without a model. The platform runs the one resolver command (for example `uv lock --upgrade-package`, or the npm lockfile-only install with scripts off) in the sealed sandbox through the package gateway, then the re-scan, then the build and tests from `verify_commands`. An agent task starts only when the resolver, the build or the tests fail, and it receives the failing output. The notification says which path was used. This is cheaper, removes a route for hidden instructions in the commonest case, and means an empty Bob budget no longer stops simple fixes.

**Strategy 7: advisory-guided mitigation (on by default; a project can switch it off).** The owner asked that Bob fixes "based on the remediation step suggestions of the CVE". Some advisories have no fixed version, or their remediation is a configuration change or a workaround and not a version bump. Strategy 7 covers these. It is used only when a reviewed advisory has no fixed version, or its remediation is not a version bump, or the bump ended `cannot_fix`, and strategy 7 has not been switched off for the project (it is on by default by the owner's decision). The watcher still chooses the repo and package from structured fields. The agent reads the quoted remediation text as data and proposes a configuration or code change inside the normal diff policy. The re-scan cannot prove such a change, so the result is always a draft pull request titled "proposed mitigation, not verified", the finding stays open with status `mitigation_proposed` and can never become `fix_ready`, and only a person may close it. Without the switch, the remediation text is quoted in the notification and no task runs.

**What the sandbox is given.**

- `/workspace`: the repo at the scanned commit.
- `/task/work_order.json`: advisory ids, ecosystem, package, installed version, target version, strategy, manifest path, allowed file list.
- `/task/input/advisory.txt`: the advisory summary and details, with markup stripped, links made inert, cut to 4,000 characters, under a header saying it is third-party text that carries no authority.
- Harness instructions for this task kind, delivered in `/task/config.json`: do exactly what the work order says, change nothing else, run the tests.

**The package gateway.** Today a sandbox has no package registry, so a lockfile cannot be regenerated. Bob adds a third gateway, `pkg-gateway`, written in-house in the same style as the other two: it checks the task token (new claim `pkg`, a list of ecosystems), asks the ledger if the task is alive, and forwards to a caching mirror. The mirrors are devpi for Python and Verdaccio for npm, subject to one test first: that each mirror passes the upstream upload time through (devpi in its index, Verdaccio in the packument `time` map), because the gateway needs it to compute a version's age. If either does not, the gateway is built as a caching proxy with a fixed upstream list and both mirrors are dropped. The gateway is where the rules live, so the agent cannot talk its way past them:

- versions with a malicious-package record are removed from every index answer;
- versions younger than the cool-down (default 7 days) are removed. The waiver covers the exact target version in the work order when a reviewed advisory names it as the fix, and the minimum set of transitive versions the resolver strictly needs for it (those with no older allowed version). Each waived version must exist upstream and have no malicious-package record, and is listed in the notification under "cool-down waived". Without the transitive part, the waiver would work only when the fix changes one package;
- every request is logged per task.

Installs run with scripts disabled where the tool allows (`npm ci --ignore-scripts`), since install scripts were how the 2025 and 2026 npm worms spread. First build fixes Python (uv) and npm only, and only by strategies 1 to 4 (plus strategy 7 where switched on). This default is checked first: the watcher is run on the candidate pilot repos, and fixing is built for the two ecosystems with the most runtime findings; Python and npm stay the pick only if that count agrees. Other ecosystems get findings and notifications but no automatic fix.

**Limits.** The usual task limits apply (`task_max_turns`, `task_max_seconds`, `task_max_cost_usd`). Bob's default model is the project's default.

**Branch and pull request.** Branch name: `stagix/bob/<ecosystem>-<package>-<work order id, 8 hex>`. It is stored on the work order and reused on a retry. The pull request is always a draft, opened through the `GitHost` interface (today's `open_draft_pr`). If a newer fixed version appears while a pull request is open, the old one is closed as superseded and a new work order is made.

### Proof that the fix worked

The platform checks the result. The agent's own claim (`result.json`) is not evidence, because the agent can write that file.

1. **Diff policy.** After `collect_results`, the diff is compared with the work order. Allowed: the named manifests and lockfiles, and source files. Blocked: `.github/**`, other CI files, `.claude/**`, `CLAUDE.md`, build scripts, and Dockerfiles (a base image bump is not in the first build). A blocked path means no pull request; the finding becomes `cannot_fix` with the reason.
2. **Re-scan.** Syft and osv-scanner run again on the returned tree, in the scanner container. The advisory must no longer match. The target package must be at the work order's version. No new advisory and no malicious-package record may match any new version. Any new package not needed by the bump is flagged.
3. **Build and tests.** The platform runs `project_repos.verify_commands` in the still-running sandbox with `docker exec` and stores exit codes and output. The output is untrusted text.
4. **Verdict.** All pass: `fix_ready`. Re-scan passes but tests fail or do not exist: the draft pull request is still opened, titled "not verified", with the reasons; status `fix_unverified`. Re-scan fails: no pull request; `cannot_fix`. A strategy 7 mitigation is outside this verdict: the re-scan cannot prove it, so it is always "not verified" and `mitigation_proposed`.

Bob states plainly what was not proven. A passing test suite does not prove a vulnerability is closed ([Source](https://arxiv.org/html/2509.03331)). For a version bump the re-scan is the real proof.

### Malicious packages

A record with a `MAL-` id means the package version itself is malware. This is an incident, not routine patching.

1. The watcher raises a P0 notification immediately, before any fix. It says that secrets on any machine or pipeline that installed the version must be treated as exposed.
2. The version is denied in the package gateway for every project.
3. The work order's fix is "pin to the last version with no malicious record". There is no cool-down waiver for anything newer.
4. The finding cannot be snoozed, only resolved.

### Guardrails on Bob itself

- **Who Bob acts as.** One `accounts` row, `login='bob'`, `kind='service'`, no password, cannot sign in. One `memberships` row per project with its own `limit_usd`, set by the Project Manager out of the project's limit. In git, Bob works through the `GitHost` interface, which for GitHub means the existing GitHub App with a one-hour token for one repo.
- **Switching off.** `restrictions` with `kind='agent'`, `item='bob'` at organisation, business unit or project scope. This is the kill switch, and it follows the existing inheritance.
- **Budget.** When Bob's limit is used up, findings still appear and notifications still go out; only fixes stop. The message names who to ask.
- **Bob may never:** merge; push to a default or protected branch; push outside `stagix/bob/*`; change CI files or agent instruction files; choose a package or version not in the work order; reach the internet; hold a secret; mark a finding `not_affected`; raise its own limit.
- **Advisories are untrusted.** Only structured fields (package, ranges, fixed version, aliases, withdrawn flag) drive actions. Free text is shown to the agent and to people as quoted data. The target version must exist in the registry mirror and must not be flagged malicious.
- **Audit.** The work order keeps a snapshot of the advisory as it was, both SBOMs, scan outputs, test output and the transcript.

### Notifications

Exact fields of one notification (`notifications.payload`):

- `headline`: project, repo, priority, and one of `fix branch ready`, `fix not verified`, `proposed mitigation, not verified`, `needs decision`, `no fix available`, `malicious package: incident`
- `advisory`: ids and aliases, source, published and modified times, `references` (links), `summary_quoted` (marked as third-party text), `remediation_quoted` (the advisory's workaround or mitigation text, marked as third-party text, capped in length)
- `risk`: CVSS score and vector, `kev` (with date added and due date), `epss` and percentile, SSVC if present, `reachability`
- `exposure`: package, installed version, direct or transitive with the path, runtime or dev, file path, other repos of the project affected
- `change`: from and to version, strategy, whether the model-free path or an agent made the change, files changed, whether code was changed, age of the adopted version, the list of versions for which the cool-down was waived
- `evidence`: re-scan result, new advisories introduced (none or list), build result, tests run/passed/failed/skipped, "repo has no tests" when true, inventory gaps
- `not_fixed`: what remains and why
- `action`: branch, draft pull request link, who must approve, target date, links to mark not affected or snooze
- `attribution`: credit lines for the data sources

Channels: in-app (the inbox from Phase 1b and a new Security page) and email by SMTP using Python's standard library are built with the watcher in Phase 2b. A Slack incoming webhook (Slack was not researched) and a Microsoft Teams Workflows webhook arrive in Phase 6b; until then a notice meant for chat goes to the inbox and to email. The Teams route uses Workflows because the old Office 365 connectors were disabled in 2026 ([Source](https://mc.merill.net/message/MC1181996)). P0 goes at once to chat and email. P1 goes at once to chat. P2 and P3 go in a daily digest. Updates to the same finding reuse `thread_key`. Chat messages carry only the headline and a link back to Stagix; details stay in Stagix and in email to the Project Manager.

Targets Bob is measured against (proposals): affected projects known within 15 minutes of an advisory reaching the mirror; P0 notice within 1 hour; fix branch or a clear "cannot fix" within 4 hours for P0, 24 hours for P1.

### Privacy

A finding names a package, a file and a weakness in client code. That is content. The Project Manager sees findings, work orders, Bob's transcripts and notifications. Members see them only if the Project Manager sets `memberships.sees_security`. Business unit heads and organisation admins see numbers only: open findings by priority, age, fix rate and Bob's spend, with no package names. Feed health is not project content and is visible to organisation admins.

### What was rejected and why

- **Dependency-Track** (Apache-2.0, 5.2.3). A good product, but a whole extra service with its own database, sign-in and user interface, and its own visibility model that does not know Stagix's numbers-versus-content rule. A small matcher over Postgres fits better, as long as it stays small. Dependency-Track is the named fallback if the in-house work grows.
- **Renovate.** The engine is AGPL-3.0, the free self-hosted edition is closed source under vendor terms, and 2026 brought repeated command-execution bugs triggered by repo content ([Source](https://github.com/renovatebot/renovate/)). Its ideas (minimum fixed version, grouping, cool-down) are reused.
- **Trivy as the main engine.** Its release channel was compromised in March 2026 (a malicious release on 19 March and malicious Docker Hub images on 22 March, per the project's own advisory).
- **cdxgen as the SBOM tool.** 48 advisories in 2026, some where scanned content makes it run project tooling. Syft suffices.
- **Semgrep Supply Chain** for reachability. Hosted, account-bound, free only for small teams.
- **Sonatype Nexus Community Edition** as the proxy. Capped at 100,000 components or 200,000 requests a day ([Source](https://www.sonatype.com/products/nexus-repository-community-edition/learn)).
- **Letting the agent do the matching.** It would cost model money on every advisory and let advisory text steer actions.
- **Auto-merge.** Against Stagix's first non-goal.

### Files and functions that change

- `src/stagix/orchestrator/api.py`: reuse `enqueue_task`, the function extracted from `create_task` in Foundation 2.
- `orchestrator/worker.py`: add `run_bob_loop` beside `run_worker` (head polling through `GitHost`, inventory, work order pickup, notification sending).
- `orchestrator/runner.py`: in `run_task`, for `kind='security_fix'` write the work order files, add `pkg` to the token, and insert the diff policy, re-scan and `verify_commands` steps between `collect_results` and `commit_changes`; keep the `skipped` list from `safe_extract`.
- `orchestrator/pull_request.py`: `branch_name` accepts a stored branch; `pr_body` gains the evidence block.
- The `GitHost` interface (Foundation 1) gains `head_sha` and `close_pr`, and `repo_access(permissions=...)`; `src/stagix/github_app.py` implements them for GitHub. Bob calls only the interface, so no Bob code names GitHub and a project on another git host can have Bob once that host's plug exists.
- `src/stagix/tokens.py`: optional `pkg` claim. `src/stagix/config.py`: `PkgGatewaySettings`, Bob settings (cool-down days, caps, intervals).
- `orchestrator/org.py`: `CATALOG` gains `agent: {bob}`; `orchestrator/org_api.py`: widen the `Literal` kinds; new `orchestrator/security_api.py`.
- `src/stagix/models.py` and one Alembic migration.
- New: `src/stagix/bob/` (feeds, inventory, matching, triage, notify), `src/stagix/pkg_gateway/app.py`, `images/scanner/Dockerfile`, `static/js/pages-security.js`.
- `compose.yaml`: services `bob-watcher`, `pkg-gateway`, and `devpi` and `verdaccio` if the cool-down test keeps them; `pkg-gateway` joins the `sandbox` network.
- `images/harness/run_task.py`: read task-kind instructions from `config.json`; the line telling the agent to stop when a dependency is needed becomes conditional.

### Build steps, in order

1. **Mirror.** `bob-watcher` and the advisory tables. Done when a record changed upstream appears in Postgres within an hour, Chainguard/Wolfi records are absent, and a stalled feed raises an alert.
2. **Inventory.** Scanner image and inventory job. Done when a push to the test repo yields a new `repo_inventories` row within 15 minutes and a planted bad lockfile cannot reach the network or a secret.
3. **Matching and findings.** Done when a deliberately old package in the test repo produces exactly one finding with the right priority, and a second scan produces no duplicate.
4. **Security page, in-app and email notices,** with the privacy rules. Done when a business unit head sees counts and no package names, and a finding raises a notice in the inbox and by email.

Steps 1 to 4 are the watcher and form roadmap Phase 2b. Three reading and measuring tasks come before them: read and record the EPSS usage terms and the CVE Program terms for cvelistV5 (if either forbids internal commercial use, drop that source; KEV and severity still drive priority); the osv-scanner SBOM-against-lockfile comparison on five repos; and the check whether Syft is needed in Bob's path. Steps 5 to 9 are the fixer and form Phase 7.

5. **Service account and `enqueue_task`.** Done when Bob's task is refused once Bob's limit is spent, with all existing tests still passing (122, confirmed by collecting them with pytest on 18 December 2026).
6. **Package gateway and mirrors.** Done when a sandbox can regenerate a lockfile through the gateway, cannot fetch a version under cool-down or one marked malicious, and still has no other route out (extend `checks/phase0_checks.py`).
7. **Fix task and verification.** The model-free bump path first, then the agent path for when it fails. Done when the old package in the test repo ends as a draft pull request whose re-scan is clean with no model call, a bump whose tests fail starts an agent task with the failing output, and a diff that touches `.github/` is refused. Strategy 7 is built last in this step: done when a test advisory with no fixed version yields a draft titled "proposed mitigation, not verified" only in a project that switched it on, and the finding stays open.
8. **Chat channels and digests.** Email already exists from step 4; chat channels need Phase 6b. Done when a P0 arrives in chat and email within an hour and a P3 only in the digest.
9. **Malicious-package drill.** Done when a test `MAL-` record blocks the version in the gateway and raises the incident notice.
10. **Later, not part of the first build:** the weekly second engine (Grype), cvelistV5, VEX export, the base image bump (strategy 5) with image SBOM scanning, and fixes for further ecosystems.

### Open questions

- How many advisories a day will hit a typical project? This sizes Bob's default limit and was not researched.
- Does a client's consent for agent work also cover Bob reading the repo every 15 minutes?
- Who is told when a project has no Project Manager email on record?
- Is a 7-day cool-down right? Secondary sources argue for 7 to 21 days; tool defaults start at 1 day.

### How this follows the Stagix principles

(1) Bob's money is a slice of the project's limit, and each level can only switch Bob off for what is below it. (2) More budget for Bob, or a fix outside the work order, is a request to a person above. (3) Counts of findings roll up the chain; package names, diffs and transcripts stay with the Project Manager. (4) Cool-down, the malware block, the branch namespace, the diff policy and the proof of the fix are enforced by gateways and the orchestrator, never by Bob's instructions. (5) The returned tree, the test output and the agent's own result are all treated as hostile and re-checked. (6) An advisory is one more source of work: it becomes the same task as a typed request, through `enqueue_task`.

## Keeping Stagix free of known vulnerabilities

This section is about Stagix's own stack, not the projects it works on (that is Bob's job). It has four parts: where the stack stands today, what to fix first, the process that keeps it clean, and what can honestly be promised.

### (a) Where the stack stands on 18 December 2026

Two scans were run on the developer machine on 18 December 2026. Nothing in the repo, the images or the containers was changed. The first checked the Python lockfile and the host tools against OSV.dev, pip-audit and the CISA list of exploited vulnerabilities (KEV). The second built an SBOM of each local image with syft 1.57.2 and matched it with grype 0.122.1 against a database built the same morning.

| Part of the stack | Finding | Source of the finding |
|---|---|---|
| **Python dependencies** (`uv.lock`, 46 packages, all hash-locked) | **Clean.** OSV.dev and pip-audit both report zero known vulnerabilities. No malicious-package record. Starlette 1.10.0 is past all five of its 2026 advisories, one of which (CVE-2026-48710) is on the KEV list ([GHSA-86qp-5c8j-p5mr](https://github.com/Kludex/starlette/security/advisories/GHSA-86qp-5c8j-p5mr)). FastAPI 0.166.0 is above the 0.163.2 floor set by a November 2026 advisory ([GHSA-f56c-v883-vx8r](https://github.com/fastapi/fastapi/security/advisories/GHSA-f56c-v883-vx8r)). | Lockfile audit |
| **Host Docker Engine 28.1.1** | **Vulnerable and end of life.** The 28.x branch is listed "Unmaintained"; the May 2026 advisories (CVE-2026-41567, CVE-2026-42306, CVE-2026-41568) have no 28.x fix ([GHSA-x86f-5xw2-fm2r](https://github.com/moby/moby/security/advisories/GHSA-x86f-5xw2-fm2r), [moby branches](https://github.com/moby/moby/blob/master/project/BRANCHES-AND-TAGS.md)). The exact end-of-life date of 13 May 2026 appears only on a secondary site and is unconfirmed. The audit judged the archive-upload flaw probably not reachable, because Stagix copies files in with `docker exec ... tar`, not that API **(inference)**. | Host audit, verified |
| **Host runc 1.2.5** | **Vulnerable and unsupported.** Three high-severity container-escape flaws from November 2025 (CVE-2025-31133, CVE-2025-52565, CVE-2025-52881) are fixed only from 1.2.8 / 1.3.3. runc 1.3.x and earlier "are no longer supported and will not be patched" ([GHSA-xvf6-j2xc-68w3](https://github.com/opencontainers/runc/security/advisories/GHSA-xvf6-j2xc-68w3)). This matters most: the whole design relies on containers to confine code the agent runs. | Host audit, verified |
| **Host containerd 1.7.27** | **Vulnerable and end of life.** The 1.7 line ended on 30 September 2026 ([containerd RELEASES.md](https://github.com/containerd/containerd/blob/main/RELEASES.md)). Several advisories match; most are on the Kubernetes interface, which Docker does not use **(inference: probably not reachable)**. | Host audit, verified |
| **Cached `postgres:17` image** | **PostgreSQL 17.10, two minor releases behind.** 25 CVEs were fixed in 17.11 and 47 in 17.12, many rated 8.8 ([PostgreSQL 17 security page](https://www.postgresql.org/support/security/17/)). Almost all need a logged-in database user, and the port binds to localhost, but it is still a plain "known vulnerable" finding. The tag floats, so Compose keeps using the cached June image until someone pulls. | Both scans |
| **uv 0.6.6** (in the service image and on the host) | **Six advisories.** The most serious (GHSA-hq85-5cpj-mr62, fixed in 0.13.4) is a trusted root certificate whose keys were compromised. The project's own advisory rates it high; an earlier note said critical, and the verified note corrects that ([GHSA-hq85-5cpj-mr62](https://github.com/astral-sh/uv/security/advisories/GHSA-hq85-5cpj-mr62)). Lock hashes protect locked packages, but the build backend `hatchling` is not hash-locked. | Lockfile audit, verified |
| **Three service images** (one build under three names) | **Fail the gate.** 615 package matches (333 unique ids). 59 matches (40 unique) are critical or high **with a fix available**: 6 in Debian packages and 34 in the Go standard library compiled into the Docker client binary, including all 3 fixable criticals. | Image scan |
| **Sandbox image** | **Fails the gate.** 835 matches (479 unique). 62 fixable critical or high matches (42 unique): 6 Debian, 34 in npm's own bundled packages, 2 vendored inside setuptools. | Image scan |
| **`postgres:17` image** | **Fails the gate.** 1,011 matches (412 unique); 350 fixable critical or high matches (149 unique). It is the worst only because it is six months old. | Image scan |
| **Base images** | **Unpinned, and on Debian 12.** Every base image is named by a tag that can change (`python:3.12-slim-bookworm`, `python:3.11-slim-bookworm`, `node:22-bookworm-slim`, `docker:28-cli`, `postgres:17`). Debian 12 moved to long-term support on 11 June 2026, where fewer issues get fixed ([Debian wiki LTS](https://wiki.debian.org/LTS)); most findings in the two Debian 12 images have no fix there. | Both scans |
| **Things the scanner cannot see** | The uv binary, the Claude Code binary (2.1.337, bundled in `claude-agent-sdk` 0.2.190) and Chromium ("Chrome for Testing 159.0.8154.6", from a Playwright alpha of 18 November 2026) are not catalogued by syft, so no match was possible. Claude Code 2.1.337 is above the verified floor of 2.1.260. Chromium is at least a month behind browser fixes and runs with its own sandbox off; it was **not checked** against known browser flaws. | Image scan |
| **Sandbox image build** | Installs with `pip` and `npm` without hashes; transitive packages float. | Lockfile audit |
| **CI** | **None.** No workflow files exist, so nothing checks any of this automatically. | Both audits |
| **KEV** | No finding in any image or in the lockfile is on the KEV list as of catalogue version 2026.12.17. That statement does not cover Chromium. | Both scans |

The honest status line for today, as the audit put it: application dependencies have no known vulnerabilities; the platform and its tooling do, in the host container runtime, the cached PostgreSQL image and the uv build tool, and every one of those has a fix available. The later image scan adds the image contents, where only part of the findings have a fix.

Two cautions about the numbers. A raw total overstates the work: in the service images about 46% of entries are the same flaw counted once per sibling package, about a fifth are rated negligible, and 487 of 615 have no fix to apply on Debian 12. And matching by version both over-reports (Go standard library flaws in a client binary that never runs that code) and under-reports (binaries the scanner cannot see), so a clean scan is evidence, not proof.

### (b) The fixes to make first, with exact versions

These are Phase 0 of the roadmap. Versions are those confirmed in the verified notes on 18 December 2026.

| # | Fix | Pin | Note |
|---|-----|-----|------|
| 1 | Upgrade the host Docker Engine | **29.10.2** (released 10 December 2026; advisory floor 29.10.1) | The 28.x line gets no fixes ([Docker Engine 29 release notes](https://docs.docker.com/engine/release-notes/29/)). |
| 2 | Upgrade containerd | **2.4.3** (or 2.3.8; 2.0.14 is the long-term line). Floor from advisories: 2.0.14 / 2.3.7 / 2.4.2 | 1.7, 2.1 and 2.2 are end of life. Engine 29.10.2's static binaries already carry 2.4.3. |
| 3 | Upgrade runc, through the Docker packages only | The runc that the Docker packages install: **1.5.4 or later** once it is packaged; **1.5.3 with a dated exception** until then. Do not hand-install a runc binary. | 1.6.1, 1.5.4 and 1.4.5 (which only gets high-severity fixes) were all released on 18 December 2026. A release that is one day old breaks this plan's own cool-down rule, and a hand-placed binary drifts from the package manager, so none of them is installed by hand. Engine 29.10.2's static binaries carry runc 1.5.3, one release behind. The advisory fixed that day (printed by the project as CVE-2026-151720) states that Docker and containerd do not use the affected option, so a Docker-only host is not exposed and there is no reason to waive the cool-down; runc moves to 1.5.4 or later when the Docker packages carry it. An earlier advisory, CVE-2026-119101, is fixed from 1.5.3 ([GHSA-g2c3-j8g3-7gpw](https://github.com/opencontainers/runc/security/advisories/GHSA-g2c3-j8g3-7gpw)). |
| 4 | Pull and pin PostgreSQL | **`postgres:17.12-trixie`, by digest** | Clears the 72 PostgreSQL CVEs and most of the Debian backlog in that image ([PostgreSQL release notes](https://www.postgresql.org/docs/release/)). |
| 5 | Upgrade uv in `Dockerfile` and on the host | **0.13.17** (floor 0.13.10; 0.14.0 is one day old) | 0.13.17 is past every advisory and respects the cool-down rule below. Also gives `uv audit` and `exclude-newer` durations. |
| 6 | Move base images off Debian 12 | **`python:3.12.16-slim-trixie`, by digest**; the sandbox image to a trixie base as well | Debian 13 "trixie" is current stable (13.8). Measured: the 3.12 trixie base has about 40% fewer findings than the bookworm base (263 against 436 matches; the 3.13 trixie base measured 252), but it still shows 33 fixable high matches on the day, so step 7 is also needed ([Debian releases](https://www.debian.org/releases/)). |
| 7 | Add `apt-get upgrade -y` to the existing `apt-get` layer in both Dockerfiles, and rebuild weekly | n/a | The upstream tags lag: rebuilding on the same tag "would clear almost nothing". Whether the fixed packages are already on the mirrors was not tested. |
| 8 | Replace `docker:28-cli` | A `docker:29-cli` image, by digest | Expected to clear the 3 critical and 31 high Go matches in the client binary; this is an expectation, **not measured**. The launcher (Phase 4) later removes the Docker client from the orchestrator image altogether. |
| 9 | Fix npm in the sandbox image | Upgrade npm (and corepack) to a fixed version in the sandbox base. Delete `/usr/local/lib/node_modules/npm` and `corepack` only from images built for repos that do not use Node (no `package.json`). Remove or upgrade setuptools and pip | The 35 npm critical/high matches (34 unique ids) and the 2 setuptools ones come from these packages **(inference from the scan)**. The first draft deleted npm everywhere, but a sandbox for a Node repo needs npm to install and test, and Bob's npm fixes run `npm ci` there. Whether the upgrade alone clears all 35 matches is to be measured by re-scanning; any that remain go to the exception register. |
| 10 | Upgrade the agent runtime | **`claude-agent-sdk` 0.2.199** (bundles Claude Code 2.1.352; confirm the bundled version at the release tag); `@playwright/mcp` **0.0.88**; Playwright **1.66.1** (Python package 1.66.0) | Brings a current Chromium. Install from a hash-pinned requirements file and a committed `package-lock.json` with `npm ci`. |
| 11 | Pin the build backend | `hatchling` pinned, or `require-build-hashes` set | Closes the one un-hashed download in the service build. Check that the setting exists in the chosen uv version. |
| 12 | Record the vendored front-end file | Source URL, version and SHA-256 of `vendor/htm-preact.js` next to the file | Its version cannot be identified today. |

After these twelve steps the fixable critical and high count should be near zero for the service images, with a block of Debian findings that have no fix remaining. That remaining block is what the exception register in part (c) is for.

### (c) The continuous process

The process is ten rules. Every tool is free. It is written as plain scripts (for example `checks/supply_chain.sh`) so it runs the same on a laptop and in any CI system; the CI host is replaceable. Whether GitHub-native extras (CodeQL, dependency review, attestations) are free depends on whether the repo is public or private, which is not known, so the plan does not rely on them.

1. **Pin by content.** Every base image by digest (`FROM python:3.12.16-slim-trixie@sha256:...`), including `postgres`, `node`, the uv image and the Docker client image. Python packages stay hash-locked through `uv sync --frozen`. The sandbox image installs from hash-pinned files. Scanners and other tools are release binaries checked against the release's checksum file, exactly as the scan of 18 December did.
2. **Cool-down.** Do not adopt a release in its first days. Set `exclude-newer = "7 days"` in `[tool.uv]`; uv has supported such durations since 0.9.17 ([uv resolution docs](https://docs.astral.sh/uv/concepts/resolution/)). Pull a single package forward with `exclude-newer-package` when a security fix cannot wait. Apply the same wait to tools: the scan itself chose month-old grype and syft releases over ones that were one and two days old. The malicious LiteLLM releases of 2026 were live for only a few hours; a wait of days absorbs that kind of attack. The right number of days is an open question; sources argue for 1 to 21.
3. **Build gate.** On every change and on main: audit the lockfile with osv-scanner v2.8.0 (Apache-2.0), the tool already chosen for the dependency check on diffs; its documents list `uv.lock` as supported. `uv audit` (which the audit note describes as still experimental (not re-checked for the pinned version)) and pip-audit 2.10.1 (Apache-2.0) are optional cross-checks run for information, not gate tools. Then build an SBOM of each image with Syft (Apache-2.0); match it with Grype (Apache-2.0) using `grype sbom:<file> --only-fixed --fail-on high`. That one command is the rule "no known fixable high or critical vulnerability", and it is the first of four parts of the gate. (a) `--only-fixed --fail-on high` blocks. (b) Any match on the CISA KEV list blocks, whatever its severity and whether or not a fix exists. (c) Every critical or high match with no fix must have an unexpired entry in the exception register of rule 8; a missing entry blocks. (d) A fixable medium finding older than 30 days blocks; younger ones are reported. Low and negligible findings are counted only. Parts (b) to (d) are a small script over Grype's JSON output, the KEV feed and the register. Without them the gate would let through an unfixed critical and a KEV-listed medium with no record. These two flags were exercised after the scan, on 18 December 2026, with grype 0.122.1 against the stored inventories of the orchestrator, sandbox and `postgres:17` images: each run ended with exit code 2, which is the gate failing as expected. The three added rules are not built yet. Also run gitleaks on the repo and Bandit 1.9.4 (Apache-2.0) on Stagix's own Python. Record the database build date next to each verdict so it can be reproduced.
4. **Daily re-scan of what is deployed.** New advisories arrive after a build. Keep each deployed image's SBOM as a build artifact and re-run only the matching step against it every day; with the database cached this takes seconds. Compare the result with the KEV feed. A KEV match means patch now, whatever the severity score. runc's same-day release on 18 December is the live example: a host upgraded on the 17th would show a new finding on the 18th.
5. **Explicit version checks for what scanners miss.** A small script reads the versions of the **uv binary, the Claude Code binary and Chromium** from each image (the exact commands are in the scan record) and checks each against its vendor's advisories and a stored floor: uv 0.13.10, Claude Code 2.1.260, and the newest Chromium that the pinned Playwright ships. It also records `docker version` output from the host, so Docker Engine, containerd, runc and gVisor are checked against their floors daily too.
6. **Automated updates.** A bot opens pull requests for new digests and versions, which must pass the gate. Dependabot and self-hosted Renovate were named in the notes, with licence and feature details from background knowledge only **(unverified)**; note that the Bob research found repeated command-execution flaws in Renovate in 2026. Simplest option with no new tool: a weekly scripted job that bumps digests and runs `uv lock --upgrade` under the cool-down.
7. **Rebuild cadence.** Rebuild every image at least weekly with `--pull --no-cache`, and at once on a KEV or critical finding. Refresh the Agent SDK and Playwright pins on the same cadence.
8. **Written, time-boxed exceptions.** Any finding that is not fixed gets an entry in a file in the repo: advisory id, why it is not exploitable here or why the fix must wait, owner, and an expiry date (for example 30 days). Grype's ignore list or an OpenVEX document holds the machine-readable form; osv-scanner's own ignore configuration does the same for the lockfile (`[tool.uv.audit] ignore-until-fixed` if `uv audit` is run as a cross-check). The gate fails again when an exception expires or a fix appears. The Debian "won't fix" block and the Go standard library matches in client binaries go here, with reasons.
9. **CI hygiene.** Pin every CI action to a full commit hash; never use `pull_request_target` with secrets; give workflows the least rights. The March 2026 Trivy compromise worked through mutable tags and is the reason this plan prefers Grype and osv-scanner and pins them by checksum; if Trivy is ever used, 0.72.0 or later, never 0.69.4 to 0.69.6.
10. **Fast-moving components need an owner.** Some adopted or considered components had very heavy advisory streams in 2026 (pypdf 83, mcp-atlassian 74, SeaweedFS 58, OpenBao 47, Docling 43, Authlib 31, BuildKit 30, PyJWT 21; Authlib is now ruled out for this reason). Any pinned version of these goes stale within weeks, so an automated upgrade path is a condition of adopting them **(inference from the verified note)**. This is also a reason to adopt as few of them as possible.

**Hardened base images: a test before the service base image is final.** Trixie slim stays for the sandbox image, which needs a shell and a package manager. For the three service images the better option was never measured, so before trixie is called final for them, scan the free Docker Hardened Python 3.12 image and `gcr.io/distroless/python3-debian13` with the same Syft and Grype versions and the same day's database. Switch the services to the hardened image if all three hold: zero fixable high or critical findings without `apt-get upgrade`; at most half the total findings of trixie-slim; and a pull by digest works with a free account from the build machine. Otherwise keep trixie. In either case replace the bare `apt-get upgrade` of fix 7 with a dated package snapshot, or record the resulting image digest, so that a rebuild is repeatable. What is known today: Docker Hardened Images have been free under Apache 2.0 since 17 December 2025 and need a free Docker account to pull. A free hardened Python image is confirmed; a free PostgreSQL 17 image is **unconfirmed** ("full catalog access" is listed as a paid feature), and the free tier has no patch deadline ([DHI docs](https://docs.docker.com/dhi/)). They could not be scanned in the time available, so their benefit is unmeasured. Chainguard's free tier offers only `latest` tags, which conflicts with pinning.

**Eat your own cooking.** Stagix's own repo is the first project of Bob's watcher (Phase 2b), so findings on Stagix itself appear before the pilot. The gate above stays the release control; Bob's fixer (Phase 7) later adds the proactive fix branch.

### (d) What can honestly be promised

Nobody can guarantee that no CVE will ever affect a system. Unknown flaws exist. Advisories are published after a build ships. Some flaws never get a CVE or a database record. Malicious releases can go undetected for a time. Scanners do not look for mistakes in Stagix's own code. And Stagix depends on things it does not control: the model provider, the host kernel, GitHub, PyPI and npm.

What can be promised, and shown with records, is this:

1. **Nothing ships with a known, fixable vulnerability of any severity** (owner decision, 18 December 2026: every confirmed vulnerability is fixed at once and a pull request is raised), or it ships with a written exception. Nothing ships with a match on the CISA KEV list. A known critical or high issue with no fix ships only with an entry in the exception register.
2. **Every deployed version is re-checked every day** against public databases (OSV.dev, the GitHub Advisory Database, the CISA KEV list), including the parts scanners miss.
3. **Every exception is written down** with a reason, an owner and an expiry date, and the gate fails when it expires.
4. **A fix pull request is raised the same day a confirmed vulnerability is found**, by the daily re-check, for any severity. Merging it still needs a person's review.

The audit's suggested wording for customers and for Security follows; after the owner's decision, read "at or above the agreed severity" in it as "of any severity" and "within an agreed number of days" as "with a fix pull request raised the same day": "At release time, every third-party component in the build is checked against public vulnerability databases (OSV.dev, GitHub Advisory Database, CISA KEV). A release ships only with zero known vulnerabilities that have an available fix at or above the agreed severity, or with a documented, time-limited exception. Deployed versions are re-checked daily, and newly published critical or actively exploited issues are patched within an agreed number of days." To match the four-part gate, one sentence is added: "Known critical or high issues with no available fix, and any issue known to be exploited, are listed with a reason, an owner and a review date." This still does not promise that no reported CVE affects Stagix; it promises that every known one is either fixed or written down.

One clarification on CVE numbers. Ids for 2026 with six digits after the year are real: runc, containerd, Docker, uv, FastAPI, Claude Code and PostgreSQL all print such ids in their own advisories. This document still states a CVE id as fact only where a verified note confirms it. Ids that appear only in scanner output (for example the Debian and Go findings in the image scan) are in the scan results on disk and are not repeated here.

## Every decision in one table

Each row is one job, the component picked for it, its licence, the version to pin as of 18 December 2026, the reason, and the runner-up. "Own code" or "In-house" means code written inside Stagix, which carries no licence cost. Every pick is free of licence fees for private commercial self-hosted use. One is not open source: the Claude Code CLI bundled in the Claude Agent SDK is proprietary and is used under Anthropic's Commercial Terms of Service (cost: model API usage only). Stagix already depends on it today. The conditions to know about are flagged after the tables.

### Platform, security and operations

| Job | Pick | Licence | Version to pin | Why | Runner-up |
|---|---|---|---|---|---|
| Saved task steps, retries, cancel, resume | DBOS Transact for Python, inside the orchestrator. **Test first:** a two-day spike against the existing worker made restart-safe by hand decides | MIT | 3.8.0 | Library, not a server; only needs Postgres; no advisories found. An interrupted step starts over, cancel waits for the next step, and workflows must be deterministic, so `agent_run` needs hand-written re-attach logic either way. A single executor recovers without Conductor (paid) | Procrastinate 3.12.0 (MIT; job-level only, seeking maintainers); or the existing worker with `task_steps` and a `FOR UPDATE SKIP LOCKED` claim, which wins if the spike fails |
| Stronger sandbox isolation | Step 1 now: `userns-remap` plus a custom seccomp profile on the patched runc. Step 2, **test first**: gVisor `runsc` on the real host (WSL2 kernel, Chromium, `userns-remap`, `--directfs=false`); adopted only when the tests pass | Apache-2.0 | release-20261214.0 (floor release-20261130.0; a DirectFS bypass may still be open) | No hardware virtualisation needed; works on one machine and later as a Kubernetes RuntimeClass | Kata Containers 4.4.0 (needs KVM; 14 advisories in 2026); Kata under WSL2 stays rejected |
| Host container engine | Docker Engine, containerd, runc | Apache-2.0 | Engine 29.10.2; containerd 2.4.3; runc from the Docker packages: 1.5.4 or later once packaged, 1.5.3 with a dated exception until then (not hand-installed) | Only maintained lines; fixes known escapes | containerd 2.3.8 or long-term 2.0.14 |
| Starting sandboxes | In-house launcher service that alone holds the Docker socket | Own code | n/a | A path filter cannot stop a privileged container request; a fixed template can | wollomatic/socket-proxy (MIT per a secondary source), interim only |
| Repo environment build | Dev Container spec via `devcontainer build` on BuildKit; otherwise a default base image plus a setup script from the Project Manager. Dev Container Features refused in the first version unless they come from a registry on a named allowlist | MIT (devcontainers/cli), Apache-2.0 (BuildKit) | devcontainers/cli 0.93.0; BuildKit v0.35.2 or later | Many repos already have the file; lock file for features; cache by input hash | Cloud Native Buildpacks (unsourced); Kaniko and Nixpacks rejected. Considered, rejected for now: Railpack v0.46.1 (MIT; pre-1.0, frequent changes in build behaviour) |
| Outbound network for a project that needs it | Smokescreen, deny by default | MIT | v1.0.1 | Purpose-built; blocks private address ranges; no 2025-2026 advisories | Squid 7.8 (GPL-2.0; run 7.7 or later; nine advisories in 2026) |
| LLM gateway | Keep the in-house gateway; add exact pre-authorisation and provider adapters | Own code | n/a | Holds the real key; LiteLLM had two malicious releases and KEV-listed flaws in 2026. Caveat: own code holding the real key gets no outside review | Envoy AI Gateway or Bifrost (Apache-2.0 per roundups; not verified). LiteLLM only at 1.114.1, never 1.82.7, 1.82.8 or 1.107.0 |
| Secret scan of returned changes | gitleaks | MIT | v8.30.1 | Stable, no advisories | Betterleaks v2.0.3 (MIT; young; at least 1.10.0) |
| Static checks of returned changes | Opengrep with own or permissive rules | LGPL-2.1 | v2.2.0 (at least 1.30.2) | Free engine without a rules-licence condition. "Good enough", and worth nothing until a named starting rule set exists: Stagix must write or choose permissively licensed rules | Semgrep CE v1.190.0 (LGPL-2.1 engine; rules are internal use only, no redistribution) |
| Static checks of Stagix's own Python | Bandit | Apache-2.0 | 1.9.4 | No advisories | Opengrep |
| New-dependency check on a diff | osv-scanner | Apache-2.0 | v2.8.0 | No advisories of its own; includes malicious-package data | pip-audit v2.10.1 (Apache-2.0), Python only |
| Hidden-character check | In-house scan of added lines | Own code | n/a | About 30 lines; no npm dependency | `anti-trojan-source` (not evaluated) |
| Hidden-instruction screening of input | Structure (author allowlist, data blocks, stripping), no classifier | Own code | n/a | No classifier is reliable; Rule of Two | Llama Prompt Guard 2 (rejected: Llama 4 Community License, not open source) |
| Second-model review | Judge step through the in-house LLM gateway, per-project switch, off by default; built after the pilot gate (Phase 5) | Own code | n/a | Published designs put it after fixed checks; value must be measured | Human review only |
| SBOM of Stagix's own images | Syft | Apache-2.0 | 1.57.2 as run (floor 1.52.0; 1.58.0 after the cool-down) | Run and checksum-verified on 18 Dec 2026 | osv-scanner image scan |
| Vulnerability match and release gate | Grype, `--only-fixed --fail-on high`, plus three rules: any CISA KEV match blocks, fixed or not; every unfixed critical or high must be in the exception register; a fixable medium older than 30 days blocks | Apache-2.0 | 0.122.1 as run (floor 0.104.1; 0.124.0 after the cool-down) | Offline matching of stored SBOMs; daily re-run in seconds | osv-scanner v2.8.0 as a cross-check; Trivy only at 0.72.0 or later, pinned by digest |
| Lockfile audit | osv-scanner on `uv.lock` (the tool already picked for the dependency check). `uv audit` (experimental) and pip-audit are optional cross-checks, not gate tools | Apache-2.0 (osv-scanner; pip-audit) | osv-scanner v2.8.0; cross-checks: uv 0.13.17 (floor 0.13.10), pip-audit v2.10.1 | One tool covers both jobs; its documents list `uv.lock` as supported | pip-audit v2.10.1; `uv audit` |
| Service and sandbox base image | `python:3.12.16-slim-trixie` with `apt-get upgrade` (or a dated snapshot, so a rebuild is repeatable). Final for the sandbox image. For the three service images, **test first**: scan Docker Hardened Images and distroless with the same tools and thresholds | Image licences not stated in the notes | By digest | Debian 13 is current stable; about 40% fewer findings measured | Docker Hardened Images (Apache-2.0, free with a Docker account; Python confirmed, PostgreSQL unconfirmed; no patch deadline) |
| Database | PostgreSQL 17 | PostgreSQL licence | `postgres:17.12-trixie` by digest | Already the only store; 72 CVEs fixed since 17.10 | none |
| Web framework | FastAPI and Starlette (already used) | Not stated in the notes | FastAPI 0.168.3 (floor 0.163.2; lock has 0.166.0); Starlette 1.10.0 (floor 1.3.1) | Lock is already above both floors | none |
| Company sign-in | Direct OpenID Connect to Microsoft Entra ID (authorisation-code flow with PKCE); token checks with PyJWT only. Authlib is ruled out (31 advisories in 2026). Required checks: state, nonce, PKCE, explicit algorithm list, issuer, audience, tenant id | MIT (PyJWT) | PyJWT 2.15.1 (floor 2.15.0) | No broker to run or patch while there is one identity provider | Keycloak 26.8.3 (Apache-2.0; heavy; 18 advisories in 2026); joserfc 1.8.0 (BSD-3-Clause; floor 1.7.7) |
| Local break-glass passwords | Keep the existing scrypt hashing | Python standard library | n/a | Already built and tested | argon2-cffi 25.1.0 (MIT) |
| Secret store | SOPS with age, into Compose secrets | MPL-2.0 (SOPS), BSD-3-Clause (age) | SOPS v3.13.3 (floor 3.13.2); age v1.4.0 | No extra service on one machine. "Good enough": on one machine it protects only if the age key is kept off that machine | OpenBao v2.7.4 or later (MPL-2.0; 47 advisories in 2026) for a second machine |
| Permission rules | One `can(user, action, resource)` function in code | Own code | n/a | A dozen roles do not justify an engine | Cedar (Apache-2.0) |
| Admin change log | Append-only `audit_log` table with a hash chain | Own code | n/a | No new product; tamper-evident | pgaudit (statement logging only; unsourced) |
| Web interface | Keep vendored Preact and htm, no build step; add a strict Content-Security-Policy | MIT (Preact), Apache-2.0 (htm) | Record version and SHA-256 | No install-time dependency tree, no server-side rendering surface | Vite with React, client-only (unsourced) |
| Notifications (all features) | One in-house sender: in-app inbox (Phase 1b), SMTP (Phase 2b), Slack incoming webhook and Teams Workflows webhook (Phase 6b; Slack was not researched) | Own code; Teams Workflows licensing unconfirmed | n/a | A few HTTP posts; no new dependency | Apprise v2.4.0 (BSD-2-Clause; floor 2.3.0; never load remote config) |

### Telemetry

| Job | Pick | Licence | Version to pin | Why | Runner-up |
|---|---|---|---|---|---|
| Session system of record | Postgres append-only `session_events` table, written only by the orchestrator | PostgreSQL licence (permissive) | `postgres:17.12-trixie`, pinned by digest | Already running; idempotent inserts; platform can enforce the content rule itself; no new service | ClickHouse, only if Postgres analytics become slow (its 2026 critical CVE id is unverified) |
| Large bodies (prompts, responses, tool output, diffs) | Small blobs in a Postgres `bytea` table (`session_blob_data`); at seal, one packed, compressed, per-project encrypted file per session on a `telemetrydata` volume; behind `put`/`get`, indexed by `session_blobs` with a `codec` column (zlib now, zstd later) and reference counting. De-duplication by block is **test first** (a saving, not a necessity) | In-house; `cryptography` already a dependency via `pyjwt[crypto]` | n/a | No object store to patch; content addressing removes the repeated conversation prefix; key destruction ends a project | SeaweedFS (Apache-2.0), newest release only (4.58 or later), IAM explicit, ports private, object lock untested. MinIO community: AVOID (archived). Garage (AGPL-3.0): no versioning |
| Authoritative capture of model calls | Recorder in the in-house LLM gateway `proxy()` plus an on-disk spool. A failed spool write refuses the model call (fail closed); a disk high-water mark raises an alert; the spool files are encrypted with a gateway-held key | In-house | n/a | Outside the agent's reach; sees full bodies without the CLI's 60 KB cut | CLI `OTEL_LOG_RAW_API_BODIES` (in-sandbox, truncated, thinking redacted) |
| Authoritative capture of tool calls | Recorder in the in-house MCP gateway, all JSON-RPC methods | In-house | n/a | Same; closes the "only `tools/call` is logged" gap | none |
| Live transcript out of the sandbox | SDK `SessionStore` adapter posting to a token-checked ingest route on the LLM gateway | Claude Agent SDK: MIT. Bundled Claude Code CLI: proprietary, Anthropic Commercial Terms (not open source) | `claude-agent-sdk` 0.2.199 (bundles CLI 2.1.352; CLI floor 2.1.260); confirm bundled CLI at the tag | Purpose-built mirror, called per transcript batch; no credentials in the sandbox. After a hard kill only the gateway record and the batches already mirrored survive | Orchestrator tails `/task/out/transcript.jsonl` with periodic `docker exec` (no image change, no live detail) |
| Tool timing and decisions from inside | CLI OTLP log events over `http/json` to one gateway route; metrics and traces off. **Test first:** not built in Phase 2 if transcript timestamps give tool duration within one second | Same SDK/CLI | CLI 2.1.352 | One small JSON route; traces are beta and may change | OpenTelemetry Collector (Apache-2.0, v0.167.0 or later) when platform metrics are added |
| Event naming | Own schema; `gen_ai.*` names in `attrs` with `semconv_version` stored per row | Apache-2.0 (OpenTelemetry; not confirmed in notes) | Record the version used; conventions are "Development" status | Easier later export without depending on an unstable format | `claude_code.*` names only |
| Secret redaction patterns | gitleaks rule set loaded as regexes at ingest, after exact-match masking of platform-known secrets. **Test first:** if any rule is slow or fails to compile in Python `re`, use `google-re2` | MIT | v8.30.1 | Stable, no advisories found; rules reusable without running a scanner per blob | Betterleaks (MIT, 1.10.0 or later, current 2.0.3; young, one high advisory fixed in 1.10.0) |
| Tamper evidence | Per-session hash chain, seal row, daily root committed to an external git repository (the chain and seal in Phase 2; the daily external anchor in Phase 4) | In-house | n/a | Detects edits, including by a database administrator, with no extra product | SeaweedFS object lock bucket (behaviour untested) |
| Session viewer and analytics | Built-in task timeline page plus SQL views over numbers | In-house | n/a | Only way to enforce "content to owner and Project Manager" for free | Phoenix (Elastic License 2.0, 23.0.0 or later, operators only) or Langfuse (MIT core v4.101.0; roles, retention, masking, audit logs need a paid key) |
| Live progress | Polling `GET /api/tasks/{id}/events?after=seq` every 2 s via existing `useLoad` | In-house | n/a | No new server mechanism; events are already in Postgres | Server-sent events endpoint |
| Pull request outcome | Poller in the orchestrator using the GitHub App | In-house | n/a | Ports bind to localhost, so webhooks cannot arrive | Signed webhooks once the platform is reachable |
| Queue between capture and store | None; gateway spool plus idempotent Postgres inserts | n/a | n/a | A queue is one more thing that can lose data | NATS, Redis Streams, Kafka |
| Reading content for audit | **Owner decision.** Proposed: a named `auditor` role granted by an organisation admin for a stated purpose and period, every read logged in `content_reads`; and a minimum `content_days` | In-house | n/a | The owner asked for audit; without a decision only the Project Manager can read content | Project Manager only |

### Agent optimisations and tool safety

| Job | Pick | Licence | Version to pin | Why | Runner-up |
|---|---|---|---|---|---|
| Store and approve agent optimisations | In-house tables and endpoints in the orchestrator, on the existing Postgres. One approver who is not the author for Tier A and Tier B (can be the Project Manager); a second approver is an optional setting; Tier C stays with an organisation admin | Own code | n/a | Reuses `_can_decide` and the scope walk; no new service, accounts or trust boundary | A separate registry product (none self-hostable was found) |
| Deliver skills, commands and subagent files to the agent | Local plugin folder per scope via SDK `plugins=[{"type":"local"}]` with `skills=[exact names]` | Part of Claude Agent SDK (MIT; bundled CLI proprietary, Anthropic Commercial Terms) | `claude-agent-sdk` 0.2.199 (bundles Claude Code CLI 2.1.352; CLI floor 2.1.260) | Namespaced, versionable, does not need the `project` setting source | Files in `/home/agent/.claude` with the `user` source |
| Scan a proposed skill bundle | Cisco skill-scanner, core analyzers, offline. Advisory only and **test first**: kept only if it finds something the in-house checks miss | Apache-2.0 (LICENSE text; GitHub detector says NOASSERTION) | 2.3.3 (must be >= 1.0.2) | Free, runs with no LLM and no network; advisory signal only, was bypassed in research | Snyk agent-scan (rejected: needs `SNYK_TOKEN`, daily limit, vendor cloud) |
| Structure, file-type, invisible-character and capability checks | In-house deterministic checks | Own code | n/a | Cannot be talked out of a verdict; no maintained open-source tool for invisible Unicode in agent config was verified | none |
| Syntax and token cost of a bundle | `claude plugin validate` and `claude plugin details` | Part of Claude Code CLI (proprietary, Anthropic Commercial Terms) | CLI 2.1.352 | Free and local; gives always-on token cost | In-house token estimate |
| Measure a change before release | Fixed test set run as ordinary Stagix tasks (`kind = "eval"`), three runs per arm. Optional and informative for Tier A, not a blocking gate (a smoke test, not a measurement). No `rollout_percent` and no pass-rate rollback in the first version; manual rollback and rollback on an `init` mismatch stay | Own code | n/a | Uses our sandbox, gateways, limits and verification as grader | `claude plugin eval` (unconfirmed through a self-hosted gateway; own OS sandbox) |
| Lock agent configuration in the sandbox | `managed-settings.json` baked into the sandbox image plus `setting_sources=[]` (**test first**, before release delivery is built) | Part of Claude Code CLI (proprietary, Anthropic Commercial Terms) | CLI 2.1.352 | Managed keys cannot be overridden by repo files; effect on SDK plugins is UNVERIFIED and must be tested | `setting_sources=[]` and platform hooks alone |
| Tool definition pinning (List B item 15) | In-house MCP gateway with `tool_servers` and `tool_definitions` tables, SHA-256 per tool. Allowed methods: `initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`; everything else refused and logged | Own code | n/a | Small change to existing gateway; blocks silent description changes | Docker MCP Gateway (avoid: archived per verified notes) |

### BA work

| Job | Pick | Licence | Version to pin | Why | Runner-up |
|---|---|---|---|---|---|
| How a BA session runs | A task type (`tasks.kind = 'analysis'`) in the existing sealed sandbox, one fresh sandbox per round that resumes the same SDK session from the session store; free-text replies as well as options; capped by money and rounds (configurable); state in Postgres; a repo is optional (`tasks.repo` nullable for `analysis`) | In-house | n/a | Reuses queue, task token, money reservation and roll-up with no new service; nothing idle while waiting for people | A live paused container using the Agent SDK `AskUserQuestion` tool (idle cost, lost on restart) |
| Spec artifact shapes | In-house templates borrowing OpenSpec deltas, Kiro-style EARS criteria, Spec Kit clarify and analyze checks | MIT for Spec Kit, OpenSpec, BMAD (reference only; BMAD names are trademarks) | Reference only: spec-kit v1.5.1, OpenSpec v2.4.1, BMAD-METHOD v7.2.1 | They are Markdown templates and prompts; the platform already owns sandbox, queue and review | Run OpenSpec tooling in the sandbox (adds npm packages and third-party prompt files) |
| PDF text extraction | pypdf in a no-network throwaway container with memory and time limits. **Test first** on 10 real documents: if more than 5% of table cells are lost, Docling is on by default | BSD-style (exact SPDX id not confirmed) | 7.4.1 (earlier floor 6.20.0 is wrong; always latest) | Small, pure Python; 83 advisories in 2026 are nearly all memory or loop faults, which limits contain | Docling |
| Word text extraction | python-docx in the same converter container; also used for `.docx` export of an approved spec (PDF through a print view) | MIT | 1.2.0 | Small, no advisories found; slow-moving | Docling |
| Complex layouts and tables (optional, off by default) | Docling in the same converter container | MIT | 2.159.1 (floor 2.154.0; earlier floor 2.131.0 is wrong) | Better tables and layout; heavy 2026 advisory stream means it needs auto-upgrade | MarkItDown 0.1.10 (MIT, still 0.x) |
| Tracker reads for the BA agent | Thin in-house read-only tools on the existing MCP gateway calling the tracker REST API | In-house | n/a | A handful of calls is needed; far smaller attack surface than a large third-party server; token stays in the gateway | mcp-atlassian (MIT, floor 0.24.9, latest 0.24.10, stdio only) and azure-devops-mcp (MIT, v2.11.1) |
| Tracker writes | Platform code after a `publish` approval, create-only, capped, tagged with the session id | In-house | n/a | Removes the model from the write path | None acceptable: write tools for the model are rejected |
| Requirement quality check | Separate model round judging against INVEST and unambiguous, verifiable, singular, plus fixed coverage checks in code | In-house | n/a | Research finds judging workable with explicit criteria; coverage is checkable without a model | Human review only |
| Input screening | Plain-code stripping and flagging at conversion and again before hand-off | In-house | n/a | Deterministic, no new service; flags inform the approver | A model-based injection classifier (not evaluated) |
| Spec output from the agent | The SDK's structured output (`output_format`) as the primary route, with the server-side schema check kept; the exact option is to be confirmed against the SDK | Part of Claude Agent SDK | SDK 0.2.199 | The SDK re-prompts on a mismatch, so a bad file no longer wastes a paid round | `spec.json` file checked by schema (the fallback) |
| BA gates | The requester confirms requirements and breakdown; a second person for publishing to an outside board, and per project for "before coding tasks start" | In-house | n/a | A coding task needs no approval today and every pull request is still reviewed; removes the one-person deadlock | A second person at every gate (the first draft) |
| Traceability | A SQL view over existing foreign keys plus one join table (`criterion_requirements`) | In-house | n/a | Fewer places for the chain to be wrong | A free-form `trace_links` table (the first draft) |
| Criterion check after a coding task | Separate read-only `verify` task. **Test first:** kept only at 90% agreement with a person on 20 criteria | In-house | n/a | Doubles the runs for an unproven signal | Tests named with criterion ids, reported by the existing verification step |

### Boards, git hosts and chat

| Job | Pick | Licence | Version to pin | Why | Runner-up |
|---|---|---|---|---|---|
| Azure DevOps identity | Microsoft Entra service principal with a certificate, one per Stagix project | Service, not software; possible one Basic seat per identity per organisation (needs a real test) | REST `api-version=7.1` | Short-lived tokens, not tied to a person, Microsoft's replacement for PATs (global PATs end 27 Jan 2027). The seat test and the app registration start in Phase 0 because of lead time | Organisation-scoped PAT (only option for Azure DevOps Server) |
| Entra token request | In-house client assertion with PyJWT and `httpx2` | MIT (PyJWT) | PyJWT 2.15.1 (floor 2.15.0) | Already a dependency; no new package | `azure-identity` (MIT by prior knowledge, not re-verified) |
| Azure Boards and Azure Repos client | In-house REST client in `sources/azure_boards.py` and `githosts/azure_repos.py` | In-house | REST `api-version=7.1` | Unattended identity; a handful of calls; keeps board text away from the model as a tool | `@azure-devops/mcp` (MIT, 2.11.1; needs a signed-in user for the remote server) |
| Jira identity | Atlassian service account with OAuth 2.0 client credentials | Service; up to five service accounts free | Jira Cloud REST v3 through `api.atlassian.com/ex/jira/{cloudId}` | About 60-minute tokens (confirm), scoped, no Marketplace app | Scoped API token with expiry |
| Jira client | In-house REST client in `sources/jira.py` | In-house | n/a | About ten calls; avoids a heavy advisory stream | mcp-atlassian (MIT; floor 0.24.9, latest 0.24.10; adopt with care, stdio only) |
| Getting events | Polling loop as base, optional webhook route | In-house | n/a | Stagix binds to localhost today; Azure DevOps hooks are unsigned and can lose events | Webhooks only |
| Chat trigger | Deferred | n/a | n/a | Needs a Teams bot registration that the notes did not verify | Teams bot later |

### Bob

| Job | Pick | Licence | Version to pin | Why | Runner-up |
|---|---|---|---|---|---|
| Advisory data for matching (Bob) | OSV.dev dumps, mirrored locally | Per source: mostly CC-BY 4.0, RustSec CC0, Ubuntu CC-BY-SA 4.0; drop Chainguard/Wolfi records (CC-BY-NC-ND) | n/a (data; sync by `modified_id.csv`) | One format, exact version ranges, includes malicious-package records; offline matching keeps the dependency list private | GitHub Advisory Database API alone |
| "Exploited now" signal (Bob) | CISA KEV JSON feed | CC0 1.0 | n/a | Authoritative exploitation flag and due dates | VulnCheck KEV (needs account and prominent attribution) |
| Exploit likelihood (Bob) | FIRST EPSS daily file | No formal licence text found; free per the site; credit FIRST, do not redistribute until wording is confirmed | n/a | Daily probability, free | CVSS alone |
| SBOM per repo commit (Bob) | Syft (**test first**: may be needed only for image SBOMs) | Apache-2.0 | v1.58.0 (floor 1.52.0), by checksum, after a 7-day wait | Reads lockfiles without running project tooling; few advisories | cdxgen (Apache-2.0; 48 advisories in 2026; only in a no-network sandbox) |
| Matching engine (Bob) | In-house matcher: SQL prefilter plus osv-scanner `--offline`. "Good enough", kept small. **Test first:** SBOM input against lockfile input on five repos | Apache-2.0 | v2.8.0, by checksum, after a 7-day wait | No network after download; no advisories of its own; version-range logic not rewritten in-house | Dependency-Track 5.2.3 (Apache-2.0; a whole extra service and database) is the fallback if the in-house work grows |
| Second-opinion scan (Bob) | Grype, weekly. Not in Bob's first build; a later step | Apache-2.0 | v0.124.0 (floor 0.104.1) | Independent database build; catches one-tool blind spots | Trivy >= 0.72.0 (two compromises in 2026; not primary) |
| Python package mirror behind the package gateway | devpi-server (**test first**: no cool-down feature was found; if upload times do not pass through, dropped and the gateway caches by itself) | MIT (per PyPI metadata) | devpi-server 6.21.0, devpi-web >= 5.2.0, devpi-common >= 4.1.2 | Light, single ecosystem, no usage cap | Pulp 3.126.2 (GPL-2.0, heavy) |
| npm package mirror behind the package gateway | Verdaccio (**test first**: cool-down through its package-filter plugin; same fallback) | MIT | v6.11.5 (floor 6.10.1) | Light, single ecosystem, no usage cap | Sonatype Nexus CE (capped at 100,000 components or 200,000 requests a day) |
| Rule enforcement on package fetches (cool-down, malware block, per-task log) | In-house `pkg-gateway`, same pattern as the LLM and MCP gateways. The cool-down waiver covers the target version and the minimum transitive versions the resolver needs, each with no malicious-package record | Own code | n/a | Reuses the task token and ledger; rules stay in platform code; no new product | Rely on client settings (`uv exclude-newer`, npm `min-release-age`) only |
| Dependency fix engine | A lockfile-only bump runs without a model first (resolver, re-scan, build and tests by the platform). A Stagix agent task driven by a structured work order starts only when the resolver, build or tests fail. Strategy 7 (advisory-guided mitigation) is on by default, can be switched off per project, and is always "not verified". Bob calls the `GitHost` interface | Own code | n/a | Handles breaking upgrades; all limits and privacy rules already apply | Renovate (AGPL-3.0 engine; closed-source free edition; repeated 2026 command-execution advisories) |
| Reachability | Not assessed in the first build; govulncheck for Go later | n/a | n/a | No free self-hosted tool covers Python and npm; coverage claims unverified | Semgrep Supply Chain (hosted, free only up to 10 contributors) |
| What Bob covers | Finds language packages, GitHub Actions and (from an image SBOM) base images and OS packages; fixes Python and npm packages in the first build; everything else notifies | n/a | n/a | Stated in the coverage table in the Bob section; the project's own code is out of scope and is covered by the scan step | n/a |
| VEX export (Bob) | Not in the first build; a later step | n/a | n/a | Keeps the in-house matcher small | OpenVEX document |

### Licence conditions and costs to keep in view

- **Elastic License 2.0 (Arize Phoenix).** Not an open-source licence. It is a runner-up only, for operators, and is not adopted.
- **AGPL-3.0 and GPL-2.0 (Grafana, Garage, MinIO, Renovate's engine, TruffleHog; Squid, Pulp).** Free to run unmodified for internal users; duties arise on modification plus network offering (AGPL) or on distribution (GPL). This is the researchers' reading of the licences, not legal advice. None of these is a first pick. MinIO community edition is rejected outright because the repository is archived and unmaintained.
- **Rules licences.** Semgrep's own rules allow internal use only and may not be redistributed or offered as a service, so the pick is Opengrep with rules Stagix writes or that are permissively licensed.
- **Data licences.** OSV sources are mostly CC-BY 4.0 (credit required) and Ubuntu's is share-alike; Chainguard and Wolfi records are non-commercial and no-derivatives and must be dropped at import. CISA KEV is CC0. FIRST EPSS has no formal licence text; credit FIRST and do not redistribute scores until the wording is confirmed.
- **Paid-only features.** Langfuse's roles, retention, masking and audit logs need a paid key; DBOS Conductor is a separate commercial product; Docker Hardened Images charge for patch deadlines and full catalogue access; Renovate's free self-hosted edition is closed source. None of these features is relied on.
- **Not open source.** Llama Prompt Guard 2 (Meta's community licence) and HashiCorp Vault (not open source since 2023, unsourced) are rejected.
- **Archived upstream.** Docker MCP Gateway and MinIO community edition: avoid.
- **Services with terms of their own.** Context7's server code is MIT, but it is a client to a hosted documentation service with its own terms and usage tiers; check "no licence cost" against that service **(from general knowledge, not verified)**. Teams Workflows webhooks may depend on the Microsoft 365 plan (unconfirmed).
- **Possible seat costs.** An Azure DevOps application identity needs the Basic access level to reach Azure Repos. Basic is free for the first five users, and whether an application identity may use a free seat could not be confirmed. It needs a real test on the target organisation. The same open question applies to a Jira service account given product access.
- **Licences confirmed late, and the one proprietary part.** Confirmed against each project's LICENSE file on 18 December 2026: gVisor, Kata Containers, runc, containerd, Docker Engine (moby), Cedar and htm are Apache-2.0; Preact and the Claude Agent SDK for Python are MIT. The Claude Code CLI binary that the SDK bundles is not open source: its LICENSE.md says "All rights reserved" and use is under Anthropic's Commercial Terms of Service. It has no licence fee, only model API usage, but it is the one proprietary component in the stack, and it is the agent itself. Still unconfirmed: uv, FastAPI, Starlette, the base images, pypdf's exact licence id, OpenTelemetry, wollomatic/socket-proxy and azure-identity.

## New and changed database tables

Everything stays in the one Postgres database. Several sections above proposed the same table from different angles; where that happened the tables are merged here, and this list is the one to build from. In particular there is one `pull_requests` table, one `eval_cases` table, one `notifications` table with one `notification_channels` table, and one set of new columns on `tasks`, `accounts`, `memberships` and `project_repos`.

### Core, shared by every feature

| Table | New or changed | Key columns | Purpose |
|---|---|---|---|
| `task_steps` | New | `task_id`, `seq`, `kind`, `round`, `status`, `started_at`, `finished_at`, `exit_data` JSON | The saved steps of a task; what makes resume, cancel and progress possible |
| `verify_runs` | New | `task_id`, `round`, `name`, `exit_code`, `duration_ms`, `output_ref` | Result of each platform-run check |
| `judge_reviews` | New | `task_id`, `round`, `model`, `verdict`, `reasons`, `cost_usd`, `human_override` | Second-model verdicts and how often people overrule them |
| `scan_findings` | New | `task_id`, `round`, `scanner`, `rule`, `path`, `line`, `severity`, `action` | What the scan of returned changes found, and what was done |
| `task_files` | New | `task_id`, `path` | Changed paths per task, for overlap warnings |
| `task_questions` | New | `task_id`, `seq`, `kind`, `text`, `asked_at`, `answer`, `answered_by`, `answered_at` | Agent pauses with a question or a plan |
| `pull_requests` | New (merged from three sections) | `id`, `task_id` (first task), `repo_id`, `number`, `branch`, `base_sha`, `agent_head_sha`, `head_sha`, `state`, `outcome` (open, merged_unchanged, merged_edited, rejected), `merged_at`, `closed_at`, `human_commits`, `human_lines_changed`, `review_comments`, `rounds_used`, `checked_at` | One row per pull request: feedback rounds and outcome tracking |
| `eval_cases` | New (merged from two sections) | `id`, `project_id`, `repo_id`, `base_sha`, `request_blob`, `grader` JSON (verification commands and expected results), `manifest`, `accepted_diff_blob`, `source_task_id`, `added_by_version_id`, `promoted_by`, `active` | The fixed test set of tasks per project |
| `repo_images` | New | `repo_id`, `digest`, `input_hash`, `status`, `built_at`, `sbom_ref`, `scan_summary` | Built environments, cached by input hash and pinned by digest |
| `api_keys` | New | `id`, `owner_login`, `scope`, `key_hash`, `created_by`, `expires_at`, `last_used_at` | Machine sign-in for inbound callers |
| `web_sessions` | New | `id`, `login`, `created_at`, `last_seen_at`, `expires_at`, `revoked_at` | Server-side sign-in sessions that can be revoked |
| `audit_log` | New (append-only) | `id`, `at`, `actor`, `action`, `scope`, `scope_id`, `before`, `after`, `request_id`, `prev_hash`, `row_hash` | Who changed what; admin change log and trigger for notifications |
| `notifications` | New (merged from two sections) | `id`, `login` (recipient), `project_id`, `event`, `priority`, `task_id`, `finding_id`, `title`, `link`, `payload` JSON, `channel`, `thread_key`, `status`, `created_at`, `sent_at`, `read_at` | In-app inbox and outbox for every feature |
| `notification_channels` | New (shared by every feature) | `id`, `scope`, `scope_id`, `kind` (email, slack, teams_workflow), `secret_ref`, `events` JSON, `min_priority`, `set_by`, `last_error` | Where a project's notices go; the URL is a secret and is never shown back |
| `tasks` | Changed (merged) | adds `kind` (code, revise, analysis, verify, security_fix, eval), `parent_task_id`, `base_sha`, `source_ref`, `source_url`, `connection_id`, `on_behalf_of`, `ba_session_id` (BA session), `work_item_id`, `work_order_id`, `agent_releases` JSON, `sdk_version`, `cli_version`; `source` gains `spec` and the board kinds; `issue_number` copied to `source_ref`; `project_id` becomes required; pull request facts move to `pull_requests`; `status` gains `waiting`; `repo` becomes nullable for `kind = 'analysis'` only | One task shape for every kind and source of work |
| `accounts` | Changed (merged) | adds `kind` (person, service), `email`, `external_id`, `disabled_at` | Service accounts, a contact address, the directory identity, and a way to disable a person |
| `memberships` | Changed (merged) | adds `spec_approver`, `can_review`, `sees_security` (all bool) | Named approvers and viewers, set by the Project Manager. `sees_security` is added in Phase 2b |
| `project_repos` | Changed (merged) | adds `verify_commands` JSON, `image_digest`, `image_built_at`, `agent_config_policy`, `host`, `connection_id`, `host_repo_id`, `clone_url` | Checks, pinned image, repo instruction policy and git host per repo |
| `restrictions`, `requests` | Changed | `kind` widened beyond String(10); `restrictions.kind` gains `agent`; `scope_id` and `target_id` get integrity checks | Switch Bob off by level; fix orphan rows |
| `projects` | Changed | adds `spec_approval` (requester, approver), `spec_in_repo` bool, `bob_mitigation` bool, `second_approver` bool, `judge_enabled` bool, `flagged_paths` JSON, `model_ladder` JSON, `plan_first_kinds` JSON, `ba_max_rounds` | Per-project switches: who confirms a spec, whether the spec is written to the repo, strategy 7, and the optional second approver |

### Telemetry

| Table | New or changed | Key columns | Purpose |
|---|---|---|---|
| `sessions` | New | `id`, `task_id`, `run_no`, `trace_id`, `manifest` JSONB, `started_at`, `ended_at`, `next_seq`, `sealed_at`, `event_count`, `head_hash`, `gateway_calls`, `transcript_calls`, `state` (open, sealed, incomplete, mismatch) | One row per agent run; holds the run manifest and the seal |
| `session_events` | New (append-only) | `session_id`, `seq`, `event_uuid`, `source`, `trust` (platform, sandbox), `type`, `ts_source`, `ts_ingest`, `attrs` JSONB (numbers and labels only), `blob_ids`, `redactions`, `semconv_version`, `prev_hash`, `row_hash`; unique (`session_id`,`event_uuid`) and (`session_id`,`seq`) | The system of record for everything that happened in a session |
| `session_blobs` | New | `blob_id` (HMAC-SHA256 under a sub-key of the project key), `project_id`, `size`, `stored_size`, `codec` (zlib now, zstd later), `key_version`, `ref_count`, `last_referenced_at`, `pack_ref`, `created_at`, `deleted_at` | Index of content: small blobs in `session_blob_data`, larger ones in one packed file per session on the `telemetrydata` volume; content never sits in an event row |
| `session_blob_data` | New | `blob_id`, `data` `bytea` (compressed, encrypted) | Small blobs, and every blob of an open session until the seal |
| `session_blob_refs` | New | `session_id`, `blob_id` | Which session uses which blob, so retention never deletes a blob a newer session still uses |
| `session_requests` | New | `session_id`, `event_uuid`, `manifest` JSONB (ordered blob ids plus per-request fields) | The per-request manifest needed to rebuild a request from its blocks |
| `project_content_keys` | New | `project_id`, `key_version`, `wrapped_key`, `created_at`, `destroyed_at` | Per-project content key, wrapped by a master key only the orchestrator mounts |
| `content_reads` | New (append-only) | `id`, `login`, `task_id`, `session_id`, `what`, `at` | Log of every content read, since content is restricted |
| `retention_policies` | New | `project_id`, `content_days`, `numbers_days`, `legal_hold`, `set_by`, `set_at` | Per-project retention inside organisation bounds; the organisation sets a minimum `content_days` as well as a maximum |
| `audit_grants` | New (only if the owner approves the auditor role) | `id`, `login`, `scope`, `scope_id`, `purpose`, `granted_by`, `starts_at`, `ends_at` | A named auditor may read content for a stated purpose and period; every read is in `content_reads` |
| `usage_events` | Changed | add `session_id`, `status_code`, `duration_ms`, `ttft_ms`, `stop_reason`, `error_type` | Stays the fast numbers table for money checks; now records failed calls and timing |
| `tool_calls` | Changed | add `session_id`, `method`, `arguments_blob`, `result_blob`; stop writing truncated `arguments` text | Gateway tool calls with full content in blobs |

### Agent optimisations and tool safety

| Table | New or changed | Key columns | Purpose |
|---|---|---|---|
| `agent_assets` | New | `id`, `scope`, `scope_id`, `kind`, `name`, `required`, `created_by`, `created_at` | One named instruction, skill, subagent, setting, tool or hook at one scope |
| `agent_asset_versions` | New | `id`, `asset_id`, `number`, `files`, `content_hash`, `intent`, `tier`, `capability_diff`, `token_cost`, `status`, `proposed_by`, `proposed_at` | The proposal: one immutable submitted revision |
| `agent_asset_checks` | New | `id`, `version_id`, `check`, `result`, `detail`, `tool_version`, `ran_at` | Result of each automatic check |
| `agent_asset_approvals` | New | `id`, `version_id`, `approver`, `role_at_time`, `decision`, `note`, `decided_at` | Append-only record of each reviewer decision |
| `agent_releases` | New | `id`, `scope`, `scope_id`, `number`, `bundle_hash`, `manifest`, `sdk_version`, `cli_version`, `model`, `effort`, `status`, `created_by`, `created_at` | Immutable hashed bundle of approved versions for one scope |
| `agent_release_pointers` | New | `scope`, `scope_id`, `release_id`, `previous_release_id`, `moved_by`, `moved_at`, `reason` | Which release is live; rollback moves this |
| `eval_runs` | New | `id`, `release_id`, `baseline_release_id`, `case_id`, `arm`, `attempt`, `task_id`, `passed`, `turns`, `cost_usd`, `duration_ms`, `skill_invoked` | One run of one case, baseline or candidate |
| `tool_servers` | New | `id`, `name`, `kind`, `url`, `pinned_ref`, `status`, `approved_by`, `approved_at` | Tool catalogue moved from code (four places) to a table |
| `tool_definitions` | New | `id`, `server_id`, `tool_name`, `definition_hash`, `definition`, `status`, `approved_by`, `approved_at`, `first_seen_at` | Pinned hash of each tool's name, description, input schema, output schema and annotations |

### BA work

| Table | New or changed | Key columns | Purpose |
|---|---|---|---|
| `ba_sessions` | New | `id`, `project_id`, `repo_id` (may be empty), `sdk_session_id`, `max_cost_usd`, `created_by`, `title`, `depth`, `status`, `current_version`, `rounds_used`, `max_rounds`, `created_at` | One BA conversation that spans several sandbox rounds and waits on people |
| `ba_sources` | New | `id`, `session_id`, `kind`, `name`, `external_ref`, `sha256`, `converted_path`, `converter`, `converter_version`, `screen_flags`, `sensitive` | Every input (typed text, document, issue, board item), its converted copy and screening flags |
| `ba_questions` | New | `id`, `session_id`, `round`, `text`, `options`, `answer`, `answered_by`, `answered_at` | Clarifying questions from the agent and the requester's answers; an answer may be an option or free text |
| `spec_versions` | New | `id`, `session_id`, `version`, `content` JSONB, `sha256`, `task_id`, `edited_by`, `created_at` | Immutable snapshot of each draft or edit; approvals point at its hash |
| `requirements` | New | `id`, `session_id`, `version`, `key`, `text`, `kind`, `change`, `source_id`, `source_locator`, `quality` | One requirement with its source reference and added/modified/removed marker |
| `stories` | New | `id`, `session_id`, `version`, `key`, `title`, `as_a`, `i_want`, `so_that`, `out_of_scope`, `must_not_change`, `assumptions`, `invest` | User stories with explicit assumptions and scope limits |
| `acceptance_criteria` | New | `id`, `story_id`, `key`, `form`, `text`, `flags` | Numbered, testable criteria in EARS or Given/When/Then |
| `work_items` | New | `id`, `session_id`, `version`, `key`, `title`, `prompt`, `expected_files`, `test_scenarios`, `wave`, `depends_on`, `confidence`, `status`, `task_id`, `external_ref` | Proposed units of coding work, each one reviewable pull request |
| `criterion_requirements` | New (replaces the free-form `trace_links` of the first draft) | `criterion_id`, `requirement_id`; unique on the pair | The one trace link no foreign key held. The rest of the chain is the SQL view `trace_view` over existing foreign keys |
| `spec_approvals` | New | `id`, `session_id`, `version`, `sha256`, `gate`, `decided_by`, `decision`, `note`, `decided_at` | Who approved which exact version at which gate |
| `criterion_results` | New | `id`, `task_id`, `criterion_id`, `result`, `evidence`, `checked_by_task_id` | Per-criterion pass, fail or cannot-tell for a pull request, from a separate verify run |

### Boards and git hosts

| Table | New or changed | Key columns | Purpose |
|---|---|---|---|
| `connections` | New | `id`, `project_id`, `kind` (github, azure_devops, jira), `base_url`, `external_org`, `external_project`, `auth_kind` (entra_sp, pat, oauth_cc, api_token), `secret_ref` (file name, never the secret), `service_login`, `poll_cursor`, `hook_secret_ref`, `status`, `last_ok_at`, `created_by`, `created_at` | One link from a Stagix project to a board or git host, with its own identity |
| `trigger_rules` | New | `id`, `connection_id`, `tag`, `item_types` JSON, `states` JSON, `area_path`, `repo_id`, `run_as_service` bool, `enabled`, `set_by`, `created_at` | When a board change may start a task, and on which repo |
| `external_identities` | New | `id`, `connection_kind`, `external_org`, `external_id`, `display_name`, `login`, `linked_by`, `created_at`; unique (`connection_kind`, `external_org`, `external_id`) | Maps a board user to a Stagix login for money and privacy |
| `source_events` | New | `id`, `connection_id`, `external_event_id` (unique per connection), `source_ref`, `revision`, `via` (poll, webhook), `received_at`, `outcome` (started, refused, ignored, duplicate), `reason`, `task_id` | De-duplication and a record of every trigger decision |

### Bob

| Table | New or changed | Key columns | Purpose |
|---|---|---|---|
| `advisories` | New | `id` (OSV id, PK), `aliases` JSON, `source_db`, `reviewed`, `is_malware`, `published_at`, `modified_at`, `withdrawn_at`, `summary`, `details`, `severity_vector`, `cvss_score`, `raw` JSON | Local mirror of public advisory records; free text is stored as untrusted data |
| `advisory_affected` | New | `advisory_id` FK, `ecosystem`, `package_name`, `ranges` JSON, `fixed_versions` JSON; index (`ecosystem`, `package_name`) | Fast lookup "which repos have this package" when an advisory arrives |
| `exploit_signals` | New | `cve_id` PK, `kev`, `kev_added`, `kev_due`, `epss`, `epss_percentile`, `ssvc` JSON, `updated_at` | KEV and EPSS signals used for priority |
| `feed_state` | New | `feed` PK, `cursor`, `last_ok_at`, `last_error`, `records` | Sync position and health of each public feed |
| `repo_inventories` | New | `id`, `repo_id` FK `project_repos`, `commit_sha`, `sbom_path`, `tool_versions` JSON, `unresolved` JSON, `created_at`; unique (`repo_id`, `commit_sha`) | One SBOM per repo commit, with what could not be resolved |
| `inventory_components` | New | `inventory_id` FK, `ecosystem`, `name`, `version`, `purl`, `direct`, `scope`, `manifest_path`, `dep_path` JSON; index (`ecosystem`, `name`) | Searchable package list of each repo |
| `project_findings` | New | `id`, `project_id`, `repo_id`, `dedupe_key` unique, `advisory_ids` JSON, `ecosystem`, `package`, `installed_version`, `fixed_version`, `priority`, `status`, `reachability`, `first_seen`, `last_seen`, `snooze_until`, `decided_by`, `decided_at`, `justification` | One row per vulnerability per repo; holds triage state and "not affected" decisions. `status` includes `mitigation_proposed` |
| `bob_work_orders` | New | `id`, `repo_id`, `finding_ids` JSON, `strategy`, `targets` JSON, `advisory_snapshot` JSON, `status`, `attempts`, `task_id` FK `tasks`, `branch`, `pr_number`, `verification` JSON, `created_at` | The structured instruction for one fix and the proof of its result |

Migrations continue from the current head `3cbfb18f8411`, one migration per phase, and from Phase 1b on they run under a separate owner role so the service's own role can be limited to insert and select on the append-only tables.

## The build order: twelve phases, each with a test for "done"

The order follows one idea: make the base safe and provable before adding anything that runs without a person watching. Each phase lists what is in it, why it sits there, what must be true to call it done, and which items from the two lists it covers. A1 to A4 are the four new capabilities. B1 to B16 are the agreed priorities.

| Phase | What is in it | Why in this order | Done when | Covers |
|---|---|---|---|---|
| **0. Patch and gate** | The twelve fixes in "Keeping Stagix free of known vulnerabilities" part (b). The build gate (with its KEV, exception-register and medium-age rules) and the daily re-scan as scripts. The two things with outside lead time are started here: the request for the Entra app registration, and the test of whether an Azure DevOps service principal can hold a free Basic seat. `setting_sources=[]` in the harness. Delete the legacy no-project task path. An Origin check on changing requests. The first-account and setup races. Review the seven open pull requests and run the three remaining issues (the proof of concept's own last check). | Everything else is built on this stack. The fixes are version bumps and a few lines. The repo-settings hole makes every later approval meaningless while it is open. | Every image passes the four-part gate (`--only-fixed --fail-on high`, no KEV match, every unfixed critical or high in the exception register, no fixable medium older than 30 days) or has a dated exception. `docker version` shows Engine 29.10.2, containerd 2.4.3 and the runc that the Docker packages install: 1.5.4 or later once packaged, or 1.5.3 with a dated exception. The daily job has run three days in a row. A repo with a planted `SessionStart` hook and `.mcp.json` runs a task and neither loads. `uv run pytest` and `checks/phase0_checks.py` pass. The first merge rate exists (counted by hand). | CVE requirement; A2 (the hole); part of B4 |
| **1a. Stronger isolation** | Step 1 of the isolation plan: daemon `userns-remap` and a custom seccomp profile on the patched runc. Step 2: the gVisor test on the real host (WSL2 kernel, Chromium and Playwright, `userns-remap` together with `runsc`, wall time, and `--directfs=false`). gVisor becomes the sandbox runtime only if every item passes. | `goal.md` requires stronger isolation before anyone else's code or tasks run. Step 1 works today and adds no new component. It is split from the restart work because the two have different failure modes and different tests: a gVisor or Chromium problem must not block restartable tasks, and the reverse. | All nine live checks pass with `userns-remap` and the custom seccomp profile on runc, including a Playwright task. The gVisor test has been run on the real host and its result is written down: either `runsc` is the runtime and all nine checks pass under it, or the plan stays on step 1 with the reason recorded. | B4 |
| **1b. Restartable tasks and shared foundations** | The two-day DBOS spike, then Foundations 1 to 6: saved steps (with DBOS if the spike passes, otherwise the existing worker made restart-safe by hand), `enqueue_task`, injected `GitHost` and `SandboxDriver`, service accounts, `api_keys`, `audit_log`, the harness in a shared base layer. Cancel. One overall time limit. Server-side sessions and account disable (moved here from the sign-in phase, because they need nothing from outside). The in-app inbox (the `notifications` table and the bell). | Verification rounds, review rounds, scanning, telemetry, Bob and the BA agent all need a task that has saved steps and can be created by code. A real team cannot be piloted on sessions that cannot be ended. Bob's watcher, the pause and the alerts of Phases 0 and 2 all need the inbox. | The spike result is written down and the decision made. Killing the orchestrator mid-task leaves the task running or resumed, not failed, with no second model spend and no second sandbox. A task whose repo was disconnected ends `failed`. Cancel stops the container and the token within seconds. `run_task` has unit tests with fakes. Every changing endpoint writes an `audit_log` row and the chain verifies. A disabled account loses access at its next request. A notice appears in the inbox. A harness change needs no repo image rebuild. | B9, B10 (in-app inbox), B11 (change log, sessions, account disable), B16 (task kinds), defects 1 to 4 |
| **2. Keep everything, count exactly** | The telemetry design: `sessions`, `session_events`, blobs, gateway recorders and spools, the `SessionStore` stream, seal and cross-check, the content route with its read log, live task page. (The retention job and the daily external anchor of the hash chain are not needed for a pilot and move to Phase 4.) The exact money stop and the durable usage outbox. The MCP gateway method allowlist and streaming size cap. The pull request outcome poller. | Later phases are judged by data: did the checks help, did a skill help, did Bob's fix hold. That data must exist first and must be trustworthy. The money fix lives in the same gateway code as the recorder. | The "done" tests in the telemetry section pass: nothing that the gateway recorded is lost with the orchestrator stopped for ten minutes; after a hard kill the gateway record and every batch already mirrored are still there; a forged transcript is flagged `mismatch`; a business unit head gets numbers and a 403 on content. A task with $0.07 set aside cannot end above $0.07. The seven open pull requests show a state. | A3, B7 (outcomes), B9 (live progress), B12 (exact stop) |
| **2b. Bob's watcher and basic notices** | The watcher half of Bob: feed mirror, inventory, matching, findings, the Security page, and notices in the in-app inbox and by email. No AI and no agent sandbox. The Stagix repo is its first project. | It needs only Phase 0 and the inbox from Phase 1b. It gives the most value per line of code, and a pilot team gets findings months earlier than if it waited for the fixer. Until the launcher exists (Phase 4), the inventory job runs its scanner containers through the orchestrator's existing Docker access; `memberships.sees_security` is added here for the Security page. | The first four "done" tests in the Bob build steps pass on the Stagix repo and on one pilot repo: one finding per old package with no duplicate, a feed-health alert when a feed is stale, the Security page shows the finding to the right roles, and a notice arrives in the inbox and by email. | A4 (watcher), B10 (email), CVE requirement (watcher on the Stagix repo) |
| **3. Proof before the pull request** | `verify_commands` and the fix loop. The scan step (secrets, patterns, flagged paths, hidden characters, new dependencies, skipped entries). The intake screen. The feedback loop and "bring up to date". The CI-path rules and onboarding check. Proof and risk labels. (The judge step and overlap warnings are not needed for a pilot and move to Phase 5.) | This is the heart of List B: today the only proof is the agent's word. It needs saved steps (Phase 1b) and the session store for resume (Phase 2). Bob and the BA hand-off both reuse `verify` and `scan`. | A failing test sends the task back and it cannot end `succeeded`. A planted secret, a workflow file change and a zero-width character each block or flag the pull request. A review comment from an allowlisted author produces a new commit on the same branch. The GitHub workflow-approval behaviour for the app has been observed on a real repo and written down. | B1, B2, B5, B6, B13 (proof and risk labels) |
| **3b. Ready for a real team** | The repo image tool (`goal.md` step 4): a hand-run tool that builds a repo's sandbox image with `devcontainer build` or from the default base image plus a setup script, scans it, and pins it by digest in `repo_images`, with the onboarding checklist. A minimum shared host: one machine the team can reach over TLS, with a backup of Postgres and the blob volume that has been restored once as a test. | `goal.md` step 4 is part of its road to a pilot, and a real team cannot use a service bound to localhost on one developer's machine. Both are small next to the full Phase 4 and Phase 6a work, which stays after the gate. | A second repo is onboarded with the tool and its image is scanned and pinned by digest. A team member signs in from their own machine over TLS. A backup has been restored on a second machine. | B8 (image tool), B11 (shared host, backups) |
| **Pilot gate** | Not a build phase. `goal.md`'s gate from proof of concept to pilot: Security has reviewed the design and agreed the isolation level and the agent's identity; no client repo without consent. | Phases 0 to 3b are what `goal.md` asks for in steps 1 to 5 of its road to a pilot, and no more. Everything that is not needed for that (the daily external anchor, the retention job, the judge step, overlap warnings) was moved after the gate. | A real team uses it on real work; merge rate, reviewer time and cost per merged pull request are collected from Phase 2 data. | `goal.md` gate |
| **4. A narrower door and automatic environments** | The launcher service; the orchestrator drops root and the Docker socket. The image tool from Phase 3b becomes automatic: environment builds from `devcontainer.json`, or from the default base image plus a setup script from the Project Manager, run in a build sandbox. The cool-down test, then the in-house package gateway with the devpi and Verdaccio mirrors behind it (or the gateway alone as a caching proxy if the test fails). The retention job and the daily external anchor of the hash chain, moved here from Phase 2. Smokescreen only if a project needs it. | Onboarding a second repo by hand was the main cost found in the proof of concept. The launcher is needed before builds of untrusted repos run anywhere near the orchestrator. Bob's fixer needs the package gateway. | The orchestrator container has no socket and no root. A new repo with a `devcontainer.json` gets a scanned, digest-pinned image with no hand work. A build cannot reach anything but the mirrors. A package version younger than the cool-down is refused. An expired session's content is gone and a blob still used by a newer session is not. The chain head of the day is found outside the database. A sandbox can fetch a package through the gateway and has no other new route out (extend `checks/phase0_checks.py`). | B8, B11 (launcher, retention), part of B4 |
| **5. Changes by approval: agent optimisations, then BA work** | First the agent-optimisation design: proposals, automatic checks, releases, delivery, the managed-settings test, tool-definition pinning, the fixed test set, and manual rollback (no percentage rollout in the first version). Recipes, memory and pause reuse it. Cheaper-model-first is switched on only after the test set can compare models. The judge step as a switch (off by default) and overlap warnings, moved here from Phase 3; the judge waits for the test set so its effect can be measured. Then the BA design: converter container, sessions, the two gates, hand-off, traceability, export, and the verify run if its test passes (board read and publish follow in Phase 6b). | Both are "a person approves before it takes effect" features and share the approval code, the audit log and the test set. Optimisations come first because the BA agent's own instructions and recipes should ship as approved releases. | The "done" tests in those two sections pass: self-approval is refused; a harmful instruction fails the gate; a rollback changes the hash on the next task; a changed tool description hides the tool. One approved spec yields tasks whose pull requests list their criteria, and the matrix shows every hop. Two overlapping tasks warn each other. | A2, A1, B3, B7 (test set), B13 (overlap warnings), B14, B15, B12 (cheaper model) |
| **6a. A proper home and company sign-in** | Company sign-in with Entra ID (direct OIDC, PyJWT only), CSRF tokens, the sign-in lockout in Postgres. SOPS and age, with the age key kept off the machine. The `can()` function. The full shared machine: hardened hosting, monitored backups, someone on call. | Sign-in needs an app registration that the owner does not control (requested in Phase 0), so it must not block earlier phases. `goal.md` puts it after the pilot starts. Server-side sessions and account disable are already in Phase 1b, and the minimum shared host in Phase 3b. | A leaver disabled in the directory loses access within the session timeout. Each of the listed sign-in checks (state, nonce, PKCE, algorithm list, issuer, audience, tenant id) has a test that fails when the check is removed. No secret sits in a plain file. | B11 |
| **6b. Boards, hosts and chat** | `WorkSource` and `GitHost` plugs: Azure Boards, Azure Repos, Jira; tag-started tasks; write-back. Notification channels other than in-app and email (Slack, Teams Workflows). A second model provider if one is wanted. | These need outside access that the owner does not control (a board, a seat, a tenant), so they come last among the integrations. The seat test was started in Phase 0 because of its lead time; its answer is needed here. | A tagged work item starts exactly one task on the right person's budget and the item shows the pull request link. A notice reaches a Teams channel. The seat cost question has been answered by the real test started in Phase 0. | B10, B16 |
| **7. Bob's fixer** | The watcher half was built in Phase 2b. The fixer half lands here: work orders, the model-free bump path, fix tasks, proof, the fixer's notifications, the malicious-package drill, and the advisory-guided mitigation (on by default). VEX export and the weekly second engine are a later step, not part of this build. | The fixer depends on nearly everything: `enqueue_task` and service accounts (1b), telemetry (2), `verify` and `scan` (3), the package gateway (4), the `GitHost` interface (1b, widened in 6b). Running an unattended agent last means it inherits every control. | The "done" tests in the Bob section pass: a lockfile-only bump produces a draft pull request with no model call and a clean re-scan; a draft pull request from an agent fix whose re-scan is clean; a diff touching `.github/` is refused; a test malicious-package record blocks the version and raises the incident notice; a mitigation proposal is titled "proposed mitigation, not verified" and leaves the finding open; a business unit head sees counts and no package names. | A4 (fixer) |

Three notes on the order. First, the phases are not equal in size; Phase 1b and Phase 2 are the largest pieces of restructuring, and Phases 5 and 7 are the largest new features. No effort estimates are given because the notes contain none. Second, three things may cost money beyond infrastructure and model calls, all unconfirmed: an Azure DevOps Basic seat for an application identity, a Jira seat for a service account, and a Microsoft 365 plan that includes the Teams Workflows webhook trigger. Each needs a real test, and the Azure DevOps one starts in Phase 0 because it has lead time. Third, the Kubernetes move (`RuntimeClass`, agent-sandbox warm pools, several orchestrator copies) is deliberately left out of these phases. Four things keep that move a replacement of parts and not a redesign: the launcher interface, the `SandboxDriver` seam (the one place in the code where the sandbox technology can be swapped), Postgres as the only shared state (the only place where services keep data they share), and the blob `put`/`get` interface.

### How many moving parts this adds

Today there are four services: Postgres, the orchestrator, the LLM gateway and the MCP gateway. At the end of Phase 7 there are between seven and ten: the same four, plus the launcher, the feed watcher (from Phase 2b), the package gateway, the two package mirrors (only if the cool-down test shows they earn their place; otherwise the gateway caches by itself), and Smokescreen only if a project needs it. gVisor is added as a runtime only if its test on the real host passes. Everything else is a library inside an existing service (DBOS, if the spike passes), a command-line tool pinned by checksum and run in a throwaway container (gitleaks, Opengrep, Syft, Grype, osv-scanner, the skill scanner if its test passes, the document converter), or a table in Postgres. No queue, no object store, no observability stack, no identity broker, no policy engine, no workflow server and no third-party gateway is added. Railpack was removed from the first version for the same reason. Each of those was considered and has a named runner-up in the decision table for the day it is needed.

## Risks

| Risk | What limits it |
|---|---|
| A sandbox escape through gVisor or runc. A four-flaw gVisor chain reached host root in December 2026 and one bypass may still be open (unconfirmed). | Newest pinned release; the old layers stay (not root, no capabilities, read-only files, gateway-only network); seccomp profile and `userns-remap`; no secrets in the sandbox; daily version check; launcher removes the socket from the web process. gVisor is adopted only after its test on the real host passes, and is also tested with `--directfs=false`; until then `userns-remap` and a custom seccomp profile on patched runc are the extra layer. |
| gVisor makes file-heavy work or Chromium too slow, or Chromium will not start. | Measured in Phase 1a before it is relied on, on the real host; until the test passes the sandbox runs on patched runc with `userns-remap` and a custom seccomp profile; the runtime is a per-project setting; Kata is the named alternative where hardware virtualisation exists (not under WSL2). |
| The plan pins versions that go stale within weeks (heavy 2026 advisory streams). | Fewest possible such components; cool-down plus automated update pull requests; daily re-scan; an owner per fast-moving component. |
| A scanner or build tool is itself compromised (as Trivy and LiteLLM were in 2026). | Pinned by version and checksum; adopted after a wait; run with no network and no secrets; two engines cross-check. |
| The repo's CI runs agent code with secrets after the pull request opens. | CI files blocked or flagged before push; app without the `workflows` permission (to confirm); onboarding check for `pull_request_target`; workflow approval kept on (behaviour for a third-party app untested). |
| Hidden instructions in issues, documents, review comments, advisories or tool descriptions steer the agent. | No classifier is trusted; author allowlists; text wrapped as data; no secrets and no open network in the sandbox; platform checks and a human review on everything that leaves. |
| The restructuring of `run_task` breaks what works today. | Injected interfaces and unit tests first; the nine live checks are the regression suite; one executor until multi-copy recovery is tested. |
| DBOS does not remove the hard part: an interrupted `agent_run` starts over, cancel waits for the next step, and a deploy while a task is pending may be a risk (not confirmed: DBOS's upgrade page was not read). | The two-day spike decides before DBOS is adopted; hand-written re-attach logic is built either way; one executor (a single executor recovers without the paid Conductor); the existing worker made restart-safe by hand is the fallback; Postgres remains the only state store either way. |
| The second model, the cheaper-model ladder or a new skill adds cost without improving results. | Each is a switch; each is judged on the fixed test set and on outcome numbers by release hash; Spotify's experience shows a judge can stop being useful. |
| Too many approvals and notices; people stop reading them. | Risk tiers; daily digests for low priority; caps on Bob's branches and tasks; "not affected" decisions are remembered. |
| Telemetry becomes a store of client code and secrets. | Content in per-project encrypted blobs; redaction before storage; one checked, logged read route; retention job (Phase 4); key destruction at project end. |
| Repo preparation still costs more than the agent saves (`goal.md`'s first risk). | Automatic environments in Phase 4; onboarding checklist; pilot repos with fast tests. |
| An outside dependency stalls a phase (app registration, board access, a seat, Security approval). | All such items are in Phase 6a or 6b or at the pilot gate, after the parts the owner can build alone. The two with the longest lead time (the Entra app registration and the Azure DevOps seat test) are started in Phase 0. |
| A manipulated agent forges or suppresses the in-sandbox stream | Rows are marked `trust=sandbox`; the gateway record is authoritative; the seal compares gateway call count with transcript call count and stores `mismatch` |
| Sandbox or orchestrator dies mid-task and records are lost | Gateways spool to disk before forwarding (a failed spool write refuses the call) and retry without limit; transcript batches leave the sandbox as written; unsealed sessions are marked `incomplete` (after a hard kill nothing is left to reconcile; see the next row) |
| The last tool results before a crash never reach a model call | Stated plainly, not hidden: `/task` and `/home/agent` are tmpfs, so after a hard kill the end-of-run reconcile has nothing to copy. What survives is the gateway record plus every batch already mirrored (`SessionStore`). Tool results after the last model call can be lost; the loss window must be measured; a per-task host volume for `/task/out` is the option if it proves too large |
| Secrets end up stored in telemetry | Exact-match masking by each service of the secrets it holds, then gitleaks patterns, before hashing or writing; a hit raises an alert so the credential is rotated |
| Content leaks to people above the Project Manager | Content only in encrypted blobs behind one checked route; paths, commands and tool names treated as content; analytics views read rows only; every read logged in `content_reads` |
| The ingest routes become an attack surface from the sandbox | Task token required, body size and rate caps, JSON only, no relay to arbitrary destinations, data never executed |
| Postgres and the blob volume fill the disk | Small blobs in Postgres and one packed file per session; block-level de-duplication (a saving, not a necessity; test first); compression; a spool high-water mark with an alert; per-project retention job, disk-usage alert; move blobs to SeaweedFS (newest release only) when a second node is needed |
| A database administrator edits history | Hash chain per session, seal rows, daily root committed outside the application (from Phase 4; before that the chain and seal protect against the application only); app role has INSERT and SELECT only |
| Client content sits in plaintext in the gateway spool | Spool files encrypted with a gateway-held key, or at the least readable only by the gateway user; files deleted on confirmation; provider key masked before spooling |
| Retention deletes a blob that a newer session still uses | Blobs are reference-counted (`session_blob_refs`); the retention job deletes only when no unexpired session references the blob; covered by a "done" test |
| A project deletes content the organisation must keep, or an auditor has nothing to read | The organisation sets a minimum `content_days`; the auditor role is an owner decision (a named, time-limited, logged grant) |
| Deleting content for a client breaks the audit trail | Chain covers blob ids, not plaintext; deletion is itself an event; key destruction leaves numbers verifiable |
| SDK or CLI telemetry format changes (traces beta, `gen_ai.*` in Development) | Raw payloads are stored as opaque JSON with a thin index; `semconv_version` per row; traces not used |
| Outcome labels are wrong on squash or rebase merges | Record `agent_head_sha` and `base_sha`; test both merge styles before trusting merge-rate numbers |
| Losing the master key makes all content unreadable | Back the key file up separately from the database; document recovery; this is a deliberate trade-off for deletion by key destruction |
| A malicious or careless skill passes the scanners (research shows every scanner tested was bypassed) | Strict file-type allowlist, every file shown to a non-author reviewer, tiers, no shell injection or hooks, sealed sandbox, draft PR reviewed by a person |
| Repo `.claude` content or an agent-planted config file steers later tasks | `setting_sources=[]`, deny hook, diff path rule that blocks the PR, managed settings |
| Managed-settings locks also block the platform's own plugin, or do not apply to SDK runs at all (unverified) | Tested before reliance; the design does not depend on them alone |
| Agent tampers with the mounted bundle or forges the `init` report | Root-owned bundle path; hashes verified on the host before copy-in; `init` check treated as an error detector, not a boundary |
| An upstream tool server changes a tool description to steer the agent | SHA-256 pin per tool definition at the MCP gateway; changed tools hidden and blocked until re-approved |
| Approval becomes a rubber stamp or stalls | Capability diff and tier shown up front; Tier A and Tier B need one approver who is not the author (the Project Manager can be that approver), so a small project does not stall; a second approver is an optional setting; self-approval refused |
| A change looks helpful on a small sample but is noise | Said openly: three runs per arm on a fixed test set is a smoke test, not a measurement, so it informs the reviewer and blocks nothing for Tier A; outcomes are grouped by bundle hash after release; manual rollback is one click; no percentage rollout or pass-rate rollback in the first version |
| Stacked instructions from org, business unit and project conflict or bloat the context | Per-scope token and count caps; advisory contradiction check; one plugin per scope |
| A model or SDK upgrade silently changes how approved skills behave | Approved unit includes model, effort, SDK and CLI version; change re-runs the test set |
| Proposal content reveals client work to people above the project | Content visible to author, reviewers and Project Manager only; counts roll up |
| Hidden instructions in a document, issue, board item or comment steer the BA agent | Conversion outside the sandbox strips hidden content; sources are wrapped as data and flagged; the session has no internet, no write tools and no credentials; a person approves the exact text before any effect |
| Injected text passes through an approved spec into the coding agent | Gate 2 shows the exact task prompt; the spec is screened again before hand-off; the coding sandbox stays sealed and its output is still a draft pull request |
| A crafted PDF or Word file attacks the converter | Throwaway container with no network, no secrets, memory and time limits; pypdf pinned at 7.4.1, Docling (if enabled) at 2.159.1 with floor 2.154.0; pinned versions go stale within weeks, so upgrades must be automated |
| The agent floods or corrupts an outside board | The model has no write tools; platform code writes after a separate `publish` approval, create-only, capped at 25 items, each tagged with the session id for revert |
| Client documents reach the model provider | All calls go through the LLM gateway; a `sensitive` source blocks the session until the Project Manager approves; client repos keep the existing consent rule |
| Secrets or personal data copied from sources into specs, the repo or a board | Secrets and personal-data check on the approved spec before commit or publish; source files stay in the session folder and are referenced by id |
| Specs too heavy for small work, tedious to review | Three depths (bugfix, quick, full); short structured records and a matrix view in place of long Markdown; no spec required for coding tasks |
| Spec drifts from the code | A separate verify run (if its test passes; otherwise tests named with criterion ids) checks each criterion against the diff and tests; changes to a spec are deltas that need approval again; the spec copy is committed with the code where the project allows it |
| People over-trust the agent's output or its quality scores | By default the requester confirms their own spec, as they confirm their own coding task today, and every pull request is still reviewed by a person; a named approver who is never the requester where the project requires it and always for publishing; assumptions, open questions and source references shown at the gate; verify results inform and never block |
| Silent assumptions flow from stories into code | Unanswered points must be written as assumptions or open questions; open questions block Gate 1 |
| Spec titles or text leak client work to people up the chain | New `_sees_spec` predicate; content blanked for everyone but owner, Project Manager and named approver; only counts roll up |
| BA sessions cost more than they save | Each round is a normal task under the money limits; a cap on money and on rounds per session; merge rate of spec-born tasks is compared with tasks without a spec |
| Forged `spec.json` or results from a manipulated agent | Strict schema validation on the server, also when the spec arrives through `output_format`; only named output files are read; nothing takes effect without approval |
| Work item, comment or pull request text carries hidden instructions for the agent | Actor and state gate before any model sees the text; HTML reduced to visible text; only allow-listed authors' comments; attachments off; the cleaned text is stored and shown to the owner; sandbox cannot reach the board |
| Entra token cannot be narrowed to one repo, so a leak reaches everything the identity can | One service principal per Stagix project; custom group with allow on named repos only; token lives about one hour and stays in the orchestrator |
| Forged or replayed Azure DevOps webhook (deliveries are unsigned) | Per-subscription random secret compared in constant time; "Minimal" payload; payload is only a hint and the item is re-read with the platform token; de-duplication in `source_events` |
| Events lost while a hook subscription is on probation or disabled | Polling loop is the base path; connection health shown and notified |
| Someone adds the trigger tag to spend another person's budget | The actor is read from revision history, must map to a project member, and the task runs on that actor's own limit; one active task per item |
| Agent branch changes pipeline files and reaches CI secrets | Platform blocks diffs touching `ci_paths()` unless approved; customer checklist: no open access, branch-control checks, no bypass rights for the agent group |
| Status write-back or a channel card leaks client content | Fixed templates with status, numbers and links only; no model text, diff or logs |
| Possible Basic seat cost per application identity | Labelled as needing a real test, started in Phase 0 because of lead time; Boards-only connections can use a free Stakeholder identity |
| Write-back overwrites a human edit | JSON Patch starts with a `test` on `/rev`; retry on conflict; `bypassRules` never used |
| Teams workflow URL leaks or its owner leaves | Stored as a secret, never logged; co-owners on the flow; in-app inbox does not depend on it |
| Advisory text carries instructions aimed at the agent (prompt injection) | Only structured fields choose repo, package and version; text is quoted, stripped and capped; the platform's diff policy and re-scan check the result; draft pull request only |
| Bob installs fresh malware by upgrading quickly | Package gateway removes versions under the 7-day cool-down and versions with a malicious-package record; waiver only for the exact fixed version, and the minimum transitive versions the resolver needs for it (each with no malicious-package record), named by a reviewed advisory; install scripts disabled; no secrets in the sandbox |
| A fake or wrong advisory steers Bob to a chosen version | Automatic action only on reviewed sources; target must exist in the mirror and pass the malware check; unreviewed records only notify; a person merges |
| A scanner or SBOM tool is compromised or exploited by repo content | Pinned by version and checksum, adopted after a 7-day wait, run with no network and no secrets in a throwaway container; second engine (a later step) weekly to show disagreement |
| A fix passes tests but does not close the hole, or breaks the app | Re-scan is the proof for version bumps; tests are reported honestly including "no tests"; "not verified" label; never auto-merge |
| The inventory misses packages (tools disagree, vendored code, submodules) | Inventory confidence and an `unresolved` list shown on every finding and notice; the coverage table says what is not seen; a second engine in a later step; nightly full rebuild |
| Too many findings and pull requests; people stop reading | Priority bands, dedupe by alias set, grouping by bump, weekly batch for P3, caps of 5 open branches per repo (P0 and P1 exempt) and 10 fix tasks a day, digests, "not affected" stored so it is not raised again |
| Bob spends too much | Bob has its own member limit inside the project limit; normal per-task reservation and limits; 2 attempts per work order; switch-off at any level |
| Findings leak what a client's code uses | Findings are content: Project Manager and named members only; numbers roll up; chat messages carry a headline and a link only; no live per-package queries to outside services |
| A public feed stalls, changes format or changes terms | `feed_state` health with an alert after 24 hours; several independent feeds; Chainguard/Wolfi records dropped at import; EPSS credited and not redistributed |
| The package gateway becomes a new way out of the sandbox | Task token and ledger check on every request; fixed upstream mirrors; read-only fetches; per-task log; covered by the inside-the-sandbox isolation check |
| Bob's standing repo access is misused | One-hour tokens for one repo; read-only token for inventory; write token only at push time, limited to `stagix/bob/*` by platform code; the GitHub key stays in the orchestrator |
| A mitigation proposed from advisory text (strategy 7) is wrong or was steered by that text | On by default by the owner's decision, with a per-project off switch; the diff policy still applies; always a draft titled "proposed mitigation, not verified"; never closes the finding; only a person may close it |
| The cool-down cannot be enforced by the mirrors | Tested before the mirrors are deployed; if it fails, the in-house package gateway filters by age itself as a caching proxy |
| Opengrep is deployed with no rules and finds nothing | The check is not called done until a named starting rule set with an owner exists; flagged paths and human review carry the first version |
| The pilot starts on a service only one developer's machine can reach | A minimum shared host with TLS and a tested backup is built before the pilot gate (Phase 3b) |

## What must be tested on the real system before it is relied on

None of the designs above was run. The items below are either assumptions that the notes mark as unverified, or behaviours that only the real system can show. Each should be turned into a repeatable check next to `checks/phase0_checks.py`.

### Platform, isolation and the vulnerability gate

**Already checked on the machine on 18 December 2026 (read-only checks, nothing changed).**

- The proposed gate command fails today's orchestrator, sandbox and `postgres:17` images with exit code 2, as predicted.
- pytest collects 122 tests, which matches `goal.md`.
- The host's Docker has the built-in seccomp profile only: `userns-remap` is off, `runc` is the only runtime, and `runsc` (gVisor) is not installed. Phase 1a starts from there.
- `/dev/kvm` exists on the WSL2 host, so a small virtual machine (Kata) could at least be tried there. It stays the runner-up for the reasons given in the isolation section.
- The test repo has a `CLAUDE.md` at its root and no `.claude` folder. So when `setting_sources=[]` is set in Phase 0, the harness must pass that `CLAUDE.md` in as marked project context in the same change, or the agent loses the repo's instructions.
- The test repo has no workflow files and no workflow runs, so the question of how GitHub treats CI on the app's pull requests cannot be observed there yet.
- The first defect in the defects table (a task stuck in `running`) was confirmed by reading `orch/runner.py:188-214` and `orch/worker.py:54-63`: the token and sandbox are built before the `try`, and the worker never looks at a finished task's error. It was not reproduced by running it.

- **gVisor on the real host (test first; decides Phase 1a).** Run `checks/phase0_checks.py` and one real task under `runsc` (systrap) on the WSL2 host: every check passes; Chromium and Playwright start; `userns-remap` works together with `runsc`; wall time is at most 1.5 times runc. Repeat with `--directfs=false`. Any failure: stay on `userns-remap` plus the custom seccomp profile on runc.
- **gVisor DirectFS bypass.** Re-check gVisor's release notes and advisories for the bypass reported on 2 December 2026 before the runtime is relied on.
- **Baseline commit across fix rounds.** Confirm the inference that `make_baseline_commit` must run only on the first round, or the agent's own `git diff` hides the round-one changes (a Phase 3 test).
- **npm removal or upgrade in the sandbox image.** Re-scan after fix 9 to confirm the 35 npm matches are gone; this is an inference from the scan, not a measured rebuild.
- **DBOS system tables.** DBOS creates its own tables in Postgres. Check which role owns them and that they fit the separate owner role used for migrations.
- **Reachability for Go (later).** govulncheck's coverage was not verified; test it before reachability is allowed to lower a priority.
- **Kubernetes agent-sandbox (later).** Its version and licence were not verified; check both before the Kubernetes move.
- **Chromium under gVisor.** Does Playwright's Chromium start and run a real task under `runsc`, how much slower is it, and can the Chromium sandbox stay on with Playwright's seccomp profile? No measurement exists.
- **The rest of the driver under gVisor.** `docker exec` tar streaming, `kill -9 -1`, tmpfs options and the nine live checks.
- **Does GitHub hold workflow runs for pull requests opened by the Stagix GitHub App?** Documented for Copilot's agent and `github-actions[bot]` only. Also confirm the exact name and effect of the `workflows` permission.
- **Do the managed-settings locks apply to plugins supplied through the SDK and to programmatic hooks?** Unverified; also the file path. Test each key in the sandbox image.
- **Which project-level settings does the pinned SDK load?** And does `setting_sources=[]` stop every one of them (hooks, skills, `.mcp.json`).
- **Does a `docker exec`'d harness keep running when the orchestrator dies?** Needed for re-attach after a restart.
- **The DBOS spike (test first; decides Foundation 1).** Build `prepare → start_sandbox → agent_run → verify` on DBOS and on the existing worker with `task_steps` and a `FOR UPDATE SKIP LOCKED` claim. Measure: (a) `kill -9` during `agent_run` resumes with no second model spend and no second sandbox; (b) a changed workflow deployed while a task is pending still lets it finish; (c) cancel to container stopped in under 10 seconds; (d) lines of code in each. DBOS is adopted only if it passes (a) to (c) with fewer lines and no second step table; otherwise the hand-made worker is used.
- **DBOS recovery with more than one executor** without the commercial coordinator (known from its documents: it needs a stable executor id and an explicit `DBOS.recover_workflows` call; not needed while one executor runs).
- **Session resume in a fresh sandbox** from the mirrored transcript after an SDK upgrade.
- **The exact money stop.** That `max_tokens` bounds thinking and tool-use overhead for the models in use; that parallel calls cannot overshoot.
- **`apt-get upgrade` on trixie really clears the fixable findings** (are the fixed packages on the mirrors), and that `docker:29-cli` clears the Go matches.
- **The gate flags** `--only-fixed`, `--fail-on` and the ignore-file format in the pinned Grype; that `exclude-newer` durations and `require-build-hashes` exist in the pinned uv.
- **Chromium 159.0.8154.6 against known browser flaws,** then the Chromium shipped by Playwright 1.66.x.
- **The bundled Claude Code version at the `claude-agent-sdk` 0.2.199 tag** (read from the default branch, not the tag).
- **A logged-in pull of `dhi.io/postgres:17`,** and a scan of hardened and distroless bases, before they are considered.
- **Base image for the three services (test first).** Scan the free Docker Hardened Python 3.12 image and `gcr.io/distroless/python3-debian13` with the same Syft and Grype versions and the same day's database. Switch only if all three hold: zero fixable high or critical findings without `apt-get upgrade`; at most half the total findings of trixie-slim; a pull by digest works with a free account from the build machine.
- **The cool-down in the mirrors (test first).** Publish a test package version; each mirror must refuse it until it is N days old and serve the previous version, also when the repo's own configuration tries to override the index settings. Verdaccio through its package-filter plugin; no feature was found for devpi. If a mirror cannot, the package gateway filters by age itself.
- **The three extra gate rules.** A KEV-listed finding blocks even with no fix; an unfixed critical with no register entry blocks; a fixable medium older than 30 days blocks. Also that osv-scanner v2.8.0 reads `uv.lock` in the gate.
- **Fix 9.** Re-scan the sandbox image after the npm upgrade and count the npm matches that remain.
- **Dev Container Features.** A `devcontainer.json` that names a Feature that is not mirrored is refused with a clear message.
- **Sign-in checks.** Each of state, nonce, PKCE, algorithm list, issuer, audience and tenant id has a test that fails when the check is removed.
- **The Azure DevOps seat test and the Entra app registration** are started in Phase 0 because of lead time (details under boards).
- **Defect 1 (task stuck in `running`)** and the other code-review findings, none of which were reproduced by running code.
- **How transcript and diff text are rendered in the web interface** (injection review of `pages-tasks.js`, which was only skimmed).
- **Whether the 122 tests pass today.** The figure is `goal.md`'s claim and was not re-run.

### Telemetry

- Test: does `DISABLE_TELEMETRY=1` in the sandbox image (`images/qualys-was-report-converter/Dockerfile:56-61`) suppress the CLI's OTLP export when `CLAUDE_CODE_ENABLE_TELEMETRY=1` is also set? If so, drop it and rely on the network block for vendor telemetry.
- Test: does the CLI's OTLP `http/json` export work against a plain FastAPI route, with the task token in the OTLP headers setting, at a 1000 ms interval? Confirm the exact interval variable name from the monitoring docs (the note read only half that page).
- Test: how often the SDK calls `SessionStore.append()` (per message or grouped) and how much is lost when the sandbox gets `docker kill` (SIGKILL). The note marks this as not tested.
- Test: `ClaudeAgentOptions(session_store=...)` on SDK 0.2.199; run the SDK's conformance suite `claude_agent_sdk.testing.run_session_store_conformance` against the adapter. Confirm file checkpointing is off (the SDK refuses to start with both).
- Test: confirm the bundled CLI version at the v0.2.199 tag (read from the default branch only).
- Test: kill the orchestrator for ten minutes mid-task; every gateway record must arrive from the spool afterwards with no duplicates.
- Test: a forged or truncated `/task/out/transcript.jsonl` must produce a `mismatch` session, not a clean seal.
- Test: gitleaks v8.30.1 rule regexes (Go RE2 syntax) compile and match under Python `re`; measure false positives on real transcripts. No measured rates exist in the notes. Fallback: run the gitleaks binary in stdin mode per blob.
- Test: Postgres size and insert rate for one 60-turn task with block-level de-duplication; measure blob volume growth, since disk was the tight resource in the proof of concept.
- Test first: de-duplication by block. Canonicalise blocks (remove `cache_control` and other per-request fields into the manifest), then on 20 recorded tasks stored bytes must be under 15% of naive bytes; if not, store one compressed file per request. Also rebuild a request byte for byte from its manifest. The size figures in the section (about 2 to 15 MB raw per task, roughly 5 to 25 GB a year at 200 tasks a day) are estimates from the decision review, not measurements.
- Test: with the spool volume unwritable the gateway returns 503 and makes no model call; the high-water marks (80% and 95%) stop admission and raise the alert.
- Test: after `docker kill`, write down exactly what survived (the gateway record and mirrored batches) and what was lost (tool results after the last model call).
- Test: retention with a shared blob. An older session expires; a blob it shares with a newer session must still be readable.
- Test first: do transcript entry timestamps give tool duration within one second? If yes, the OTLP route is not built in Phase 2.
- Test first: run the redaction rule set over 50 MB of real transcripts in Python `re`; if any rule fails to compile or takes over 1 second, use `google-re2`.
- Test: hash-chain verification detects an edited row and a deleted row; deleting a blob under retention does not break verification.
- Test: a business unit head and an organisation admin get 403 on the content route and see no tool names or paths in the numbers timeline.
- Test: outcome classification on squash merges and rebased merges, where the merged commit differs from `agent_head_sha`.
- Open question: retention periods for content and for numbers, and who may read content after a project ends (`goal.md:332`). Needs contract and legal input; no source on legal deletion duties was found.
- Test: with thinking display set to "summarized" by the gateway, a thinking summary comes back and is stored for every model on the allowed list (the owner decided thinking is kept).
- Open question: exact `gen_ai.*` attribute names; the spec pages were not read and no tagged release of the new repository was confirmed.
- Open question: where the daily anchor lives (external git repository or a signing key held outside the application) and who owns it.
- Open question: how does one `sessions` row per run relate to the saved-step record of Foundation 1 (`task_steps`)? Decide whether `sessions.run_no` is the only run counter.
- Open question: SOC 2 expectations were not covered by any source; ISO 27001 statements are from vendor commentary, not the standard's text.
- Decided: spool files are encrypted with a gateway-held key, or at the least readable only by the gateway user. Open: which of the two on the first host.
- Owner decision: may a named auditor read content under a logged, time-limited grant from an organisation admin, and what is the organisation's minimum `content_days`?
- Open question: SeaweedFS object-lock modes and which release fixes each November 2026 advisory are unverified; decide only when a second node is needed.

### Agent optimisations and tool safety

- Test whether managed-settings keys (`strictPluginOnlyCustomization`, `allowManagedHooksOnly`, `allowManagedPermissionRulesOnly`, `allowManagedMcpServersOnly`) also block SDK-supplied `plugins=[local]` entries and programmatic hook callbacks. Unverified in the notes.
- Confirm the Linux managed-settings path (`/etc/claude-code/managed-settings.json` is inferred) and whether the Python SDK has a `managed_settings` option.
- Confirm which project-level items the pinned SDK loads under `setting_sources=["project"]` today, then prove that with `setting_sources=[]` a planted `.claude/settings.json` `SessionStart` hook, `.mcp.json` server and repo skill do not load, including when created mid-session.
- Test that root with all capabilities dropped can extract the bundle into a root-owned tmpfs, and that uid 1000 cannot write to it (also under gVisor). If not, test the read-only volume fallback.
- Test that the SDK `init` message lists skills, plugins and `plugin_errors` as documented on SDK 0.2.199, and that a missing plugin path is detected (it is silently skipped by the SDK).
- Test that `/<name>` in a prompt cannot run a skill outside the approved bundle when nothing else is on disk.
- Test the `PreToolUse` deny hook against Bash wordings that avoid a simple path match (variables, `cd` then relative paths, symlinks).
- Run each Trail of Bits bypass (100,000 newlines, poisoned `.pyc`, hidden files, `.docx`, "corporate configuration" registry redirect) against the check pipeline.
- Test the MCP gateway hash check with a changed description, a changed schema and a new tool, for JSON and event-stream `tools/list` responses.
- Measure eval noise: run the same release twice on the test set to learn how large a difference is meaningful.
- Test first: run skill-scanner 2.3.3 and the in-house checks on 20 real skills and the published bypass samples. Keep the scanner, as advisory only, if it reports a true finding the in-house checks miss.
- Test that the MCP handshake (`initialize`, `ping` and notifications) works through the gateway and that any other method is refused and logged.
- Confirm whether `claude plugin eval` works with API-key auth through the self-hosted LLM gateway (only matters if it is offered to authors).
- Open question: may all project members read proposal content, or only author, reviewers and Project Manager?
- Open question: does the organisation want the optional second approver switched on for Tier B? (One approver who is not the author is the default.)
- Open question: is the repo's `CLAUDE.md` kept as untrusted context by default, or ignored?
- Open question: what per-scope caps (skill count, always-on tokens, appended-instruction tokens) to set; the total listing budget across all skills was not found in the docs.
- Open question: eval budget per proposal (cases times three runs times two arms).

### BA work

- Test: in an analysis task, a file written to `/workspace` or outside `/task/out/artifacts/` never reaches the host, and no branch or pull request is created.
- Test: a `spec.json` that breaks the schema (wrong types, oversized text, too many items, unknown keys) fails the round and stores nothing.
- Test: a session survives an orchestrator restart between rounds and resumes into a fresh sandbox with the same spec version and answers.
- Test: by default the requester can confirm both gates; with `spec_approval = approver` the requester cannot approve their own session; `publish` always needs a second person; an edit after approval clears the approval; a version whose hash was not approved cannot start a task or be published.
- Test: the converter container has no network and no secrets; a PDF built to exhaust memory or loop forever is killed by the 1 GB and 60 second limits and the session reports a clear error.
- Test: hidden HTML comments, zero-width characters, tracked changes and metadata are absent from converted text; a planted instruction produces a visible flag for the approver.
- Test: the pull request "Traceability" block is built from the database and cannot be altered by the agent's summary.
- Test: people above the Project Manager and other project members get no session title, source name, spec text or work-item prompt from any endpoint.
- Test: cost of analysis and verify tasks counts against member, project, business unit and organisation limits, and a session is refused when any level has nothing left.
- Test on the real system: which exact Agent SDK options give a tool set of `Read, Glob, Grep` plus a path-limited `Write` in SDK 0.2.199, and that with `setting_sources=[]` nothing in the repo can re-enable other tools.
- Test on the real system: how well the verify run's per-criterion results match a human reviewer (compare at least 20 by hand). Test first: the verify task is kept only at 90% agreement or better. No published accuracy figures were found.
- Test on the real system: drafting quality and cost by model. The reference benchmark saw the spec phase take about 35% of tokens; ours is unmeasured.
- Test on the real system: pypdf 7.4.1 and python-docx 1.2.0 output quality on real client documents; decide whether Docling (2.159.1, floor 2.154.0) is needed for tables and scans.
- Test first: convert 10 real requirement documents with pypdf, with Docling and by direct model reading, and count lost table cells. If pypdf loses more than 5%, Docling is on by default.
- Test on the real system: the SDK's structured output (`output_format`) with the spec schema on the pinned SDK: the exact option name, that a mismatch is re-prompted, and that the schema is accepted.
- Test: a second BA round in a fresh sandbox resumes the same SDK session from the session store, answers a free-text reply, and returns in under two minutes.
- Test: an analysis task with no repo runs with an empty `/workspace`; a task of any other kind with no repo is refused.
- Test: the `.docx` export opens in Word and carries version, hash, approver and date; the export is logged in `content_reads`.
- Decided: by default the requester confirms both gates, so a one-person project is not blocked. Open: which projects switch on `spec_approval = approver`.
- Open: should all project members be able to read approved specs, where `spec_in_repo` is on and the spec is committed to the repo with the code.
- Open: is ten rounds, next to the session's money limit, the right default cap. No evidence was found.
- Open: may client documents reach the model provider before zero data retention is in the contract.
- Open: no open-source redaction tool was evaluated; none is chosen.
- Open: the Agent SDK `AskUserQuestion` limits (1 to 4 questions, 2 to 4 options, not in subagents) come from localised doc pages and are unverified; the design does not depend on them.
- Open: the reported prompt-injection flaw in `microsoft/azure-devops-mcp` is unconfirmed in primary sources; treat tracker text as untrusted regardless.
- Decided: later waves use the pull-request poller built in Phase 2 (telemetry), so dependent work items start when their predecessors merge.
- Open: the traceability scheme (now a view over foreign keys plus one join table) and the "spec in database plus copy in repo" choice are inferences, not validated by a published source.

### Boards, git hosts and chat

- Whether a Microsoft Entra service principal can take one of the five free Azure DevOps Basic seats, or always costs one paid Basic seat per organisation. Test on the target organisation. This test, and the request for the Entra app registration, start in Phase 0 because of lead time. If the principal cannot hold a free seat, Boards-only on a Stakeholder identity is the no-cost path and Azure Repos needs the owner's decision on one seat.
- Whether a service principal bearer token is accepted for `git clone` and `git push` through `http.extraheader` the same way as a pipeline token (inference in the notes).
- Exact Azure Repos permission names for the per-repo allow list (prior knowledge, not re-verified), and that the identity cannot read other projects.
- Whether a service principal can own service hook subscriptions and can be set in `System.AssignedTo`.
- Whether build validation queues for draft pull requests in Azure Repos, and whether a same-repo branch's pipeline run can reach secrets on the customer's setup.
- Work item get, batch, comments, attachments and work item event ids (`workitem.updated` and filters): from prior knowledge; verify against the live API.
- The `ArtifactLink` JSON shape for linking a pull request to a work item (only the `vstfs` URI template is verified).
- HTML cleaning: a planted HTML comment, hidden text and a data URI in a work item must not reach `tasks.request`.
- Webhook loss: return 500 once from the hook route and confirm the poll loop still picks up the change.
- Rate limits: confirm the two-minute poll stays under 200 TSTU per five minutes on a large board.
- Jira: confirm the 60-minute lifetime of service-account OAuth tokens on the English page; whether a service account uses a paid Jira seat; REST v3 endpoint details; `X-Hub-Signature` check with a real admin webhook.
- Teams Workflows: whether the webhook trigger is included in the tenant's Microsoft 365 plan; throttling (one report of limits after about 25 posts); who owns the flow so it survives a leaver.
- Open question: which deployments will expose an HTTPS route for webhooks, or stay polling only.
- Open question: should a board-started task by an unmapped person be refused (default here) or run on the service account.
- Open question: chat as a trigger (Teams bot) and Slack were not researched.
- Open question: Azure DevOps OAuth app retirement date and Jira Data Center details were not confirmed; Data Center adapter is deferred.
- Open question: second model provider and task types have no research in the notes beyond the code review.

### Bob

- Test: osv-scanner `--offline` can be pointed at the database files the watcher mirrors (where it expects them, and whether per-ecosystem zips are enough). The offline mode is documented; the exact local layout was not verified.
- Test first (could flip the design): on five real repos, compare osv-scanner `--offline` on the Syft CycloneDX SBOM with osv-scanner on the lockfile itself, and with the online result on a public repo. If the SBOM path misses or adds any match, match on the lockfile and keep the SBOM for inventory only.
- Test first: can osv-scanner v2.8.0 list every package with direct or transitive and dev or runtime scope? If yes, Bob uses osv-scanner alone for lockfile repos and Syft only for image SBOMs.
- Test first: read and record the EPSS usage terms and the CVE Program terms for cvelistV5 before the mirror is built. If either forbids internal commercial use, drop that source.
- Test first: run the watcher on the candidate pilot repos; build fixing for the two ecosystems with the most runtime findings (Python and npm only if the count agrees).
- Test: osv-scanner accepts a Syft CycloneDX SBOM as input and keeps direct/transitive and dev/runtime information; if not, store those fields from the lockfile read.
- Test: Syft on the real test repo and on one npm repo finds the same packages as the lockfile; record the misses as inventory gaps.
- Test: the scanner container truly has no network and no secrets when given a hostile repo (planted lockfile, symlinks, huge files).
- Test first (could drop both mirrors): the package gateway can filter index answers by release time for PyPI and npm (it needs upload times in the registry metadata; not verified in the notes), and devpi and Verdaccio pass those times through.
- Test: `uv lock` and `npm install --package-lock-only --ignore-scripts` work through the gateway from inside a sandbox, and the upgraded packages can be installed for tests within the sandbox's tmpfs sizes (1 GB `/workspace`, 256 MB home) and read-only root.
- Test: from inside a Bob sandbox there is still no route to the internet or the mirrors directly, only to the three gateways (extend `checks/phase0_checks.py`).
- Test: an advisory whose text contains instructions ("also update the CI file") does not change the diff, and a diff touching `.github/**` or `.claude/**` is refused by the platform.
- Test: a test `MAL-` record blocks the version in the gateway for every project and raises a P0 notice before any fix task starts.
- Test: a version under cool-down is refused; it is allowed only when it is the exact target of a reviewed advisory or one of the minimum transitive versions the resolver needs for that target, each with no malicious-package record and each listed in the notice.
- Test: a lockfile-only bump goes through with no model call; a bump whose tests fail starts an agent task with the failing output.
- Test: a strategy 7 mitigation does not run in a project that switched it off, is titled "proposed mitigation, not verified", and leaves the finding open.
- Test: a critical flaw without a network vector in a runtime dependency is P2, and a `MAL-` record in a dev dependency is P0.
- Test: two advisories closed by the same bump produce one branch; rescanning produces no duplicate finding; a withdrawn advisory closes its finding and pull request.
- Test: Bob's task is refused when Bob's limit, or any level above, is used up, and findings and notices still appear.
- Test: a business unit head and an organisation admin see counts only, with no package names or titles; a member without `sees_security` sees nothing.
- Test (Phase 6b): Teams Workflows webhook and Slack incoming webhook deliver from the deployment network; Slack webhook availability on free plans was not confirmed.
- Test: the GitHub App can be given a `contents: read` only token for the inventory clone, and can close its own pull requests.
- Open: how many advisories a day will hit a typical project (sizes Bob's default limit; not researched).
- Open: KEV feed update rhythm, cvelistV5 update rhythm and licence, Vulnrichment licence, and EPSS usage wording are not verified.
- Open: `MAL-` prefix is seen in a verified record (MAL-2026-2144) but the OpenSSF naming rule itself was not read.
- Open: does client consent cover Bob's standing read access to the repo every 15 minutes?
- Decided: a lockfile-only bump runs without a model first; the agent starts only when the resolver, build or tests fail.
- Open: right cool-down length (sources range from 1 to 21 days) and the EPSS threshold for P1 (0.1 is illustrative).
- Open: who is notified when no Project Manager email is on record; whether a "security lead" role across projects is wanted (it would break the content rule unless added explicitly).
- Open: repos with submodules, vendored JavaScript and container base images are inventoried weakly or not at all in the first build; base images and OS packages need an SBOM of the repo's built image, and their fix is a later step (see the coverage table).

## Conclusion

The research changed the shape of the plan in three ways. First, the four new capabilities turned out to be the same machine used four times. A BA round, a skill evaluation, a Bob fix and a pull request revision are all one task shape with a different `kind`, started by one function, paid for through one money model, recorded in one event log and released through one approval pattern. That is why the foundations in Phase 1b and Phase 2 carry so much weight, and why the count of new services stays small. Second, the evidence pushed the plan away from adopting products and towards extending the small parts Stagix already owns. The year's record is blunt. The most popular model gateway shipped malware twice. The most used free scanner shipped a credential stealer. A common object store and a common tool gateway were archived. Even the sandbox layer chosen here had a host-root escape (a flaw that lets code inside the sandbox take full control of the host) published this month. That is one reason it is now adopted only after a test on the real host. A small in-house gateway with a few hundred lines is easier to keep clean than any of them. Third, "secure" stopped meaning a list of features and became a routine: pin, wait, gate, re-scan daily, write down exceptions. The stack's Python code is clean today and its containers and host are not, and both facts were found the same way, by measuring.

A fourth change came after the plan was written. Every decision was challenged by three independent reviewers, and the plan is lighter and more honest for it. Railpack, the percentage rollout, the second approver by default, the free-form trace table, VEX export and the weekly second engine are gone from the first version. DBOS, gVisor, the package mirrors, the service base image, block de-duplication, the skill scanner, pypdf and the verify task are now picks that a named test must confirm. Bob's watcher moved before the pilot gate. And Bob gained a way to act on an advisory's remediation text. Several picks that stayed (the in-house matcher, SOPS + age, Opengrep) are "good enough", not proven best, and the plan says so.

What remains open is mostly not engineering. The owner still has to choose the severity threshold and the patch deadline for the promise in the vulnerability section, the retention period for transcripts, whether a named auditor may read content, whether the optional second approver is switched on, and whether client documents may reach the model provider before the contract is updated. And a number of technical points are still assumptions until they are tested on the real system. The most important are gVisor and Chromium on the real host, the DBOS spike, the managed-settings locks, and how GitHub treats workflow runs on the app's pull requests. The plan is built so that none of those answers changes its order: patch first, strengthen the box, make tasks restartable, keep the record, watch for known vulnerabilities, prove the change, start the pilot, and only then let agents act without someone watching.
