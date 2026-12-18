# Stagix: a managed coding agent platform

Dec 11, 2026 · @Abhijith

**Status:** the proof of concept is built and works on one machine. It has not been piloted with a team yet.

## Contents

- [Summary](#summary)
- [Why stagix](#why-stagix)
- [What the proof of concept showed](#what-the-proof-of-concept-showed)
- [What we learned](#what-we-learned)
- [How it works](#how-it-works)
- [Organisation model](#organisation-model)
- [Security](#security)
- [Decisions](#decisions)
- [Known gaps](#known-gaps)
- [Road to a pilot](#road-to-a-pilot)
- [Risks, metrics and open questions](#risks-metrics-and-open-questions)
- [Appendix: proof of concept record](#appendix-proof-of-concept-record)
- [References](#references)

## Summary

Stagix is a place where a company runs AI coding agents on its own machines. An engineer hands it a task, such as "fix this bug" or "add tests for this module". An agent does the work in a sealed sandbox and returns a draft pull request. A person reviews it and decides whether to merge.

The reason to build it is control. When each engineer runs an agent on their own computer, the company cannot see what is spent, cannot set rules, and cannot say what code went where. Stagix puts every agent run behind one gateway, inside limits the organisation sets.

The proof of concept does this end to end. Seven tasks from a real backlog each became a draft pull request in about a minute, for between 1 and 34 cents. The organisation structure, spending limits, tool controls and privacy rules are built and tested.

What it has not shown yet is value. None of the seven pull requests has been merged or rejected, the test repo is small, and one person has played every role. That is what a pilot is for.

## Why stagix

A coding agent on each laptop makes every laptop an island: its own settings, its own keys, no shared record. Stagix replaces that with one managed setup. Four aims drive it.

- **Control:** the organisation decides who can use which models, tools and repos.
- **Cost:** spending is limited and visible at every level.
- **Compliance:** every run is recorded, and code stays inside a sealed sandbox.
- **A standard way of working:** everyone uses agents the same way, by the same rules.

### Goals

- Engineers can delegate well-scoped tasks and get a reviewable draft pull request back.
- The agent's code runs in isolation on our infrastructure, with no internet access.
- One gateway controls model keys, budgets and usage reporting.
- One gateway controls which tools agents can use, with a record of every call.
- Limits and permissions follow the shape of the organisation.
- It starts on a single machine and can grow to a cluster without a redesign.

### Non-goals

- Merging without human review.
- Hosting the model ourselves. Code is still sent to the model provider.
- Replacing the coding tools engineers use in their own editors.
- Covering all AI use in the company. The gateway and the limits cover stagix tasks only.

## What the proof of concept showed

### What was built

- A web interface: Overview, Tasks, Projects, Spend, Requests and Organisation.
- An orchestrator that queues tasks, starts sandboxes, enforces limits and opens draft pull requests.
- A sandbox per task that can reach only two gateways.
- An LLM gateway that holds the real model key, and an MCP gateway in front of outside tools.
- The organisation model: business units, projects, members, limits handed down, and requests for more.
- Stagix's own sign-in, by invite.
- Three ways to give the agent a task: type it, point to a GitHub issue, or upload a document.

### Results

| Measure | Result |
|---------|--------|
| Tasks that ended as a draft pull request | 7, from 7 different issues on the test repo |
| Time per task | 48 to 96 seconds |
| Cost per task on Claude Opus 5.5 (5 tasks) | $0.21 to $0.34 |
| Cost per task on Claude Sonnet 5.5 (2 tasks) | $0.06 to $0.09 |
| Cost per task on Claude Haiku 5.5 (1 task) | $0.01 |
| Total model spend, including all checks | About $2.10 |
| Share of tokens served from the provider's cache | 81% |
| Automated tests | 122, all passing |
| Live checks on the running platform | Isolation, limits, crash recovery, copy-back, the organisation rules and the full flow all pass |

One of the seven was checked by hand: its changes were applied to a fresh copy of the repo and the tests went from 3 to 5 passing. The other six have not been reviewed.

### What it did not show

- **Value.** No agent pull request has been merged or rejected yet, so the merge rate and the reviewer's time are unknown. Three issues from the backlog have not been run.
- **Variety.** One repo, about 2,200 lines of Python, with tasks written for the test. Larger and messier codebases will behave differently.
- **Real roles.** One person held every role. The rules were tested with made-up people, not a real team.
- **Scale.** At most two tasks ran at once, on one workstation.
- **Model quality.** Cheaper models cost far less per task, but whether their pull requests are as good was not compared.

## What we learned

**1. Getting a repo ready is most of the work of onboarding it.** The test repo had no tests, no sample input, no backlog and no instructions for an agent. Its real inputs are scan reports that must not be committed or sent to a provider, so a made-up sample had to be generated. It then needed a sandbox image with its dependencies and a browser inside, which is 2 GB. *What it means:* every new repo needs a checklist (tests, safe sample data, agent instructions, an image), and building the image has to become a tool, not hand work.

**2. Given tests and a browser, the agent checks its own work.** On the parser fix it undid its change to confirm the new tests failed without it. On the upload changes it started the app and drove the page in a browser. *What it means:* the quality of a repo's environment sets the quality of its pull requests. Pick pilot repos with fast, reliable tests.

**3. Tasks at this size are quick and cheap, and the model choice decides the cost.** The same kind of task cost about 25 cents, 7 cents or 1 cent depending on the model. Most tokens came from the provider's cache, because the agent resends its context on every step. *What it means:* the default model should be a per-project choice, made after comparing the quality of results, which has not been done yet.

**4. "No internet" is not the same as "no way out".** A sandbox on a network with no route out could still reach services on the host machine through the network's own address. This was found by probing from inside a sandbox and fixed by removing the host's address from that network. *What it means:* isolation is proved by testing from inside, and that test is kept as a repeatable check.

**5. A signed token per task keeps the gateways simple and strict.** The token names the task, the money set aside for it, and the models and tools it may use. The gateways can check a token but cannot create one, hold no database, and ask the orchestrator only whether the task is still running. This kept working across restarts.

**6. Limits belong in money, not tokens.** The first limit was a token count. It meant little, because cached tokens cost a fraction of new ones. Limits are now amounts of money, and each task sets its share aside when it starts. *One flaw remains:* the check runs before each model call, so a task can overshoot by the cost of one call. A task with $0.068 set aside ended at $0.083.

**7. Everything that comes back from a sandbox must be treated as hostile, and that is practical to do.** Planted git hooks, git settings and links to host files had no effect, because the host's own repository never enters the sandbox and returning files pass through a filter. The same applies to text: the agent kept adding a signature line to its summary despite being told not to, so the platform now removes it. *What it means:* a rule that matters is enforced by the platform, never left to the agent's instructions.

**8. Agents that start from the same point collide.** Seven pull requests were all cut from the same version of the code. Several touch the same files, so once one is merged the others need updating, and a reviewer has no way to send comments back to the agent. *What it means:* revising a pull request and bringing it up to date must exist before a pilot can measure a merge rate fairly.

**9. Sign-in must not depend on where the code is hosted.** Signing in with GitHub was convenient at first and doubled as a check on repo access. It broke down for an organisation: projects on other hosts, managers who never touch a repo, and people who leave. Stagix now has its own accounts by invite, and the company directory can replace the password step later.

**10. An organisation is not a tidy tree.** People work on several projects and across business units. Trying to work out cost from where a person sits does not add up. The model that works is one chain, organisation → business unit → project → member, where a project is owned and paid for by one business unit and its members can come from anywhere.

**11. One rule covers both money and tools: a level can only narrow what it was given.** Limits are handed down and cannot exceed what the level above gave. Allowed models and tools are inherited and can only be switched off further down. Anything more is a request to the level above. This was easy to explain and easy to enforce.

**12. Seeing the numbers and seeing the work are different rights.** Cost rolls up the chain to whoever is responsible for it. The transcript and the code stay with the person who ran the task and the Project Manager. Even a task's title can give away what a client's work is about, so people higher up do not see it.

**13. Where a request comes from should be a plug, not a feature.** A typed request, a GitHub issue and an uploaded document all become the same thing inside stagix. Adding the document source needed no change to how tasks run, which is the evidence that a board such as Azure DevOps or Jira can be added the same way.

**14. A developer workstation is enough to prove the idea and not enough to run it.** Disk was the tight resource. A restart of the orchestrator loses the transcript of a running task. The orchestrator needs control of Docker, which is as good as full control of the machine. The sandbox is a plain container beside other projects and credentials.

## How it works

Every task gets a fresh, sealed sandbox. The agent inside can reach only two gateways, and the gateways add the real credentials on the way out.

> **Figure: platform architecture** (diagram not included in the source text)
>
> The sandbox is the only place agent-chosen code runs; everything that touches credentials sits outside it.

### One task, end to end

1. A member picks a project and repo, and gives the request: typed, from a GitHub issue, or as a document.
2. The orchestrator checks they are on the project, that the model and tools are open to them, and that the task fits under every limit in the chain. It sets money aside for the task and queues it.
3. It clones the repo on the host with a one-hour token for that repo only, and copies the files into a new sandbox.
4. It gives the sandbox a signed task token. The token works only through the gateways, only for this task, and only for the model, tools and money chosen.
5. The agent works: model calls go through the LLM gateway, outside tool calls through the MCP gateway.
6. It edits code and runs tests until it is done or reaches its turn, time or money limit.
7. The orchestrator copies the changed files back through a filter, commits them on the host and opens a draft pull request.
8. The sandbox is destroyed and the token stops working. The transcript, changes, usage and cost are kept, and the unspent money is released.
9. A person reviews the pull request and merges or rejects it.

### Components

| Component | What it does | As built in the proof of concept | Still to do |
|-----------|--------------|----------------------------------|-------------|
| **Agent loop** | Runs the cycle of model and tools: read, edit, run, repeat. | The Claude Agent SDK inside the sandbox, guided by the repo's `CLAUDE.md`. | Try models from other providers. |
| **Sandbox** | The sealed place where the agent's commands run. | One Docker container per task: not root, no special permissions, read-only system files, memory-backed scratch space with size caps. | Stronger isolation (gVisor or a small virtual machine). |
| **Orchestrator** | Accepts tasks, starts sandboxes, enforces limits, collects results. | One service with a queue, two tasks at once, cleanup on every exit and after a crash. | Live progress, cancel, more than one copy running. |
| **Git** | Gets code in and changes out as a draft pull request. | A GitHub App with one-hour tokens for one repo. All git work happens on the host. | Other git hosts; revising an open pull request. |
| **LLM gateway** | The only route from a sandbox to a model. | Holds the real key, accepts only task tokens, records usage and cost, stops a task at its money limit. | Other providers; an exact stop at the limit. |
| **MCP gateway** | The only route from a sandbox to outside tools. | Context7 behind a token check, a tool allowlist and a call log. | Internal company tools; a firewall around its own outbound calls. |
| **Network** | Limits what a sandbox can reach. | The two gateways and nothing else: no internet, no database, no host. | A package registry route, if repos need one. |
| **Repo environments** | Lets the agent build and test a repo. | One image per repo, built by hand, with dependencies and a browser baked in. | A tool that builds the image from the repo. |
| **Records** | What happened and what it cost. | Transcript, changes, usage and estimated cost per task, in Postgres and on disk. | Export to company monitoring; a record of admin changes. |
| **Web interface** | How people use and manage it. | Six sections, with pages for each role. | Deleting and archiving; email for invites. |

## Organisation model

### Structure

- The chain is **organisation → business unit → project → member**.
- A project is owned by one business unit, which pays for it. Its members can come from any business unit.
- A project has one or more repos. A repo belongs to one project only.
- A member has a designation, such as tester or DevOps, set per project. It is a label and controls nothing.

### Money

- There is one gateway and one pot. The organisation holds the pot.
- Limits are handed down the chain: organisation to business unit, business unit to project, project to member.
- A level cannot hand out more than it was given, and cannot drop below what it has already handed out.
- The organisation and business units are limited per month. A project is either monthly or a fixed total, chosen when it is created. A member's limit is the same kind as their project's.
- A task sets money aside when it starts, up to $2, and is stopped if it reaches that amount. What it does not spend is released when it ends.
- The cost of a task counts against its member, project, business unit and organisation at once.
- When any level has nothing left, new tasks are refused, and the message says who to ask.
- A fixed-total project is not carved out of its business unit's monthly limit. Its spending is checked against that limit as it happens.

### Roles

| Role | What they do | What they see |
|------|--------------|---------------|
| **Organisation admin** | Holds the pot. Creates business units and sets their limits. Keeps the list of models and tools. Resets passwords. | Numbers for everything |
| **Business unit head** | Creates projects in the unit, names their Project Managers and sets their limits. | Numbers for the unit |
| **Project Manager** | Adds members and sets their limits. Connects repos. Manages the project's models and tools. | Every task on the project, with its content |
| **Member** | Starts tasks. Chooses their own tools and usual model from what is open to them. | Their own tasks |

Nobody can raise their own limit or approve their own request. One person can hold different roles in different places.

### Models and tools

- The allowed list is inherited down the chain. Each level can switch items off for everything below it.
- By default a member may use everything on their project's list. The Project Manager can switch items off for one person.
- Members switch on what they want from what is open to them.
- Anything else is a request. It goes to the highest level that has the item switched off. A Project Manager approves for the whole project or for one person.

### Requests

A request for more money always goes one level up: a member asks the Project Manager, a Project Manager asks the business unit head, a head asks an organisation admin. The approver can only give what they still have spare.

### Who sees what

- Numbers (who, which project, when, how long, how much) roll up the chain.
- Content (the request, the transcript and the code changes) is visible only to the member who ran the task and to the Project Manager.
- People above the Project Manager see numbers only, without the task's title, unless they are on the project.
- Members of the same project do not see each other's tasks.

### Sign-in

- Stagix keeps its own accounts: a sign-in name and a password. GitHub is only a connection for repos.
- People do not register themselves. Adding someone anywhere in the chain creates their account and gives the person who added them a one-time link to pass on. The new person opens it and chooses a password.
- The first account on an empty system sets up the organisation and becomes its admin.
- Passwords are stored only as salted hashes. An organisation admin can issue a new link when someone forgets theirs.
- The company's Active Directory can replace the password step later without changing roles, projects or history.

### Where tasks come from

Every input becomes the same thing inside stagix: a task request with a description, attached files, a project and a requester.

| Source | Status |
|--------|--------|
| Typed request | Built |
| GitHub issue | Built |
| Uploaded document (Markdown, text, PDF or Word, up to 5 MB) | Built |
| Azure DevOps work item | Later; needs access to a board |
| Jira ticket | Later; needs access |
| Tasks started by a tag on a board, without a person | Later; sits on top of the sources |

## Security

We assume the agent will sometimes be manipulated, and design so that a manipulated agent can do little damage. The agent reads repo files, issue text, documents and tool results. Any of these can contain instructions aimed at it.

| Threat | Defence | How it was checked | Still open |
|--------|---------|--------------------|------------|
| **Instructions hidden in what the agent reads** | No internet, no real credentials in the sandbox, a person reviews every pull request. | A probe from inside a sandbox reached nothing but the two gateways. | Tools that write to company systems will need tighter rules. |
| **Data leaving through an allowed channel** | Every allowed destination is treated as a way out. The only one is Context7, through a gateway that logs every call. | Tool calls and their arguments are recorded per task. | Context7 receives the agent's questions. Whether that is acceptable for client code is undecided. |
| **Escape from the sandbox** | Not root, no special permissions, read-only system files, no host folders, no Docker access. | The settings were verified inside a running sandbox. | It is still a plain container. Stronger isolation is the first step before a pilot. |
| **Tricking the host when results come back** | The host's repository never enters the sandbox. Files come back through a filter that drops git folders and never follows links. | Planted hooks, git settings and links to host files had no effect. | None known. |
| **Credentials leaking** | The sandbox holds only its task token. Real keys stay in the gateways and the orchestrator. | The sandbox's settings, processes and files were searched for 32 real secret values; none were found. The token was refused by both gateways once its task ended. | Secrets sit in files on the machine; a pilot needs a proper secret store. |
| **Runaway cost** | Limits on turns, time and money per task, and money limits at every level of the chain. | Each limit stopped a real task. | A task can overshoot by the cost of one model call. |
| **Tools with more power than needed** | A per-task list of allowed tools, enforced by the gateway. | An automated test shows the gateway refusing a tool that is switched off for a task. In a live run, a switched-off tool was absent from the sandbox. | No internal tools are connected yet. |

> **Note:** the model provider still receives the code the agent works on. The proof of concept accepts this on the existing terms. The organisation adds zero data retention to the contract before rollout, and a client's repo is used only after that client has agreed.

## Decisions

| # | Decision | Where it stands after the proof of concept |
|---|----------|--------------------------------------------|
| 1 | **Data sent to the model provider** | Deferred. Existing terms for now; zero data retention before rollout. |
| 2 | **Sandbox isolation** | Open. The proof of concept used hardened plain containers. gVisor is proposed before any pilot. |
| 3 | **Who the agent acts as** | One GitHub App for now. A separate identity per project is still proposed for client work, so credentials never mix. |
| 4 | **Git and pull requests** | Confirmed: a GitHub App with short-lived tokens for one repo, draft pull requests only. Support for other hosts is not built. |
| 5 | **Agent harness** | Confirmed: the Claude Agent SDK ran headless, offline and through the gateway. |
| 6 | **Where sandboxes run** | One machine with Docker for now. The organisation's Kubernetes for production; the sandbox driver is one replaceable part. |
| 7 | **Network policy** | Decided and tested: sandboxes reach the two gateways only. Dependencies are baked into the image. |
| 8 | **Other model providers** | Not tested. The gateway routes by model name, with one provider wired up. |
| 9 | **Tools for agents** | Decided: an organisation-managed list (Context7, Playwright), switchable at every level. |
| 10 | **How tasks are started** | Decided: a web interface over an API. |
| 11 | **Budgets** | Decided: money limits handed down the chain, with money set aside per task. |
| 12 | **Pilot scope** | Open: which teams and repos. |
| 13 | **Project model** | Decided: one deployment, one record per project, each owned by one business unit. |
| 14 | **Where tool servers run** | Decided and working: tools that act on the sandbox run inside it; tools that call out sit behind the gateway. |
| 15 | **Sign-in** | Changed: stagix's own accounts by invite, replacing GitHub sign-in. Active Directory later. |
| 16 | **Where tasks come from** | Decided: each source is a plug. Three are built. |
| 17 | **What the gateway covers** | Decided: stagix tasks only, not all AI use in the company. |

## Known gaps

- **Isolation is a plain container.** Acceptable only while the repo and every task come from the owner.
- **A task can overshoot its money** by the cost of one model call.
- **A reviewer cannot send feedback to the agent,** and an open pull request cannot be brought up to date.
- **Nothing is visible while a task runs,** and it cannot be cancelled.
- **An orchestrator restart fails the running tasks** and loses their transcripts.
- **Each repo's image is built by hand.**
- **Nothing can be deleted or archived** from the interface except members and repos.
- **Invite links are passed on by hand;** stagix sends no email.
- **Changes to limits and switches are not logged** as a history of who changed what.
- **One git host and one model provider.**
- **The MCP gateway's outbound calls are limited by its settings,** not by a firewall.
- **Costs are estimates** from token counts and a price table kept by hand.
- **It runs on one workstation,** with secrets in files and the orchestrator in control of Docker.

## Road to a pilot

In order. Each step removes something that would make a pilot unsafe or its results unfair.

1. **Finish the proof of concept's last check.** Review the seven open pull requests and run the three remaining issues. This gives the first merge rate.
2. **Stronger sandbox isolation.** Required before anyone else's code or tasks run.
3. **Revise and refresh a pull request.** Send review comments back to the agent, and bring an open pull request up to date with the main branch.
4. **A tool to build a repo's sandbox image,** and a written checklist for onboarding a repo.
5. **Live progress and cancel,** and keeping the transcript when the orchestrator restarts.
6. **A second repo on a different stack,** to test whether repo preparation is the main cost.
7. **A proper home:** a shared machine or cluster, a secret store, backups, and someone on call.
8. **Company sign-in** through Active Directory, once an application can be registered.
9. **A board as a source:** Azure DevOps or Jira, once access is granted.

Later, and not needed to start a pilot: other model providers, internal tools for the agent, rules for each stage of the work, and tasks that start from a board without a person.

### Gates

- **Proof of concept → pilot:** steps 1 to 5 are done. Security has reviewed the design and agreed the isolation level and the agent's identity. No client repo is used until its client has agreed.
- **Pilot → production:** teams have used it on real work for several weeks. Merge rate, reviewer time and cost per merged pull request meet targets set before the pilot. No security incidents.
- **Production:** shared infrastructure, company sign-in, monitoring and an owner.

## Risks, metrics and open questions

### Risks

- **Repo preparation costs more than the agent saves.** The proof of concept needed real work to make one small repo usable. *Mitigation:* start with repos that already have fast tests; build the image tool.
- **Low-quality pull requests erode trust.** *Mitigation:* narrow task types, draft pull requests, and a way to send feedback back.
- **Cost grows faster than value.** *Mitigation:* limits at every level, a cheaper default model where quality holds, and cost per merged pull request as the tracked number.
- **People work around it.** The limits cover stagix only; anyone can still run an agent on their own machine. *Mitigation:* make stagix the easier path, and decide as a company whether local agents are allowed.
- **Other providers behave differently.** *Mitigation:* test each model on our own tasks before offering it.
- **Approval stalls.** *Mitigation:* show the working system and this document; agree isolation and data terms with Security first.

### Metrics for a pilot

- Share of agent pull requests merged, with or without small edits.
- Reviewer time per agent pull request, against a human one of similar size.
- Median task time, and cost per merged pull request, by model.
- Share of tasks that fail because of the environment and not the agent.
- Spend against limits at each level.
- Security incidents: target zero.

### Open questions

- [ ] Which business units, projects and repos take part in a pilot?
- [ ] Which model should be the default, once results are compared across models?
- [ ] Does the company allow agents on personal machines alongside stagix?
- [ ] Client consent: who signs on the client side, and what must it state?
- [ ] Client-owned git hosts: does the client install our app or issue a credential, and can stagix reach a host behind a client's network?
- [ ] Transcripts contain code. Where are they kept, for how long, and who may read them after a project ends?
- [ ] Is Context7 acceptable for client projects, given that it receives the agent's questions?
- [ ] Do repos need a package registry from inside the sandbox, or can dependencies always be baked in?
- [ ] Does the Agent SDK work well enough with models from other providers?
- [ ] Who runs stagix in production, and does the Kubernetes team accept sandbox workloads on their clusters?
- [ ] How much machine does a pilot need? One sandbox with a browser was sized at 2 CPUs and 4 GB, but peak use was not measured.

## Appendix: proof of concept record

### Setup

- **Machine:** one workstation (Windows with WSL2, 8 CPUs, 24 GB of memory), Docker 28.
- **Services:** Postgres, the orchestrator, the LLM gateway and the MCP gateway, run with `docker compose`. The web interface is at `http://localhost:8700`.
- **Secrets:** kept in `~/.config/stagix/`, outside the repo. Each service is given only the files it needs.
- **Model key:** a separate key with its own spend limit.
- **Test repo:** [Qualys-WAS-Report-Converter](https://github.com/Abhi268170/Qualys-WAS-Report-Converter), a small Flask app. It was given a generated sample report, smoke tests and a `CLAUDE.md` before the first task, and ten issues were written as its backlog.
- **Organisation in use:** PITS, with the business unit CMS and the project "Qualys WAS Report Converter".

### The first phase's checklist

- [x] A person signs in, submits a task in the web interface and gets a draft pull request with no manual step.
- [ ] Ten real tasks have run, and at least half produced a pull request the reviewer accepted. *Seven of ten run, as pull requests #12 to #18. None reviewed to a decision yet.*
- [x] One task used Context7 and one used Playwright, and the gateway logged the Context7 calls.
- [x] From inside a sandbox there is no route to the internet and no real key.
- [x] A task token is refused by both gateways after its task ends.
- [x] A task that passes its turn, time or money limit is stopped and its sandbox is removed.
- [x] Killing the orchestrator mid-task leaves no sandbox running after it restarts.
- [x] A link and a git hook planted in the sandbox have no effect on the host.
- [x] Transcript, changes, usage and cost are visible for every task. *Exception: a task cut off by an orchestrator restart.*

### Checks that can be rerun

| Command | What it checks |
|---------|----------------|
| `uv run pytest` | 122 automated tests of the rules, the gateways and the interface's API. |
| `uv run python checks/phase0_checks.py` | Isolation, token lifetime, limits, crash recovery and copy-back, on the running platform. |
| `uv run python checks/org_runthrough.py` | The organisation model end to end with a temporary organisation. Runs only before an organisation exists. |
| `uv run python tools/accounts.py` | Creates accounts or resets a password from the machine itself. |

## References

- **Hosting the Agent SDK:** session patterns, resources, credential proxy, isolation.
- **Agent SDK secure deployment:** isolation options and network controls.
- **Agent SDK MCP guide:** connecting agents to tool servers.
- **Claude Code gateway protocol:** what a model gateway must accept and forward.
- **Kubernetes Agent Sandbox:** sandbox resources on Kubernetes with gVisor or Kata.
- **E2B open-source infrastructure:** self-hostable Firecracker sandboxes.
- **OpenTelemetry for the Agent SDK:** exporting traces, metrics and logs.
