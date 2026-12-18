# Plain-language edits for "Stagix next build plan.md"

Each ORIGINAL occurs exactly once in the document (checked by exact string search). Bracketed definitions are editor's wording and should be confirmed by the owner.

## 1. Long paragraph: the short answer, split into a list and short paragraphs

ORIGINAL:

```text
**The short answer.** Build in this order: first patch the stack and close the known holes, then turn the single unsaved `run_task` coroutine into saved steps inside a stronger sandbox, then keep every session on durable storage and make the money stop exact, then make the platform (not the agent) prove that a change works, and only then add the capabilities that act on approval or without a person watching (approved agent optimisations, the BA agent, boards and company sign-in, and the fixer half of Bob the security guard; Bob's watcher, which has no AI in it and only reports, comes earlier, before the pilot). The reason for this order is simple: today the only proof that a change works is the agent saying so, a restart loses the running task and its transcript, and **all five container images would fail a "no known fixable high or critical vulnerability" release gate**, while the host runs an end-of-life Docker line with known container-escape advisories. Almost everything can be built with what Stagix already has: Postgres, the two small in-house gateways, the signed task token, the money model and the request-and-approval pattern. The plan adds only a handful of new free components (gVisor and DBOS Transact, each only if its named test passes, a secret scanner, an SBOM tool and a vulnerability matcher, an egress proxy and two package mirrors) and rejects several popular ones on evidence (LiteLLM, Docker MCP Gateway, MinIO community edition, heavy observability stacks). Nobody can promise that no CVE will ever affect Stagix. What this plan lets the owner promise, and prove, is that nothing ships with a known fixable vulnerability above an agreed severity, that deployed versions are re-checked daily, and that every exception is written down with an expiry date. Several points still need a test on the real system before they are relied on; they are listed near the end. After this plan was written, every decision in it was challenged by three independent reviewers; what changed, and what is still unknown until a test is run, is in "How the decisions were challenged".
```

REPLACEMENT:

```text
**The short answer.** Build in this order:

1. Patch the stack and close the known holes.
2. Turn the single unsaved `run_task` coroutine into saved steps inside a stronger sandbox.
3. Keep every session on durable storage and make the money stop exact.
4. Make the platform (not the agent) prove that a change works.
5. Only then add the capabilities that act on approval or without a person watching: approved agent optimisations, the BA agent, boards and company sign-in, and the fixer half of Bob the security guard.

Bob's watcher, which has no AI in it and only reports, comes earlier, before the pilot.

The reason for this order is simple. Today the only proof that a change works is the agent saying so. A restart loses the running task and its transcript. **All five container images would fail a "no known fixable high or critical vulnerability" release gate**. And the host runs an end-of-life Docker line with known container-escape advisories.

Almost everything can be built with what Stagix already has: Postgres, the two small in-house gateways, the signed task token, the money model and the request-and-approval pattern. The plan adds only a handful of new free components: gVisor and DBOS Transact (each only if its named test passes), a secret scanner, an SBOM tool and a vulnerability matcher, an egress proxy and two package mirrors. It rejects several popular ones on evidence: LiteLLM, Docker MCP Gateway, MinIO community edition and heavy observability stacks.

Nobody can promise that no CVE will ever affect Stagix. What this plan lets the owner promise, and prove, is that nothing ships with a known fixable vulnerability above an agreed severity, that deployed versions are re-checked daily, and that every exception is written down with an expiry date.

Several points still need a test on the real system before they are relied on. They are listed near the end. After this plan was written, every decision in it was challenged by three independent reviewers. What changed, and what is still unknown until a test is run, is in "How the decisions were challenged".
```

## 2. Abstract wording, sentence joined by a semicolon

ORIGINAL:

```text
Numbers are visible up the chain; content only to the task owner and the Project Manager.
```

REPLACEMENT:

```text
The numbers can be seen at every level up the chain. The content can be seen only by the task owner and the Project Manager.
```

## 3. Jargon: zero data retention

ORIGINAL:

```text
Whether client documents may reach the model provider before the contract has zero data retention.
```

REPLACEMENT:

```text
Whether client documents may reach the model provider before the contract has zero data retention (a term under which the provider keeps none of the data sent to it).
```

## 4. Term not explained: gVisor

ORIGINAL:

