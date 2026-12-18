# Sceptical review: "Platform, security and operations" decisions

Reviewed 18 Dec 2026 against the plan (lines 92-271, 1062-1198) and the research notes. Result: 17 KEEP, 3 CHANGE, 5 TEST FIRST.
"Checked" = a primary page fetched in this review. "Notes" = taken from the `verified_*` notes, not re-checked. "Unverified" = from memory, confirm before relying on it.
"Good enough" in a KEEP row means the pick is acceptable but not shown to be the best.

| # | Decision | Pick | Strongest counter-argument | Best alternative | Verdict | Reason | Source checked |
|---|---|---|---|---|---|---|---|
| 1 | Durable task steps | DBOS Transact 3.8.0 | The hard part is not solved by DBOS: a step interrupted by a crash "starts over", so `agent_run` (spends money, non-durable sandbox) still needs hand-written re-attach logic. Cancel does not interrupt a running step by default. Workflows must be deterministic, and recovery is tied to the application version, so a deploy mid-task is a risk. The plan also adds its own `task_steps` table, giving two step records. | Existing worker made restart-safe by hand: `task_steps` plus a `SELECT ... FOR UPDATE SKIP LOCKED` claim loop, no dependency | TEST FIRST | DBOS is sound for one executor, and recovery at startup needs no Conductor (checked). Whether it removes more code than it adds for an 11-step flow with one unsafe step is unproven. | https://docs.dbos.dev/production/workflow-recovery ; https://docs.dbos.dev/python/tutorials/step-tutorial ; https://docs.dbos.dev/python/tutorials/workflow-tutorial ; https://www.dbos.dev/dbos-pricing |
| 2 | Sandbox isolation | gVisor `runsc` release-20261214.0 | A default-configuration escape to host root was published 8 Dec 2026; the DirectFS fix is reported incomplete; gVisor has issued no advisory or CVE. No source confirms `runsc` works on the WSL2 kernel, or with Chromium, or with `--userns-remap`. | Now: hardened runc (userns-remap + custom seccomp, no new component). Later: Kata on Kubernetes nodes with real KVM | TEST FIRST | Still the best extra layer without hardware virtualisation: gVisor's docs call nested virtualisation "not recommended for production" and Kata had 14 advisories in 2026 (notes). It is unproven on this host, so it must not be scheduled as a given. | https://gvisor.dev/docs/user_guide/platforms/ ; https://gvisor.dev/docs/user_guide/compatibility/ (silent on Chromium and userns) ; https://gvisor.dev/docs/user_guide/filesystem/ |
| 3 | Host container engine | Docker Engine 29.10.2, containerd 2.4.3, runc 1.6.1 | Root daemon; rootless Docker or Podman would shrink the damage of any escape | Rootless Docker (not researched in the notes) | KEEP | Only maintained line; a rootless switch changes networking and cgroup behaviour for little gain once userns-remap and the launcher exist. | Notes |
| 4 | Starting sandboxes | In-house launcher that alone holds the socket | One more service, and unreviewed own code now holds root-equivalent power | Socket proxy with path filter | KEEP | The counter-argument fails: the danger is in the request body, which a path filter cannot see. Keep it one file, same image, different process. | Notes (reasoned, unsourced in plan) |
| 5 | Repo environment build, step 1 | `devcontainer build` 0.93.0 on BuildKit v0.35.2 | The CLI is a Node program (an npm tree in the build path), and Dev Container Features are pulled from OCI registries, which contradicts "network only to the package mirrors" | Plain `docker buildx build` of the repo's Dockerfile | KEEP | A standard many repos already have. The plan must say how Features are fetched: a registry allowlist, or Features disabled in the first version. | Notes |
| 6 | Repo environment build, step 2 | Railpack v0.46.1 | Pre-1.0; 10 releases in 11 weeks; 3 of the last 4 minor releases changed build behaviour (v0.43.0, v0.45.0, v0.46.0). The plan already has a third fallback that covers the same gap. | Build nothing: default base image plus a Project Manager setup script | CHANGE | Fewest moving parts. Each Railpack bump can silently change every auto-built image; add it only when measured need exists. | https://github.com/railwayapp/railpack/releases |
| 7 | Package mirrors | devpi-server 6.21.0 + Verdaccio 6.10.1 | The plan claims the mirrors "refuse versions younger than N days". Verdaccio can (package-filter plugin, `minAgeDays`; older docs call filter plugins experimental). No devpi feature for this was found. Two more services, each with 2026 advisories. | The in-house package gateway (already planned for Bob) enforces age in front of the public index | TEST FIRST | The cool-down is the reason to have mirrors at all, and it is unproven for the Python side. | https://www.verdaccio.org/docs/plugin-filter ; search found nothing for devpi |
| 8 | Egress proxy | Smokescreen v1.0.1, added only when needed | Clients must honour proxy settings; 1.0 line is one month old | Squid 7.8 (GPL-2.0, 9 advisories in 2026) | KEEP | Purpose-built, MIT, no advisories, and deferred until a project needs it. | Notes |
| 9 | LLM gateway | Keep in-house; add adapters | Own code holding the real key gets no outside review; Envoy AI Gateway is Apache-2.0, foundation-run, has a standalone `aigw run` mode and an Anthropic Messages route | Envoy AI Gateway | KEEP | Envoy's token limits are rate limits built on Envoy Gateway's global rate-limit API (configured with Kubernetes resources) and return 429 after the fact; they cannot do a per-task set-aside checked against the signed task token. It would be added beside the in-house code, not instead of it. Re-check at the Kubernetes step as an upstream router only. | https://github.com/envoyproxy/ai-gateway ; https://aigateway.envoyproxy.io/docs/capabilities/traffic/usage-based-ratelimiting |
| 10 | Exact money stop | Estimate, clamp `max_tokens`, set aside, settle | A `count_tokens` call per request adds a round trip and its own rate limit; a clamped `max_tokens` can cut a tool call mid-way and fail the task | Bound input by body size only; refuse the call when the remainder is below a floor instead of clamping low | KEEP | Correct design. Start with the body-size bound, include cache-write prices in the worst case, and add `count_tokens` only if the margin proves too loose. | Notes; not re-checked |
| 11 | Secret scan | gitleaks v8.30.1 | Slow-moving; its author now works on Betterleaks | Betterleaks v2.0.3 (MIT) | KEEP | Stable, no advisories; the rule file is shared, so switching later costs nothing. | Notes |
| 12 | Pattern scan of returned changes | Opengrep v2.2.0, own rules | An engine with no rules finds nothing; the plan names no rule set and no owner. Three advisories in Nov 2026. | Build nothing until a rule set exists; flagged paths plus human review cover the first version | KEEP (good enough) | Best free engine without a rules-licence condition. Its value is zero until the plan lists the first rules. | Notes |
| 13 | Static checks of own Python | Bandit 1.9.4 | One more tool; a linter's security rules would do the same | Ruff `S` rules (ruff is not in `pyproject.toml` today) | KEEP | Nothing in the stack replaces it. | Repo `pyproject.toml` |
| 14 | New-dependency check | osv-scanner v2.8.0 | Needs network or an offline database copy | pip-audit (Python only) | KEEP | Multi-ecosystem and includes malicious-package data. | Notes |
| 15 | Hidden-character check | In-house, about 30 lines | none worth a dependency | n/a | KEEP | Smaller than any dependency. | n/a |
| 16 | Input screening | Structure, no classifier | A classifier adds a cheap extra signal | Prompt Guard 2 (licence not open source) | KEEP | Licence rules the alternative out; the model card's own figure is about 81%. | Notes |
| 17 | Second-model judge | Per-project switch | Spotify dropped its judge as models improved; it costs money per task with unmeasured benefit | Do not build until the fixed test set exists | KEEP | A switch with recorded veto rates is the right shape. State that it defaults to off. | Notes |
| 18 | SBOM and release gate | Syft 1.57.2 + Grype 0.122.1 | Two tools where one image scanner would do | osv-scanner image scan | KEEP | Stored SBOMs allow a daily offline re-match in seconds; both were run and checksum-verified. | Notes |
| 19 | Lockfile audit | `uv audit` (experimental) + pip-audit | Two tools for one job, one experimental, when osv-scanner is already picked (row 14) and reads `uv.lock` (checked) | osv-scanner v2.8.0 on `uv.lock` | CHANGE | One tool, already in the plan, covers both jobs. | https://google.github.io/osv-scanner/supported-languages-and-lockfiles/ |
| 20 | Base image | `python:3.12.16-slim-trixie` + `apt-get upgrade` | Still 33 fixable high findings on the day (notes); `apt-get upgrade` makes a digest-pinned build non-repeatable. Hardened images were never scanned, so "about 42% fewer" compares only with bookworm. | Docker Hardened Images Python (Apache-2.0; needs a free account login) for the three services | TEST FIRST | Chainguard free tier is `latest` only (notes) and distroless has no shell for the sandbox, so trixie is right for the sandbox image. For the services the better option was never measured. | Notes (DHI terms, Chainguard tier) |
| 21 | Database | `postgres:17.12-trixie` by digest | PostgreSQL 18 exists | PostgreSQL 18 | KEEP | No feature needed from 18; a major upgrade is work with no gain here. | Notes |
| 22 | Web framework | FastAPI 0.168.3, Starlette 1.10.0 | none | n/a | KEEP | Already used, above the floors. | Notes |
| 23 | Company sign-in | Direct OIDC to Entra ID; PyJWT; "Authlib if used" | Hand-written flows are where state, nonce, PKCE, issuer and tenant checks get missed. PyJWT had a critical bypass in 2026, Authlib 31 advisories. | A broker (Keycloak, or a small auth proxy), or Microsoft's own client library (unverified) | CHANGE (narrow) | Direct is right: a broker adds a service with its own account-takeover history (Keycloak, 18 advisories). But "Authlib if used" leaves the riskiest choice open. Close it: no Authlib. | Notes |
| 24 | Break-glass passwords | Existing scrypt | Argon2id is the current recommendation | argon2-cffi 25.1.0 | KEEP | Built and tested; scrypt is still acceptable. | n/a |
| 25 | Secret store | SOPS v3.13.3 + age v1.4.0 | On one machine the age key sits beside the files it protects, so it adds nothing against a host compromise over mode-0600 files. One high advisory has no patched version (notes). | Do it more simply: per-service Compose file secrets with strict permissions | KEEP (good enough) | Proportionate only if the encrypted files go into git and the age key is kept off the machine. Otherwise it is ceremony. The real gain is moving the GitHub App key out of the web process. | Notes |
| 26 | Permission rules | One `can()` function | none at a dozen roles | Cedar | KEEP | Correct. | n/a |
| 27 | Admin change log | `audit_log` with hash chain | A chain inside the same database is worthless unless the head leaves it; chaining forces inserts to run one at a time | pgaudit | KEEP | The plan exports the daily head. Take a lock on insert and accept the cost at this volume. | n/a |
| 28 | Web interface | Vendored Preact + htm, strict CSP | Bundle version is unknown today | Vite + React | KEEP | No install-time tree; fix the unknown version first. | n/a |
| 29 | Notifications | One in-house sender | none | Apprise v2.4.0 | KEEP | A few HTTP posts. | n/a |

