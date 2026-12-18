# Stack CVE audit and continuous-assurance process (scan of 18 Dec 2026)

Scan record (repeatable):
- OSV.dev batch scan of `uv.lock`: 2026-12-18T09:15:53Z (14:45 IST), `POST https://api.osv.dev/v1/querybatch`, ecosystem PyPI, 46 packages; system `python3 -I`, standard library only.
- OSV.dev single queries for non-lockfile components: 2026-12-18T09:16:10Z, `POST https://api.osv.dev/v1/query` (ecosystems PyPI, npm, Go).
- Cross-check: `uv export --frozen --no-emit-project -o <scratch>/req.txt` then `uvx pip-audit -r req.txt --require-hashes --disable-pip`, about 14:46 IST.
- CISA KEV catalogue version 2026.12.17 (released 2026-12-17T20:04Z, 1,853 entries), fetched from `https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json`.
- Local facts from read-only `docker version`, `docker image ls`, `docker image inspect`, `docker history`. No repository file, lockfile, image or container was changed. No stagix container was running at scan time.
- Throwaway scripts: `/tmp/claude-1000/s/167284657194/scratchpad/osv_scan.py` and `/tmp/claude-1000/s/167284657194/scratchpad/osv2.py` (session-scoped; will be cleaned up).

## 1. Inventory: what third-party components does the stack contain, at what exact versions, and what is unpinned?

### Takeaway
The Python dependency set is small (45 third-party packages, all hash-locked in `uv.lock`), but almost everything around it floats: every base image is pinned by mutable tag only, the sandbox image installs with un-hashed `pip`/`npm`, and the build tool (uv 0.6.6) and the host container runtime (Docker 28.1.1, runc 1.2.5, containerd 1.7.27) are old. There is no CI and no `.github/` directory, so nothing checks any of this automatically today.

### Cited Findings

Python packages in `/home/abhi/stagix/uv.lock` (lock `revision = 1`, `requires-python >=3.12`, 897 hash lines, no `exclude-newer` recorded). All from `https://pypi.org/simple`.

| Kind | Package == version |
|---|---|
| Direct (runtime) | alembic 1.20.1, fastapi 0.166.0, httpx2 2.18.1, itsdangerous 2.2.0, psycopg 3.3.10 (+ psycopg-binary 3.3.10), pydantic-settings 2.16.4, pyjwt 2.15.1 (extra `crypto`), python-multipart 0.0.34, sqlalchemy 2.1.10 (extra `asyncio`), uvicorn 0.56.0 (extra `standard`) |
| Direct (dev group) | pytest 9.2.0, httpx2 2.18.1 |
| Transitive | annotated-doc 0.0.7, annotated-types 0.8.0, anyio 4.16.0, cffi 2.1.1, click 8.5.1, colorama 0.4.6, cryptography 51.0.1, greenlet 3.5.6, h11 0.16.0, httpcore2 2.18.1, httptools 0.9.0, httpx2-jsfetch 1.0, idna 3.21, iniconfig 2.3.1, mako 1.4.3, markupsafe 3.0.4, opentelemetry-api 1.46.1, packaging 26.4, pluggy 1.7.0, pycparser 3.12, pydantic 2.14.4, pydantic-core 2.50.5, pygments 2.21.0, python-dotenv 1.2.4, pyyaml 6.0.4, starlette 1.10.0, truststore 0.10.5, typing-extensions 4.16.0, typing-inspection 0.4.5, tzdata 2026.6, uvloop 0.24.0, watchfiles 1.3.0, websockets 17.4 |
| Build backend | `hatchling`, unpinned and not in the lock (`[build-system] requires = ["hatchling"]`); resolved from PyPI at image build time |