```text
Test gVisor on the real machine and adopt it only if the tests pass.
```

REPLACEMENT:

```text
Test gVisor (an extra isolation layer that sits between a container and the host) on the real machine and adopt it only if the tests pass.
```

## 5. Term not explained: package mirrors

ORIGINAL:

```text
Repo environments are built automatically. Package mirrors are added.
```

REPLACEMENT:

```text
Repo environments are built automatically. Package mirrors (local copies of the public package stores) are added.
```

## 6. Long sentence (about 50 words)

ORIGINAL:

```text
The document runs in this order: how the decisions were challenged, rules, defects, foundations, the List B designs, the four List A designs (with the boards and chat design between BA work and Bob), the vulnerability section, then the decision table, the database tables, the roadmap, risks, tests and a conclusion.
```

REPLACEMENT:

```text
The document runs in this order. First come how the decisions were challenged, rules, defects and foundations. Next come the List B designs and the four List A designs (with the boards and chat design between BA work and Bob). Then come the vulnerability section, the decision table, the database tables, the roadmap, risks, tests and a conclusion.
```

## 7. Terms not explained: deterministic, preemptible; semicolon chain

ORIGINAL:

```text
DBOS's own documents say an interrupted step starts over, so `agent_run` still needs hand-written re-attach logic; cancel waits for the next step unless the step is async and preemptible; workflows must be deterministic.
```

REPLACEMENT:

```text
DBOS's own documents say an interrupted step starts over, so `agent_run` still needs hand-written re-attach logic. Cancel waits for the next step unless the step is async and preemptible (able to be stopped part-way). Workflows must be deterministic (the same inputs must always lead to the same steps in the same order).
```

## 8. Jargon: spike

ORIGINAL:

```text
A two-day spike builds the first four steps twice (DBOS, and the existing worker made restart-safe by hand) and the measurements decide.
```

REPLACEMENT:

```text
A two-day spike (a short trial build) builds the first four steps twice (DBOS, and the existing worker made restart-safe by hand) and the measurements decide.
```

## 9. Terms not explained: userns-remap, seccomp

ORIGINAL:

```text
Step 1, now: `userns-remap` plus a custom seccomp profile on the patched runc (works today, no new part).
```

REPLACEMENT:

```text
Step 1, now: `userns-remap` (a Docker setting that maps the root user inside a container to an unprivileged user on the host) plus a custom seccomp profile (a list of the kernel calls a container is allowed to make) on the patched runc (works today, no new part).
```

## 10. Term not explained: OIDC

ORIGINAL:

```text
Direct OIDC with PyJWT only.
```

REPLACEMENT:

```text
Direct OIDC (OpenID Connect, a standard sign-in protocol) with PyJWT only.
```

## 11. Term not explained: KEV; semicolon chain

ORIGINAL:

```text
That flag pair plus three rules: any match on the CISA KEV list blocks, fixed or not; every critical or high finding with no fix must be in the exception register; a fixable medium older than 30 days blocks.
```

REPLACEMENT:

```text
That flag pair plus three rules. Any match on the CISA KEV list (Known Exploited Vulnerabilities, a public list of flaws that attackers are already using) blocks, fixed or not. Every critical or high finding with no fix must be in the exception register. A fixable medium older than 30 days blocks.
```

## 12. Terms not explained: canonicalised, hashing, manifest

ORIGINAL:

```text
Blocks must be canonicalised before hashing (cache markers move, compaction rewrites history) and a per-request manifest is needed to rebuild a request.
```

REPLACEMENT:

```text
Blocks must be canonicalised (put into one standard form) before hashing (cache markers move, compaction rewrites history). Hashing means turning a block into a short fingerprint. A per-request manifest (a list of the blocks that made up the request) is also needed to rebuild a request.
```

## 13. Term not explained: tmpfs

ORIGINAL:

```text
`/task` and `/home/agent` are tmpfs and are gone after a kill, so reconcile has nothing to copy.
```

REPLACEMENT:

```text
`/task` and `/home/agent` are tmpfs (storage held in memory, not on disk) and are gone after a kill, so reconcile has nothing to copy.
```

## 14. Term not explained: HKDF

ORIGINAL:

```text
Two sub-keys are derived with HKDF.
```

REPLACEMENT:

```text
Two sub-keys are derived with HKDF (a standard method for deriving several keys from one).
```