## CHANGE and TEST FIRST items: wording for the plan

**1. Durable steps (TEST FIRST).**
"Before adopting DBOS Transact 3.8.0 (MIT), run a two-day spike that builds `prepare → start_sandbox → agent_run → verify` twice: once on DBOS, once on the existing worker with a `task_steps` table and a `FOR UPDATE SKIP LOCKED` claim. Measure:
- (a) `kill -9` the orchestrator during `agent_run`: the task must resume without a second model spend and without a second sandbox;
- (b) deploy a changed workflow while a task is pending: the task must still finish;
- (c) time from cancel to container stopped, target under 10 seconds;
- (d) lines of Stagix code in each version.

Adopt DBOS only if it passes (a) to (c) with fewer lines than the hand-written version and without a second step table. Otherwise use the hand-written version; Procrastinate is not needed. Known from DBOS's documents: an interrupted step starts over; cancel takes effect at the next step unless the step is async and marked preemptible; a single executor recovers its own pending workflows at start without Conductor; a second executor needs a stable executor id and an explicit `DBOS.recover_workflows` call. Conductor is paid: the vendor's pricing page lists hosted plans from $99 a month and self-hosting only under Enterprise at custom pricing, so the plan must never depend on it."

**2. Sandbox isolation (TEST FIRST).**
"Step 1, now, no new component: daemon `userns-remap` and a custom seccomp profile on the existing runc sandbox.
Step 2: run `checks/phase0_checks.py` and one real task under `runsc` release-20261214.0 (systrap platform) on the WSL2 host. Measure:
- every check passes, including the `docker exec` tar streams, `kill -9 -1` and the tmpfs options;
- Chromium and Playwright start;
- `userns-remap` works together with `runsc`;
- task wall time is at most 1.5 times runc.