- `pyproject.toml` uses lower bounds only (`>=`); the lock is what fixes versions. `.python-version` is `3.12` (no patch pin). Source: `/home/abhi/stagix/pyproject.toml`, `/home/abhi/stagix/.python-version`.
- `httpx2` / `httpcore2` are a new distribution, first uploaded to PyPI on 2026-05-11; 2.18.1 was uploaded 2026-12-07 (11 days before this scan); listed homepage `github.com/pydantic/httpx2`, author field Tom Christie. `httpx2-jsfetch` 1.0 was uploaded 2026-08-07 and has only two releases. — [PyPI JSON httpx2](https://pypi.org/pypi/httpx2/json), [httpcore2](https://pypi.org/pypi/httpcore2/json), [httpx2-jsfetch](https://pypi.org/pypi/httpx2-jsfetch/json)

Services image (`/home/abhi/stagix/Dockerfile`), built locally 2026-12-10:

| Component | Declared | Actually present locally | Pin quality |
|---|---|---|---|
| Base image | `python:3.12-slim-bookworm` | Python 3.12.16 on Debian 12 (base layers about 3 weeks old) | Floating tag, no digest |
| uv | `ghcr.io/astral-sh/uv:0.6.6` | 0.6.6 (binary stays in the runtime image) | Version tag, no digest |
| Docker CLI | `docker:28-cli` | Exact 28.x patch not determined | Floating major tag, no digest |
| apt | `git`, `ca-certificates` | Versions not determined | Unpinned |
| Python deps | `uv sync --frozen --no-dev` | As in `uv.lock` | Hash-locked |

Compose (`/home/abhi/stagix/compose.yaml`):
- `postgres:17`, floating tag. The image cached locally under that tag is PostgreSQL **17.10** (`PG_VERSION=17.10-1.pgdg13+1`, created 2026-06-11, digest `sha256:2203e6282d9e7de7c24d7da234e2a744fb325df366a3fd8ed940e8abbee39527`). Compose will keep using this cached image until someone pulls.
- The orchestrator mounts `/var/run/docker.sock` and runs as root (no `user:`); the two gateways run as `1000:1000`. Ports are bound to `127.0.0.1` only.

Sandbox image (`/home/abhi/stagix/images/qualys-was-report-converter/Dockerfile`), built locally 2026-12-10, 2.01 GB:

| Component | Declared | Actually present / resolved | Pin quality |
|---|---|---|---|
| Base | `python:3.11-slim-bookworm` | Python 3.11.18, Debian 12 | Floating tag |
| Node.js | `node:22-bookworm-slim` (copied in) | Exact 22.x not determined (not inspectable without running a container) | Floating tag |
| Playwright MCP | `@playwright/mcp@0.0.86` | Depends on `playwright` and `playwright-core` `1.66.0-alpha-2026-11-18`; published 2026-11-18; npm `latest` is 0.0.88 | Exact version, no integrity hash, transitive npm deps unlocked |
| Chromium | `playwright install --with-deps chromium` | Build tied to the Playwright alpha above; version not determined | Indirect |
| Claude Agent SDK | `claude-agent-sdk==0.2.190` | Bundles Claude Code CLI **2.1.337**; SDK uploaded 2026-12-04; latest SDK 0.2.199, latest CLI 2.1.352 | Exact version, `pip` without hashes, its transitive deps unpinned |
| Target repo deps | `requirements.txt`, `requirements-dev.txt` of the target repository | Outside this repository; not audited | Unknown |
| apt | `git`, `ripgrep`, `ca-certificates`, Chromium system libraries | Not determined | Unpinned |
| pip | Whatever ships in the base image | Not determined | Unpinned |

- Playwright MCP dependency and publish date — [npm registry @playwright/mcp 0.0.86](https://registry.npmjs.org/@playwright/mcp/0.0.86)
- Bundled CLI version `__cli_version__ = "2.1.337"` — [claude-agent-sdk-python v0.2.190 `_cli_version.py`](https://raw.githubusercontent.com/anthropics/claude-agent-sdk-python/v0.2.190/src/claude_agent_sdk/_cli_version.py); latest versions from [PyPI claude-agent-sdk](https://pypi.org/pypi/claude-agent-sdk/json) and [npm @anthropic-ai/claude-code](https://registry.npmjs.org/@anthropic-ai/claude-code/latest)
- `images/harness/run_task.py` starts Chromium with `--no-sandbox` (`playwright-mcp --headless --isolated --no-sandbox --browser chromium`), so the browser's own sandbox is off and the container is the only boundary.

Host (developer machine, WSL2 kernel 6.18.58.1): Docker Engine 28.1.1 (built 2025-04-18, Go 1.23.8), containerd 1.7.27, runc 1.2.5, buildx 0.31.1, Compose 2.35.1, host uv 0.6.6.

Vendored front-end: `/home/abhi/stagix/src/stagix/orchestrator/static/vendor/htm-preact.js` (13,194 bytes, minified, no version banner) and `plus-jakarta-sans.woff2` with its licence file.

Support status of the platforms:
- Debian 12 "bookworm" moved to LTS on 2026-06-11 (LTS until 2028-06-30); LTS is provided by the Debian LTS team, not the Debian Security team. — [Debian wiki LTS](https://wiki.debian.org/LTS)
- Docker Engine 28 reached end of life on 2026-05-13; latest is 29.10.2 (2026-12-10). — [endoflife.date docker-engine](https://endoflife.date/api/docker-engine.json), [moby releases](https://api.github.com/repos/moby/moby/releases)
- PostgreSQL 17 is supported until 2029-11-08; latest minor 17.12 (2026-11-09). Python 3.12.16 is the latest 3.12 release (2026-10-25). — [endoflife.date postgresql](https://endoflife.date/api/postgresql.json), [python](https://endoflife.date/api/python.json)
- Node.js latest 22.x is 22.24.0 (security release, 2026-12-07). — [nodejs.org dist index](https://nodejs.org/dist/index.json)
- uv latest is 0.14.0; pip latest is 26.3.1. — [PyPI uv](https://pypi.org/pypi/uv/json), [PyPI pip](https://pypi.org/pypi/pip/json)

### Inferences
- The only component with strong, verifiable pinning is the Python dependency set. Two rebuilds of either image on different days can produce different Debian packages, Node, Docker CLI, Chromium, hatchling and (in the sandbox) transitive Python and npm packages.
- The sandbox image was built on 2026-12-10, three days after Node 22.24.0 was released, so it probably contains 22.24.0 or 22.23.5; this is a guess until the image is inspected.
- `httpx2` is a deliberate choice in `pyproject.toml` and nothing found suggests it is malicious, but it is a seven-month-old distribution and the 2.18.1 release was only 11 days old at scan time, well inside any sensible cool-down window.

### Gaps
- Exact Node.js, npm, pip, Chromium, Docker CLI and Debian package versions inside the two built images were not read, because that needs a container to be started (forbidden for this task) or an SBOM tool (Syft is not installed). Running `syft <image>` once would close this.
- The preact and htm versions in `htm-preact.js` could not be identified; the file has no banner. The code shape (a `removeNode` helper and `__d` vnode field) suggests an older preact 10.x, but that is not proof.
- The target repository's `requirements.txt` / `requirements-dev.txt` (installed into the sandbox image) are outside this repository and were not scanned.

## 2. Matching: which known advisories affect those versions today?

### Takeaway
The application's own Python dependencies are clean: OSV.dev and pip-audit both report zero known vulnerabilities for all 46 locked packages, and no advisory hit is in CISA KEV. The real exposure is in infrastructure: the host container runtime (runc, containerd, Docker Engine on an end-of-life line) has known high-severity container-escape advisories, the cached `postgres:17` image is two minor releases (72 CVEs) behind, and uv 0.6.6 carries six advisories including one rated critical.

### Cited Findings

Python lockfile:
- All 46 packages in `uv.lock` returned no vulnerabilities from the OSV.dev batch API (this includes OSV's PyPI advisory and malicious-package data). — [OSV.dev API](https://api.osv.dev/v1/querybatch)
- `pip-audit` on the exported, hash-pinned requirements reported "No known vulnerabilities found". — [pip-audit](https://pypi.org/project/pip-audit/)
- Starlette has had five advisories in 2026, all fixed at or below 1.3.1, so the installed 1.10.0 is past all of them: CVE-2026-48710 (Host header validation, fixed 1.0.1), CVE-2026-48817 and CVE-2026-48818 (fixed 1.1.0), CVE-2026-54282 (fixed 1.3.0), CVE-2026-54283 (form limits ignored, fixed 1.3.1). — [OSV starlette query](https://api.osv.dev/v1/query), [CVE-2026-48710](https://api.osv.dev/v1/vulns/CVE-2026-48710)
- CVE-2026-48710 (Starlette) is in the CISA KEV catalogue, i.e. exploited in the wild; this stack is not affected at 1.10.0, but it shows the framework is an active target. — [CISA KEV feed](https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json)
- `claude-agent-sdk` 0.2.190, `@anthropic-ai/claude-code` 2.1.337, `@playwright/mcp` 0.0.86, `playwright` / `playwright-core` 1.66.0-alpha-2026-11-18 and `hatchling`: zero OSV hits. — [OSV.dev API](https://api.osv.dev/v1/query)

Advisories that do match installed versions (none is in CISA KEV as of catalogue 2026.12.17):

| Component (installed) | Advisory | Severity | Fixed in | What it is | Does this stack use the path? |
|---|---|---|---|---|---|
| uv 0.6.6 (image build + host) | GHSA-hq85-5cpj-mr62 | Critical, CVSS 4.0 9.1 | 0.13.4 | Bundled CA store trusts an emSign root whose intermediate keys are compromised; man-in-the-middle possible | Yes at build time (`uv sync` downloads from PyPI). Lock hashes limit package tampering, but the build-backend download (hatchling) is not hash-locked |
| uv 0.6.6 | CVE-2025-54368 / GHSA-8qf3-x8v5-2pj8 | Moderate | 0.8.6 | ZIP parsing differential lets a crafted archive install different content | Only with a malicious package; low |
| uv 0.6.6 | CVE-2025-13327 / GHSA-pqhf-p39g-3x64 | Moderate | 0.9.6 | Second ZIP parsing differential | Same; low |
| uv 0.6.6 | GHSA-w476-p2h3-79g9 | Low | 0.9.5 | tar extraction differential with PAX headers | Same; low |
| uv 0.6.6 | CVE-2026-114109 / GHSA-4gg8-gxpx-9rph | Moderate | 0.11.15 | Arbitrary file write through entry-point names | Malicious package needed; low |
| uv 0.6.6 | CVE-2026-114110 / GHSA-pjjw-68hj-v9mw | Low | 0.11.6 | Arbitrary file deletion through RECORD entries | Malicious package needed; low |
| runc 1.2.5 (host) | CVE-2025-31133, CVE-2025-52565, CVE-2025-52881 | High (CVSS 4.0 vectors with high impact on host) | 1.2.8 / 1.3.3 | Container escapes through masked-path, `/dev/console` and procfs write races | Relevant: the whole design relies on containers to confine agent-run code |
| runc 1.2.5 | CVE-2026-41579 | Moderate | 1.3.6 / 1.4.3 | Malicious image with `/dev` symlink can alter host files | Needs a malicious image; sandbox images are built locally |
| containerd 1.7.27 (host) | CVE-2024-25621 | High, CVSS 7.3 vector | 1.7.29 | Local privilege escalation from wide directory permissions | Local users on the host only |
| containerd 1.7.27 | CVE-2026-53488 | High | 1.7.33 | Image `LABEL` reaches restart-monitor logger: host-root command execution on image pull (CRI) | CRI is the Kubernetes interface; Docker does not use it. Probably not reachable |
| containerd 1.7.27 | CVE-2026-46680 | High | 1.7.32 | User ID handling bypass evades runAsNonRoot | Kubernetes-oriented; probably not reachable |
| containerd 1.7.27 | CVE-2025-64329, CVE-2026-47262, CVE-2026-53495, CVE-2026-53493, CVE-2026-95838 | Moderate | 1.7.29 to 1.7.36 | Denial of service via goroutine leaks, group parsing, image pull, unpack | Mostly CRI or malicious-image driven; low |
| Docker Engine 28.1.1 (host) | CVE-2026-41567 | High, CVSS 3.1 7.2 | No 28.x fix; 29.5.1 | `PUT /containers/{id}/archive` runs a decompression binary from the container as host root | Needs a compressed archive uploaded into a container from a malicious image. The code copies in with `docker exec ... tar -x` (`src/stagix/sandbox/docker.py`), not this API; probably not reachable |
| Docker Engine 28.1.1 | CVE-2026-42306, CVE-2026-41568 | High / Moderate | 29.5.1 | `docker cp` races redirect bind mounts or create files on the host | Only if `docker cp` is used against a hostile container |
| Docker Engine 28.1.1 | CVE-2026-34040 | High | 29.3.1 | AuthZ plugin bypass with oversized bodies | No AuthZ plugin in use; not affected in practice |
| Docker Engine 28.1.1 | CVE-2026-33997 | Moderate | 29.3.1 | Off-by-one in plugin privilege validation | No plugins installed by this stack; low |
| Docker Engine 28.1.1 | CVE-2026-92542 | Moderate | 29.8.2 | Frame injection into encrypted Swarm overlay networks | Swarm not used; not affected |
| Go 1.23.8 runtime inside Docker 28.1.1 | 70 Go standard-library advisories by version match | Mixed | Newer Go | net/http, crypto/tls, archive/tar and others | Version match only; most are in code paths the daemon does not expose here |
| PostgreSQL 17.10 (cached `postgres:17`) | 25 CVEs fixed in 17.11 and 47 fixed in 17.12 | Many CVSS 8.8 (arbitrary code execution by an authenticated SQL user) | 17.12 | Examples: CVE-2026-14664 regexp heap overflow, CVE-2026-14669 `to_char` overflow, CVE-2026-116317 `ts_rank_cd()` overflow, CVE-2026-120139 tuple-size wraparound, CVE-2026-14672 SCRAM user-existence oracle | Almost all need a logged-in database user. Here only the app connects and the port is bound to localhost, so exploitation needs SQL injection or stolen credentials first. Still a plain "known vulnerable" finding |

Sources for the table:
- uv advisories and fix versions — [OSV query for PyPI uv 0.6.6](https://api.osv.dev/v1/query); critical CA-store advisory detail (published 2026-10-20, fix removes the root in line with webpki-root-certs 1.0.10) — [GHSA-hq85-5cpj-mr62](https://github.com/advisories/GHSA-hq85-5cpj-mr62)
- runc, containerd, Docker/Moby and Go standard-library matches — [OSV.dev API](https://api.osv.dev/v1/query) (Go ecosystem: `github.com/opencontainers/runc` 1.2.5, `github.com/containerd/containerd` 1.7.27, `github.com/docker/docker` 28.1.1+incompatible, `stdlib` 1.23.8)
- CVE-2026-41567 detail: affected through 28.5.2 with no patch on the 28 line, preconditions and what is not affected (standard `docker cp` sends uncompressed tar) — [GHSA-x86f-5xw2-fm2r](https://github.com/advisories/GHSA-x86f-5xw2-fm2r)
- Docker Engine fix versions: CVE-2026-41567 / 41568 / 42306 in 29.5.1 (2026-05-18); CVE-2026-34040 / 33997 in 29.3.1 (2026-03-25); CVE-2026-92542 in 29.8.2 (2026-09-30); 29.10.2 updates containerd to 2.4.3, 29.10.0 updates runc to 1.5.3 — [Docker Engine 29 release notes](https://docs.docker.com/engine/release-notes/29/)
- PostgreSQL: 97 CVEs listed for version 17, 72 of them fixed in 17.11 or 17.12; latest minor 17.12 — [PostgreSQL 17 security page](https://www.postgresql.org/support/security/17/)
- runc published 1.6.1, 1.5.4 and 1.4.5 on the day of this scan (2026-12-18) fixing a new high-severity issue, CVE-2026-151720 (`tmpcopyup` mount option, used by Podman and CRI-O) and a medium one, CVE-2026-135844. — [runc v1.5.4 release](https://api.github.com/repos/opencontainers/runc/releases/tags/v1.5.4)
- Claude Code has published security advisories through 2026, the latest listed being 26 Oct 2026 (Edit tool TOCTOU file write outside workspace, High), 13 Oct 2026 (malicious git executable search path, High), 9 Oct 2026 (plugin commit SHA pin bypass, High), 5 Oct 2026 (write-time symlink following, High). The list page does not show patched versions. — [anthropics/claude-code security advisories](https://github.com/anthropics/claude-code/security/advisories)

How the application uses the sensitive framework features (read from `/home/abhi/stagix/src`):
- File upload: one `UploadFile` form field (`document`) with bounded form fields in `src/stagix/orchestrator/api.py`; multipart parsing is `python-multipart` 0.0.34 via Starlette 1.10.0 (both clean).
- Static files: `StaticFiles` mounted at `/static` in `src/stagix/orchestrator/app.py` (Linux only, so the Windows UNC issue CVE-2026-48818 would not apply even on an old version).
- Sessions: Starlette `SessionMiddleware` (signed cookies via `itsdangerous` 2.2.0, clean).
- JWT: `jwt.encode(..., algorithm="RS256")` for the GitHub App and `jwt.decode(..., algorithms=[ALGORITHM])` in `src/stagix/tokens.py`; the algorithm list is fixed, which avoids algorithm-confusion bugs. PyJWT 2.15.1 and cryptography 51.0.1 are clean.
- No PDF or Word parser, no `pickle`, no `yaml.load`, no `shell=True`; subprocesses are `asyncio.create_subprocess_exec` calls to `docker` and `git` with argument lists.
- Sandboxes start with `--read-only --cap-drop ALL --security-opt no-new-privileges --user 1000:1000 --pids-limit 512 --memory 4g --cpus 2` on an internal network (`src/stagix/sandbox/docker.py`).

Supply-chain incidents checked against installed versions:
- March 2026 TeamPCP campaign: malicious Trivy v0.69.4, 76 of 77 `aquasecurity/trivy-action` tags and all seven `setup-trivy` tags force-pushed to malicious commits, Docker Hub Trivy tags 0.69.5 and 0.69.6, then LiteLLM 1.82.7 and 1.82.8 on PyPI (24 March, live about three hours, PYSEC-2026-2) and telnyx 4.87.1 and 4.87.2 (27 March, PYSEC-2026-3), plus the CanisterWorm npm worm in 50+ packages. — [PyPI incident report](https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/), [Semgrep](https://semgrep.dev/blog/2026/the-teampcp-credential-infostealer-chain-attack-reaches-pythons-litellm/), [Snyk](https://snyk.io/articles/poisoned-security-scanner-backdooring-litellm), [Datadog Security Labs](https://securitylabs.datadoghq.com/articles/litellm-compromised-pypi-teampcp-supply-chain-campaign/)
- May 2026 "Mini Shai-Hulud" waves hit TanStack, UiPath, Mistral AI, OpenSearch and Guardrails AI packages across npm and PyPI (170+ packages by one count, 320+ npm packages in a later wave) and Microsoft's Durabletask Python SDK; further attacks were reported June to mid-July 2026. — [The Hacker News](https://thehackernews.com/2026/05/mini-shai-hulud-worm-compromises.html), [SecurityWeek](https://www.securityweek.com/over-320-npm-packages-hit-by-fresh-mini-shai-hulud-supply-chain-attack), [GitGuardian](https://blog.gitguardian.com/shai-hulud-npm-pypi-supply-chain-attacks)
- None of litellm, telnyx, Trivy, TanStack, Mistral, Guardrails or Durabletask packages appear in `uv.lock` or the Dockerfiles, and no locked package has a malicious-package (MAL-) or PYSEC record in OSV. Source: `uv.lock` plus the OSV batch scan above.

### Inferences
- Honest status line for today: "Application dependencies: no known vulnerabilities (OSV.dev and pip-audit, 18 Dec 2026, 09:15 UTC). Platform and tooling: known vulnerabilities present in the host container runtime, the cached PostgreSQL image and the uv build tool; all have fixes available."
- Fixing order by risk: (1) upgrade the host to Docker Engine 29.10.2 or later, which brings current runc and containerd, because container isolation is the main control for LLM-driven code and the 28 line no longer gets fixes; (2) pull PostgreSQL 17.12 and pin it; (3) move uv to 0.13.4 or later (0.14.0 is current) in the Dockerfile and on the host; (4) move the base images off Debian 12 to a release still under the Debian Security team.
- The uv CA-store issue mostly threatens un-hashed downloads. `uv sync --frozen` checks every wheel against the lock hash, so a man-in-the-middle could not swap a locked package, but `hatchling` and anything fetched by `pip` or `npm` in the sandbox build has no such check.
- runc's same-day release (CVE-2026-151720) is a live example of why a point-in-time "no CVEs" statement expires: a host upgraded yesterday would show a new finding today.
- Bundled Claude Code CLI 2.1.337 shipped around 4 Dec 2026, after the latest listed advisory (26 Oct 2026), and OSV has no match for it, so it is probably past all published fixes; patched versions were not confirmed per advisory.
- Chromium in the sandbox is tied to a Playwright alpha from 18 Nov 2026 and so lacks about a month of browser security fixes, and it runs with `--no-sandbox`. Exposure is limited because the browser can only reach the app under test on an internal network, but a page served by code the agent wrote is still untrusted content.

### Gaps
- OSV lists `CVE-2026-119327` as an alias for the uv CA-store advisory, while the GitHub advisory page says no CVE is assigned. The GHSA id is the reliable identifier.
- OS-package CVEs inside the images (Debian glibc, OpenSSL, git and so on) were not scanned: it needs Grype, osv-scanner or Docker Scout against the image, none of which were run. This is the largest unmeasured area.
- Chromium, Node.js and vendored preact could not be matched because their exact versions are unknown (see section 1 gaps). A preact advisory from January 2026 affecting a narrow 10.26 to 10.28 range is recalled from background knowledge but was not re-verified today.
- Docker's own security announcements page lists no Engine advisories after February 2024, so Engine fixes had to be taken from the release notes; whether Docker back-ported anything to 28.x after 28.5.2 was not found.
- No search result covered supply-chain incidents dated November or December 2026; absence of results is not evidence of absence.
- No incident involving uv, FastAPI, Starlette, httpx, PyJWT, cryptography, SQLAlchemy, psycopg, Alembic or the Claude Agent SDK releases was found, but only two searches were run.
- EPSS scores were not collected, apart from 0.318% for CVE-2026-41567.

## 3. Process: what free, automatable process keeps the stack free of known vulnerabilities, and what can honestly be promised?

### Takeaway
Nobody can promise "no reported CVE will ever affect it"; what can be promised and proven is "no build is released with a known, fixable vulnerability above an agreed threshold, every exception is written down with an expiry date, and running versions are re-checked daily". All of it can be done with free, Apache-2.0 or MIT licensed tools; the repository currently has none of it in place.

### Cited Findings
- uv has a built-in `uv audit` command that reads the project lockfile, queries OSV, reports vulnerabilities and "adverse" project statuses such as deprecation, and exits non-zero on findings; it is included from uv 0.10.12 and is still marked experimental (preview). — [Astral blog: uv audit](https://astral.sh/blog/uv-audit), [pydevtools handbook](https://pydevtools.com/handbook/how-to/how-to-scan-python-dependencies-for-vulnerabilities/)
- One independent comparison found `uv audit` and `pip-audit` returned the same 79 advisory IDs on the same data, so the benefit is speed and integration, not coverage. — [dev.to comparison](https://dev.to/curioustore_48788631d0e2e/uv-audit-vs-pip-audit-and-a-gate-narrower-than-it-looks-30nf)
- uv settings: `[tool.uv.audit]` supports `ignore`, `ignore-until-fixed` (reported again once a fix exists), `malware-check` (default false; runs a malware check during sync) and `malware-check-url` (default `https://api.osv.dev/`). — [uv settings reference](https://docs.astral.sh/uv/reference/settings/)
- uv cool-down: `exclude-newer` accepts RFC 3339 timestamps, friendly durations such as `"1 week"` or `"30 days"`, and ISO 8601 durations such as `P7D`; `exclude-newer-package` sets or disables it per package; `require-build-hashes` requires hashes for build dependencies. — [uv settings reference](https://docs.astral.sh/uv/reference/settings/)
- The host and image use uv 0.6.6, which predates `uv audit` (0.10.12) and is itself vulnerable, so upgrading uv is a precondition for these features. — [OSV.dev](https://api.osv.dev/v1/query), [pydevtools handbook](https://pydevtools.com/handbook/how-to/how-to-scan-python-dependencies-for-vulnerabilities/)
- osv-scanner v2 is Apache-2.0 and does layer-aware container image scanning for Debian and Alpine based images as well as lockfile scanning. — [Google announcement](https://security.googleblog.com/2025/03/announcing-osv-scanner-v2-vulnerability.html), [google/osv-scanner](https://github.com/google/osv-scanner)
- Syft (SBOM generation) and Grype (vulnerability scan of an image or SBOM) are both Apache-2.0, sponsored by Anchore. — [anchore/syft](https://github.com/anchore/syft/blob/main/README.md?plain=1), [anchore/grype](https://github.com/anchore/grype)
- Docker Hardened Images: since December 2025 the catalogue of more than 1,000 Debian and Alpine based hardened images is free under Apache 2.0, including for production use; paid tiers (Select, Enterprise) add SLAs, customisation and faster patching, and Docker's comparison table reserves "full catalog access" for the top tier. — [Docker blog](https://www.docker.com/blog/docker-hardened-images-for-every-developer/), [Docker press release](https://www.docker.com/press-release/docker-makes-hardened-images-free-open-and-transparent-for-everyone/), [Docker DHI docs](https://docs.docker.com/dhi/)
- Chainguard free images are limited to the latest build (`latest` and `latest-dev` tags); version tags need a paid tier, digests work for everyone, and the free tier has no SLA. — [Chainguard docs](https://edu.chainguard.dev/chainguard/chainguard-images/versions/), [Chainguard free tier notice](https://support.chainguard.dev/hc/en-us/articles/40405733238299-Customer-Notice-Free-Image-Tier-Changes)
- The Trivy compromise worked because workflows referenced `trivy-action` by mutable tag; the attacker got in through a misconfigured `pull_request_target` workflow that exposed a token. PyPI's report recommends Trusted Publishers with a reviewed GitHub Environment instead of long-lived API tokens. — [PyPI incident report](https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/), [Snyk](https://snyk.io/articles/poisoned-security-scanner-backdooring-litellm)
- Malicious LiteLLM releases were live for about three hours before quarantine, which is the case a dependency cool-down of a few days is designed to absorb. — [PyPI incident report](https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/)
- Google's threat intelligence group expects open-source supply-chain compromise to keep growing through 2026 and beyond. — [Google Cloud blog](https://cloud.google.com/blog/topics/threat-intelligence/mitigation-guidance-for-supply-chain-compromise)
- CISA KEV is a free, machine-readable feed of vulnerabilities known to be exploited, usable as a "fix immediately" trigger. — [CISA KEV feed](https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json)

### Inferences

Proposed process (all free; items marked * rest on the researcher's background knowledge of the tool and were not re-verified against its documentation today):

1. Pin everything, by content.
   - Base images by digest (`FROM python:3.12-slim-trixie@sha256:...`), including `postgres`, `node`, the uv image and the Docker CLI image; let a bot update the digests.
   - Keep `uv sync --frozen` (hash-verified); add `require-build-hashes` or pin `hatchling` so the build backend is covered.
   - Sandbox image: replace bare `pip install` with a hash-pinned requirements file (`pip install --require-hashes`* or `uv pip sync --require-hashes`*) for `claude-agent-sdk` and its transitive deps, and install `@playwright/mcp` from a committed `package-lock.json` with `npm ci`*.
   - Record the vendored JS version and source URL next to the file, or replace it with a pinned, checksummed download.
2. Cool-down. Set `exclude-newer = "7 days"` (or longer) in `[tool.uv]` so freshly published releases are not picked up automatically; use `exclude-newer-package` to pull one package forward when a security fix is needed sooner.
3. Gate every build (pull request and main).
   - `uv audit` (after upgrading uv) or `pip-audit` (Apache-2.0*) on the lock; fail on any finding.
   - `osv-scanner` on the repository and on each built image, or `syft` to produce an SBOM followed by `grype sbom:... --fail-on high`*; fail on fixable findings at or above the agreed severity.
   - Secret scanning with gitleaks (MIT*); Python static analysis with Bandit (Apache-2.0*) and Semgrep Community Edition (LGPL-2.1 engine; rule licences vary*). CodeQL code scanning is free for public repositories only; private repositories need a paid GitHub security product*.
   - GitHub dependency review on pull requests is free for public repositories and otherwise part of the paid security product*.
4. Scheduled re-scan (daily). Advisories arrive after a build, so re-run the lock audit and the image scan against the images that are actually deployed, not just against new commits, and compare findings with the CISA KEV feed. A KEV match means patch now regardless of CVSS.
5. Automated updates. Dependabot (free on GitHub, supports uv lockfiles, Docker and GitHub Actions*) or self-hosted Renovate (AGPL-3.0, free*, has a `minimumReleaseAge` cool-down*) opening pull requests that must pass the gate.
6. Rebuild cadence. Rebuild both images at least weekly with `--pull --no-cache` so Debian, Node, Chromium and the Docker CLI pick up fixes, and immediately on a KEV or critical finding. Refresh the Claude Agent SDK and Playwright MCP pins on the same cadence, since both ship security-relevant updates often.
7. Exceptions (VEX). Any finding not fixed gets a written entry: advisory id, why it is not exploitable here or why the fix is delayed, owner, and an expiry date (for example 30 days). Tools: `[tool.uv.audit] ignore-until-fixed`, an osv-scanner config file with `ignoreUntil`*, Grype's ignore rules or an OpenVEX document*. The gate fails again when the exception expires or a fix appears.
8. Provenance. Generate an SBOM per image with Syft (SPDX or CycloneDX*), sign images with cosign (Apache-2.0*) and, if built on GitHub Actions, add artifact attestations (SLSA build provenance*; free for public repositories, private repositories may need a paid plan*).
9. CI hygiene. Pin every GitHub Action to a full commit SHA, avoid `pull_request_target` with repository secrets, give workflows least-privilege tokens, and install scanners from pinned, checksummed release binaries. The Trivy incident shows that a security scanner referenced by tag is itself a supply-chain risk; that is the reason to prefer osv-scanner or Grype here, or to pin Trivy by digest if it is ever used.
10. Host and data tier are part of the stack. Track Docker Engine, runc, containerd and the kernel with normal OS patching and include `docker version` output in the scheduled check; pin `postgres` to a minor version by digest and follow PostgreSQL's quarterly minor releases.

Base-image choice:
- Cheapest safe step: move from `-bookworm` to `-trixie` slim tags, pinned by digest; Debian 13 is under the Debian Security team until August 2028.
- Lower-CVE option at no cost: Docker Hardened Images for Python, Node and PostgreSQL (Apache 2.0, free tier without SLA). These are minimal images, so the services image's `apt-get install git` and the sandbox's Chromium dependencies need a build stage or the `-dev` variants*.
- Chainguard's free tier only offers `latest`, which conflicts with pinning a Python minor version; workable only by digest and with frequent forced upgrades.
- Distroless* suits the three FastAPI services in principle but not the sandbox image, which needs a shell, git, Node and a browser.

What cannot be guaranteed, and suggested wording:
- Unknown (zero-day) vulnerabilities; advisories published after a build (runc published a new high-severity fix on the day of this scan); vulnerabilities with no CVE or OSV record; flaws in the model provider's service, the host OS and kernel, the hypervisor or WSL2, GitHub, PyPI or npm themselves; malicious releases not yet detected; and flaws in the application's own code, which CVE scanners do not look for.
- Version-only matching over-reports (for example 70 Go standard-library advisories against the Docker daemon) and under-reports (unversioned vendored files, statically linked libraries), so a clean scan is evidence, not proof.
- Suggested wording: "At release time, every third-party component in the build is checked against public vulnerability databases (OSV.dev, GitHub Advisory Database, CISA KEV). A release ships only with zero known vulnerabilities that have an available fix at or above the agreed severity, or with a documented, time-limited exception. Deployed versions are re-checked daily, and newly published critical or actively exploited issues are patched within an agreed number of days."

### Gaps
- Docker Scout free-plan limits (number of repositories with continuous analysis) were not found in search results and are not stated here.
- Licences and free-tier limits marked * above (pip-audit, gitleaks, Bandit, Semgrep CE, Renovate, cosign, GitHub dependency review, CodeQL, artifact attestations, Dependabot's uv support) come from background knowledge, not from pages fetched today; confirm each before it goes into a commitment.
- Whether `exclude-newer` friendly durations and `require-build-hashes` exist in the exact uv version chosen should be checked against that version's CLI reference; the settings page read today documents the current release (0.14.0) and the text was truncated before the `[tool.uv.pip]` `require-hashes` / `verify-hashes` details.
- The exact flag to silence the `uv audit` preview warning is reported inconsistently (`--preview-features audit` vs `audit-command`).
- Whether the repository will be hosted publicly or privately on GitHub is not known; it decides which GitHub-native features (CodeQL, dependency review, attestations) are free.
- No tool was actually installed or run in CI as part of this task; the process above is a design, not a tested pipeline.
