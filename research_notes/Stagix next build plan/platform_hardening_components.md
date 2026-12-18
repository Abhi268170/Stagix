# Free, open-source building blocks for hardening and scaling a self-hosted AI coding-agent platform (state as of 18 Dec 2026)

Reading notes for the report writer:
- "Cited Findings" are from sources fetched or searched on 18 Dec 2026. Most version/CVE facts come from search-result summaries of NVD/OSV/vendor pages, not from reading each advisory in full; re-check exact fixed versions against the linked advisory before pinning.
- "Inferences" are my recommendations and reasoning. Where an inference relies on general knowledge I could not source in the time available, it is marked "(unsourced)".
- Licence statements marked "(secondary source)" were not confirmed against the upstream LICENSE file.

---

## 1. Sandbox isolation (gVisor, Kata, Firecracker, Sysbox, rootless, agent-sandbox, sandbox-runtime; escape CVEs)

### Takeaway
Pragmatic path: keep the existing hardened-container flags and add gVisor (`runsc`) as the Docker runtime now, because the same runtime becomes a Kubernetes RuntimeClass later; plan for Kata Containers 4.x (microVM) as the Kubernetes-side alternative and treat the Kubernetes SIG agent-sandbox CRDs as the future pod/warm-pool API. gVisor is not a silver bullet: a four-bug host-root escape chain was published in December 2026, so it must be pinned and patched like runc.