Also test with `--directfs=false` (DirectFS is on by default; gVisor's documents say turning it off "increases security but comes with a performance trade-off"), because the DirectFS fix is reported incomplete; if the slowdown is acceptable, run that way until gVisor makes a statement.
If any item fails, stay on step 1 for the single machine and choose between gVisor and Kata 4.4.0 at the Kubernetes step, on nodes with real KVM. Do not use the KVM platform or Kata under WSL2: gVisor's documents call nested virtualisation not recommended for production."

**6. Railpack (CHANGE).**
"Remove Railpack from the first version. Order: `devcontainer.json` if present; otherwise the default base image plus a setup script from the Project Manager. Record how many onboarded repos needed a hand-written script. Reconsider Railpack (MIT) when it reaches 1.0 or when more than a third of repos needed one. Also state how Dev Container Features are fetched during a build: through an allowlist of named registries, or disabled in the first version."

**7. Package mirrors (TEST FIRST).**
"Before deploying devpi and Verdaccio, prove the cool-down. Publish a test package version, then confirm each mirror refuses it until it is N days old and serves the previous version, including when the repo's own configuration tries to override the index settings. Verdaccio: use its package-filter plugin with `minAgeDays`. devpi: no such feature was found. If devpi cannot do it, the in-house package gateway enforces age from the public index's upload time and devpi is only a cache behind it, or is dropped."

**19. Lockfile audit (CHANGE).**
"Gate the lockfile with osv-scanner v2.8.0 (Apache-2.0), the tool already chosen for the dependency check on diffs. Drop pip-audit and `uv audit` from the gate; `uv audit` may be run for information while it is experimental. osv-scanner's documents list `uv.lock` as supported."

**20. Base image (TEST FIRST).**
"Sandbox image: `python:3.12.16-slim-trixie` by digest, as planned.
The three services: scan the free Docker Hardened Python 3.12 image (Apache-2.0) and `gcr.io/distroless/python3-debian13` with the same Syft and Grype versions and the same day's database. Switch the services to the hardened image if all three hold:
- zero fixable high or critical findings without `apt-get upgrade`;
- at least half the total findings of trixie-slim;
- a pull by digest works with a free account from the build machine.

Otherwise keep trixie. In either case replace the bare `apt-get upgrade` with a dated package snapshot, or record the resulting image digest, so that a rebuild is repeatable."

**23. Company sign-in (CHANGE, narrow).**
"Direct OpenID Connect to Entra ID, authorisation-code flow with PKCE, as a confidential client. Use `httpx` for the token exchange and PyJWT 2.15.1 (MIT) for the identity token. Do not add Authlib. Required checks, each with a test: `state`, `nonce`, an explicit algorithm list, signing keys taken only from the tenant's published key set, exact `iss` and `aud`, the tenant id (`tid`) equal to the configured tenant, and `exp`. Keycloak remains the runner-up only if a second identity provider appears."

## Notes on confidence

- Not settled in the time available: whether gVisor has answered the DirectFS bypass report; the current Envoy AI Gateway release number; Microsoft's own Python sign-in library as an alternative for row 23; how DBOS treats pending workflows after a code change (its upgrade page was not read).
- Rows 3, 8, 11, 14, 16, 18, 21 and 22 were judged from the verified notes only.
- Rows 12 and 25 are "good enough" picks, not best-in-class: each is worth having only under the condition stated in its row.
