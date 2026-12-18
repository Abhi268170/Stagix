# Automated per-project "security guard" agent: CVE monitoring, impact matching, sandboxed auto-fix and notification (state as of 18 December 2026)

Reading notes for the report writer:
- Research was time-boxed (about 45 tool calls' worth of searching, mostly search-result summaries rather than full page reads). Where a fact came only from a search summary of a secondary source, it is marked "(secondary)". Where something is from my prior knowledge and was not confirmed in this session, it is in a Gaps list and marked "unverified this session".
- Several CVE identifiers returned by search for 2026 have unusually long numbers (for example CVE-2026-114938, CVE-2026-110867). They are reported as found but each must be checked against the vendor's own advisory page before being quoted in a final report.
- "Free" below means no paid licence or paid tier is needed. Licence flags used: AGPL, source-available, non-open rules licence, usage-capped free edition, free-with-attribution.

## Recommended end-to-end design (synthesis of all questions)

### Takeaway
Build the guard as two halves: an always-on, non-AI "watcher" outside the sandbox that mirrors free advisory data locally, keeps one SBOM per repo commit, and deterministically matches new or changed advisories to projects; and a sandboxed "fixer" agent task that receives a structured work order (advisory id, package, current version, target fixed version), applies the change through an internal package proxy, proves the fix by re-scan plus build and tests, and returns a draft pull request plus a notification. Only structured advisory fields may drive actions; advisory prose is shown to the agent and to people as quoted data.

### Cited Findings
- OSV.dev aggregates more than 30 sources (GitHub Advisory Database, PyPA, Go, RustSec, Debian, Alpine, Ubuntu, Red Hat, SUSE, OpenSSF Malicious Packages, and converted NVD/CVE list records for open source) and exports everything to a public bucket with a full `all.zip`, per-ecosystem `all.zip`, per-record JSON and a `modified_id.csv` change list sorted newest first, which is what makes a local mirror plus incremental polling practical — [OSV data sources](https://google.github.io/osv.dev/data/)
- osv-scanner can run with `--offline` against a locally downloaded database, with no network needed after the download — [osv-scanner repo](https://github.com/google/osv-scanner)
- NIST stopped enriching most CVEs on 15 April 2026 and moved about 29,000 backlogged CVEs to "Not Scheduled", so a design cannot depend on NVD for affected-product data or severity — [NIST announcement](https://www.nist.gov/news-events/news/2026/04/nist-updates-nvd-operations-address-record-cve-growth), [Help Net Security](https://helpnetsecurity.com/2026/04/16/nist-national-vulnerability-database-nvd-enrichment)
- The most widely used free scanner (Trivy) shipped a malicious release and had nearly all its GitHub Action tags repointed to malicious code on 19 March 2026, so scanners must be version-pinned, checksum-verified and run without secrets — [Trivy advisory GHSA-69fq-xp46-6x23](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23)
- GitHub itself now lets Dependabot alerts be assigned to AI coding agents that open a draft pull request, and warns that agents "can produce incomplete patches, miss edge cases, or suggest changes that introduce new issues" — [GitHub changelog, 7 April 2026](https://github.blog/changelog/2026-04-07-dependabot-alerts-are-now-assignable-to-ai-agents-for-remediation)
- Exploit-based academic evaluation finds much lower real fix rates than test-based evaluation (best model fixed 5 of 23 Python CVEs; passing tests does not prove the vulnerability is closed) — [VulnRepairEval, arXiv 2509.03331](https://arxiv.org/html/2509.03331)

### Inferences
Proposed pipeline (all components free; my synthesis, not a published reference design):

1. Inventory (outside sandbox, on every push to the default branch and nightly): clone the repo read-only, generate a CycloneDX SBOM per repo commit with a pinned Syft (plus a lockfile-native check per ecosystem), store it keyed by `repo + commit`. Record for each component: purl, version, direct or transitive, dev or runtime scope, the manifest or lockfile path that introduced it, and for containers the base image and layer.
2. Advisory mirror (outside sandbox, every 15-60 minutes): sync OSV dumps incrementally using `modified_id.csv`; sync CISA KEV JSON, FIRST EPSS daily scores, and the CVE list (cvelistV5, which also carries CISA Vulnrichment/SSVC data in the CISA ADP container). Keep the mirror in the platform's own database. Nothing about the project's dependencies leaves the platform.
3. Matching (deterministic code, no AI): for each new or modified advisory, look up affected package + version ranges against the stored SBOM index ("which projects have package X in range R"). For each new SBOM, scan with osv-scanner `--offline` against the mirror. Cross-check with a second engine (Grype) on a schedule to catch single-tool blind spots.
4. Triage (deterministic rules, optional AI summary): compute priority from KEV membership, EPSS, CVSS, direct vs transitive, runtime vs dev-only, reachability where a free tool exists (govulncheck for Go; osv-scanner call analysis). Apply stored VEX statements ("not affected, because ...") to suppress repeats. Malicious-package records (OSV `MAL-`) skip the queue and raise an immediate alert.
5. Work order (structured): advisory ids (GHSA/CVE/OSV aliases), ecosystem, package, installed version, manifest path, minimal fixed version taken from the advisory's `fixed` event, candidate strategy (in-place lockfile bump, direct-dependency bump, transitive override, base image bump, no fix available). Dedupe key: `repo + package + advisory alias set` so one advisory produces one open fix branch per repo; several advisories fixed by the same version bump are grouped into one branch.
6. Fix (agent task in sealed sandbox): sandbox gets the repo, the work order, and network access only to an internal package proxy that already holds the target version (pre-fetched and scanned by the watcher). Agent edits manifest/lockfile, regenerates the lockfile via the proxy, adapts calling code if the upgrade breaks the build, runs build and tests.
7. Verification (platform, not the agent): re-generate the SBOM on the fix branch and re-scan; the advisory must no longer match, and no new advisory or `MAL-` record may match the new versions. Record build and test results. If verification fails, the branch is still pushed but labelled "not verified" with reasons.
8. Delivery: push branch, open draft pull request (never auto-merge), send notification with the evidence pack (see notifications section). Unfixable cases (no fixed version, major upgrade too invasive, tests failing) produce a notification and a tracked finding instead of a branch.
9. Guard rails: per-project budget and rate limit, cool-down on brand-new upstream versions (waived, with a flag, only when the advisory itself names that version as the fix and the version has passed the proxy's malware check), kill switch, full audit log.

- The "new advisory arrives -> which projects are hit" model needs a stored inventory and an index; one-shot scanners (osv-scanner, Grype, pip-audit, npm audit) only answer "what is wrong with this repo right now". Dependency-Track is the free off-the-shelf product built for the continuous model; the alternative is a small custom matcher over the OSV mirror, which fits a platform that already has its own database and UI.
- Keeping matching deterministic and outside the AI path means the model's cost is spent only on the fix, and a prompt injection in advisory text cannot change which repo or package is touched.

### Gaps
- No public reference architecture was found for a self-hosted guard of exactly this shape; the design above is assembled from the cited tool capabilities.
- Volume estimates (advisories per day that would hit a typical project) were not researched; needed to size budgets.

## Data sources: which free public feeds, their limits, and what to mirror

### Takeaway
The credible minimum is OSV.dev (mirrored locally) + CISA KEV + FIRST EPSS + the CVE list (cvelistV5, including CISA's Vulnrichment data), with the GitHub Advisory Database as the main upstream inside OSV. NVD is no longer a dependable primary source after NIST's April 2026 decision to enrich only prioritised CVEs. Mirror OSV, KEV, EPSS and the CVE list locally and match offline; do not send dependency lists to third-party query APIs.

### Cited Findings

OSV.dev
- Data sources and licences listed by OSV: GitHub Advisory Database (CC-BY 4.0), PyPI Advisory Database (CC-BY 4.0), Go Vulnerability Database (CC-BY 4.0), Rust Advisory Database (CC0), OSS-Fuzz (CC-BY 4.0), OpenSSF Malicious Packages (Apache 2.0), Ubuntu (CC-BY-SA 4.0), Red Hat (CC-BY 4.0), SUSE/openSUSE (CC-BY 4.0), Rocky, AlmaLinux, Android, Bitnami, Docker Hardened Images, curl and others; converted by the OSV team: Debian Security Advisories (CC-BY 4.0), Alpine SecDB (CC-BY-SA 4.0), and "NVD and CVEListV5 CVEs for open source software" (CC-BY 4.0). One source is not freely usable commercially: Chainguard/Wolfi data is CC-BY-NC-ND 4.0 or a separate "Chainguard License for Commercial Scanners" — [OSV data sources](https://google.github.io/osv.dev/data/)
- GitHub Actions is a covered ecosystem in OSV — [OSV data sources](https://google.github.io/osv.dev/data/)
- Dumps: `gs://osv-vulnerabilities/all.zip` (full database including withdrawn records), `gs://osv-vulnerabilities/<ECOSYSTEM>/all.zip` (HTTP example `https://storage.googleapis.com/osv-vulnerabilities/PyPI/all.zip`), individual `<ECOSYSTEM>/<ID>.json`, `modified_id.csv` at top level and per ecosystem (`<iso modified date>,<ecosystem_dir>/<id>`, reverse chronological), and `ecosystems.txt` — [OSV data sources](https://google.github.io/osv.dev/data/)
- API: OSV's FAQ says there is currently no rate limit on the API; responses are capped at 32 MiB on HTTP/1.1 (no cap on HTTP/2); batch queries paginate with `page_token` — [OSV FAQ](https://google.github.io/osv.dev/faq), [querybatch docs](https://google.github.io/osv.dev/post-v1-querybatch)
- A third-party client documents a maximum of 1000 queries per `querybatch` call (secondary) — [stacktower OSV integration](https://pkg.go.dev/github.com/stacktower-io/stacktower/pkg/integrations/osv)
- OSV record structure: affected versions are a timeline of events `introduced`, `fixed`, `last_affected`, `limit`; `fixed` is exclusive and `last_affected` inclusive; the two cannot be in the same events array; `fixed` is preferred — [OSV data quality](https://google.github.io/osv.dev/data_quality.html), [Socket OSV glossary](https://socket.dev/glossary/osv)

NVD (NIST)
- Rate limits: 5 requests per rolling 30 seconds without a key, 50 with a free key; NIST recommends sleeping about six seconds between requests; keys must not be shared between organisations — [NVD developers: start here](https://nvd.nist.gov/developers/start-here), [NVD API key page](https://nvd.nist.gov/developers/api-key-requested)
- On 15 April 2026 NIST moved to risk-based enrichment: full enrichment only for CVEs in CISA KEV, software used by the federal government/critical software and similar priority categories; all CVEs are still listed. Backlogged CVEs published before 1 March 2026 (about 29,000) were moved to "Not Scheduled" with no committed date; enrichment can be requested by email — [NIST](https://www.nist.gov/news-events/news/2026/04/nist-updates-nvd-operations-address-record-cve-growth), [Infosecurity Magazine](https://www.infosecurity-magazine.com/news/nvd-enrichment-premarch-2026/), [Socket](https://socket.dev/blog/nist-officially-stops-enriching-most-cves), [CSA research note](https://labs.cloudsecurityalliance.org/research/csa-research-note-nist-nvd-enrichment-overhaul-20260429-csa/)
- A US Commerce Department Inspector General report on the NVD exists (OIG-26-020-I); not read in this session — [OIG report](https://www.oig.doc.gov/wp-content/OIGPublications/OIG-26-020-I-SECURED.pdf)

CVE Program / cvelistV5 / CISA Vulnrichment
- CISA Vulnrichment adds SSVC decision points, CWE and CVSS to CVE records and publishes them in the CISA ADP container of each CVE record, so anyone pulling the CVE API or the cvelistV5 GitHub repo already receives it — [CISA: Unlocking Vulnrichment](https://cisa.gov/news-events/news/unlocking-vulnrichment-enriching-cve-data)
- The CVE Program nearly lapsed in April 2025 when the MITRE contract was not initially renewed; CISA later said there would be "no funding cliff in March" (2026), a statement of position rather than a confirmed multi-year contract — [CyberScoop](https://cyberscoop.com/gcve-vulnerability-database-launches/), [CSO Online](https://www.csoonline.com/article/4142600/)

GitHub Advisory Database
- Licence CC-BY 4.0 (as listed by OSV) — [OSV data sources](https://google.github.io/osv.dev/data/)
- REST "global advisories" endpoint: default returns only reviewed, non-malware advisories; `type` accepts `reviewed`, `malware`, `unreviewed`; malware advisories must be requested explicitly; also available via GraphQL — [GitHub REST docs](https://docs.github.com/en/rest/security-advisories/global-advisories)

CISA KEV and remediation directive
- BOD 26-04 (issued 10 June 2026) supersedes BOD 22-01 and BOD 19-02 and sets risk-based deadlines from 3 to 60 days using exposure, KEV status, automatability and technical impact (SSVC-informed); binding only on US federal civilian agencies — [Tenable FAQ](https://www.tenable.com/blog/cisa-bod-26-04-FAQ-vulnerability-remediation-impact), [CyberScoop](https://cyberscoop.com/cisa-vulnerability-remediation-directive-bod-26-04/)

FIRST EPSS
- Free API at `https://api.first.org/data/v1/epss`; no API key mentioned; `limit` 0-10,000 with `offset`; scores refreshed daily; no published numeric rate limit was found — [FIRST EPSS API](https://api.first.org/epss), [GitLab design note](https://handbook.gitlab.com/handbook/engineering/architecture/design-documents/epss/decisions/003_use_epss_api)

deps.dev
- Free API (v3 is the stable version with a deprecation policy) covering dependencies, licences and advisories; unauthenticated examples in docs — [deps.dev API v3](https://docs.deps.dev/api/v3/), [deps.dev blog](https://blog.deps.dev/api-v3/)

VulnCheck Community (free tier, account required)
- VulnCheck KEV and "NVD++" are free with a free account but require prominent attribution; NVD++ serves NVD-API-2.0-compatible endpoints (change base URL and key); VulnCheck KEV tracks more than 6,000 exploited vulnerabilities (up from 3,600 in May 2025); not endorsed by NVD — [VulnCheck Community docs](https://docs.vulncheck.com/community), [NVD++ FAQ](https://docs.vulncheck.com/community/nist-nvd/faq), [VulnCheck press release](https://www.vulncheck.com/press/community-25000-members-nvd-api-c2-intelligence)

EUVD (ENISA) and GCVE
- EUVD is free, GET-only, no authentication; API at `euvdservices.enisa.europa.eu`, docs at `euvd.enisa.europa.eu/apidoc`; includes EU exploitation data — [ENISA](https://www.enisa.europa.eu/topics/vulnerability-services), [EUVD client docs (secondary)](https://docs.rs/crate/euvd/0.2.0)
- A May 2025 analysis found the EUVD API returned fewer records than the website (243,969 vs 264,920) and lacked fields such as CWE — [VulnCheck on EUVD](https://www.vulncheck.com/blog/enisa-euvd)
- GCVE (run by CIRCL, Luxembourg) is a decentralised identifier scheme that maps existing CVEs under numbering authority 0 and states it does not replace CVE — [GCVE](https://gcve.eu/about), [GCVE FAQ](https://www.gcve.eu/faq)

### Inferences
- Credible minimum set: (1) OSV full dump, mirrored, as the matching source, because it already merges GHSA, PyPA, Go, RustSec, distro trackers, malicious packages and CVE-list records in one machine-readable schema with exact version ranges; (2) CISA KEV for "exploited now"; (3) EPSS for exploitation likelihood; (4) cvelistV5 for CVE metadata, CNA-supplied CVSS and CISA's SSVC data. NVD becomes optional enrichment (CPE data for non-package software) queried by CVE id only.
- What each adds uniquely: GHSA = curated ranges for language packages plus malware type; KEV = authoritative exploitation flag and due dates; EPSS = daily probability; Vulnrichment = SSVC "exploitation/automatable/technical impact"; distro trackers (via OSV) = whether the distro's package build is actually fixed, which differs from upstream; deps.dev = resolved dependency graphs and licences; VulnCheck KEV = wider exploited list (attribution duty); EUVD = EU identifiers and EU exploited list, lower data completeness.
- Mirror locally: OSV dumps, KEV JSON, EPSS daily file, cvelistV5 git repo. Query live only by advisory id, never by package list: NVD, EUVD, VulnCheck. Avoid live per-package queries to OSV `querybatch`, deps.dev and the npm audit endpoint for private projects, since they disclose the dependency list; use them only for public projects or not at all.
- Licence duties: most data is CC-BY 4.0 (attribution in the product UI/notifications is enough); Ubuntu and Alpine data are CC-BY-SA (share-alike applies to redistributed derived data, not to internal matching); exclude or separately license the Chainguard/Wolfi feed (non-commercial, no-derivatives).

### Gaps
- CISA KEV JSON feed URL, its licence (I believe CC0) and update cadence were not re-verified in this session (unverified this session).
- cvelistV5 repo update cadence (I believe roughly hourly delta releases) and CVE Services API terms were not verified (unverified this session).
- Current state of the NVD backlog after May 2026 was not found; sources stop at April-May 2026.
- Official statement of the Vulnrichment repo licence (I believe CC0) and whether Vulnrichment coverage changed in 2026 were not found.
- deps.dev rate limits and data licence: no official statement found.
- npm audit bulk endpoint, PyPA advisory DB, RustSec and Go vulndb were not researched individually beyond their presence and licences inside OSV; Debian security tracker JSON and Alpine secdb direct endpoints likewise.
- EPSS data licence/terms and any rate limit not found.

## Knowing what a project uses: SBOM and inventory per repo commit

### Takeaway
Generate a CycloneDX SBOM per repo commit with Syft (and optionally cdxgen for deeper language resolution), but do not treat any single SBOM tool as ground truth: independent studies show tools disagree widely. Complement with ecosystem-native lockfile reads, and handle GitHub Actions, container base images, vendored files and submodules explicitly.

### Cited Findings
- Syft outputs CycloneDX (1.6 per its README) and SPDX 2.3, can convert between formats and write several outputs in one run, and includes a `githubactions` cataloger for actions and workflows; version 1.57.x is listed on pkg.go.dev — [Syft README](https://github.com/anchore/syft/blob/main/README.md?plain=1), [pkg.go.dev Syft v1.57.2](https://pkg.go.dev/github.com/anchore/syft@v1.57.2)
- Syft CVE-2026-33481 (medium), fixed in 1.42.3 (secondary) — [Kodem CVE archive](https://www.kodemsecurity.com/cve-archive/cve-2026-33481)
- cdxgen is Apache-2.0; 2026 advisories include a Docker registry credential forwarding issue fixed in 12.3.3 (GHSA-QHH4-458H-XWH2, 8 May 2026) and possible shell command injection via repository-controlled module paths during Maven scanning (GHSA-5vwr-qchf-q4pf, 26 June 2026); versions 13.x exist — [GitLab advisory DB](https://advisories.gitlab.com/npm/@cyclonedx/cdxgen/GHSA-5vwr-qchf-q4pf/), [Snyk cdxgen page](https://security.snyk.io/package/npm/%40cyclonedx%2Fcdxgen), [JSR cdxgen 13.9.0](https://jsr.io/@cdxgen/cdxgen@13.9.0)
- A January 2026 preprint reports poor consistency between SBOM tools (package-detection agreement as low as roughly 8-13%) and mediocre accuracy for packages and licence fields — [arXiv 2601.05622](https://arxiv.org/abs/2601.05622v1)
- A November 2025 empirical study examines the limits of SBOM-based vulnerability management — [arXiv 2511.20313](https://arxiv.org/html/2511.20313)
- osv-scanner v2 added layer-aware container image scanning for Debian, Ubuntu and Alpine with base image identification; v2.5.0 adds base image information to output — [Google blog, 17 March 2025](https://security.googleblog.com/2025/03/announcing-osv-scanner-v2-vulnerability.html?hl=ja&m=1), [osv-scanner releases](https://github.com/google/osv-scanner/releases)
- OSV covers a GitHub Actions ecosystem, so action versions in an SBOM can be matched — [OSV data sources](https://google.github.io/osv.dev/data/)

### Inferences
- Prefer CycloneDX as the stored format: it is what Dependency-Track consumes and produces, and it has a native VEX form; export SPDX on demand (Syft converts).
- Scanning a repository that is itself untrusted input is a real attack surface: the cdxgen Maven advisory shows an SBOM tool executing commands influenced by repo content. Run SBOM generation in a no-secrets, no-network container, prefer tools/modes that parse lockfiles without invoking the project's build tool.
- Coverage checklist per repo: language lockfiles (direct/transitive and dev/runtime scope kept), Dockerfile `FROM` lines and built image OS packages, GitHub Actions `uses:` references (and whether they are pinned to a commit SHA), git submodules (commit pinned; match via OSV git-range records), vendored JavaScript/minified files (weakest area; needs a hash or filename/version heuristic tool).
- Because tools disagree, the guard should report "inventory confidence" and list files it could not resolve (for example a manifest without a lockfile).

### Gaps
- Licence of Syft and Grype (I believe Apache-2.0) not confirmed from the upstream repos in this session (unverified this session).
- No source found for a free, reliable detector of vendored JavaScript libraries (I know of Retire.js, Apache-2.0; unverified this session) or for submodule matching quality.
- Trivy as an SBOM generator was not evaluated beyond the incident (see next section).

## Matching tools and scanner trust (including the 2026 Trivy compromise)

### Takeaway
Use osv-scanner (offline, against the mirrored OSV data) as the primary matcher and Grype as a second opinion; use Dependency-Track 5.x if an off-the-shelf continuous SBOM monitor is wanted rather than a custom matcher. Treat every scanner as untrusted third-party code: in March 2026 Trivy, its GitHub Actions and Checkmarx's KICS action were all turned into credential stealers within one week.

### Cited Findings

Trivy / trivy-action compromise (CVE-2026-33634)
- Entry: a vulnerable `pull_request_target` workflow in the Trivy repo (present since October 2025) was exploited by an automated account ("hackerbot-claw") in late February 2026 (first action 27 February; campaign window 21 February - 2 March). On 1 March 2026 the attacker used a stolen token to make the repo private temporarily and delete releases v0.27.0 to v0.69.1 — [Snyk write-up](https://snyk.io/articles/trivy-github-actions-supply-chain-compromise/), [StepSecurity](https://www.stepsecurity.io/blog/hackerbot-claw-github-actions-exploitation), [CSA note](https://labs.cloudsecurityalliance.org/research/csa-research-note-teampcp-cicd-supply-chain-20260403-csa-sty/)
- 19 March 2026: malicious Trivy binary v0.69.4 was published (live about 18:22-21:42 UTC); 76 of 77 `trivy-action` tags (0.0.1-0.34.2) were force-pushed to malicious commits (exposure about 17:43 UTC 19 March to 05:40 UTC 20 March); `setup-trivy` 0.2.0-0.2.6 affected (about 17:43-21:44 UTC). 22-23 March: malicious Docker Hub images v0.69.5 and v0.69.6 (about 15:43 UTC 22 March to 01:40 UTC 23 March). Payload was an infostealer for CI secrets; actor reported as TeamPCP — [Trivy advisory GHSA-69fq-xp46-6x23](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23), [Aqua blog](https://www.aquasec.com/blog/trivy-supply-chain-attack-what-you-need-to-know/), [Rapid7](https://www.rapid7.com/db/vulnerabilities/cve-2026-33634/), [Docker blog](https://www.docker.com/blog/trivy-supply-chain-compromise-what-docker-hub-users-should-know/)
- Safe versions at the time: Trivy binary 0.69.2 and 0.69.3 (0.69.3 "last known good"), trivy-action 0.35.0, setup-trivy 0.2.6 (recreated). Sources differ on tag counts (Aqua: 76 of 77; Snyk: 75 of 76) — [Trivy advisory](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23), [Snyk write-up](https://snyk.io/articles/trivy-github-actions-supply-chain-compromise/)
- Guidance: users who referenced a version tag rather than a full commit SHA were the most exposed; treat every secret reachable by affected pipelines as compromised and rotate — [Trivy advisory](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23)

Related scanner and tooling incidents
- 23 March 2026: Checkmarx KICS GitHub Action tags were poisoned for roughly three to four hours (reported as all 35 tags); the Checkmarx `ast-github-action` was also hit; sources disagree on exact version boundaries (one says treat KICS before v2.3.29 as compromised) — [Dark Reading](https://www.darkreading.com/application-security/checkmarx-kics-code-scanner-widening-supply-chain%250A), [SANS ISC diary](https://isc.sans.edu/diary/32834), [Arctic Wolf](https://arcticwolf.com/resources/blog/teampcp-supply-chain-attack-campaign-targets-trivy-checkmarx-kics-and-litellm-potential-do)
- 24 March 2026: LiteLLM PyPI versions 1.82.7 and 1.82.8 were malicious, published with credentials stolen via the Trivy compromise — [Trend Micro](https://www.trendmicro.com/zh_hk/research/26/c/inside-litellm-supply-chain-compromise.html), [Kaspersky](https://www.kaspersky.com/blog/critical-supply-chain-attack-trivy-litellm-checkmarx/55510/)
- March 2025 precedent: `tj-actions/changed-files` (CVE-2025-30066) and `reviewdog/action-setup@v1` (CVE-2025-30154) had tags rewritten to dump CI secrets into logs; CISA audit window 12-15 March 2025 — [CISA alert](https://www.cisa.gov/news-events/alerts/2025/03/18/supply-chain-compromise-third-party-github-action-cve-2025-30066), [Unit 42](https://unit42.paloaltonetworks.com/github-actions-supply-chain-attack/)

osv-scanner
- v2 announced 17 March 2025; latest release listed is v2.5.1 (v2.5.0 keeps transitive dependency scanning enabled with `--offline-vulnerabilities` and adds base image info); `--offline` scans against a local database with no network after the initial download — [osv-scanner releases](https://github.com/google/osv-scanner/releases), [osv-scanner repo](https://github.com/google/osv-scanner)
- Guided remediation (`osv-scanner fix`) supports npm and Maven and is described as experimental; Maven only in non-interactive mode, for example `osv-scanner fix --non-interactive --strategy=override -M path/to/pom.xml` — [osv-scanner repo](https://github.com/google/osv-scanner), [OSV blog, v2 beta](https://osv.dev/blog/posts/osv-scanner-v2-beta1-is-ready)
- No upstream security advisory for osv-scanner itself was found; distro-packaged builds (Wolfi/Chainguard) list many advisories, apparently for bundled Go dependencies — [Snyk Wolfi osv-scanner listing](https://security.snyk.io/package/linux/wolfi:latest/osv-scanner)

Grype
- Database is rebuilt daily from upstream providers (NVD, GitHub advisories, Linux distributions) by the open tools vunnel and grype-db into a SQLite file; for air-gapped use the DB is hosted internally and the CLI pointed at that URL — [Anchore OSS docs: grype-db](https://oss.anchore.com/docs/architecture/grype-db/), [Anchore OSS docs: vulnerability database](https://oss.anchore.com/docs/guides/vulnerability/database/)
- Grype CVE-2025-65965: credential disclosure, affects v0.68.0-v0.104.0, fixed in 0.104.1 — [OSV GHSA-6gxw-85q2-q646](https://osv.dev/vulnerability/GHSA-6gxw-85q2-q646), [Docker Scout](https://scout.docker.com/v/CVE-2025-65965)

OWASP Dependency-Track
- 5.0 became generally available on 9 June 2026 (largest redesign; horizontal scaling and active/active high availability; own PostgreSQL; no in-place upgrade from 4.x); Apache 2.0; 4.14.x receives security and high-severity fixes for at least about six months after 5.0 — [OWASP blog](https://owasp.org/blog/2026/06/09/dependency-track-v5), [Dependency-Track 5.0 news](https://dependencytrack.org/news/dependency-track-5-0)
- 5.1 adds known-exploited-vulnerability tracking and VEX documents that name the affected component; a 5.2 release is listed — [Dependency-Track 5.1 news](https://dependencytrack.org/news/dependency-track-5-1), [Dependency-Track news](https://www.dependencytrack.org/news/)
- Features: vulnerability sources NVD, GitHub Advisories, OSV, Sonatype OSS Index, Snyk; security, operational and licence policies; consumes and produces CycloneDX VEX; alerts to Slack, Microsoft Teams, Mattermost, email and webhooks with filtering — [Dependency-Track features](https://dependencytrack.org/features), [OWASP project page](https://owasp.org/projects/dependency-track?tab=platform)
- 4.x patch stream in 2026: v4.14.0 (9 March 2026), v4.14.1 (3 April), v4.14.3 (20 July), v4.14.7 (18 November 2026, includes a mitigation attributed to "CVE-2026-114938" - identifier needs checking) — [Dependency-Track v4.14.7 notes](https://docs.dependencytrack.org/2026/11/18/v4.14.7/), [v4.14.0 notes](https://docs.dependencytrack.org/2026/03/09/v4.14.0/)
- Reported Dependency-Track issues in 2026 via distro trackers: CVE-2026-40542 (missing authentication step; fixed in packaged 4.14.1-r2), CVE-2026-54512 (incomplete blacklist; packaged 4.14.2-r3), CVE-2025-67030 (packaged 4.14.0-r5) (secondary; package revisions are the distro's, upstream fixed versions must be checked) — [Snyk Chainguard listing](https://security.snyk.io/vuln/SNYK-CHAINGUARDLATEST-DEPENDENCYTRACK-16345183), [Snyk Wolfi listing](https://security.snyk.io/vuln/SNYK-WOLFILATEST-DEPENDENCYTRACK-17812198)

### Inferences
- Fit for the continuous model: Dependency-Track (stores SBOMs per project version, re-evaluates as its mirrored sources update, emits notifications and has an API) and a custom matcher over the OSV mirror both fit. osv-scanner, Grype, pip-audit, govulncheck, cargo-audit and npm audit are point-in-time checks best used (a) at SBOM time and (b) as the post-fix verification re-scan.
- Scanner trust rules that follow from the 2025-2026 incidents: install scanners by exact version and verified checksum (or build from a pinned commit) into the platform's own image; never use `latest`, floating tags or `curl | sh`; never reference third-party GitHub Actions by tag (pin full commit SHA) and preferably do not run scanners through marketplace actions at all; run scanners with no credentials in their environment, no outbound network (offline DB), and read-only code access; delay adoption of new scanner releases by some days (the malicious Trivy release was live only about 3 hours; the Docker images about 10 hours); verify release signatures/provenance where offered; keep two independent engines so one compromised or broken tool is detectable.
- Trivy remains technically capable (and is Apache-2.0, to my knowledge), but given two repository compromises in three weeks, the recommendation is not to make it the primary engine; if used, pin to a post-incident release verified by checksum and never via `trivy-action` tags.

### Gaps
- Current latest safe Trivy version in December 2026, and whether Aqua published a full post-incident report and signing changes, were not found.
- osv-scanner v2.5.x release dates and exact offline container scanning limits not confirmed (guided-remediation doc URL returned 404).
- Grype's current version, licence confirmation, and its KEV/EPSS output support (I believe added in 2025) not confirmed (unverified this session).
- pip-audit, govulncheck, cargo-audit, npm audit: no 2025-2026 incident search was done for each.
- Upstream fixed versions for the Dependency-Track CVEs listed above; the complete 5.x advisory list.

## Cutting noise: reachability, VEX, prioritisation

### Takeaway
Prioritise with KEV first, then EPSS, then severity, and reduce volume by distinguishing direct vs transitive and runtime vs dev-only dependencies; add reachability where a free tool exists and record "not affected" decisions as VEX so they are not re-raised. CISA's own 2026 directive uses the same factors (exploitation, exposure, automatability, technical impact).

### Cited Findings
- BOD 26-04's model uses four factors (asset exposure, KEV status, automatability, technical impact), informed by SSVC; deadlines 3 to 60 days; the most urgent case (publicly exposed, KEV-listed, automatable, total technical impact) requires remediation in 3 days; a KEV addition accelerates the deadline immediately; agencies must triage within 2 hours of a KEV addition — [Tenable FAQ](https://www.tenable.com/blog/cisa-bod-26-04-FAQ-vulnerability-remediation-impact), [BleepingComputer](https://bleepingcomputer.com/news/security/cisa-tells-govt-agencies-to-patch-critical-exploited-flaws-in-3-days), [CSA note](https://labs.cloudsecurityalliance.org/research/csa-research-note-cisa-bod-26-04-risk-based-vulnerability-re/)
- CISA Vulnrichment publishes SSVC decision points per CVE inside the CVE record — [CISA](https://cisa.gov/news-events/news/unlocking-vulnrichment-enriching-cve-data)
- Dependency-Track consumes and produces CycloneDX VEX; 5.1 adds VEX documents naming the affected component and exploited-vulnerability tracking — [Dependency-Track features](https://dependencytrack.org/features), [Dependency-Track 5.1 news](https://dependencytrack.org/news/dependency-track-5-1)
- Semgrep Supply Chain (reachability-based dependency scanning) is free only for organisations with 10 or fewer monthly contributors (official docs); a secondary 2026 source says the free edition allows up to 10 repositories and 10 contributors; reachability is only run for generally-available languages — [Semgrep usage and billing](https://semgrep.dev/docs/usage-and-billing), [Semgrep Supply Chain overview](https://semgrep.dev/docs/semgrep-supply-chain/overview)
- OSV guidance: `last_affected` ceilings can wrongly clear later unpatched versions, hence preference for `fixed` to minimise false negatives — [OSV data quality](https://google.github.io/osv.dev/data_quality.html)

### Inferences
- Suggested priority bands (my proposal): P0 = KEV-listed or `MAL-` malicious package in a runtime dependency; P1 = EPSS high (for example at or above 0.1) or CVSS critical with network vector, runtime, reachable or unknown reachability; P2 = high severity runtime; P3 = everything else, dev-only, or proven unreachable. Auto-fix P0-P2 immediately; batch P3 weekly.
- Semgrep Supply Chain is a hosted, account-bound service with a small free cap, so it does not satisfy "free, self-hosted, no dependency list leaving the platform"; use govulncheck (Go) and osv-scanner's call analysis as the free reachability options.
- Store triage outcomes as VEX (CycloneDX VEX if the SBOM is CycloneDX; OpenVEX is the alternative) with status and justification, and have the agent propose, but a human confirm, any "not affected" statement.

### Gaps
- govulncheck and osv-scanner call-analysis language coverage in 2026 were not confirmed (I believe govulncheck = Go only, symbol-level; osv-scanner call analysis = Go and experimental Rust; unverified this session).
- OpenVEX specification status in 2026 not researched.
- No sourced numeric EPSS threshold recommendation was found; thresholds above are illustrative.

## Fixing: choosing the fixed version, overrides, no-fix cases, and lockfile regeneration without internet

### Takeaway
Follow the Dependabot rule: upgrade to the minimum version that removes the vulnerability, taken from the advisory's structured `fixed` field, prefer lockfile-only changes, and fall back to bumping the parent or adding an override for transitive dependencies. The sealed sandbox needs an internal package proxy that already contains the fixed version; without it the lockfile cannot be regenerated.

### Cited Findings
- Dependabot security updates raise a pull request to the "minimum possible secure version needed to avoid the vulnerability", using the most conservative update that respects version requirements; they apply to transitive dependencies declared in a lockfile — [GitHub docs: Dependabot security updates](https://docs.github.com/en/code-security/concepts/supply-chain-security/dependabot-security-updates)
- For npm, Dependabot will update a parent dependency, or remove a sub-dependency no longer needed, to unlock a transitive fix; for other ecosystems it cannot update a transitive dependency if that needs a parent update — [GitHub blog](https://github.blog/security/supply-chain-security/unlocking-security-updates-for-transitive-dependencies-with-npm/), [GitHub docs: troubleshooting](https://docs.github.com/en/enterprise-server@3.17/code-security/reference/supply-chain-security/troubleshoot-dependabot/vulnerability-detection)
- osv-scanner guided remediation: npm and Maven, experimental; Maven uses an `override` strategy in non-interactive mode — [osv-scanner repo](https://github.com/google/osv-scanner), [OSV blog](https://osv.dev/blog/posts/osv-scanner-v2-beta1-is-ready)
- Renovate (open-source CLI) is AGPL-3.0-only. Mend Renovate Community Edition (self-hosted) is a separate closed-source product, free, under Mend's Terms of Service, needing a licence key requested by form (up to three working days); supports GitHub.com, GitHub Enterprise Server, GitLab and Bitbucket Data Center — [Renovate repo](https://github.com/renovatebot/renovate/), [mend/renovate-ce-ee](https://github.com/mend/renovate-ce-ee), [Mend Renovate Community](https://www.mend.io/mend-renovate-community/)
- Renovate has options `vulnerabilityAlerts` (with `vulnerabilityFixStrategy`), `osvVulnerabilityAlerts` (with a "malicious package detection and protection" section) and `minimumReleaseAge`; body text not retrieved — [Renovate configuration options](https://docs.renovatebot.com/configuration-options/)
- Renovate 2026 advisories (command execution in the Renovate runtime via repository content): Gradle wrapper `distributionUrl` (GHSA-pfq2-hh62-7m96 / CVE-2026-76228; fix 42.68.5 per advisory DB, Snyk range ">=32.124.0 <42.68.5"); npm manager command injection (GHSA-36j9-mx87-2cff, fixed 40.33.0); kustomize, helmv3, gleam and other managers (fixed 40.33.0, ranges vary); Bazel with lockFileMaintenance (43.65.0 to before 43.102.11); allowlist bypass letting repos override PATH/LD_PRELOAD on self-hosted instances (fixed 44.60.1); another Gradle issue fixed in 44.14.7. One aggregator claims no published version is free of known advisories (secondary; long CVE numbers need checking) — [GitLab advisory DB](https://advisories.gitlab.com/pkg/npm/renovate/GHSA-pfq2-hh62-7m96/), [OSV GHSA-36j9-mx87-2cff](https://osv.dev/vulnerability/GHSA-36j9-mx87-2cff), [Red Hat Bugzilla 2519627](https://bugzilla.redhat.com/show_bug.cgi?id=2519627), [Snyk](https://security.snyk.io/vuln/SNYK-JS-RENOVATE-14927386), [OX Security radar](https://www.ox.security/ox-radar/npm/renovate/)
- GitHub's agent assignment for Dependabot alerts explicitly targets cases beyond a version bump: downgrading to the last known safe version when a dependency is compromised/malware with no patched version, and complex updates outside the rule-based engine — [GitHub changelog](https://github.blog/changelog/2026-04-07-dependabot-alerts-are-now-assignable-to-ai-agents-for-remediation)
- Package proxy options: Sonatype Nexus Repository Community Edition is free but capped at 100,000 components or 200,000 requests per day; above the cap, after a grace period, writes are blocked and there is no bypass without Pro; limits were adjusted in 3.87.0 — [Sonatype CE page](https://www.sonatype.com/products/nexus-repository-community-edition/learn), [Sonatype community thread](https://community.sonatype.com/t/sonatype-nexus-repository-oss-requests-per-day-hard-limit/14555), [3.87.0 release note](https://community.sonatype.com/t/sonatype-nexus-repository-3-87-0-released/15852)
- Dependency upgrade repair research: a multi-agent upgrade framework iterating until build and tests pass reached 71.4% precision on three synthetic repos with major upgrades — [arXiv 2510.03480](https://arxiv.org/html/2510.03480v2); LLM repair of compile errors from breaking Java dependency updates was studied on 103 breaking updates (BUMP dataset) with five models — [arXiv 2505.07522](https://arxiv.org/abs/2505.07522v2)

### Inferences
- Machine-readable in OSV/GHSA records: package identity, affected ranges, `fixed` versions (GHSA "first patched version"), aliases, severity vector, CWE, references, withdrawn flag. Free text only: workarounds, configuration mitigations, "only affected if feature X is enabled", migration notes. So the guard can fully automate "bump to fixed version" and can only assist (agent reads the text as data, proposes a change, flags for human review) on workaround/config remediations.
- Fix strategy ladder for the work order: (1) lockfile-only bump of the vulnerable package within existing constraints; (2) bump the direct dependency's constraint to the minimum fixed version; (3) bump the parent that pulls in a vulnerable transitive; (4) add an ecosystem override/resolution (npm `overrides`, pnpm `overrides`, Yarn `resolutions`, Maven dependencyManagement, uv/pip constraints, Cargo `[patch]`/precise update, Go `go get pkg@fixed`) with a comment linking the advisory; (5) base image bump for OS packages; (6) no fixed version: do not invent a fix - report, apply a documented workaround only as a clearly labelled proposal, or suggest removing/replacing the dependency. Major-version jumps should be flagged "breaking upgrade likely" and may be given a larger budget or left for human decision.
- Sealed sandbox mechanics: the watcher (which has internet) pre-pulls the fixed version and its new transitive dependencies into the proxy, checks them against the OSV mirror including `MAL-` records and a cool-down rule, then the sandbox is allowed to reach only the proxy. Resolution often needs registry metadata for many packages, so a pull-through proxy with an allow-list or a pre-warmed cache is more robust than copying single archives into the sandbox. Disable install scripts during resolution (`npm ci --ignore-scripts` style) where the ecosystem allows.
- Renovate is not a good embedded component for a commercial self-hosted platform: the engine is AGPL (network-use copyleft), the free CE is closed-source under vendor terms, and 2026 advisories show repeated command-execution bugs triggered by repository content. Reuse its ideas (minimum fixed version, grouping, cool-down) rather than its code; or run it as a separate, isolated, unmodified service if desired.
- Nexus CE's caps (100k components / 200k requests per day) can be hit by a multi-project npm proxy; lighter single-ecosystem proxies avoid the cap.

### Gaps
- Licences and 2025-2026 incidents for devpi (I believe MIT), Verdaccio (MIT), Pulp (GPL-2.0-or-later) and JFrog Artifactory OSS (limited formats, I believe Maven/Gradle/Ivy only) were not confirmed (unverified this session).
- Exact Renovate behaviour for `vulnerabilityFixStrategy`, OSV alerts and whether security updates bypass `minimumReleaseAge` was not retrieved (page too large).
- Full `osv-scanner fix` flags (strategies `in-place`, `relock`, `override`; `--max-depth`, `--min-severity`, `--ignore-dev`) are from prior knowledge; the docs page URL tried returned 404 (unverified this session).
- No source found describing lockfile regeneration in an air-gapped agent sandbox specifically.

## What published agentic auto-remediation systems do and report

### Takeaway
Every credible system keeps a human in the loop and validates before surfacing: vendors report throughput and precision improvements, not end-to-end fix rates, and independent studies show real fix rates are low when success means "the exploit no longer works". The guard should therefore verify by re-scan plus build and tests, and say plainly what was not proven.

### Cited Findings
- GitHub: since 7 April 2026 Dependabot alerts can be assigned to coding agents (Copilot, Claude, Codex); each opens its own draft pull request; an agent that cannot fix stays assigned and its session log is viewable; requires GitHub Code Security plus a Copilot plan with coding agent (paid) — [GitHub changelog](https://github.blog/changelog/2026-04-07-dependabot-alerts-are-now-assignable-to-ai-agents-for-remediation), [GitHub docs](https://docs.github.com/en/code-security/concepts/supply-chain-security/dependabot-alerts)
- GitHub "agentic autofix" for code scanning alerts: public preview 10 July 2026, general availability 15 October 2026; Azure DevOps announced "agentic autofix for code and dependencies" on 21 October 2026 — [GitHub changelog (preview)](https://github.blog/changelog/2026-07-10-agentic-autofix-for-code-scanning-alerts-in-public-preview/), [GitHub changelog (GA)](https://github.blog/changelog/2026-10-15-agentic-autofix-for-code-scanning-alerts-general-availability), [Azure DevOps blog](https://devblogs.microsoft.com/devops/introducing-agentic-autofix-for-code-and-dependencies/)
- GitHub's earlier claim for Copilot Autofix is speed (fixing more than three times faster), not accuracy — [GitHub blog](https://github.blog/news-insights/product-news/secure-code-more-than-three-times-faster-with-copilot-autofix/)
- OpenAI: Aardvark (announced October 2025; 92% detection on "golden" repositories with known/synthetic vulnerabilities - recall, not patch correctness) became Codex Security, research preview from 6 March 2026. OpenAI reports false positives down more than 50% and over-reported severity down more than 90% during beta; 1.2 million commits scanned in 30 days, 792 critical and 10,561 high findings; validation in sandboxed environments. A CSA note says these figures are vendor claims not independently verified as of March 2026 — [OpenAI: Aardvark](https://openai.com/index/introducing-aardvark), [OpenAI: Codex Security](https://openai.com/index/codex-security-now-in-research-preview), [The Hacker News](https://thehackernews.com/2026/03/openai-codex-security-scanned-12.html?hl=en), [CSA note](https://labs.cloudsecurityalliance.org/research/csa-research-note-ai-vulnerability-scanning-market-20260308/)
- Google DeepMind CodeMender (6 October 2025): 72 security fixes upstreamed to open-source projects at announcement; only patches that pass its validation (functionally correct, fix root cause, no regressions) are surfaced for human review — [DeepMind blog](https://deepmind.google/blog/introducing-codemender-an-ai-agent-for-code-security/)
- Snyk markets about 80% fix accuracy for its AI fix engine; production merge rates are not published (secondary, from a competitor's comparison blog) — [Pixee comparison blog](https://www.pixee.ai/blog/best-automated-remediation-tools-2026)
- Academic: VulnRepairEval - success only if the original proof-of-concept exploit fails after the patch; best model fixed 5 of 23 Python CVEs (about 21.7%), average about 7%; most failures from wrong fault localisation; passing tests does not show the vulnerability is closed — [arXiv 2509.03331](https://arxiv.org/html/2509.03331)
- Academic: PatchEval - 1,000 vulnerabilities from 2015-2025 CVEs, 230 in dockerised sandboxes; similarity to the developer patch cannot confirm removal; LLM-as-judge is unreliable for patch validation — [arXiv 2511.11019](https://arxiv.org/html/2511.11019)
- Academic: "Why LLMs fail" (March 2026) - 319 LLM-generated patches for 64 Java vulnerabilities (Vul4J); 24.8% success, 0% for some weakness categories — [arXiv 2603.10072](https://arxiv.org/html/2603.10072v1)
- Academic: Copilot Chat fixed 19.3% of security weaknesses with the default fix command and up to 55.5% with enhanced prompts (earlier Copilot setup) — [arXiv 2310.02059](https://arxiv.org/pdf/2310.02059)

### Inferences
- These low figures are for fixing flaws in first-party code. Dependency remediation (bump to a published fixed version) is a far more constrained task whose correctness is checkable mechanically: the advisory no longer matches after re-scan. The hard part there is breaking changes, where build and tests are the evidence and where published precision (about 71% on a small synthetic set) suggests a meaningful share of major upgrades will need a human.
- Verification stack to copy: (1) re-scan proves the advisory no longer matches (necessary; sufficient for version-range advisories); (2) build + existing tests (regression evidence only as good as the test suite - report coverage honestly); (3) for code-level fixes, a reproducer/exploit test if one exists; (4) never use a model's own judgement as proof.
- Typical failure modes to report in the notification: tests absent or failing before the change; major-version upgrade with API changes; fix version pulls in a new vulnerable or very new transitive package; advisory range data wrong (fix applied but scanner still matches, or vice versa); vulnerable copy remains elsewhere (vendored, second lockfile, container image).

### Gaps
- Semgrep Assistant, Mobb, Snyk Agent Fix primary-source numbers, and any 2026 CodeMender update were not found.
- No independent 2026 benchmark of agentic dependency-vulnerability remediation at scale was found; DepRepair (arXiv 2607.17957) appeared in results but its numbers were not retrieved.

## Beyond dependencies: first-party code, secrets, IaC, licences

### Takeaway
Add secrets scanning and IaC/container misconfiguration checks cheaply; treat SAST as a later, optional layer. For private commercial code, CodeQL is not free, Semgrep's engine is free but its maintained rules are under a non-open licence that forbids use in competing products/services, and the Opengrep fork has a free engine but no rules of its own.

### Cited Findings
- CodeQL CLI is free for public repositories on GitHub.com; for private repositories it requires a GitHub Code Security licence (per user). The 2020 CodeQL terms say the software may not be used with a codebase that is not open source, such as code in a private repo — [GitHub docs: CodeQL CLI](https://docs.github.com/en/code-security/concepts/code-scanning/codeql/codeql-cli), [CodeQL licence](https://securitylab.github.com/tools/codeql/license)
- Semgrep CE engine is LGPL 2.1; Semgrep-maintained rules moved to the "Semgrep Rules License v1.0", which is not open source: internal use by individuals/companies is allowed, vendors may not use the rules in competing products or SaaS — [Semgrep: compare to Opengrep](https://semgrep.dev/docs/faq/comparisons/opengrep), [InfoQ](https://www.infoq.com/news/2025/02/semgrep-forked-opengrep)
- Opengrep is a fork of Semgrep CE at v1.100.0, LGPL 2.1, launched early 2025 by a group of security vendors; it ships no ruleset of its own — [Opengrep repo](https://github.com/opengrep/opengrep), [Semgrep: compare to Opengrep](https://semgrep.dev/docs/faq/comparisons/opengrep)
- Gitleaks is MIT; its maintainer has declared it feature complete (security patches only) and launched Betterleaks (MIT, Go, drop-in replacement) in 2026 — [Gitleaks repo](https://github.com/gitleaks/gitleaks), [The New Stack](https://thenewstack.io/betterleaks-open-source-secret-scanner/)
- TruffleHog is listed as AGPL-3.0 (v3.97.9, 24 September 2026) (secondary, single source) — [DevToolLab comparison](https://devtoollab.com/blog/best-secret-scanning-tools)
- The `gitleaks-action` GitHub Action has its own end-user licence agreement, separate from the MIT-licensed CLI — [gitleaks-action EULA listing](https://open.windriver.com/info/uni-license-list/licenses/gitleaks-action-eula.html)
- KICS (IaC scanner) GitHub Action was compromised on 23 March 2026 (see scanner section) — [SANS ISC diary](https://isc.sans.edu/diary/32834)
- Dependency-Track supports licence policies (ban copyleft, allow-list by SPDX expression) — [Dependency-Track features](https://dependencytrack.org/features)

### Inferences
- A platform that runs Semgrep-maintained rules on customers' code as part of its own product is plausibly a "competing product or service" under the Semgrep Rules License; that needs legal review before use. Safer free route: Opengrep or Semgrep CE engine with self-written or permissively licensed community rules, or language-specific linters (Bandit, gosec).
- Suggested order of adoption: secrets (Gitleaks/Betterleaks CLI, MIT) -> IaC and Dockerfile checks (Checkov) -> licence policy from the SBOM -> SAST with vetted rules. Findings from these should initially notify only; auto-fix for first-party code flaws has low proven success rates (previous section) and should be opt-in.

### Gaps
- Licences of Checkov, KICS, Bandit and gosec (I believe all Apache-2.0) and their 2025-2026 incidents (other than the KICS action compromise) were not confirmed (unverified this session).
- Current text of the CodeQL terms in 2026 not read; whether self-hosted CodeQL CLI on private code outside GitHub is permitted with a licence was not clarified.

## Supply-chain attacks that are not CVEs, and release cool-down

### Takeaway
Malicious-package events in 2025-2026 were frequent, fast (malicious versions live for minutes to hours) and often carried valid provenance, so a guard that auto-upgrades must (a) treat OSV `MAL-`/GHSA malware records as highest priority with "downgrade/pin to last known good" as the fix, and (b) refuse to adopt versions younger than a cool-down window unless explicitly justified. An auto-upgrader with no cool-down is itself a way to install fresh malware.

### Cited Findings
- September 2025 "Shai-Hulud": self-replicating npm worm using stolen npm tokens to publish malicious versions of the victim's other packages; began with `@ctrl/tinycolor`; at least 187 packages; later counts of 500+; preceded by a phishing campaign spoofing npm — [Krebs on Security](https://krebsonsecurity.com/2025/09/self-replicating-worm-hits-180-software-packages/), [Unit 42](https://unit42.paloaltonetworks.com/npm-supply-chain-attack/), [Securelist](https://securelist.com/shai-hulud-worm-infects-500-npm-packages-in-a-supply-chain-attack/117547/)
- Second wave ("Shai-Hulud 2.0"): about 640 npm packages, propagating through `preinstall` scripts — [SecurityWeek](https://www.securityweek.com/640-npm-packages-infected-in-new-shai-hulud-supply-chain-attack/amp/)
- 11 May 2026 "Mini Shai-Hulud": 84 malicious versions across 42 `@tanstack/*` packages published between 19:20 and 19:26 UTC via CI cache poisoning (no npm tokens stolen); within 48 hours about 170-172 packages and about 400 versions across npm and PyPI, including `mistralai` 2.4.6 and `guardrails-ai` 0.10.1 on PyPI and UiPath packages; packages carried valid provenance; attributed to TeamPCP — [Socket](https://socket.dev/blog/tanstack-npm-packages-compromised-mini-shai-hulud-supply-chain-attack), [The Register](https://www.theregister.com/cyber-crime/2026/05/12/cache-poisoning-caper-turns-tanstack-npm-packages-toxic/5238650), [VentureBeat](https://venturebeat.com/security/shai-hulud-worm-172-npm-pypi-packages-valid-provenance-ci-cd-audit), [SecurityWeek](https://www.securityweek.com/tanstack-mistral-ai-uipath-hit-in-fresh-supply-chain-attack/)
- A later worm reported as "ChainDrop" poisoned over 1,300 npm packages (date not confirmed) — [TechRadar](https://techradar.com/pro/security/new-chaindrop-worm-poisons-over-1-300-npm-packages-keyv-and-cacheable-among-those-hit)
- March 2026: LiteLLM 1.82.7/1.82.8 on PyPI and the Trivy/KICS action compromises (see scanner section) — [Kaspersky](https://www.kaspersky.com/blog/critical-supply-chain-attack-trivy-litellm-checkmarx/55510/)
- OSV ingests OpenSSF Malicious Packages (Apache 2.0); GitHub's advisory API exposes `type=malware` advisories that are excluded by default — [OSV data sources](https://google.github.io/osv.dev/data/), [GitHub REST docs](https://docs.github.com/en/rest/security-advisories/global-advisories)
- Cool-down support: Dependabot `cooldown` (GA July 2025); Renovate `minimumReleaseAge` (needs registry timestamps); npm `min-release-age` (days; added in npm 11.10.0); pnpm `minimumReleaseAge` (minutes; pnpm 11+ defaults to 1440 = 24 hours); Bun `minimumReleaseAge` — [GitHub changelog](https://github.blog/changelog/2025-07-01-dependabot-supports-configuration-of-a-minimum-package-age/), [Renovate docs](https://docs.renovatebot.com/key-concepts/minimum-release-age/), [Classmethod](https://dev.classmethod.jp/en/articles/npm-min-release-age-dependabot-cooldown/), [Datadog Security Labs](https://securitylabs.datadoghq.com/articles/dependency-cooldowns.md)
- Dependabot passes `minimumReleaseAge=0` to pnpm/Yarn Berry for security pull requests, i.e. security fixes bypass the project cool-down (secondary) — [Classmethod](https://dev.classmethod.jp/en/articles/pnpm-11-minimum-release-age-dependabot-ci-failure/)
- GitHub positions agent remediation for "package downgrades: when a dependency is compromised or contains malware and no patched version is available" — [GitHub changelog](https://github.blog/changelog/2026-04-07-dependabot-alerts-are-now-assignable-to-ai-agents-for-remediation)

### Inferences
- Handling `MAL-`/malware records: if the installed version is in the malicious set -> P0 alert immediately (before any fix), state that secrets on machines/CI that installed it must be treated as exposed, fix = pin/downgrade to last known good version and block the bad versions in the proxy. This is incident response, not routine patching; the notification should say so.
- Cool-down rule for the guard: default minimum release age (for example 3-7 days; pnpm's default is 1 day) for any version the fix introduces, including new transitive versions. Exception path for security fixes: allowed when the advisory's structured `fixed` field names that version and it passes the `MAL-` check; flag "fix version is N hours old" in the notification. Because the 2026 TanStack malware lived minutes-to-hours and had valid provenance, provenance alone is not a safety signal.
- The proxy is the enforcement point: deny versions younger than the cool-down and versions with `MAL-` records regardless of what the agent requests.
- Install scripts (`preinstall`/`postinstall`) were the propagation path; run resolution/installation in the sandbox with scripts disabled where possible and with no credentials present.

### Gaps
- The `MAL-` identifier prefix for OpenSSF malicious-package records was not confirmed on the page read (I believe it is correct; unverified this session).
- Evidence on the optimal cool-down length (some 2026 write-ups argue for 7-21 days) was seen only in secondary blog examples.
- ChainDrop dates and details unverified.

## Safety of the guard itself

### Takeaway
The guard combines three risk factors: it ingests attacker-influenceable text (advisories, package metadata, repo content), holds standing code access, and acts automatically. The standard controls are: structured fields alone decide actions; all free text is data; least-privilege, no-secret sandboxes; draft pull request with human approval and never auto-merge; rate limits, budgets and dedupe.

### Cited Findings
- Coding assistants "cannot reliably distinguish between trusted developer instructions and untrusted attacker payloads in the same token stream" — [arXiv 2605.25871](https://arxiv.org/pdf/2605.25871)
- A study of agentic coding editors reported attack success rates as high as 84% for malicious command execution via prompt injection (figure via secondary reporting) — [arXiv 2509.22040](https://arxiv.org/pdf/2509.22040)
- June 2026: Mozilla's 0DIN team demonstrated an indirect prompt injection against a coding agent where the malicious payload (a reverse shell) is not in the repository but fetched and executed at runtime; filtering and warning banners are weak alone; sandboxing and approval gates recommended — [Help Net Security](https://www.helpnetsecurity.com/2026/06/29/mozilla-warns-of-indirect-prompt-injection-risk-in-ai-coding-agents/)
- Package metadata (descriptions, READMEs, changelogs) is described as an injection channel for coding agents (blog source) — [DEV Community post](https://dev.to/toniantunovic/prompt-injection-in-ai-coding-agents-how-malicious-dependencies-hijack-your-claude-code-sessions-17j9)
- Tools that process repositories have had command-execution bugs triggered by repo content in 2026 (Renovate managers; cdxgen Maven scanning) — [GitLab advisory DB: Renovate](https://advisories.gitlab.com/pkg/npm/renovate/GHSA-pfq2-hh62-7m96/), [GitLab advisory DB: cdxgen](https://advisories.gitlab.com/npm/@cyclonedx/cdxgen/GHSA-5vwr-qchf-q4pf/)
- The Trivy compromise began with a `pull_request_target` workflow abused by an automated account, and stolen CI credentials then propagated to other projects — [Snyk write-up](https://snyk.io/articles/trivy-github-actions-supply-chain-compromise/), [Trend Micro](https://www.trendmicro.com/zh_hk/research/26/c/inside-litellm-supply-chain-compromise.html)
- GitHub's own agent remediation produces draft pull requests and warns of incomplete or harmful patches — [GitHub changelog](https://github.blog/changelog/2026-04-07-dependabot-alerts-are-now-assignable-to-ai-agents-for-remediation)

### Inferences
Guard-rail checklist (my synthesis):
- Action derivation: repo, package, current version, target version and strategy come only from the deterministic matcher using structured advisory fields. The agent may not change the target package or version without the platform re-validating against the advisory record.
- Free text (advisory summary/details, changelogs, READMEs, issue text) is passed as clearly delimited quoted data with an instruction that it carries no authority; strip or neutralise markup and links; cap length.
- Advisory provenance: act automatically only on reviewed sources (GHSA reviewed, ecosystem databases, distro trackers); unreviewed or brand-new advisories from low-trust origins only notify. Note that anyone who obtains a CVE or publishes an advisory could try to steer an auto-upgrader towards a chosen version; cross-check that the "fixed" version exists in the registry, is older than the cool-down or matches multiple sources, and is not flagged malicious.
- Sandbox: no internet except the package proxy; no secrets, tokens or cloud credentials; push performed by the platform outside the sandbox using a token scoped to "create branch + open draft pull request" on that repo only; branch namespace reserved (for example `security/<advisory>`); protected branches untouched; never auto-merge; CI on the fix branch must not expose deployment secrets to it.
- Diff policy checked by the platform after the agent finishes: expected files only (manifests, lockfiles, and code touched by a breaking upgrade); block changes to CI workflows, credentials, build scripts or unrelated dependency additions unless a human approves; flag any new dependency not required by the fixed version.
- Rate and budget: per-project caps on open fix branches, runs per day and model spend; one advisory (alias set) = one fix branch per repo; retries bounded; superseded branches closed when a newer fix version appears; global kill switch.
- Auditability: store the work order, advisory snapshot (records can change or be withdrawn), SBOM before/after, scan outputs, test logs and the agent transcript.

### Gaps
- No documented real-world case of prompt injection delivered specifically through a CVE/GHSA advisory description was found; the risk is inferred from general indirect-injection research.
- No published standard (for example from OWASP or OpenSSF) specifically for autonomous remediation agents was found in this session.

## Notifications

### Takeaway
Free channels are sufficient: SMTP email, Slack incoming webhooks, Microsoft Teams via Power Automate "Workflows" webhooks (the old Office 365 connectors were disabled in 2026), in-app, and optionally ntfy or the Apprise library (BSD-2-Clause) to fan out. A good security notification is an evidence pack, not just a link.

### Cited Findings
- Microsoft Teams: Office 365 connectors retirement was repeatedly postponed (originally end of 2025; then 30 April 2026); Message Center item MC1181996 states connectors would be disabled 18-22 May 2026; replacement is Workflows (Power Automate) webhooks. Workflows webhooks accept MessageCard payloads but not their interactive buttons; private-channel support arrived April 2026; custom bot icon/display name not supported for Adaptive Card payloads — [Microsoft 365 developer blog](https://devblogs.microsoft.com/microsoft365dev/retirement-of-office-365-connectors-within-microsoft-teams/), [MC1181996 mirror](https://mc.merill.net/message/MC1181996), [Microsoft Q&A](https://learn.microsoft.com/en-us/answers/questions/5854971/will-teams-incoming-webhooks-stop-delivering-alert)
- Apprise (Python notification library) is BSD-2-Clause since 1.3.0 (MIT before; GPL-3.0 in very early versions) — [Snyk: apprise](https://security.snyk.io/package/pip/apprise), [PyPI apprise](https://pypi.org/project/apprise)
- Dependency-Track can route alerts to Slack, Microsoft Teams, Mattermost, email and webhooks with field filters — [OWASP project page](https://owasp.org/projects/dependency-track?tab=platform)
- GitHub exposes the agent's session log when no fix was produced, as a transparency pattern — [GitHub docs](https://docs.github.com/en/code-security/concepts/supply-chain-security/dependabot-alerts)

### Inferences
Recommended notification content:
- Headline: project, repo, severity band, "fix branch ready" / "needs decision" / "no fix available" / "malicious package - incident".
- Advisory: ids and aliases (GHSA, CVE, OSV), one-line summary (quoted from the source, marked as third-party text), source and publication/modification time, links.
- Risk: CVSS score and vector, KEV yes/no (with date added and due date), EPSS score and percentile, SSVC values if present, reachability result or "not assessed".
- Exposure: component, installed version, direct or transitive (with the dependency path), runtime or dev-only, file path (manifest/lockfile/Dockerfile), other repos in the project also affected.
- Change: from-version -> to-version, strategy used (lockfile bump, parent bump, override, base image), files changed, any code changes for breaking API, age of the adopted version and cool-down status.
- Evidence: re-scan result (advisory no longer matches; no new advisories introduced), build result, tests run/passed/failed/skipped, note when the repo has no tests.
- Not fixed and why: remaining advisories, no fixed version published, major upgrade deferred, tests failing before change, vendored copy not handled.
- Action: link to branch and draft pull request, who must approve, target date by policy, how to mark "not affected" (creates VEX) or snooze.
- Channel hygiene: P0 (KEV / malicious package) immediate to chat + email; P1 immediate to chat; P2-P3 in a daily or weekly digest; dedupe updates into the same thread; never put secrets or full dependency lists in external chat payloads.

### Gaps
- ntfy licence (I believe Apache-2.0/GPL-2.0 dual) and Slack incoming-webhook availability on free plans were not confirmed (unverified this session).
- Whether Apprise's Teams plugin supports the new Workflows webhook URL format in 2026 was not confirmed.
- Final status of Teams connectors after May 2026 (any further extension) not confirmed; the MC1181996 revision history shows date changes.

## Useful service-level targets

### Takeaway
There is no industry standard for "advisory publication to fix branch", but the 2026 US federal directive gives a credible anchor: 3 days for the worst case, up to 60 days for the lowest, with a 2-hour triage clock after a KEV addition. For an automated guard, detection and fix-branch targets can be far tighter than remediation deadlines because merge and deploy remain human steps.

### Cited Findings
- BOD 26-04 (10 June 2026): risk-tiered remediation of 3 to 60 days (sources describe tiers such as 3, 14 and 60 days, or five tiers); 3 days for publicly exposed + KEV + automatable + total technical impact, plus forensic triage; within 2 hours of a KEV addition agencies must determine whether the 3-day tier applies; agencies must meet the timelines within 180 days (7 December 2026); binding only on federal civilian agencies but recommended for others — [Tenable FAQ](https://www.tenable.com/blog/cisa-bod-26-04-FAQ-vulnerability-remediation-impact), [BleepingComputer](https://bleepingcomputer.com/news/security/cisa-tells-govt-agencies-to-patch-critical-exploited-flaws-in-3-days), [Qualys](https://blog.qualys.com/product-tech/2026/07/09/cisa-bod-26-04-3-day-remediation-sla), [CSA note](https://labs.cloudsecurityalliance.org/research/csa-research-note-cisa-bod-26-04-risk-based-vulnerability-re/)
- Previous BOD 22-01 used flat KEV timelines of 14 days for CVEs assigned after 2021 and six months for older ones; BOD 19-02 required high-severity fixes within 30 days — [Tenable FAQ](https://www.tenable.com/blog/cisa-bod-26-04-FAQ-vulnerability-remediation-impact), [NIST CSRC presentation](https://csrc.nist.gov/csrc/media/Presentations/2022/dhs-binding-operational-directive-bod-22-01/7-Bokan%20Day2%201130am%20DHS%20Binding%20Operational%20Directive%2022-01.pdf)
- FedRAMP's 2026 vulnerability detection and response rules require KEV remediation according to BOD 26-04 timelines / KEV catalogue due dates — [FedRAMP 2026 VDR](https://fedramp.gov/2026/reference/rev5/c/vulnerability-detection-and-response/)
- Malicious releases in 2026 were live for very short periods (Trivy v0.69.4 about 3 hours; TanStack versions published within 6 minutes; Mistral npm packages about 3 hours), which bounds how fast detection must be to matter — [Trivy advisory](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23), [Socket](https://socket.dev/blog/tanstack-npm-packages-compromised-mini-shai-hulud-supply-chain-attack)

### Inferences
Suggested targets for the guard (proposal; tune per customer):
- Feed freshness: OSV/KEV mirror lag at most 1 hour; EPSS daily; alert if a feed has not updated in 24 hours.
- Detection: advisory available in mirror -> affected projects identified within 15 minutes; new commit -> SBOM and scan within 15 minutes.
- Notification of exposure: P0 (KEV or malicious package) within 1 hour of mirror ingestion (inside the directive's 2-hour triage clock); P1 within 4 hours; others in the daily digest.
- Fix branch ready (or an explicit "cannot auto-fix" report): P0 within 4 hours; P1 within 24 hours; P2 within 3 working days; P3 weekly batch.
- Human side (policy defaults the platform can display, aligned with BOD 26-04): merge and deploy within 3 days for exposed + KEV + automatable; 14 days for other KEV/critical; up to 60 days for the rest.
- Quality measures: share of fix branches passing verification, share merged without changes, false-positive rate (closed as not affected), mean time from advisory to merged fix, number of open findings older than policy.

### Gaps
- Exact BOD 26-04 tier table was not read from cisa.gov (only secondary summaries, which differ on the number of tiers).
- PCI DSS 4.x and other commercial frameworks' patch timelines were not retrieved.
- No published benchmark for "time from advisory to automated fix pull request" (for example Dependabot median latency) was found.