### Cited Findings
- Anthropic's secure-deployment guide compares: sandbox-runtime "Good (secure defaults)", very low overhead, low complexity; Docker containers "Setup dependent", low overhead; gVisor "Excellent (with correct setup)", medium/high overhead; VMs (Firecracker, QEMU) "Excellent (with correct setup)", high overhead, medium/high complexity — [Anthropic secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment.md)
- The same guide's hardened `docker run` example: `--cap-drop ALL`, `--security-opt no-new-privileges`, custom seccomp profile, `--read-only`, tmpfs for `/tmp` and home (noexec,nosuid), `--network none`, memory/cpu/`--pids-limit 600`, `--user 1000:1000`, code mounted read-only, and a Unix socket to a host-side proxy as the only way out; extra options `--userns-remap` and `--ipc private` — [Anthropic secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment.md)
- gVisor with Docker: install `runsc`, register it under `runtimes` in `/etc/docker/daemon.json`, run with `docker run --runtime=runsc`. Stated overhead: CPU-bound ~0%, simple syscalls ~2x slower, file-I/O-heavy open/close patterns "up to 10-200x slower" — [Anthropic secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment.md)
- The guide warns "VMs aren't automatically 'more secure' than alternatives like gVisor. VM security depends heavily on the hypervisor and device emulation code"; Firecracker boots in under 125 ms with under 5 MiB overhead and the pattern is no external NIC, vsock to a host proxy — [Anthropic secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment.md)
- sandbox-runtime (bubblewrap on Linux, sandbox-exec/Seatbelt on macOS) applies a write allowlist/read denylist and routes traffic through a built-in allowlisting proxy; limits stated by Anthropic: shares the host kernel, no TLS inspection by default (domain fronting possible), and credentials for allowed domains remain a risk. "For many single-developer and CI/CD use cases, sandbox-runtime raises the bar significantly" — [Anthropic secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment.md); repo and Linux dependencies (bubblewrap, socat, ripgrep) — [sandbox-runtime repo](https://github.com/anthropic-experimental/sandbox-runtime)
- Untrusted working directories: if `settingSources` is omitted or includes `project`/`local`, a session loads `.claude/settings.json`, runs its `SessionStart` hooks and can start `.mcp.json` servers from the repo with no trust dialog; pass `setting_sources=["user"]` or `[]` to skip — [Anthropic secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment.md)
- Hosting guide: one session = one `claude` CLI subprocess; start sizing at 1 GiB RAM, 5 GiB disk, 1 CPU per agent; no top-level session timeout (use `max_turns`); the "ephemeral sessions" pattern (one container per task, destroyed after) is a documented pattern; route outbound traffic through an egress proxy that enforces allowlists, injects credentials and logs — [Anthropic hosting](https://code.claude.com/docs/en/agent-sdk/hosting.md)
- gVisor's default platform since mid-2023 is systrap (seccomp traps, no virtualisation needed); gVisor's own docs name reduced application compatibility and higher per-syscall cost as the trade-offs — [gVisor systrap release](https://gvisor.dev/blog/2023/04/28/systrap-release/), [gVisor performance guide](https://gvisor.dev/docs/architecture_guide/performance/)
- gVisor security 2026: researchers (Xint) chained four gVisor flaws to host root in the default configuration (reported Dec 2026); systrap bugs reported fixed in `release-20261130.0` (2 Dec 2026), DirectFS bug in `release-20261116.0` with a reported bypass still under review; no CVE assigned to the chain at time of writing — [The Hacker News](https://thehackernews.com/2026/12/researchers-chain-four-gvisor-flaws-to.html), [CSA research note](https://labs.cloudsecurityalliance.org/research/csa-research-note-gvisor-sandbox-escape-agent-isolation-2026/), [Corgea write-up](https://corgea.com/research/gvisor-systrap-directfs-sandbox-escape-host-root-december-2026/)
- CVE-2026-96812 (published 25 Sep 2026): gVisor escape to host root via `/dev/cuse` passthrough on hosts with CUSE enabled, CVSS 4.0 8.8 — [Feedly CVE page](https://feedly.com/cve/CVE-2026-96812), [CSA research note](https://labs.cloudsecurityalliance.org/research/csa-research-note-gvisor-sandbox-escape-agent-isolation-2026/). CVE-2026-95702 (VFS use-after-free, single source, unverified) — [SentinelOne](https://www.sentinelone.com/vulnerability-database/cve-2026-95702/). CVE-2025-2713 (medium, runsc local privilege escalation) — [OSV](https://osv.dev/vulnerability/CVE-2025-2713)
- runc CVE-2025-31133, CVE-2025-52565, CVE-2025-52881 (container breakout via masked-path / `/dev/console` / procfs write redirection): fixed in runc 1.2.8, 1.3.3, 1.4.0-rc.3; affected 1.2.7, 1.3.2, 1.4.0-rc.2 and earlier (52565 from 1.0.0-rc3). The fixes caused regressions; 1.3.4 is the regression-fix release on the 1.3 line — [oss-security announcement](https://openwall.com/lists/oss-security/2025/11/05/3), [CNCF technical overview](https://www.cncf.io/blog/2025/11/28/runc-container-breakout-vulnerabilities-a-technical-overview/), [Ubuntu USN-7851-1](https://ubuntu.com/security/notices/USN-7851-1), [Ubuntu USN-7851-2 regression](https://ubuntu.com/security/notices/USN-7851-2)
- containerd 2026: CVE-2026-53492 (CDI annotations in checkpoint images, escape on CDI-enabled nodes) fixed in 2.3.2 / 2.2.5 / 2.1.9; CVE-2026-53488 (label propagation, CVSS 4.0 9.4 per Ubuntu) fixed in 1.7.33 / 2.0.10 / 2.1.9 / 2.2.5 / 2.3.2; CVE-2026-46680 affects 1.7.27-1.7.32, 2.0.4-2.0.9, 2.1.0-2.2.4, 2.3.0-2.3.1 — [SentinelOne CVE-2026-53492](https://www.sentinelone.com/vulnerability-database/cve-2026-53492/), [NVD CVE-2026-53488](https://nvd.nist.gov/vuln/detail/CVE-2026-53488), [NVD CVE-2026-46680](https://nvd.nist.gov/vuln/detail/CVE-2026-46680), [oss-sec June 2026](https://seclists.org/oss-sec/2026/q2/970)
- NVIDIA Container Toolkit CVE-2025-23266 ("NVIDIAScape"): fixed in toolkit 1.17.8 (GPU Operator 25.3.1); public PoCs exist — [NVD](https://nvd.nist.gov/vuln/detail/CVE-2025-23266), [Tenable plugin](https://www.tenable.com/plugins/nessus/242246)
- Kubernetes SIG Apps agent-sandbox: first release v0.1.0 introduced the `Sandbox` API plus extensions including `SandboxWarmPool`; releases reached v0.4.3 by May 2026; docs now use v1.0.2 as the pinned example; warm pool now creates full Sandbox CRs and a `SandboxClaim` takes a ready sandbox while the pool refills — [Kubernetes blog, 20 Mar 2026](https://kubernetes.io/blog/2026/03/20/running-agents-on-kubernetes-with-agent-sandbox), [agent-sandbox docs](https://agent-sandbox.sigs.k8s.io/docs/), [repo](https://github.com/kubernetes-sigs/agent-sandbox), [Red Hat article, 15 Jul 2026](https://developers.redhat.com/articles/2026/07/15/red-hat-build-agent-sandbox-isolated-workload-management-kubernetes)
- Kata Containers 4.0 released 22 Jul 2026 (Rust runtime default; Go runtime removal not before 5.0, forecast Q1 2028); project positions itself for AI-agent sandboxing; 3.x line continued to 3.28 in 2026; NVD lists CVE-2026-24834 for Kata — [Kata 4.0 overview](https://katacontainers.io/blog/kata-containers-4-0-0-release-overview/), [HPCwire](https://www.hpcwire.com/aiwire/2026/07/22/openinfras-kata-containers-4-0-brings-rust-runtime-to-ai-agent-sandboxing/), [NVD CVE-2026-24834](https://nvd.nist.gov/vuln/detail/cve-2026-24834)

### Inferences
- Pick now (single Docker host): runc-hardened container (already in place) + `--runtime=runsc` + `no-new-privileges` + custom seccomp + `--pids-limit` + userns-remap on the daemon. Runner-up now: Kata 4.x with Docker/containerd if the host has nested-virt/KVM (WSL2 and many cloud VMs make this awkward). Later on Kubernetes: `RuntimeClass: gvisor` or `kata`, launched through agent-sandbox `Sandbox`/`SandboxClaim`/`SandboxWarmPool`.
- gVisor needs no KVM, which is why it fits "one Linux machine today"; this matches Anthropic's table. The December 2026 chain means: pin gVisor at or after `release-20261130.0`, track the DirectFS bypass, and keep the layered controls (non-root, no caps, no network, read-only root) because they are what an attacker lands in after a sandbox bug.
- Minimum safe versions to state in the plan: runc >= 1.2.8 / 1.3.4 (prefer 1.3.4+), containerd >= 1.7.33 / 2.0.10 / 2.1.9 / 2.2.5 / 2.3.2, NVIDIA toolkit >= 1.17.8 (only if GPUs are used).
- sandbox-runtime is a good fit only as an inner layer (wrapping Bash inside the task container) or for developer laptops; it is not a replacement for per-task containers because it shares the kernel and its proxy does not inspect TLS (per Anthropic's own caveats).
- Set `setting_sources=[]` (or `["user"]` with an empty user config) inside the task container: a cloned repo's `.claude/settings.json` hooks and `.mcp.json` are attacker-controllable input.
- Licences (unsourced, from general knowledge): gVisor Apache-2.0, Kata Apache-2.0, Firecracker Apache-2.0, agent-sandbox Apache-2.0, runc/containerd Apache-2.0.

### Gaps
- No primary measurement found for Chromium/Playwright under gVisor; gVisor docs only say compatibility is reduced and syscall-heavy work is slower. Must be tested with the real workload.
- Sysbox status/licence, rootless Docker/Podman limits and firecracker-containerd maintenance status were not verified in this pass.
- Kata's Docker (non-Kubernetes) integration state in 4.x not verified.
- gVisor chain details (CVE IDs, whether DirectFS is fully fixed) were unsettled at time of writing; sources are security-news and vendor write-ups, not a gVisor advisory.
- sandbox-runtime licence not confirmed.

---

## 2. Removing the Docker socket from the orchestrator

### Takeaway
A filtering socket proxy is better than a raw socket but is still broad; the sounder design is a tiny dedicated launcher service that alone holds the socket and exposes a fixed, parameter-validated "run task container" API, optionally with a socket proxy in front of it and rootless Docker underneath.

### Cited Findings
- wollomatic/socket-proxy: Go, allowlist per HTTP method using Go regexp, "heavily inspired by" Tecnativa's proxy and can replace it; licence MIT (secondary source) — [wollomatic/socket-proxy](https://github.com/wollomatic/socket-proxy), [ecosyste.ms listing](https://awesome.ecosyste.ms/projects/github.com%2Fwollomatic%2Fsocket-proxy)
- Tecnativa/docker-socket-proxy: HAProxy-based, blocks API sections via environment toggles; image label licence Apache-2.0 (secondary source) — [Docker Hub](https://hub.docker.com/r/tecnativa/docker-socket-proxy)
- A newer option, sockguard (Apache-2.0), positions itself as a migration path from Tecnativa — [sockguard](https://github.com/CodesWhat/sockguard)
- Anthropic recommends `--userns-remap` so container root maps to an unprivileged host user, limiting damage from an escape — [Anthropic secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment.md)

### Inferences
- Pick: in-house launcher (about 200 lines) that accepts only `{task_id, image_digest, limits}` and builds the full container spec itself from a fixed template (runtime, user, caps, mounts, network all hard-coded). Path-level proxies cannot do this: allowing `POST /containers/create` still lets the caller request `--privileged` or a host bind mount, because the dangerous part is in the request body (unsourced; follows from how the Docker API works).
- Runner-up: wollomatic/socket-proxy (regex per method gives tighter rules than Tecnativa's section toggles) in front of the orchestrator as an interim step.
- The launcher maps one-to-one to a Kubernetes design later: it becomes the only component with RBAC to create `Sandbox`/`Pod` objects.

### Gaps
- No 2025-2026 CVEs found for either socket proxy (not searched exhaustively).
- Rootless Docker and Podman trade-offs not researched in this pass.

---

## 3. Controlled egress, package mirrors, setup-phase vs agent-phase network

### Takeaway
Adopt the two-phase model used by OpenAI Codex cloud and GitHub Copilot's agent (setup with network, agent phase restricted) and replace all-or-nothing with a deny-by-default forward proxy reachable over a Unix socket or internal network, plus an internal pip/npm caching mirror so installs work without internet.

### Cited Findings
- OpenAI Codex cloud: setup scripts run with internet access; agent internet access is off by default and can be set per environment to off, or on with a domain allowlist and allowed HTTP methods; secrets are available only to setup scripts and are removed before the agent phase; all outbound traffic goes through an HTTP/HTTPS proxy — [Codex agent internet access](https://developers.openai.com/codex/cloud/agent-internet), [Codex cloud environments](https://developers.openai.com/codex/cloud/environments)
- GitHub Copilot cloud agent: firewall on by default with a recommended allowlist for dependency hosts; `copilot-setup-steps.yml` runs in Actions before the agent starts; stated limitation: the firewall "only applies to processes started by the agent via its Bash tool" and does not cover MCP servers or setup steps — [Customize the agent firewall](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/coding-agent/customize-the-agent-firewall), [Customize the agent environment](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/coding-agent/customize-the-agent-environment)
- Anthropic: with `--network none`, mount a host proxy's Unix socket into the container; the proxy can "enforce domain allowlists, inject credentials, and log all traffic"; warning: "Within your proxy's allowlist, the agent can send data to any allowed domain." Named proxies: Envoy (`credential_injector` filter), mitmproxy (TLS-terminating), Squid (ACLs), LiteLLM — [Anthropic secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment.md)
- Anthropic: an `HTTPS_PROXY` CONNECT tunnel cannot see or modify request contents without TLS interception; credential injection for arbitrary HTTPS needs a TLS-terminating proxy with its CA in the sandbox trust store, or (preferred, no interception) a custom tool/MCP server that makes the authenticated call outside the boundary. Node `fetch()` ignores proxy env vars unless `NODE_USE_ENV_PROXY=1` (Node 24+) — [Anthropic secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment.md)
- Smokescreen (Stripe): HTTP CONNECT egress proxy with ACL files and deny ranges for internal IPs; only known CVEs are 2022 SSRF deny-list bypasses (CVE-2022-24825 fixed 0.0.3; CVE-2022-29188 fixed 0.0.4) — [stripe/smokescreen](https://github.com/stripe/smokescreen), [NVD CVE-2022-29188](https://nvd.nist.gov/vuln/detail/CVE-2022-29188)
- Squid: CVE-2025-62168 (credential leak in error handling) fixed in 7.2; CVE-2025-54574 (heap overflow in URN handling) fixed in 6.4 — [NVD CVE-2025-62168](https://nvd.nist.gov/vuln/detail/CVE-2025-62168), [Debian tracker CVE-2025-54574](https://security-tracker.debian.org/tracker/CVE-2025-54574)
- Nexus Repository Community Edition enforces usage caps (reported as 200,000 requests per 24 h and 100,000 components from v3.77, with blocking after a grace period); Sonatype later said limits were updated, so current numbers need checking — [Sonatype CE blog](https://www.sonatype.com/blog/sonatype-nexus-repository-community-edition), [Sonatype community thread](https://community.sonatype.com/t/sonatype-nexus-repository-oss-requests-per-day-hard-limit/14555)
- Supply-chain context that motivates a pinned mirror: axios 1.14.1 and 0.30.4 were malicious for about three hours on 31 Mar 2026; Shai-Hulud worm (Sep 2025, 500+ packages) and "Mini Shai-Hulud" waves from 29 Apr 2026 (373 malicious versions across 169 packages in a day) — [Snyk on axios](https://snyk.io/blog/axios-npm-package-compromised-supply-chain-attack-delivers-cross-platform/), [Unit 42 npm supply-chain tracker](https://unit42.paloaltonetworks.com/monitoring-npm-supply-chain-attacks/)

### Inferences
- Pick: (a) image build / setup phase runs with network through the mirror and allowlist only; (b) agent phase keeps `--network none` or an internal-only network whose sole routes are the LLM gateway, MCP gateway, package mirror, and optionally the egress proxy with a per-project allowlist. Egress proxy pick: Smokescreen (purpose-built, blocks private IP ranges, small; MIT per general knowledge, unsourced). Runner-up: Squid >= 7.2 (heavier, long CVE history) or Envoy if credential injection is wanted.
- Package mirror pick: devpi (pip) + Verdaccio (npm) as two small containers; both are free caching proxies (licences MIT, unsourced). Runner-up: Pulp (one system, heavier, GPL, unsourced). Avoid Nexus CE because of the hard usage caps.
- Add a "quarantine window" in the mirror or installer config (refuse versions younger than N days): the axios and LiteLLM incidents were each live for about two to three hours, so even a 24-72 h delay would have avoided them.
- Prefer the "custom tool outside the boundary" pattern for any credentialed call (git push, tracker APIs) over TLS interception; this is what the current design already does for git.
- Kubernetes later: default-deny NetworkPolicy per sandbox namespace plus the same proxy; Cilium `toFQDNs` policies are an option but tie the cluster to Cilium (unsourced).

### Gaps
- Cilium FQDN policy behaviour and limits were not researched.
- devpi, Verdaccio, Pulp licences and CVE history not verified.
- No 2025-2026 Smokescreen advisories found; project activity level not checked.
- Current Nexus CE limits unconfirmed.

---

## 4. Building repo environments automatically

### Takeaway
Use the Dev Container spec as the per-repo contract (many repos already have one) built with `devcontainer build` on rootless BuildKit, fall back to Railpack auto-detection when a repo has no config, cache by content hash, and scan each image before first use. Do not adopt Kaniko or Nixpacks for new work.

### Cited Findings
- `devcontainer build` (reference implementation of the Dev Container spec) pre-builds images and can push them; it writes `.devcontainer-lock.json` by default to pin Feature versions and supports `--frozen-lockfile`; it uses Docker build under the hood; licence MIT (secondary source) — [VS Code Dev Container CLI docs](https://code.visualstudio.com/docs/devcontainers/devcontainer-cli), [containers.dev reference](https://containers.dev/implementors/reference/)
- Nixpacks is in maintenance mode and its README points to Railpack; Railpack builds with BuildKit and is Railway's default builder; Nixpacks licence MIT — [railwayapp/nixpacks](https://github.com/railwayapp/nixpacks), [Introducing Railpack](https://blog.railway.com/p/introducing-railpack)
- Kaniko upstream was archived by Google in June 2025; Chainguard maintains a fork (security patches, no major features); the old `gcr.io/kaniko-project` images are no longer updated — [Chainguard: bringing kaniko back](https://www.chainguard.dev/unchained/fork-yeah-were-bringing-kaniko-back), [The New Stack](https://thenewstack.io/kaniko-lives-on-chainguard-forks-googles-dumped-tool/)
- Warm pools on Kubernetes: `SandboxWarmPool` keeps pre-warmed sandboxes that claims take instantly — [agent-sandbox docs](https://agent-sandbox.sigs.k8s.io/docs/)
- Codex cloud and Copilot both model the environment as "setup script/steps, then agent" — [Codex cloud environments](https://developers.openai.com/codex/cloud/environments), [Copilot agent environment](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/coding-agent/customize-the-agent-environment)

### Inferences
- Pick: devcontainer.json (if present) -> `devcontainer build` -> image tagged by hash of (devcontainer files + lockfiles + base digest); else Railpack; else a default polyglot base image. Runner-up: Cloud Native Buildpacks (`pack`), which gives rebasing but weaker dev-tool coverage (unsourced).
- The build is untrusted-code execution (Dockerfiles, Features, postinstall scripts), so it must run in its own sandbox with only the mirror/allowlist network, never in the orchestrator. Rootless BuildKit (`buildkitd` rootless, or `docker buildx` with a rootless builder) avoids handing the build a root daemon (unsourced).
- Treat the repo's devcontainer.json as attacker-influenced: ignore `mounts`, `runArgs`, `privileged`, `initializeCommand` and use only the image/build/Features part; the runtime spec always comes from the launcher template.
- Scan built images with Trivy or Grype before first use; note Trivy's own release pipeline was the entry point for the March 2026 LiteLLM compromise ([Snyk](https://snyk.io/articles/poisoned-security-scanner-backdooring-litellm)), so pin scanner versions/digests too.

### Gaps
- Railpack licence, BuildKit 2026 CVEs, and envbuilder were not verified.
- Trivy/Grype licences and current safe versions not researched.

---

## 5. Durable task execution, retries, cancel, live progress

### Takeaway
Use a Postgres-backed durable-workflow library inside the existing FastAPI app rather than a separate workflow server: DBOS Transact for Python (MIT) is the best fit because it gives step checkpointing, automatic recovery on restart, queues with concurrency limits, cancel and resume, with only Postgres as infrastructure. Runner-up: Procrastinate (MIT) as a plain Postgres job queue with hand-rolled step state.

### Cited Findings
- DBOS Transact (Python) is MIT-licensed and runs as a library inside the application with Postgres as the state store — [PyPI dbos](https://pypi.org/project/dbos), [DBOS Transact](https://dbos.dev/dbos-transact)
- DBOS: workflows can be cancelled (`DBOS.cancel_workflow`, CLI, UI) and resumed from the last completed step (`DBOS.resume_workflow`), including workflows that were cancelled or exceeded max recovery attempts; fork/rewind only from terminal states — [DBOS workflow management](https://docs.dbos.dev/python/tutorials/workflow-management)
- DBOS: `DBOS.launch()` recovers incomplete workflows automatically after a crash; queues are durable with per-process `worker_concurrency`; DBOS Conductor (separate commercial product) coordinates recovery across processes — [DBOS durability concepts (mirror)](https://www.mintlify.com/dbos-inc/dbos-transact-py/concepts/durability), [Introducing DBOS Conductor](https://dbos.dev/blog/introducing-dbos-conductor)
- Hatchet: described as MIT with engine, dashboard and SDKs open and no feature gates (secondary source); Postgres-backed; sources conflict on whether hatchet-lite embeds RabbitMQ or can run Postgres-only (`SERVER_MSGQUEUE_KIND=postgres`) — [hatchet-dev/hatchet](https://github.com/hatchet-dev/hatchet), [Railway hatchet-lite template](https://railway.com/deploy/hatchet-lite)
- Procrastinate: Postgres-based task queue for Python with FastAPI/Django integration, retries, periodic tasks, locks; MIT; latest seen 3.5.3; project is "looking for additional maintainers" — [PyPI procrastinate](https://pypi.org/pypi/procrastinate), [docs](https://procrastinate.readthedocs.io/)
- PGQueuer: Python 3.11+/Postgres 14+ queue using LISTEN/NOTIFY with a dashboard — [PGQueuer README](https://raw.githubusercontent.com/janbjorge/pgqueuer/main/README.md)
- Temporal self-hosted: four services (frontend, history, matching, worker); the small-deployment guide runs one server process + one PostgreSQL + Web UI without Elasticsearch/Cassandra; no paid support for self-hosted; repo MIT (secondary source) — [Temporal small deployment](https://docs.temporal.io/self-hosted-guide/small-deployment), [Temporal Server](https://docs.temporal.io/temporal-service/temporal-server)
- Stripe "blueprints": "workflows defined in code that direct a minion run"; a node is either deterministic code ("Run configured linters", "Push changes", no LLM) or an agent loop ("Implement task", "Fix CI failures") — [Stripe Minions part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)
- Agent SDK facts that shape the task model: sessions do not time out on their own (bound with `max_turns`); transcripts live on container local disk and are lost on restart unless mirrored with a `SessionStore` adapter; `mirror_error` system messages signal a dropped batch; OpenTelemetry export is configured by environment variables — [Anthropic hosting](https://code.claude.com/docs/en/agent-sdk/hosting.md)

### Inferences
- Pick: DBOS Transact. Model each task as one workflow whose steps mirror a blueprint: `prepare_workspace -> build_env -> agent_implement -> lint/test (fixed) -> agent_fix (bounded loop) -> scan -> judge -> commit/push -> open_pr`. Each step is checkpointed in Postgres, so an orchestrator restart resumes at the failed step instead of losing the task. The container is the non-durable part: on recovery, a step must detect "container gone" and either re-attach (label lookup by task id) or restart that step from a workspace snapshot plus a resumed Agent SDK session.
- Runner-up: Procrastinate (simplest, same database, but only job-level durability; maintainer-capacity risk noted by the project itself). Not recommended now: Temporal (a second stateful system to run), Celery (needs Redis/RabbitMQ and has no step durability; unsourced), Hatchet (a separate engine; self-host footprint unclear from sources).
- Cancel: workflow-level cancel flag + launcher `stop/kill` of the task container + revoke the per-task gateway token. Retry: step-level retries with backoff for transient failures (clone, API 429/529), no blind retry of agent steps that already spent money; resume the session instead.
- Live progress: persist every SDK message as an append-only `task_events` row, `NOTIFY` on insert, and serve Server-Sent Events from FastAPI with `Last-Event-ID` replay from the table (unsourced; standard pattern). This works unchanged on Kubernetes with multiple API replicas because Postgres is the fan-out.
- Mirror Agent SDK transcripts to Postgres/object storage with a `SessionStore` so a follow-up round (area 6) can resume after the original container is destroyed.

### Gaps
- No 2025-2026 CVEs found for DBOS, Procrastinate, PGQueuer or Hatchet (not exhaustively searched).
- DBOS behaviour with multiple orchestrator replicas without Conductor not verified; test recovery ownership before running more than one executor.
- pgmq licence/fit and PGQueuer licence not confirmed.

---

## 6. Feedback loop with the git host (webhooks, session resume, CI trust)

### Takeaway
Receive GitHub App webhooks (HMAC-verified), turn review comments and failed checks into a follow-up workflow that resumes the stored Agent SDK session on the same branch, and treat CI on agent-authored pull requests as untrusted-code execution that must be gated by approval, `pull_request` (not `pull_request_target`) and path rules.

### Cited Findings
- GitHub webhook verification: use `X-Hub-Signature-256` (HMAC-SHA256 of the raw payload with the webhook secret, value prefixed `sha256=`), compare in constant time; `X-Hub-Signature` (SHA-1) is legacy; the header is absent if no secret is set — [GitHub: validating webhook deliveries](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries)
- Installation tokens expire after 1 hour; from 27 Apr 2026 GitHub began rolling out a new stateless installation-token format — [GitHub: generating an installation access token](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app)
- Copilot agent pull requests: by default workflows do not run until a user with write access clicks "Approve and run workflows"; since 13 Mar 2026 a repo admin can disable that requirement — [GitHub changelog 2026-03-13](https://github.blog/changelog/2026-03-13-optionally-skip-approval-for-copilot-coding-agent-actions-workflows/), [Copilot risks and mitigations](https://docs.github.com/en/copilot/concepts/agents/cloud-agent/risks-and-mitigations)
- 21 May 2026: pull requests created by `github-actions[bot]` can run workflows if a user approves, matching Copilot behaviour — [GitHub changelog 2026-05-21](https://github.blog/changelog/2026-05-21-bot-created-pull-requests-can-run-workflows-if-approved)
- `pull_request_target`: workflow definition comes from the base repo's default branch and gets a read/write token and secrets; GitHub now has a default event policy that "blocks the `pull_request_target` event in public repositories" (not private/internal), with opt-out; `actions/checkout` has an `allow-unsafe-pr-checkout` guard; guidance: prefer `pull_request`, never build/run PR code with secrets — [GitHub: securely using pull_request_target](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target.md). One search summary gave an enforcement date of 2 Dec 2026; the fetched page did not state a date (conflict, unverified).
- Agent SDK sessions: `resume` and fork are options on `ClaudeAgentOptions`; session files live on local disk keyed by working directory, so resuming on another host needs a `SessionStore`; a fork gets a new session id and branches history but not the filesystem; resuming from any working directory needs Python SDK v0.2.140+ / TypeScript v0.3.234+ — [Agent SDK sessions](https://code.claude.com/docs/en/agent-sdk/sessions.md), [Anthropic hosting](https://code.claude.com/docs/en/agent-sdk/hosting.md)
- Stripe's blueprint includes an agent node "Fix CI failures" after deterministic push/CI steps — [Stripe Minions part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)
- Azure DevOps: service hooks cover build completed, code pushed, pull request created/updated; a pull-request-commented event (`ms.vss-code.git-pullrequest-comment-event`) is listed by third-party references; subscriptions can be created via REST; replies go through the Pull Request Thread Comments API; service hooks do not carry an HMAC signature header (third-party statement) — [Azure DevOps service hooks](https://learn.microsoft.com/en-gb/azure/devops/integrate/concepts/service-hooks?view=azure-devops), [PR thread comments - create](https://learn.microsoft.com/en-us/rest/api/azure/devops/git/pull-request-thread-comments/create), [StackOne guide](https://docs.stackone.com/connectors/azuredevops/guides/webhook-setup)
- GitLab: merge request, note (comment; header `X-Gitlab-Event: Note Hook`) and pipeline webhook events; authenticity via a shared secret in `X-Gitlab-Token` — [GitLab webhook events](https://docs.gitlab.com/user/project/integrations/webhook_events/), [GitLab webhooks](https://docs.gitlab.com/user/project/integrations/webhooks/)

### Inferences
- Events to subscribe (GitHub App): `pull_request_review`, `pull_request_review_comment`, `issue_comment`, `check_suite`/`check_run`, `workflow_run`, `pull_request` (closed/merged for cleanup). Deduplicate on `X-GitHub-Delivery`, store raw payload, verify HMAC before parsing (unsourced beyond the signature doc).
- Only act on comments from an author allowlist (repo collaborators with write access, or the task requester). Review-comment text and CI logs are untrusted input and a prompt-injection path (see area 12); pass them as quoted data, cap size, and strip CI logs to the failing step.
- Follow-up round = new durable workflow that restores the workspace at the branch head, resumes the session via `SessionStore` (or starts fresh with a summary if the SDK version changed), applies changes, and pushes a new commit; cap rounds and money per pull request.
- Updating against main: prefer merge-from-base in the sandbox (conflicts handled by the agent) over force-push rebases, so reviewer comments keep their anchors (unsourced).
- CI trust: keep the App without the `workflows` permission so it cannot push changes under `.github/workflows/` (unsourced from memory of GitHub App permissions); additionally block CI files, CODEOWNERS and dependency manifests in the copy-back filter or flag them for mandatory human review; require CODEOWNERS review + a ruleset on the default branch; keep workflow approval for bot pull requests on; ensure repos use `pull_request` with read-only token for PR validation and no self-hosted runners with internal network reach.
- Azure DevOps has no signed deliveries, so use basic-auth/custom-header secrets on the subscription, restrict source IPs, and re-fetch the object from the API before acting. GitLab's token is a static shared secret (compare in constant time).

### Gaps
- Whether GitHub requires workflow approval for pull requests opened by an arbitrary third-party GitHub App (as opposed to Copilot or `github-actions[bot]`) was not found documented; needs a test on a real repo.
- GitHub rulesets "restrict file paths" push rule and exact App permission names not verified in this pass.
- Azure DevOps event ids and auth come from third-party guides; GitLab discussions API not checked.

---

## 7. Second-model review / verification before a pull request opens

### Takeaway
Published designs agree on the order: deterministic verifiers first (format, build, tests), then an independent model judge that sees the original task and the diff and can veto, with the veto text fed back to the implementing agent for a bounded number of rounds. Evidence on the judge's lasting value is mixed: Spotify credits it with large gains early and later removed it as models improved.

### Cited Findings
- Spotify (Honk, built on the Claude Agent SDK): an LLM judge sits on top of deterministic verifiers for syntax, build and tests; across thousands of sessions the judge vetoed about 25% of proposed changes, and the agent corrected course about half the time after a veto; Spotify had not run formal evals of the judge — [Spotify engineering, part 3](https://engineering.atspotify.com/2025/12/feedback-loops-background-coding-agents-part-3)
- Later (QCon London 2026 coverage): the team found the judge no longer necessary as models improved, with verification steps in the prompt being sufficient — [InfoQ, March 2026](https://www.infoq.com/news/2026/03/spotify-honk-rewrite)
- Open SWE (LangChain): Manager, Planner, Programmer, with a Reviewer that runs after the Programmer, checks quality/correctness/completeness and sends work back before any pull request is created — [LangChain: introducing Open SWE](https://blog.langchain.com/introducing-open-swe-an-open-source-asynchronous-coding-agent), [InfoQ](https://infoq.com/news/2025/08/langchain-open-swe)
- Stripe: blueprints alternate deterministic nodes (linters, push) with agent nodes (implement, fix CI failures) — [Stripe Minions part 2](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2)

### Inferences
- Pick: a judge step in the durable workflow, run outside the sandbox by the orchestrator through the LLM gateway, given: the original task text, acceptance criteria, the unified diff, the list of flagged paths from the scanner (area 11), and the test/lint results. It must not be given the implementing agent's transcript (keeps it independent and removes one injection path). Output is structured: `approve | veto` plus reasons; veto reasons go back to the agent as a new turn in the resumed session; maximum two rounds, then open the draft pull request with the unresolved veto shown to the human.
- Judge focus that Spotify's account implies is most valuable: scope creep (changes beyond the task) and "claims done but is not". Make it a per-project toggle and record veto/override rates so its value can be measured, given Spotify later dropped it.
- Use a different model (or at least a fresh context) from the implementer; cost is one extra call per task and should be pre-authorised like any other (area 14).

### Gaps
- Anthropic's own code-review tooling design (what its reviewers are given, false-positive handling) was not researched in this pass.
- No public data found on judge false-positive/false-negative rates.

---

## 8. Secrets

### Takeaway
For one machine: SOPS + age for secrets at rest in the repo/host, delivered to containers as Docker Compose secrets (files under `/run/secrets`), with the real model key only in the LLM gateway. Move to OpenBao (MPL-2.0, Linux Foundation) when there is a second machine or a need for dynamic/short-lived credentials; on Kubernetes use External Secrets Operator in front of it.

### Cited Findings
- OpenBao is a fork of the last MPL-2.0 Vault release under Linux Foundation governance; releases in 2026: 2.5.x (Feb-May), 2.6.0 (14 Jul 2026; announced by OpenSSF 6 Aug), 2.7.0 (Sep/Oct 2026, dates differ by source); 2.7 coverage mentions PostgreSQL horizontal scalability, external HSM/KMS keys and post-quantum cryptography; eight companies offer commercial support — [OpenBao 2.6 release notes](https://openbao.org/community/release-notes/2-6-0/), [OpenBao 2.7 release notes](https://openbao.org/community/release-notes/2-7-0/), [OpenSSF announcement](https://openssf.org/blog/2026/08/06/announcing-openbao-v2-6/), [InfoQ Nov 2026](https://infoq.com/news/2026/11/vault-fork-openbao-27), [TechTarget](https://www.techtarget.com/searchitoperations/news/366644831/Nvidia-adopts-OpenBao-open-source-fork-of-HashiCorps-Vault)
- Infisical: MIT core with an `ee` directory of enterprise features under a separate non-FOSS licence; EE features are disabled without a licence — [Infisical repo](https://github.com/Infisical/infisical), [Infisical EE docs](https://infisical.com/docs/self-hosting/ee), [isitreallyfoss](https://isitreallyfoss.com/projects/infisical)
- Anthropic: keep tool credentials out of the agent environment; inject through a proxy after the request leaves the container; files to exclude from mounts include `.env`, `.npmrc`, `.pypirc`, `*.pem`, cloud credential files — [Anthropic secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment.md), [Anthropic hosting](https://code.claude.com/docs/en/agent-sdk/hosting.md)

### Inferences
- Pick now: SOPS + age (encrypted files in git, one age key on the host with 0400 permissions, decrypted at deploy into Compose secrets). Zero extra services. (SOPS is MPL-2.0 and a CNCF project; age is BSD-3; unsourced.)
- Runner-up / next step: OpenBao single node with integrated storage; gives audit log of secret reads, GitHub App private-key isolation (transit signing so the orchestrator never holds the key), and dynamic Postgres credentials. HashiCorp Vault itself is BSL 1.1 since 2023 (source-available, not open source; unsourced) so it fails the "free and open" constraint in spirit; Infisical is acceptable only if no `ee` feature is needed.
- Highest-value secret change regardless of tool: the GitHub App private key and webhook secret should live only in the component that mints installation tokens; the orchestrator should receive one-hour, repo-scoped tokens.

### Gaps
- OpenBao CVEs in 2025-2026 were not searched; check its advisories before pinning (2.6.x/2.7.x lines are current).
- SOPS, age and External Secrets Operator status/licences not verified in this pass.

---

## 9. Sign-in

### Takeaway
Go direct to Microsoft Entra ID with OIDC authorization-code + PKCE from the FastAPI app (no broker) while there is one identity provider; add Keycloak (Apache-2.0) only when multiple providers, SAML or SCIM-style provisioning are needed. Whatever JWT library is used must be pinned to a current release: Authlib had several JOSE-level CVEs in 2025-2026.

### Cited Findings
- Authlib CVE-2025-59420: JWS verification accepted unknown `crit` header parameters; fixed in 1.6.4 — [OSV CVE-2025-59420](https://osv.dev/vulnerability/CVE-2025-59420), [GitLab advisory](https://advisories.gitlab.com/pypi/authlib/CVE-2025-59420/)
- Authlib 2026: PYSEC-2026-287 (use of attacker-supplied `jwk` header when no key is given; fixed 1.6.9); GHSA-wvwj-cvrp-7pv5 (critical JWK header injection bypass); CVE-2026-28802 (`alg: none` acceptance, reproduced on 1.6.5); PYSEC-2026-1200 also listed — [OSV PYSEC-2026-287](https://osv.dev/PYSEC-2026-287), [OSV GHSA-wvwj-cvrp-7pv5](https://osv.dev/GHSA-wvwj-cvrp-7pv5), [Docker Scout CVE-2026-28802](https://scout.docker.com/vulnerabilities/id/CVE-2026-28802), [OSV PYSEC-2026-1200](https://osv.dev/PYSEC-2026-1200)
- Keycloak CVE-2026-18963: critical unauthenticated account takeover via the reset-credentials flow; fixed upstream in 26.7.2 (19 Aug 2026); several other 2026 advisories exist — [The Hacker News](https://thehackernews.com/2026/08/critical-keycloak-password-reset-flaw.html), [Keycloak 26.7.2 release](https://www.keycloak.org/2026/08/keycloak-2672-released)
- Zitadel moved from Apache-2.0 to AGPL-3.0 starting with v3; a commercial licence is offered for those who cannot use AGPL — [Zitadel: moving to AGPL 3.0](https://zitadel.com/blog/apache-to-agpl), [Zitadel licence FAQ](https://zitadel.com/license-faq)
- Anthropic hosting guidance: "put authentication at a gateway in front of the agent container"; the agent should not validate user tokens — [Anthropic hosting](https://code.claude.com/docs/en/agent-sdk/hosting.md)

### Inferences
- Pick: direct OIDC to Entra ID. Validate ID tokens with PyJWT (`PyJWKClient`, fixed `algorithms=["RS256"]`, check `iss`, `aud`, `tid`, `nonce`, `exp`) or joserfc; if Authlib is used for the OAuth client flow, pin >= 1.6.9 and re-check the two 2026 advisories with no fixed version in my sources. MFA, conditional access and offboarding then come from Entra; map Entra group/app-role claims to platform roles; shorten session lifetime and re-check on refresh so disabled users lose access without SCIM (unsourced).
- Runner-up: Keycloak >= 26.7.2 as broker (Apache-2.0, heavy JVM service, steady CVE flow). authentik is MIT core with paid enterprise features; Dex (Apache-2.0) is a light connector-only broker; Zitadel is AGPL from v3 (flag). (authentik and Dex licence points unsourced.)
- Keep local passwords only as break-glass: argon2id via `argon2-cffi` with library defaults, rate limiting, and TOTP (unsourced).
- Session and CSRF for a FastAPI SPA: server-side session id in a `__Host-` cookie (`Secure; HttpOnly; SameSite=Lax; Path=/`), CSRF token (double-submit or custom header) on all state-changing requests, check `Origin`, rotate session on login, idle and absolute timeouts (unsourced; standard OWASP guidance).

### Gaps
- authentik licence split, Dex status, SCIM options, PyJWT/joserfc advisories and argon2 parameters were not researched in this pass.
- Latest Authlib release and whether CVE-2026-28802 / GHSA-wvwj-cvrp-7pv5 have fixed versions were not confirmed.

---

## 10. Policy and audit

### Takeaway
Keep permission rules in code (a small, tested Python policy module) at this size; adopt Cedar or OPA only if administrators need to edit policy without a deploy. Build the admin audit log as an append-only Postgres table with a hash chain.

### Cited Findings
- OPA is a CNCF graduated project; in August 2025 Apple hired OPA's maintainers (Styra founders) and Styra's commercial offerings are being wound down, with OPA remaining under CNCF governance; vendor blogs note this raised doubts about OPA's future — [Cerbos blog](https://cerbos.dev/blog/opa-alternative), [Oso comparison](https://www.osohq.com/learn/open-policy-agent-authorization-alternatives)
- Cedar (open-source authorisation language and SDK from AWS) joined CNCF as a Sandbox project; adopters named include Cloudflare, MongoDB, StrongDM — [AWS open source blog](https://aws.amazon.com/blogs/opensource/cedar-joins-cncf-as-a-sandbox-project), [InfoQ Jan 2026](https://www.infoq.com/news/2026/01/cedar-joins-cncf-sandbox)

### Inferences
- Pick: code. A dozen roles/permissions do not justify a policy engine; a single `can(user, action, resource)` function with table-driven tests is auditable and has no extra runtime. Runner-up: Cedar (application-level authorisation, analysable policies, Apache-2.0; embeddable from Python via bindings; unsourced) over OPA (Rego is more general, sidecar model suits Kubernetes admission more than app permissions).
- Audit log design (unsourced; standard pattern): table `audit_log(id bigserial, at, actor, action, target, before, after, request_id, prev_hash, row_hash)` where `row_hash = sha256(prev_hash || canonical_json(row))`; the application database role has only `INSERT` and `SELECT`; a trigger rejects `UPDATE`/`DELETE`; a periodic job verifies the chain and writes the latest head hash somewhere outside the database (a file in object storage, or an email) so a database superuser cannot rewrite history undetected. Log admin changes, token mints, policy/allowlist changes, MCP tool approvals, and judge overrides.

### Gaps
- cedarpy/bindings maturity and licences of OPA/Cedar were not verified.
- No off-the-shelf Postgres hash-chain audit library was evaluated (pgaudit covers statement logging, not tamper evidence; unsourced).

---

## 11. Scanning what an agent sends back before a pull request opens

### Takeaway
Run a fixed scan step outside the sandbox on the filtered diff: a secret scanner (Betterleaks or gitleaks, both MIT), Opengrep or Semgrep CE with rules whose licence permits the use, a flagged-path list, and an invisible-Unicode/bidi check. Avoid TruffleHog as an embedded component because it is AGPL-3.0.

### Cited Findings
- Betterleaks: released 19 Mar 2026, MIT, by the original gitleaks author with the same maintainers, drop-in replacement that reads `.gitleaks.toml`, adds configurable secret validation; self-reported 4-5x speedup (not independently reproduced) — [Help Net Security](https://www.helpnetsecurity.com/2026/03/19/betterleaks-open-source-secrets-scanner/), [BleepingComputer](https://www.bleepingcomputer.com/news/security/betterleaks-a-new-open-source-secrets-scanner-to-replace-gitleaks/amp/), [Aikido](https://www.aikido.dev/blog/betterleaks-gitleaks-successor)
- TruffleHog CLI is AGPL-3.0 with a separate commercial enterprise product — [dev.co summary](https://dev.co/security/open-source/trufflehog), [Debian copyright file](https://tracker.debian.org/media/packages/t/trufflehog/copyright-3.60.0-1)
- Semgrep: engine remains LGPL-2.1; since December 2024 Semgrep-maintained rules are under the Semgrep Rules License v1.0, limited to internal, non-competing, non-SaaS use — [Semgrep announcement](https://semgrep.dev/blog/2024/important-updates-to-semgrep-oss), [Semgrep vs Opengrep docs](https://semgrep.dev/docs/faq/comparisons/opengrep)
- Opengrep: fork of Semgrep CE (at v1.100.0) by a consortium (Aikido, Endor Labs, Orca and others) in early 2025 in response to the licence change — [InfoQ](https://www.infoq.com/news/2025/02/semgrep-forked-opengrep), [The New Stack](https://thenewstack.io/opengrep-launches-as-free-fork-after-semgrep-license-shift/)
- Invisible Unicode in code is an active technique: GlassWorm (Oct 2025) hid payloads in Unicode variation selectors/Private Use Area characters that do not render in editors; MITRE ATT&CK T1027.018; Trojan Source (CVE-2021-42574) used bidi controls; the open-source `anti-trojan-source` tool flags bidi controls, zero-width characters and variation selectors — [Palo Alto Networks on GlassWorm](https://www.paloaltonetworks.com/blog/security-operations/glassworm-first-self-propagating-worm-using-invisible-code-hits-openvsx-marketplace/), [MITRE T1027.018](https://attack.mitre.org/techniques/T1027/018), [Snyk: defending against GlassWorm](https://snyk.io/articles/defending-against-glassworm/)
- Scanner supply chain is itself a risk: the March 2026 LiteLLM compromise started from a poisoned Trivy scanner in CI — [Snyk](https://snyk.io/articles/poisoned-security-scanner-backdooring-litellm)

### Inferences
- Pick: Betterleaks (or gitleaks; same config) for secrets; runner-up detect-secrets (Apache-2.0, baseline-file model; unsourced). Static analysis pick: Opengrep (LGPL engine) with self-written and permissively licensed rules; runner-up Semgrep CE, acceptable here because use is internal, but the rules licence bars offering it as part of a hosted service to others, which matters if this platform is ever offered to third parties.
- Flagged paths (force human attention, block auto-follow-ups, or reject outright by project policy): `.github/workflows/**`, other CI files (`azure-pipelines.yml`, `.gitlab-ci.yml`, `Jenkinsfile`), `CODEOWNERS`, dependency manifests and lockfiles, `Dockerfile`/compose/devcontainer files, auth/crypto code paths (per-project globs), git hooks, `.claude/**`, `.mcp.json`, `AGENTS.md`/`CLAUDE.md` (agent-instruction files are a persistence vector for later runs), binaries, symlinks, files with mode changes, and anything outside the repo root.
- Unicode check: a 30-line in-house scan of added lines for categories Cf/Co/Cn, bidi controls (U+202A-202E, U+2066-2069), zero-width (U+200B-200D, U+FEFF mid-file), tag characters (U+E0000-E007F) and variation selectors (U+FE00-FE0F, U+E0100-E01EF), with an allowlist for legitimate emoji/RTL files. Cheaper and safer than adding an npm dependency.
- Run all scanners on the orchestrator side against the diff, with pinned versions/digests and no network.

### Gaps
- gitleaks/detect-secrets licences and 2025-2026 advisories for the scanners were not verified.
- Opengrep's 2026 release state and feature gap versus Semgrep CE (for example cross-file analysis) not confirmed.

---

## 12. Prompt-injection screening of inputs; safe document parsing

### Takeaway
No classifier reliably stops prompt injection in 2026; the dependable controls are architectural: limit who can supply input (author allowlists), keep untrusted content clearly separated, and never let one session combine untrusted input, sensitive access and outbound/state-changing ability (Meta's "Rule of Two", Willison's "lethal trifecta"). Classifiers such as Prompt Guard 2 are an optional signal, not a gate. Parse uploaded files in a separate no-network sandbox.

### Cited Findings
- Meta "Agents Rule of Two" (Oct 2025): "until robustness research allows us to reliably detect and refuse prompt injection, agents must satisfy no more than two of the following three properties within a session": processing untrustworthy inputs; access to sensitive systems or private data; changing state or communicating externally. Meta says it is not a finish line — [Meta: practical AI agent security](https://ai.meta.com/blog/practical-ai-agent-security/)
- Anthropic's guide links the "lethal trifecta" and states agent behaviour "can be influenced by the content they process: files, webpages, or user input"; defence in depth is still advised — [Anthropic secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment.md), [Simon Willison: the lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/)
- Llama Prompt Guard 2 (86M and 22M parameter BERT-style classifiers labelling text benign/malicious) is gated on Hugging Face under the Llama 4 Community License (not an OSI licence); base models are MIT DeBERTa from Microsoft. Meta's own card reports attack-prevention rate at 3% utility reduction of 81.2% (86M), 78.4% (22M) versus 22.2% for the ProtectAI model, and warns attackers may craft bypasses — [Hugging Face model card](https://huggingface.co/meta-llama/Llama-Prompt-Guard-2-22M), [Meta Prompt Guard docs](https://www.llama.com/docs/model-cards-and-prompt-formats/prompt-guard/)
- LlamaFirewall bundles Prompt Guard 2, Agent Alignment Checks and CodeShield as "a final layer of defense" — [LlamaFirewall paper](https://arxiv.org/abs/2505.03574)
- Independent bypass: SpecterOps defeated Prompt Guard via tokenizer manipulation — [SpecterOps: tokenization confusion](https://specterops.io/blog/2025/06/03/tokenization-confusion/)
- pypdf 2026 denial-of-service CVEs (infinite loops/crafted PDFs): CVE-2026-27024 (fixed 6.7.1), CVE-2026-27628 (6.7.2), CVE-2026-54531 (6.13.0), CVE-2026-59936 (6.14.1), CVE-2026-59935 (6.14.2), CVE-2026-113794 (6.20.0); so use >= 6.20.0 — [GitLab advisory CVE-2026-27024](https://advisories.gitlab.com/pypi/pypdf/CVE-2026-27024/), [Debian tracker CVE-2026-27628](https://security-tracker.debian.org/tracker/CVE-2026-27628), [SentinelOne CVE-2026-54531](https://www.sentinelone.com/vulnerability-database/cve-2026-54531/), [Debian tracker CVE-2026-59936](https://security-tracker.debian.org/tracker/CVE-2026-59936), [Debian tracker CVE-2026-113794](https://security-tracker.debian.org/tracker/CVE-2026-113794)
- pdfminer.six CVE-2025-64512: arbitrary code execution through `pickle.loads()` in CMap loading; first fix 20251107 was incomplete (CVE-2025-70559), proper fix in 20251230 — [NVD CVE-2025-64512](https://nvd.nist.gov/vuln/detail/CVE-2025-64512), [Debian tracker CVE-2025-70559](https://security-tracker.debian.org/tracker/CVE-2025-70559)

### Inferences
- Apply the Rule of Two to this platform: the coding agent necessarily reads untrusted content (issue text, repo files, review comments) and changes state (writes code). So the third property must stay off: no secrets or private data beyond the one repo inside the sandbox, no open egress. The existing design (no internet, gateway-held key, filtered copy-back, human-reviewed draft pull request) already follows this; widening egress (area 3) or adding MCP tools with private data access (area 13) is what would break it, so evaluate each MCP tool and each allowlisted domain against the three properties per project.
- Practical controls that work: only accept tasks/comments from allowlisted authors; record provenance for every input chunk; wrap untrusted text in clearly delimited data blocks with an instruction that it is data; never put untrusted text in the system prompt; cap sizes; strip HTML comments, invisible Unicode and hidden text from issue bodies and extracted documents before the model sees them; show the human the exact text the agent received.
- Classifier: optional. Prompt Guard 2 is free to use but under Meta's community licence (flag: not open source); ProtectAI's DeBERTa models are Apache-2.0 (unsourced) but score far lower on Meta's benchmark. Use as a logging/triage signal at most; a determined attacker adapts.
- Document parsing pick: pypdf >= 6.20.0 (BSD-3, pure Python; unsourced) for PDF and python-docx (MIT; unsourced) for Word, run in a throwaway container with no network, non-root, read-only root, tight CPU/memory/time limits and output limited to plain text. Runner-up: pdfminer.six >= 20251230 (better layout extraction; had an RCE). Avoid PyMuPDF unless AGPL obligations are acceptable (AGPL-3.0 or commercial; unsourced). Reject macro-enabled and encrypted files; treat extracted text as untrusted input.

### Gaps
- No source fetched for adaptive-attack studies of classifier defences; LlamaFirewall licence not confirmed.
- python-docx/lxml CVE history and PyMuPDF licence not verified in this pass.

---

## 13. MCP gateway hardening

### Takeaway
Keep the small in-house MCP gateway and add pinning: an approved catalogue of servers (image digest or package hash) and a hash of every tool's name, description and input schema, with calls blocked and re-approval required when any hash changes, plus result size limits and scanning. The open-source gateways are either heavy or have had serious 2026 CVEs; borrow their ideas rather than their code.

### Cited Findings
- mcp-remote CVE-2025-6514: OS command execution when connecting to a malicious MCP server; affects 0.0.5-0.1.15, fixed in 0.1.16 (17 Jun 2025) — [GitLab advisory](https://advisories.gitlab.com/npm/mcp-remote/CVE-2025-6514/), [The Hacker News](https://thehackernews.com/2025/07/critical-mcp-remote-vulnerability.html?m=0)
- MCP Inspector CVE-2025-49596: RCE due to no authentication between Inspector client and proxy; fixed in 0.14.1 — [NVD](https://nvd.nist.gov/vuln/detail/CVE-2025-49596), [GitLab advisory](https://advisories.gitlab.com/npm/@modelcontextprotocol/inspector/CVE-2025-49596/)
- Anthropic Filesystem MCP server: CVE-2025-53110 and a related flaw, fixed in 0.6.3 / 2025.7.1 (single article; verify) — [BankInfoSecurity](https://www.bankinfosecurity.com/serious-flaws-patched-in-model-context-protocol-tools-a-28924)
- Anthropic `mcp-server-git`: CVE-2025-68143 (`git_init` accepted arbitrary paths; tool removed), CVE-2025-68144 (argument injection in `git_diff`/`git_checkout`), CVE-2025-68145 (repo path validation bypass); chained with the Filesystem server to reach code execution via prompt injection; databases differ on per-CVE fixed versions (2025.9.25 vs 2025.12.17/18), so use >= 2025.12.18 — [The Hacker News](https://thehackernews.com/2026/01/three-flaws-in-anthropic-mcp-git-server.html?m=0), [NVD CVE-2025-68145](https://nvd.nist.gov/vuln/detail/CVE-2025-68145), [The Register](https://www.theregister.com/2026/01/20/anthropic_prompt_injection_flaws/)
- MCP Python SDK: CVE-2025-66416 (DNS rebinding protection off by default for HTTP servers) fixed in `mcp` 1.23.0; CVE-2025-53366 fixed in 1.9.4. TypeScript SDK: CVE-2025-66414 (same class) fixed in `@modelcontextprotocol/sdk` 1.24.0; stdio transport not affected — [NVD CVE-2025-66416](https://nvd.nist.gov/vuln/detail/CVE-2025-66416), [NVD CVE-2025-66414](https://nvd.nist.gov/vuln/detail/CVE-2025-66414), [SD Times](https://sdtimes.com/mcp/jfrog-finds-mcp-related-vulnerability-highlighting-need-for-stronger-focus-on-security-in-mcp-ecosystem/)
- Playwright MCP CVE-2025-9611: missing Origin validation allowed DNS rebinding to invoke all tools; fixed in 0.0.40 — [NVD](https://nvd.nist.gov/vuln/detail/CVE-2025-9611), [GitLab advisory](https://advisories.gitlab.com/npm/@playwright/mcp/CVE-2025-9611/)
- IBM ContextForge (`mcp-contextforge-gateway`) 2026 CVEs: CVE-2026-53709 (hard-coded default JWT secret lets attackers forge admin tokens, CVSS 9.8; fixed 1.0.2), CVE-2026-53710 (RestrictedPython sandbox bypass, CVSS 10; fixed 1.0.2), CVE-2026-53708 (SSRF; fixed 1.0.3), CVE-2026-11918 (fixed 1.0.5), CVE-2026-18905 (SSRF via DNS rebinding; fixed 1.0.7), CVE-2026-18486 (jq filter validation; fixed 1.0.8) — [OSV CVE-2026-53709](https://osv.dev/vulnerability/CVE-2026-53709), [OSV CVE-2026-53710](https://osv.dev/vulnerability/CVE-2026-53710), [OSV CVE-2026-53708](https://osv.dev/vulnerability/CVE-2026-53708), [Tenable CVE-2026-11624 listing](https://www.tenable.com/cve/CVE-2026-11624), [CERT.hr CVE-2026-18905](https://cve.cert.hr/cve/CVE-2026-18905)
- Docker MCP Gateway: open source, MIT (per Go package listing and mirrors), runs each MCP server as an isolated container, with flags for signature verification, call logging and secret blocking, plus tool-call interceptors; Docker's docs say the gateway "as part of Docker AI Governance is an invite-only feature" — [Docker blog](https://www.docker.com/blog/docker-mcp-gateway-secure-infrastructure-for-agentic-ai/), [pkg.go.dev listing](https://pkg.go.dev/github.com/docker/mcp-gateway@v0.41.0), [Docker docs](https://docs.docker.com/ai/mcp-gateway/)
- agentgateway: created by Solo.io, accepted by the Linux Foundation 25 Aug 2025 and later hosted by the Agentic AI Foundation; Apache-2.0 with no licence-key checks (single secondary source) — [agentgateway blog](https://agentgateway.dev/blog/2025-08-25-solo-contributes-agentgateway-to-lf), [AAIF announcement](https://aaif.io/blog/agentgateway-joins-aaif-as-an-open-gateway-for-agentic-ai-infrastructure), [MLOps Community](https://mlops.community/blog/litellm-is-the-known-option-agentgateway-is-the-open-one)
- Anthropic: project-level `.mcp.json` servers start automatically unless `settingSources` excludes `project` — [Anthropic secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment.md)

### Inferences
- Pick: keep in-house, add (1) catalogue of approved servers pinned by container digest; (2) on connect, fetch `tools/list`, canonicalise and hash each tool (name + description + JSON schema) and compare with the approved hash; any new/changed tool is hidden and raises an admin approval item (defends "rug pull"/tool-poisoning via description changes); (3) per-task allowlist of tools carried in the signed task token; (4) argument validation against the pinned schema; (5) result limits (size, content type), secret-pattern and invisible-Unicode scan of results, and results passed to the model as data; (6) full call log into the audit trail; (7) each MCP server in its own no-internet container with only the credentials it needs.
- Runner-up: Docker MCP Gateway (MIT, already container-per-server and has signature verification and secret blocking) if the catalogue grows beyond a handful of servers; on Kubernetes, agentgateway (Apache-2.0, foundation-governed) is the candidate. Not recommended: ContextForge, given six CVEs in 2026 including a default-secret admin takeover (if used, >= 1.0.8 and rotate all secrets).
- Version floors for the SDKs used by the gateway and servers: Python `mcp` >= 1.23.0, TypeScript SDK >= 1.24.0, `mcp-server-git` >= 2025.12.18, Filesystem server >= 2025.7.1, Playwright MCP >= 0.0.40, never use `mcp-remote` < 0.1.16. Prefer stdio or authenticated internal HTTP; never expose an unauthenticated MCP HTTP port, even on localhost.
- The git-server chain shows the general risk: two individually "safe" tools (filesystem + git) composed into code execution. Evaluate tool sets, not single tools.

### Gaps
- Context7-related issue ("ContextCrush" or similar), Microsoft MCP gateway and Lasso gateway details were not found/researched.
- No source located that documents tool-hash pinning in any of the named gateways; the pinning design above is my recommendation.
- Docker MCP Gateway CVE history not searched.

---

## 14. LLM gateway

### Takeaway
Keep the small in-house FastAPI gateway. LiteLLM was hit by two PyPI/Docker supply-chain compromises in 2026 (March and October) and a pre-authentication SQL injection that was exploited within days; a credential-holding gateway is exactly the wrong place for that risk. Add provider adapters and exact pre-authorisation in-house.

### Cited Findings
- LiteLLM March 2026: malicious versions 1.82.7 and 1.82.8 published to PyPI on 24 Mar 2026 with a credential stealer (malicious `.pth` file; payload in `proxy_server.py`), live about three hours; maintainer PyPI credentials obtained via a prior compromise of the Trivy scanner used in CI (attributed to "TeamPCP"); 1.82.6 was the last clean release at the time — [LiteLLM security update](https://docs.litellm.ai/blog/security-update-march-2026), [Snyk](https://snyk.io/articles/poisoned-security-scanner-backdooring-litellm), [JFrog](https://research.jfrog.com/post/litellm-compromised-teampcp/), [Socket](https://socket.dev/blog/litellm-compromise), [oss-security](https://openwall.com/lists/oss-security/2026/03/25/5)
- LiteLLM October 2026: on 21 Oct 2026 a malicious 1.107.0 was published to PyPI (all seven wheels) and Docker Hub with a credential stealer and remote code loader; PyPI exposure 11:39-13:23 UTC, Docker tags until about 14:20 UTC; GitHub source was clean; last clean release 1.106.2; indicators `cook.pth`, `cook.py`, `sitecustomize.py` — [Chainguard](https://www.chainguard.dev/unchained/litellm-attacked-again-malicious-1-107-0-wheels-on-pypi-and-docker-hub-october-2026), [StepSecurity](https://www.stepsecurity.io/blog/litellm-1-107-0-compromised-pypi-backdoored-wheels-credential-stealer), [BleepingComputer](https://bleepingcomputer.com/news/security/litellm-release-pipeline-hacked-to-distribute-info-stealer-malware)
- LiteLLM CVE-2026-42208: critical pre-authentication SQL injection in proxy API-key verification; affected 1.81.16 to before 1.83.7; fixed 1.83.7 (LiteLLM recommends 1.83.10-stable); exploited within about 36 hours and referenced in CISA KEV — [GitHub advisory GHSA-r75f-5x8p-qvmc](https://github.com/BerriAI/litellm/security/advisories/GHSA-r75f-5x8p-qvmc), [LiteLLM blog](https://docs.litellm.ai/blog/cve-2026-42208-litellm-proxy-sql-injection), [SecurityWeek](https://www.securityweek.com/fresh-litellm-vulnerability-exploited-shortly-after-disclosure/)
- LiteLLM PYSEC-2026-388: authentication bypass via host header injection, fixed in 1.84.0 — [OSV](https://osv.dev/vulnerability/PYSEC-2026-388)
- Alternatives: Portkey gateway MIT, Portkey acquired by Palo Alto Networks 29 May 2026; Bifrost Apache-2.0 (Go; performance claims are vendor self-reported); Envoy AI Gateway Apache-2.0, built on Envoy and the Kubernetes Gateway API; Kong core Apache-2.0 but AI Gateway features reported as enterprise-licensed — [Vercel open-source AI gateways overview](https://vercel.com/i/open-source-ai-gateways), [MarkTechPost roundup](https://www.marktechpost.com/2026/10/14/best-ai-gateways-2026/), [Geekflare](https://geekflare.com/open-source/llm-gateway/)
- Anthropic token counting: free, separately rate-limited, "should be considered an estimate", does not apply prompt caching — [Anthropic token counting](https://platform.claude.com/docs/en/build-with-claude/token-counting.md)
- Provider differences for counting: Bedrock has its own CountTokens API for Claude; Vertex uses a partner-models token counter that is not available on the `global` location — [LiteLLM count-tokens docs](https://docs.litellm.ai/docs/anthropic_count_tokens)
- Agent SDK routes sampling to a gateway via `ANTHROPIC_BASE_URL`; the proxy receives plaintext requests and can inject credentials — [Anthropic secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment.md)
- Hosting guide: token cost typically dominates container cost by an order of magnitude or more — [Anthropic hosting](https://code.claude.com/docs/en/agent-sdk/hosting.md)

### Inferences
- Pick: in-house gateway. Runner-up if multi-provider breadth outgrows it: Envoy AI Gateway on Kubernetes (Apache-2.0, foundation-governed) or Bifrost (single Go binary). If LiteLLM is ever used: never 1.82.7, 1.82.8 or 1.107.0; >= 1.84.0; install with hash-pinned requirements from the internal mirror with a quarantine delay; run it without direct internet except provider endpoints.
- Exact pre-authorisation: before forwarding each request compute worst-case cost = (input tokens x input price) + (`max_tokens` x output price), where input tokens come from the count-tokens endpoint (or a conservative local upper bound if the counter is unavailable or rate-limited) and prices account for cache-write multipliers; reserve that amount against the task budget in a Postgres transaction (`SELECT ... FOR UPDATE` on the task budget row), reject or clamp `max_tokens` if the reservation would exceed the limit, forward, then settle to actual `usage` from the response (for streams, from the final usage event) and release the remainder. Because counting is an estimate, add a small safety margin. Extended-thinking and tool-use overhead are covered because they are bounded by `max_tokens` (unsourced detail; verify against current API docs for the models in use).
- Multi-provider: keep the Anthropic Messages wire format toward the agent and add thin adapters for Bedrock, Vertex and Azure Foundry that differ in auth (SigV4, Google OAuth, Entra/API key), model ids and URL shape; keep per-provider price tables. Fallback only on retryable errors (429, 529, 5xx, timeouts) with capped exponential backoff and jitter, honour `retry-after`, never replay a partially streamed response to the agent, and record which provider served each call (unsourced; standard practice).
- Per-task signed token: bind to task id, allowed models, max spend, expiry; revoke on cancel.

### Gaps
- Exact Foundry token-counting behaviour and current per-provider feature parity not verified.
- Portkey OSS feature set after acquisition and Kong's current free-tier limits are unclear in sources (vendor roundups conflict).
- No CVE searches done for Bifrost, Portkey or Envoy AI Gateway.

---

## 15. Notifications and integrations that are free

### Takeaway
Use plain SMTP email plus direct webhook posts (Teams Workflows URL, Slack incoming webhook) from a small in-house notifier; Apprise is a reasonable optional library if many channels are wanted. Legacy Teams Office 365 connector URLs no longer work.

### Cited Findings
- Microsoft retired Office 365 Connectors in Teams: final schedule had deprecation rolling out 18-22 May 2026 (some third-party docs cite 30 Apr 2026); replacement is Power Automate "Workflows" webhooks; MessageCard payloads render but without buttons/interactive components; Workflows webhooks support private channels as of April 2026 — [Microsoft 365 dev blog](https://devblogs.microsoft.com/microsoft365dev/retirement-of-office-365-connectors-within-microsoft-teams/), [Message Center MC1181996](https://mc.merill.net/message/MC1181996)
- Azure DevOps: service-hook subscriptions can be created through REST; pull-request thread comments can be created via the Git REST API (up to 500 comments per thread) — [Azure DevOps service hooks](https://learn.microsoft.com/en-gb/azure/devops/integrate/concepts/service-hooks?view=azure-devops), [PR thread comments - create](https://learn.microsoft.com/en-us/rest/api/azure/devops/git/pull-request-thread-comments/create)

### Inferences
- Pick: in-house notifier (SMTP via `aiosmtplib`/stdlib; JSON POST to Teams Workflows and Slack webhooks, using Adaptive Card payloads for Teams). Runner-up: Apprise (one library for 100+ services; BSD-2-Clause per general knowledge, unsourced) if channel count grows. Notification sends should be durable workflow steps with retry (area 5).
- Webhook URLs are bearer secrets: store them as secrets (area 8), never show them back in the UI, and do not include sensitive diff content in messages; link to the platform instead.
- Notifications must go out from the orchestrator through the egress allowlist, never from the sandbox.
- Jira and Azure DevOps work-item updates are plain REST calls with a service account/PAT or OAuth; treat inbound tracker text as untrusted (area 12).

### Gaps
- Apprise licence and whether its Teams plugin supports Workflows URLs were not verified.
- Jira REST specifics and Slack webhook limits not researched in this pass.
- Whether Power Automate Workflows webhooks need a paid licence tier in the tenant was not checked.

---

## 16. Frontend

### Takeaway
A no-build Preact + htm bundle vendored into the repo and served by FastAPI is a sound choice for an internal admin SPA: it has no server-side rendering attack surface (React2Shell does not apply) and no install-time npm dependency graph (the 2025-2026 npm worms do not apply). The cost is manual upgrades and no type checking; pair it with a strict Content-Security-Policy.

### Cited Findings
- React2Shell, CVE-2025-55182: CVSS 10.0 remote code execution in React Server Components, disclosed 3 Dec 2025; fixed React versions 19.0.1 / 19.1.2 / 19.2.1 with later follow-up patches (react-server-dom 19.0.3 / 19.1.4 / 19.2.3) because the first fix was incomplete; Next.js 15.0.0-16.0.6 affected, fixed in 15.0.5, 15.1.9, 15.2.6, 15.3.6, 15.4.8, 15.5.7, 16.0.7; the Next.js id CVE-2025-66478 was rejected as a duplicate; related DoS CVEs CVE-2025-55184 and CVE-2025-67779 — [Next.js advisory](https://nextjs.org/blog/CVE-2025-66478), [Vercel React2Shell bulletin](https://vercel.com/react2shell), [JFrog analysis](https://jfrog.com/blog/2025-55182-and-2025-66478-react2shell-all-you-need-to-know)
- npm supply chain: Shai-Hulud self-replicating worm (Sep 2025, 500+ packages from one phished maintainer); axios 1.14.1 / 0.30.4 malicious on 31 Mar 2026 (postinstall dropper, attributed to a North Korea-linked actor); Mini Shai-Hulud waves from 29 Apr 2026 (373 malicious versions across 169 packages in one day; the TanStack case chained GitHub Actions weaknesses with no stolen credential); further release-pipeline compromises in June and July 2026 — [Unit 42 tracker](https://unit42.paloaltonetworks.com/monitoring-npm-supply-chain-attacks/), [Snyk on axios](https://snyk.io/blog/axios-npm-package-compromised-supply-chain-attack-delivers-cross-platform/), [Huntress on axios](https://www.huntress.com/blog/axios-npm-compromise)

### Inferences
- React2Shell affected only React Server Components / server-side frameworks; a client-only SPA served as static files has no such surface. The npm worms spread through install-time scripts and transitive dependencies; vendoring two reviewed files (preact, htm) with recorded SHA-256 hashes removes that path. So the no-build approach is defensible on security grounds, not just simplicity. Runner-up: Vite + React (client-only) with `npm ci --ignore-scripts`, lockfile, the internal mirror with quarantine delay, and no Next.js.
- Record source URL, version and hash of each vendored file in the repo and re-verify in CI; subscribe to the two projects' releases.
- Headers for a FastAPI-served SPA (unsourced; standard guidance): `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; object-src 'none'` (no `unsafe-inline`/`unsafe-eval`; htm needs neither when templates are in module files; add Trusted Types if feasible); `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, `Permissions-Policy` denying unused features, `Cache-Control: no-store` on API responses.
- Agent output (logs, diffs, model text, issue text) is attacker-influenced: render as text only, never via `dangerouslySetInnerHTML`/`innerHTML`; if Markdown is rendered, sanitise and disallow raw HTML, and do not auto-load remote images (they are an exfiltration channel).
- SSE endpoints must use cookie auth with the same CSRF/Origin checks as the API and must not accept tokens in query strings.

### Gaps
- No Preact or htm advisories were searched; licences (MIT / Apache-2.0 per general knowledge) not verified.
- CSP details were not checked against a current primary source (OWASP/MDN) in this pass.