## 15. Term not explained: OTLP

ORIGINAL:

```text
| OTLP log route |
```

REPLACEMENT:

```text
| OTLP (OpenTelemetry Protocol, a standard format for sending telemetry) log route |
```

## 16. Jargon: arm, smoke test, blocking gate

ORIGINAL:

```text
For Tier A it is optional and informative, not a blocking gate: three runs per arm is a smoke test, not a measurement.
```

REPLACEMENT:

```text
For Tier A it is optional and for information only, and it does not block approval. Three runs per arm (each of the two versions being compared) is a smoke test (a quick check that nothing is plainly broken), not a measurement.
```

## 17. Term not explained: VEX

ORIGINAL:

```text
Included VEX export and a weekly second engine
```

REPLACEMENT:

```text
Included VEX export (VEX is a standard file that states which known vulnerabilities do not affect a product) and a weekly second engine
```

## 18. Term not explained: hash chain; semicolon chain

ORIGINAL:

```text
The daily external anchor of the hash chain, the retention job, the judge step and overlap warnings move after the gate; the repo image tool moves before it; a minimum shared host with backups is added.
```

REPLACEMENT:

```text
Four things move after the gate: the daily external anchor of the hash chain (a record in which each entry carries a fingerprint of the entry before it, so a later change can be detected), the retention job, the judge step and overlap warnings. The repo image tool moves before it. A minimum shared host with backups is added.
```

## 19. Term not explained: EPSS

ORIGINAL:

```text
the EPSS threshold of 0.1 (a setting, not a sourced number)
```

REPLACEMENT:

```text
the EPSS threshold of 0.1 (EPSS is a public score from 0 to 1 for how likely a flaw is to be exploited; the threshold is a setting, not a sourced number)
```

## 20. Long sentence (about 55 words)

ORIGINAL:

```text
The remaining items, one of the 28 and two smaller notes (the `spend` daily query missing its organisation filter at `orch/org_api.py:897-904`, the single-organisation assumption in `get_org`, a stale `.pyc` file under `tests/`) are harmless today and can be cleaned up in passing.
```

REPLACEMENT:

```text
The remaining items are one of the 28 and two smaller notes. They are the `spend` daily query missing its organisation filter at `orch/org_api.py:897-904`, the single-organisation assumption in `get_org`, and a stale `.pyc` file under `tests/`. They are harmless today and can be cleaned up in passing.
```

## 21. Long sentence (about 85 words); term not explained: coroutine

ORIGINAL:

```text
The architecture review found that three things are reusable nearly as they are (the signed task token, the money model with `committed` and `levels_for`, and the request-and-approval pattern in `orch/org_api.py:703-856`) and that three assumptions get in the way of nearly every new capability: `run_task` is one unsaved coroutine, the harness is baked into each repo's image, and there is no identity for non-human callers, no scheduler and no notification channel.
```

REPLACEMENT:

```text
The architecture review found that three things are reusable nearly as they are: the signed task token, the money model with `committed` and `levels_for`, and the request-and-approval pattern in `orch/org_api.py:703-856`. It also found that three assumptions get in the way of nearly every new capability. First, `run_task` is one unsaved coroutine (a single running function whose progress is held only in memory). Second, the harness is baked into each repo's image. Third, there is no identity for non-human callers, no scheduler and no notification channel.
```

## 22. Long sentence (about 43 words)

ORIGINAL:

```text
This part covers the agreed priorities that make a pull request trustworthy before a person opens it: platform-run checks, a second model as reviewer, scanning what comes back, screening what goes in, the feedback loop on pull requests, and help for the reviewer.
```

REPLACEMENT:

```text
This part covers the agreed priorities that make a pull request trustworthy before a person opens it. They are platform-run checks, a second model as reviewer, scanning what comes back, screening what goes in, the feedback loop on pull requests, and help for the reviewer.
```

## 23. Long sentence (about 45 words); jargon: hardware virtualisation, scheduled as a given

ORIGINAL:

```text
The decision review marked this one "test first": gVisor is still the best extra layer without hardware virtualisation, but no source confirms that `runsc` works on the WSL2 kernel, or with Chromium, or with `userns-remap`, so it must not be scheduled as a given.
```

REPLACEMENT:

```text
The decision review marked this one "test first". gVisor is still the best extra layer without hardware virtualisation (running each sandbox in its own small virtual machine). But no source confirms that `runsc` works on the WSL2 kernel, or with Chromium, or with `userns-remap`. So it must not be scheduled as if it were certain to work.
```

## 24. Terms not explained: PKCE, confidential client

ORIGINAL:

```text
Use the authorisation-code flow with PKCE, as a confidential client, with `httpx2` (the HTTP client already in the lockfile) for the token exchange.
```

REPLACEMENT:

```text
Use the authorisation-code flow with PKCE (an extra check that stops a stolen sign-in code from being used), as a confidential client (an app that keeps its own secret on the server), with `httpx2` (the HTTP client already in the lockfile) for the token exchange.
```

## 25. Jargon: break-glass path

ORIGINAL:

```text
Local passwords stay only as a break-glass path; the existing scrypt hashing is kept.
```

REPLACEMENT:

```text
Local passwords stay only as a break-glass path (an emergency way in). The existing scrypt hashing is kept.
```

## 26. Long sentence (about 46 words)

ORIGINAL:

```text
Each phase lists what is in it, why it sits there, what must be true to call it done, and which items from the two lists it covers (A1 to A4 are the four new capabilities; B1 to B16 are the agreed priorities).
```

REPLACEMENT:

```text
Each phase lists what is in it, why it sits there, what must be true to call it done, and which items from the two lists it covers. A1 to A4 are the four new capabilities. B1 to B16 are the agreed priorities.
```

## 27. Jargon: seam, shared state; subject comes too late in the sentence

ORIGINAL:

```text
The launcher interface, the `SandboxDriver` seam, Postgres as the only shared state and the blob `put`/`get` interface are what keep that move a replacement of parts and not a redesign.
```

REPLACEMENT:

```text
Four things keep that move a replacement of parts and not a redesign: the launcher interface, the `SandboxDriver` seam (the one place in the code where the sandbox technology can be swapped), Postgres as the only shared state (the only place where services keep data they share), and the blob `put`/`get` interface.
```

## 28. Long sentence (about 60 words)

ORIGINAL:

```text
The year's record is blunt: the most popular model gateway shipped malware twice, the most used free scanner shipped a credential stealer, a common object store and a common tool gateway were archived, and even the sandbox layer chosen here had a host-root escape published this month, which is one reason it is now adopted only after a test on the real host.
```

REPLACEMENT:

```text
The year's record is blunt. The most popular model gateway shipped malware twice. The most used free scanner shipped a credential stealer. A common object store and a common tool gateway were archived. Even the sandbox layer chosen here had a host-root escape (a flaw that lets code inside the sandbox take full control of the host) published this month. That is one reason it is now adopted only after a test on the real host.
```

## 29. Long sentence (about 95 words)

ORIGINAL:

```text
Every decision was challenged by three independent reviewers, and the plan is lighter and more honest for it: Railpack, the percentage rollout, the second approver by default, the free-form trace table, VEX export and the weekly second engine are gone from the first version; DBOS, gVisor, the package mirrors, the service base image, block de-duplication, the skill scanner, pypdf and the verify task are now picks that a named test must confirm; Bob's watcher moved before the pilot gate; and Bob gained an opt-in way to act on an advisory's remediation text.
```

REPLACEMENT:

```text
Every decision was challenged by three independent reviewers, and the plan is lighter and more honest for it. Railpack, the percentage rollout, the second approver by default, the free-form trace table, VEX export and the weekly second engine are gone from the first version. DBOS, gVisor, the package mirrors, the service base image, block de-duplication, the skill scanner, pypdf and the verify task are now picks that a named test must confirm. Bob's watcher moved before the pilot gate. And Bob gained an opt-in way to act on an advisory's remediation text.
```

## 30. Long sentence (about 50 words)

ORIGINAL:

```text
And a number of technical points are still assumptions until they are tested on the real system, the most important being gVisor and Chromium on the real host, the DBOS spike, the managed-settings locks, and how GitHub treats workflow runs on the app's pull requests.
```

REPLACEMENT:

```text
And a number of technical points are still assumptions until they are tested on the real system. The most important are gVisor and Chromium on the real host, the DBOS spike, the managed-settings locks, and how GitHub treats workflow runs on the app's pull requests.
```
