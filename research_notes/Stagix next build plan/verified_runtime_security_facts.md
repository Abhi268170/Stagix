# Verified runtime and core-stack security facts (checked 2026-12-18, about 14:50-15:05 IST)

Method: GitHub repository security advisories and releases were read through the GitHub API (same data as the `github.com/<org>/<repo>/security/advisories` pages), plus postgresql.org, docs.docker.com, debian.org, wiki.debian.org, gvisor.dev, playwright.dev, docs.astral.sh, PyPI JSON, Docker Hub tag API, the CISA KEV JSON feed (catalogue version 2026.12.17, 1,853 entries) and the cve.org record API. endoflife.date and OSV are used only as cross-checks and are labelled as such.

Status words: CONFIRMED = seen in a primary source. CORRECTED = primary source gives a different value (stated). UNCONFIRMED = no primary source found.

**Note on six-digit CVE ids.** The brief said ids with more than five digits after the year should be marked UNCONFIRMED. That premise does not hold in the primary sources: runc, containerd, moby, uv, FastAPI, the Claude Code repo and postgresql.org all publish 2026 ids with six digits (for example postgresql.org lists 41 such ids for version 17), and CVE syntax allows any length of four or more digits. I have therefore marked a six-digit id CONFIRMED only where the project's own advisory or release notes print it, and say so in each row. The report writer should decide whether to keep that rule; nothing below relies on a six-digit id that lacks a primary source.

## 1. runc

### Takeaway
All three November 2025 CVEs and their fixed versions are confirmed, but the notes' floor (1.2.8 / 1.3.4) is obsolete: runc 1.3.x and earlier are unsupported and unpatched for the advisory published today. Pin runc 1.6.1 (or 1.5.4 / 1.4.5), all released 2026-12-18.

### Cited Findings

| Claim | Status | Primary source | Pin today |
|---|---|---|---|
| CVE-2025-31133 fixed in 1.2.8 / 1.3.3 / 1.4.0-rc.3 | CONFIRMED (high, published 2025-11-05) | [GHSA-9493-h29p-rfm2](https://github.com/opencontainers/runc/security/advisories/GHSA-9493-h29p-rfm2) | see last row |
| CVE-2025-52565 fixed in 1.2.8 / 1.3.3 / 1.4.0-rc.3, affects from 1.0.0-rc3 | CONFIRMED (high, 2025-11-05) | [GHSA-qw9x-cqr3-wc7r](https://github.com/opencontainers/runc/security/advisories/GHSA-qw9x-cqr3-wc7r) | |
| CVE-2025-52881 fixed in 1.2.8 / 1.3.3 / 1.4.0-rc.3 | CONFIRMED (high, 2025-11-05) | [GHSA-cgrx-mc8f-2prm](https://github.com/opencontainers/runc/security/advisories/GHSA-cgrx-mc8f-2prm) | |
| 1.3.4 fixes regressions from 1.3.3 | CONFIRMED. 1.3.4 (2025-11-27) "primarily contains a few fixes for some regressions introduced in 1.3.3", including a regression from the CVE-2025-52881 patches; 1.2.9 and 1.4.0 shipped the same day | [runc v1.3.4](https://github.com/opencontainers/runc/releases/tag/v1.3.4) | |
| CVE-2026-41579 fixed 1.3.6 / 1.4.3 | CONFIRMED (low in the repo advisory, not "moderate"; also 1.5.0-rc.3; published 2026-06-13) | [GHSA-xjvp-4fhw-gc47](https://github.com/opencontainers/runc/security/advisories/GHSA-xjvp-4fhw-gc47) | |
| Further 2026 advisory (not in the notes) | NEW: CVE-2026-119101, high, published 2026-11-12, malicious image can bind-mount an arbitrary host directory across checkpoint/restore; fixed 1.3.7 / 1.4.4 / 1.5.3 / 1.6.0-rc.2. cve.org record exists (published 2026-12-04, assigner Red Hat) | [GHSA-g2c3-j8g3-7gpw](https://github.com/opencontainers/runc/security/advisories/GHSA-g2c3-j8g3-7gpw), [cve.org record](https://cveawg.mitre.org/api/cve/CVE-2026-119101) | |
| "CVE-2026-151720" published about 2026-12-18 | CONFIRMED as printed by the project (six-digit id; the id is not malformed). High, published 2026-12-18: `tmpcopyup` follows symlinks, host file read/write. Affected 1.0.0-rc3 to 1.4.4, 1.5.0-rc.1 to 1.5.3, 1.6.0-rc.1 to 1.6.0. Fixed 1.4.5 / 1.5.4 / 1.6.1. cve.org had no record yet at the time of checking ("does not exist"), which is normal on publication day | [GHSA-xvf6-j2xc-68w3](https://github.com/opencontainers/runc/security/advisories/GHSA-xvf6-j2xc-68w3), [runc v1.5.4](https://github.com/opencontainers/runc/releases/tag/v1.5.4) | |
| Same release also fixes medium CVE-2026-135844 | CONFIRMED (dependency `moby/sys/user` v0.5.1; unbounded read of a huge `/etc/passwd`) | [runc v1.5.4](https://github.com/opencontainers/runc/releases/tag/v1.5.4) | |
| Current latest runc | 1.6.1, 1.5.4 and 1.4.5, all 2026-12-18 (1.6.0 was 2026-11-27) | [runc releases](https://github.com/opencontainers/runc/releases) | **1.6.1** (or 1.5.4; 1.4.5 only receives high-severity fixes) |

- The tmpcopyup advisory states who is exposed: Podman (default for `--tmpfs` and `--read-only`), CRI-O and Buildah on request; "Docker, containerd (including when used with Kubernetes), nerdctl, and BuildKit do not use it". — [GHSA-xvf6-j2xc-68w3](https://github.com/opencontainers/runc/security/advisories/GHSA-xvf6-j2xc-68w3)
- Same advisory: "runc 1.3.x and earlier are no longer supported and will not be patched." — [GHSA-xvf6-j2xc-68w3](https://github.com/opencontainers/runc/security/advisories/GHSA-xvf6-j2xc-68w3)
- Support policy: `latest` gets bug and security fixes, `latest-1` security and significant bug fixes, `latest-2` only high-severity security fixes. — [runc RELEASES.md](https://github.com/opencontainers/runc/blob/main/RELEASES.md)
- None of the runc CVEs above are in CISA KEV. — [CISA KEV feed](https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json)

### Inferences
- With 1.6 as `latest`, 1.5 is `latest-1` and 1.4 is `latest-2`; the notes' "runc >= 1.2.8 / 1.3.4" must be replaced by ">= 1.5.4 or 1.6.1".
- A Docker-only host is not exposed to CVE-2026-151720 according to the advisory, but is exposed to CVE-2026-119101 only if checkpoint/restore is used; upgrading is still the simple answer.

### Gaps
- CVSS scores were not collected; severities are the labels in the repo advisories.

## 2. containerd

### Takeaway
The claimed floors 1.7.33 / 2.0.10 / 2.1.9 / 2.2.5 / 2.3.2 are correct for the June 2026 advisories but are no longer sufficient: five later advisories raise the floors, and the 1.7, 2.1 and 2.2 lines are end of life. Pin 2.4.3 (or 2.3.8; 2.0.14 is the LTS line).

### Cited Findings

| Claim | Status | Primary source | Pin today |
|---|---|---|---|
| CVE-2026-53488 fixed 1.7.33 / 2.0.10 / 2.1.9 / 2.2.5 / 2.3.2 | CONFIRMED (critical, 2026-06-18) | [GHSA-xhf5-7wjv-pqxp](https://github.com/containerd/containerd/security/advisories/GHSA-xhf5-7wjv-pqxp) | see last row |
| CVE-2026-53492 fixed 2.1.9 / 2.2.5 / 2.3.2 | CONFIRMED (critical, 2026-06-18) | [GHSA-33vj-92qq-66hc](https://github.com/containerd/containerd/security/advisories/GHSA-33vj-92qq-66hc) | |
| CVE-2026-46680 | CONFIRMED (medium, 2026-05-20; patched 1.7.32, 2.0.9, 2.2.4, 2.3.1). The notes list those patched versions as affected; the advisory range field reads ">= 1.7.27" and ">= 2.0.4" with those as the patched versions | [GHSA-fqw6-gf59-qr4w](https://github.com/containerd/containerd/security/advisories/GHSA-fqw6-gf59-qr4w) | |
| Those floors are the current minimum | CORRECTED. Later advisories: CVE-2026-95837 (critical, 2026-09-01, checkpoint restore bypasses security context; fixed 2.2.7 / 2.3.4); CVE-2026-53495 and CVE-2026-95838 (medium, 2026-09-04; fixed 1.7.35 / 2.0.12 / 2.2.8 / 2.3.5); CVE-2026-53493 (medium, 2026-09-24; fixed 1.7.36 / 2.0.13 / 2.2.9 / 2.3.6 / 2.4.1); CVE-2026-154488, -154489, -154490, CVE-2026-95839 (medium, 2026-10-13; fixed 2.0.14 / 2.2.10 / 2.3.7 / 2.4.2). Six-digit ids as printed by the project | [containerd advisories](https://github.com/containerd/containerd/security/advisories) | |
| Current latest | 2.4.3 and 2.3.8 (both 2026-12-03); 2.0.14 and 2.2.10 (2026-10-13); 1.7.36 (2026-09-24); 2.1.9 (2026-06-18) | [containerd releases](https://github.com/containerd/containerd/releases) | **2.4.3** (2026-12-03); 2.3.8 or LTS 2.0.14 as alternatives |

- Support table: 1.7 End of Life 2026-09-30; 2.0 LTS until "March 2027*"; 2.1 End of Life 2026-07-03; 2.2 End of Life 2026-11-06. — [containerd RELEASES.md](https://github.com/containerd/containerd/blob/main/RELEASES.md)

### Inferences
- The fixed-version floor from advisories alone is 2.0.14 / 2.3.7 / 2.4.2; the newest patch releases (2.3.8, 2.4.3) are the sensible pin.

### Gaps
- The RELEASES.md rows for 2.3 and 2.4 were not captured, so their end-of-support dates are not recorded here.
- Whether 2.3.8 / 2.4.3 contain security fixes was not checked (no advisory is dated December).

## 3. Docker Engine / Moby

### Takeaway
The three May 2026 CVEs, the 29.5.1 fix and "latest 29.10.2" are confirmed. The 28.x line is confirmed unmaintained and unpatched, but the exact date 2026-05-13 appears only on endoflife.date. Four more Engine advisories followed after 29.5.1.

### Cited Findings

| Claim | Status | Primary source | Pin today |
|---|---|---|---|
| CVE-2026-41567 (`PUT /containers/{id}/archive` runs a container binary on the host), fixed 29.5.1, no 28.x fix | CONFIRMED (high, 2026-05-18; "<= v28.5.2 -> none") | [GHSA-x86f-5xw2-fm2r](https://github.com/moby/moby/security/advisories/GHSA-x86f-5xw2-fm2r) | see last row |
| CVE-2026-42306 (docker cp race, bind mount redirection), fixed 29.5.1 | CONFIRMED (high, 2026-05-18) | [GHSA-rg2x-37c3-w2rh](https://github.com/moby/moby/security/advisories/GHSA-rg2x-37c3-w2rh) | |
| CVE-2026-41568 (docker cp race, empty files on host), fixed 29.5.1 | CONFIRMED (medium, 2026-05-18) | [GHSA-vp62-88p7-qqf5](https://github.com/moby/moby/security/advisories/GHSA-vp62-88p7-qqf5) | |
| 29.5.1 released 2026-05-18 with those three fixes | CONFIRMED | [Docker Engine 29 release notes](https://docs.docker.com/engine/release-notes/29/) | |
| 28.x end of life on 2026-05-13 | PARTLY CONFIRMED. Primary: branch `docker-28.x` is listed "Unmaintained"; last 28.x release is 28.5.2 (2025-11-05); the May advisories give no 28.x fix. The date 2026-05-13 is UNCONFIRMED in primary sources (only endoflife.date) | [moby BRANCHES-AND-TAGS.md](https://github.com/moby/moby/blob/master/project/BRANCHES-AND-TAGS.md), [Engine 28 release notes](https://docs.docker.com/engine/release-notes/28/); date from [endoflife.date](https://endoflife.date/api/docker-engine.json) | |
| Later advisories (not all in the notes) | CVE-2026-92542 (medium) and CVE-2026-92543 (high, insecure-registry fallback via DNS), fixed 29.8.2; CVE-2026-115538 (high, overlay encryption rules lost after firewalld reload), fixed 29.9.3; CVE-2026-135124 (medium, docker cp race writes through read-only bind mounts), fixed 29.10.1. Six-digit ids as printed by the project | [moby advisories](https://github.com/moby/moby/security/advisories) | |
| Latest Engine 29.10.2 | CONFIRMED, 2026-12-10; security section lists CVE-2026-115540 and BuildKit and Go dependency CVEs; static binaries updated to containerd 2.4.3 | [docker-v29.10.2](https://github.com/moby/moby/releases/tag/docker-v29.10.2), [release notes](https://docs.docker.com/engine/release-notes/29/) | **29.10.2** (2026-12-10) |

- 29.10.0 updated runc in static binaries to 1.5.3; no runc update was found in the 29.10.1 or 29.10.2 notes. — [docker-v29.10.0](https://github.com/moby/moby/releases/tag/docker-v29.10.0)
- Branch table: `docker-29.x` Maintained ("After docker-30.x"); `25.0` Maintained until 2027-03-24 (Mirantis-sponsored). — [moby BRANCHES-AND-TAGS.md](https://github.com/moby/moby/blob/master/project/BRANCHES-AND-TAGS.md)

### Inferences
- Engine 29.10.2 static binaries carry runc 1.5.3, which predates today's runc 1.5.4. Docker does not use `tmpcopyup`, so the high-severity issue does not apply, but the host runc package should still be raised to 1.5.4 or later when the distribution package appears.

### Gaps
- The bundled runc version for distribution packages (containerd.io deb/rpm) was not checked.

## 4. gVisor and Kata Containers

### Takeaway
The four-bug chain is documented by the researchers and the named fix commits are present in gVisor's own release notes, but the gVisor project has published no advisory or CVE for it, and the reported DirectFS bypass is known only from the researchers. Use the newest release (release-20261214.0). Kata's latest is 4.4.0, with fourteen advisories in 2026.

### Cited Findings

| Claim | Status | Primary source | Pin today |
|---|---|---|---|
| Four chained flaws reach host root in the default configuration | CONFIRMED by the researchers' own write-up (published 2026-12-08); not by a gVisor advisory. Affected `release-20261019.0` through `release-20261109.0`. "No special flags or additional configuration were required"; start point is an attacker-controlled OCI image | [Xint write-up](https://xint.io/blog/4-vulnerabilities-that-enabled-a-gvisor-escape) | see last row |
| Systrap fixes in release-20261130.0 | CONFIRMED. The release (published 2026-12-02) lists PRs #18072, #18073, #18074, the three PRs the write-up names | [gVisor release-20261130.0](https://github.com/google/gvisor/releases/tag/release-20261130.0) | |
| DirectFS fix in release-20261116.0 | CONFIRMED. The release (published 2026-11-17) lists "directfs: Reopen host FDs through procfs' self/fd instead of by name" | [gVisor release-20261116.0](https://github.com/google/gvisor/releases/tag/release-20261116.0) | |
| DirectFS bypass pending | UNCONFIRMED from gVisor. The write-up says the patch "was incomplete", a bypass was reported 2026-12-02 and is "currently under vendor review" | [Xint write-up](https://xint.io/blog/4-vulnerabilities-that-enabled-a-gvisor-escape) | |
| CVE for the chain | None found. The write-up names no CVE; the gVisor repository lists no published security advisories | [gVisor advisories](https://github.com/google/gvisor/security/advisories) | |
| Other gVisor CVEs 2025-2026 | CVE-2026-96812, published 2026-09-25 by Google: host root escape via `/dev/cuse` passthrough in the gofer on hosts with CUSE enabled, fixed in commit 573a9e73cf844f. CVE-2026-95702 (Q4 2026, 8.5, "Patched"): use-after-free in the gVisor VFS layer, sandbox-to-Sentry, gVisor before release 20260831.0 | [cve.org CVE-2026-96812](https://cveawg.mitre.org/api/cve/CVE-2026-96812), [gVisor security record](https://gvisor.dev/security-track-record/) | |
| Current release | release-20261214.0, published 2026-12-16 | [gVisor releases](https://github.com/google/gvisor/releases) | **release-20261214.0** |
| Kata latest | 4.4.0, 2026-11-17. 4.0.0 was published 2026-07-20 (notes say 22 Jul); the 3.x line ran to 3.32.0 on 2026-06-22 (notes say 3.28) | [Kata releases](https://github.com/kata-containers/kata-containers/releases) | **4.4.0** |

- Releases after the write-up contain more hardening: 20261207.0 has "systrap: Tighten stub process and syscall thread seccomp filters", "Fix off-by-one error in usertrap page-crossing check", "Make the Sentry read SuppressDirectFS from GoferMountConf"; 20261214.0 has "systrap: Drop all capabilities from stub processes" and "General auditing and tightening across all seccomp filters". — [release-20261207.0](https://github.com/google/gvisor/releases/tag/release-20261207.0), [release-20261214.0](https://github.com/google/gvisor/releases/tag/release-20261214.0)
- gVisor's stated model: two layers (Sentry plus host seccomp, namespaces, `pivot_root`), so escapes usually need chained exploits; out of scope for CVEs are attackers who control the OCI spec or runtime flags, issues confined to one sandbox, experimental features, and exposing host resources such as `/var/run/docker.sock`; `--network=host` widens the attack surface by design. — [gVisor security page](https://gvisor.dev/security/)
- gVisor's record page says it is "not a comprehensive list of all vulnerabilities"; for CVE-2026-95702, "The compromised Sentry remains confined by host seccomp filters and namespaces." — [gVisor security record](https://gvisor.dev/security-track-record/)
- Researchers' view: "A sandbox is only the first line of defense"; layers "must have independent boundaries that fail in different ways"; a later PR (#16485) adds device cgroup restrictions against the final stage. — [Xint write-up](https://xint.io/blog/4-vulnerabilities-that-enabled-a-gvisor-escape)
- Kata advisories 2025-2026 (repo advisories; fixed version in brackets): CVE-2025-58354 (3.21.0); CVE-2026-24054 critical (3.26.0); CVE-2026-24834 critical (3.27.0); CVE-2026-41326 critical (3.29.0); CVE-2026-44210 medium and CVE-2026-47243 critical, guest-root to host-root via virtiofs in runtime-rs (3.31.0); CVE-2026-50540 critical, CVE-2026-86072 high, CVE-2026-93417 high (Dragonball virtio-blk VM escape), CVE-2026-64676 medium (all 4.0.0); CVE-2026-77176 high (4.1.0); GHSA-37rf-pj8c-g5g3 high and GHSA-ppr3-83x7-g97w medium (4.3.0); GHSA-hjjf-cq78-fj3h medium and GHSA-958x-8rq9-832p medium (4.4.0, both 2026-11-17). — [Kata advisories](https://github.com/kata-containers/kata-containers/security/advisories)

### Inferences
- The notes' floor "at or after release-20261130.0" is right for the three systrap bugs; because a DirectFS bypass may still be open, the plan should pin the newest release and not treat gVisor as a sole boundary.
- Several Kata escapes are in non-default hypervisors (Dragonball, Firecracker adapter) or runtime-rs, which became the default runtime in 4.0 according to the earlier notes; a microVM is not exempt from escape advisories.

### Gaps
- No gVisor statement on whether the DirectFS bypass is fixed in 20261207.x or 20261214.0.
- Third-party commentary (CSA research note, news sites) was found but not used, as it is secondary.

## 5. PostgreSQL 17

### Takeaway
Confirmed: 17.12 is the latest 17 minor, with 25 CVEs fixed in 17.11 and 47 in 17.12, many rated 8.8.

### Cited Findings

| Claim | Status | Primary source | Pin today |
|---|---|---|---|
| Latest 17 minor is 17.12 | CONFIRMED (majors listed: 19.0, 18.7, 17.12, 16.16, 15.20, 14.25) | [PostgreSQL release notes index](https://www.postgresql.org/docs/release/) | **17.12** |
| 25 CVEs fixed in 17.11, 47 in 17.12 | CONFIRMED (72 in total; 41 of them carry six-digit ids, as printed by postgresql.org) | [PostgreSQL 17 security page](https://www.postgresql.org/support/security/17/) | |
| Examples in the notes: CVE-2026-14664 (regexp heap overflow, 8.8), CVE-2026-14669 (`to_char`, 8.8), CVE-2026-14672 (SCRAM user-existence oracle, 5.3) in 17.11; CVE-2026-116317 (`ts_rank_cd()`, 8.8), CVE-2026-120139 (tuple-size wraparound, 8.8) in 17.12 | CONFIRMED | [PostgreSQL 17 security page](https://www.postgresql.org/support/security/17/) | |
| 17.12 release date 2026-11-09; 17 supported to 2029-11-08 | UNCONFIRMED in primary sources (dates come from endoflife.date only) | [endoflife.date](https://endoflife.date/api/postgresql.json) | |

- Docker Hub official image tags: `17.12` last pushed 2026-12-16; `17.11`, `17.11-trixie`, `17.11-bookworm` last pushed 2026-11-05/06. — [Docker Hub postgres tags](https://hub.docker.com/_/postgres/tags)

### Inferences
- Pin `postgres:17.12-trixie` by digest rather than the floating `postgres:17`.

### Gaps
- The release dates of 17.11 and 17.12 were not read from postgresql.org. The Docker Hub push dates for 17.11 (5-6 November) sit oddly against endoflife.date's 9 November for 17.12; check the 17.11 and 17.12 release-note pages before quoting dates.

## 6. uv

### Takeaway
GHSA-hq85-5cpj-mr62 and its 0.13.4 fix are confirmed, but the repo advisory rates it high, not critical, and a later advisory raises the floor to 0.13.10. Latest uv is 0.14.0.

### Cited Findings

| Claim | Status | Primary source | Pin today |
|---|---|---|---|
| GHSA-hq85-5cpj-mr62 fixed in 0.13.4 | CONFIRMED (published 2026-10-20; removal of the `emSign ECC Root CA - G3` root; CVE-2026-119327, six-digit id as printed). Severity CORRECTED: "high" in the repo advisory, with no CVSS score recorded there (notes say critical, 9.1) | [GHSA-hq85-5cpj-mr62](https://github.com/astral-sh/uv/security/advisories/GHSA-hq85-5cpj-mr62) | see last row |
| Other advisories affecting 0.6.6 | GHSA-vjvj-3m3f-fgmm (low, 2026-11-24, ZIP obfuscation, affects 0.1.29 to 0.13.9, fixed 0.13.10); GHSA-4gg8-gxpx-9rph (medium, arbitrary file write via entry point names, fixed 0.11.15); GHSA-pjjw-68hj-v9mw (low, fixed 0.11.6); GHSA-pqhf-p39g-3x64 (medium, fixed 0.9.6); GHSA-w476-p2h3-79g9 (low, fixed 0.9.5); GHSA-7j9j-68r2-f35q (low, affects <= 0.8.21); CVE-2025-54368 / GHSA-8qf3-x8v5-2pj8 (medium, fixed 0.8.6). Not affecting 0.6.6: CVE-2026-104843 (Windows only, 0.12.7 to 0.12.17) | [uv advisories](https://github.com/astral-sh/uv/security/advisories) | |
| `uv audit` introduced in 0.10.12 | CONFIRMED with nuance: 0.10.12 (2026-03-19) is the release that lists "Show `uv audit` in the CLI help"; the code landed earlier and was hidden (0.10.10, 2026-03-13, already lists `uv audit` output changes) | [uv 0.10.12](https://github.com/astral-sh/uv/releases/tag/0.10.12), [uv 0.10.10](https://github.com/astral-sh/uv/releases/tag/0.10.10) | |
| `exclude-newer` cool-downs | CONFIRMED. Relative durations ("dependency cooldowns") were added in 0.9.17 (PR #16814, merged 2025-12-09); per-package disabling in 0.9.25. Docs: friendly durations such as `24 hours`, `1 week`, `30 days` or ISO 8601; `exclude-newer-package` overrides, `<package>=false` opts out | [uv 0.9.x changelog](https://github.com/astral-sh/uv/blob/main/changelogs/0.9.x.md), [uv resolution docs](https://docs.astral.sh/uv/concepts/resolution/) | |
| Latest uv | 0.14.0, 2026-12-17 (0.13.17 on 2026-12-16) | [uv releases](https://github.com/astral-sh/uv/releases) | **0.14.0**; minimum 0.13.10 |

- The advisory says users are affected if they use uv's bundled CA certificates, "which are used by default", and that this is an ecosystem-wide incident also affecting `certifi` and `webpki-root-certs`. — [GHSA-hq85-5cpj-mr62](https://github.com/astral-sh/uv/security/advisories/GHSA-hq85-5cpj-mr62)

### Inferences
- 0.14.0 is one day old; a plan that itself applies a cool-down could pin 0.13.17, which is past every advisory.

### Gaps
- Whether `uv audit` is still preview/experimental in 0.14.0 was not checked.
- The version that first added absolute-date `exclude-newer` was not looked up.

## 7. Starlette / FastAPI

### Takeaway
All five 2026 Starlette advisories and fixed versions are confirmed, and CVE-2026-48710 is in CISA KEV (added 2026-09-02). FastAPI has its own 2026 advisory fixed in 0.163.2.

### Cited Findings

| Claim | Status | Primary source | Pin today |
|---|---|---|---|
| CVE-2026-48710 (Host header validation), fixed 1.0.1 | CONFIRMED (medium, 2026-05-21, affects <= 1.0.0) | [GHSA-86qp-5c8j-p5mr](https://github.com/Kludex/starlette/security/advisories/GHSA-86qp-5c8j-p5mr) | see last row |
| CVE-2026-48710 is in CISA KEV | CONFIRMED: vendor Kludex, product Starlette, added 2026-09-02, due 2026-09-16 | [CISA KEV feed](https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json) | |
| CVE-2026-48817 (medium) and CVE-2026-48818 (high, Windows UNC paths in StaticFiles), fixed 1.1.0 | CONFIRMED (2026-05-23) | [Starlette advisories](https://github.com/Kludex/starlette/security/advisories) | |
| CVE-2026-54282 (low), fixed 1.3.0 | CONFIRMED (2026-06-11) | [GHSA-jp82-jpqv-5vv3](https://github.com/Kludex/starlette/security/advisories/GHSA-jp82-jpqv-5vv3) | |
| CVE-2026-54283 (high, urlencoded form limits ignored), fixed 1.3.1 | CONFIRMED (2026-06-12, affects >= 0.4.1) | [GHSA-82w8-qh3p-5jfq](https://github.com/Kludex/starlette/security/advisories/GHSA-82w8-qh3p-5jfq) | |
| Latest Starlette | 1.10.0, 2026-10-24 | [PyPI starlette](https://pypi.org/project/starlette/) | **1.10.0** (minimum 1.3.1) |
| FastAPI advisory (not in the notes) | NEW: CVE-2026-155328, high, 2026-11-17, quadratic processing of request parameters, affects 0.123.2 up to before 0.163.2, fixed 0.163.2 (six-digit id as printed) | [GHSA-f56c-v883-vx8r](https://github.com/fastapi/fastapi/security/advisories/GHSA-f56c-v883-vx8r) | **0.168.3** (2026-12-17; minimum 0.163.2) |

- FastAPI 0.168.3 requires `starlette>=1.6.0`. — [PyPI fastapi](https://pypi.org/project/fastapi/)

### Gaps
- The installed FastAPI version in the project was not compared against 0.163.2 here; the notes' transitive list should be checked for it.

## 8. Claude Code CLI and Claude Agent SDK for Python

### Takeaway
All six listed CVE ids exist in the `anthropics/claude-code` advisories with the fixed versions below, and 2.1.260 is the highest fixed version among them, so the floor is confirmed. Latest CLI is 2.1.352; SDK 0.2.199 bundles 2.1.352.

### Cited Findings

| Claim | Status | Primary source | Pin today |
|---|---|---|---|
| CVE-2025-59536 | CONFIRMED, high, fixed 1.0.111 (command execution before the trust dialog) | [GHSA-4fgq-fpq9-mr3g](https://github.com/anthropics/claude-code/security/advisories/GHSA-4fgq-fpq9-mr3g) | see last rows |
| CVE-2026-21852 | CONFIRMED, medium, fixed 2.0.65 (data leak via repo-controlled environment configuration) | [GHSA-jh7p-qr78-84p7](https://github.com/anthropics/claude-code/security/advisories/GHSA-jh7p-qr78-84p7) | |
| CVE-2026-33068 | CONFIRMED, high, fixed 2.1.53 (trust dialog bypass via repo settings file) | [GHSA-mmgp-wc2j-qcv7](https://github.com/anthropics/claude-code/security/advisories/GHSA-mmgp-wc2j-qcv7) | |
| CVE-2026-40068 | CONFIRMED, high, affects 2.1.63 up to before 2.1.84, fixed 2.1.84 (trust dialog bypass via git worktree spoofing) | [GHSA-q5hj-mxqh-vv77](https://github.com/anthropics/claude-code/security/advisories/GHSA-q5hj-mxqh-vv77) | |
| CVE-2026-25725 | CONFIRMED, high, fixed 2.1.2 (sandbox escape via settings.json injection) | [GHSA-ff64-7w26-62rf](https://github.com/anthropics/claude-code/security/advisories/GHSA-ff64-7w26-62rf) | |
| CVE-2026-86063 | CONFIRMED, high, published 2026-10-09, fixed 2.1.179 (plugin commit SHA pin bypass). cve.org record exists, published 2026-10-13 | [GHSA-pq7j-f95f-qfcv](https://github.com/anthropics/claude-code/security/advisories/GHSA-pq7j-f95f-qfcv), [cve.org record](https://cveawg.mitre.org/api/cve/CVE-2026-86063) | |
| Version floor 2.1.260 | CONFIRMED as the highest CLI fixed version in the repo's advisories: CVE-2026-103012 (low, 2026-09-29, affects 2.0.68 up to before 2.1.260). Next highest: CVE-2026-88968 (high, 2026-10-26, TOCTOU in Edit tool, fixed 2.1.251); CVE-2026-86063 (2.1.179); CVE-2026-55607 and CVE-2026-54316 (2.1.163); CVE-2026-103435 (high, fixed 2.1.129); CVE-2026-46406 (2.1.128) | [claude-code advisories](https://github.com/anthropics/claude-code/security/advisories) | minimum **2.1.260** |
| Latest CLI | 2.1.352, 2026-12-17 | [claude-code releases](https://github.com/anthropics/claude-code/releases) | **2.1.352** |
| Latest Agent SDK for Python and bundled CLI | 0.2.199, 2026-12-17 (PyPI and GitHub). `_cli_version.py` on the default branch reads `__cli_version__ = "2.1.352"` | [PyPI claude-agent-sdk](https://pypi.org/project/claude-agent-sdk/), [_cli_version.py](https://github.com/anthropics/claude-agent-sdk-python/blob/main/src/claude_agent_sdk/_cli_version.py) | **0.2.199** |

- The same advisory list also carries Claude Desktop issues with a different version scheme (for example fixed 1.15962.0, 1.8089.0, 1.4304.0); these are not CLI versions. — [claude-code advisories](https://github.com/anthropics/claude-code/security/advisories)

### Gaps
- The bundled-CLI value was read from the default branch, not from the v0.2.199 tag; they were published the same day, but confirm at the tag before pinning.

## 9. Debian base and Docker Hardened Images

### Takeaway
Bookworm's move to LTS on 2026-06-11 is confirmed; stable is Debian 13 "trixie" (13.8). `python:3.x-slim-trixie` tags exist and are current. Docker Hardened Images are free under Apache 2.0 since 17 December 2025 but need a free Docker account login; a free Python image is confirmed, a free PostgreSQL 17 image is not.

### Cited Findings

| Claim | Status | Primary source | Pin today |
|---|---|---|---|
| Bookworm moved to LTS on 2026-06-11, LTS to 2028-06-30 | CONFIRMED; LTS "takes over security maintenance ... once the Debian Security team stops its work" | [Debian wiki LTS](https://wiki.debian.org/LTS) | |
| Current stable | Debian 13 "trixie"; "its latest update, version 13.8, was released on November 21st, 2026"; bookworm is "Current oldstable release, under LTS support" | [Debian releases](https://www.debian.org/releases/) | trixie |
| `python:3.x-slim-trixie` is the right base | CONFIRMED that the tags exist and are fresh: `3.12.16-slim-trixie` (pushed 2026-11-28), `3.13.18-slim-trixie` (2026-11-28), `3.14.11-slim-trixie` (2026-12-11), `3.15-slim-trixie` (2026-12-11) | [Docker Hub python tags](https://hub.docker.com/_/python/tags) | `python:3.12.16-slim-trixie` if staying on 3.12, by digest |
| DHI free, Apache 2.0, announced December 2025 | CONFIRMED. Posted 2025-12-17: "making DHI freely available and open source"; "backed by an Apache 2.0 license"; "over 1,000 images and helm charts"; Debian and Alpine based. Docs: "DHI's core features are free to use, share, and build on under Apache 2.0." | [Docker blog](https://www.docker.com/blog/docker-hardened-images-for-every-developer/), [DHI docs](https://docs.docker.com/dhi/) | |
| What is paid | Select: FIPS/STIG variants, 7-day SLA for critical and high CVEs, up to 5 customisations. Enterprise: unlimited customisation, Hardened System Packages repository, "full catalog access", optional Extended Lifecycle Support (+5 years) | [DHI docs](https://docs.docker.com/dhi/) | |
| Hardened Python image without payment | CONFIRMED: the community quickstart pulls `dhi.io/python:3.13` after `docker login dhi.io` with a free Docker account. Anonymous access to `https://dhi.io/v2/` returned HTTP 401 | [DHI get started](https://docs.docker.com/dhi/get-started/) | |
| Hardened PostgreSQL image without payment | UNCONFIRMED. A catalogue page exists (Debian 13 based, shows "PostgreSQL 18.x (fips, dev)"), but the page does not state that it is in the free community tier or that a 17.x tag exists | [DHI catalogue: postgres](https://hub.docker.com/hardened-images/catalog/dhi/postgres) | |

- Python release lines (cross-check only): 3.12.16 (2026-10-25, supported to 2028-10-31), 3.13.18, 3.14.11 (2026-12-08), 3.15.3 (2026-12-08). — [endoflife.date python](https://endoflife.date/api/python.json)

### Inferences
- Because "full catalog access" is listed as an Enterprise feature, the notes' statement that hardened Python, Node and PostgreSQL are all free should be narrowed to "Python confirmed; PostgreSQL to be tested with a logged-in pull of `dhi.io/postgres:17`".
- The free tier has no patch SLA, so it reduces CVE count but is not a guaranteed remediation channel.

### Gaps
- No logged-in pull was attempted, so the free availability of `dhi.io/postgres` and `dhi.io/node` is untested.

## 10. Playwright / Chromium

### Takeaway
Latest Playwright is 1.66.1 (released today). Playwright's Docker documentation does not present running without the Chromium sandbox as the practice for untrusted content: it recommends a separate user plus a seccomp profile so the sandbox stays on.

### Cited Findings

| Claim | Status | Primary source | Pin today |
|---|---|---|---|
| Latest stable Playwright | 1.66.1 on GitHub, 2026-12-18 (1.66.0 on 2026-12-10). Python package on PyPI: 1.66.0, 2026-12-10. Docs reference image `mcr.microsoft.com/playwright:v1.66.0-noble` | [Playwright releases](https://github.com/microsoft/playwright/releases), [PyPI playwright](https://pypi.org/project/playwright/), [Playwright Docker docs](https://playwright.dev/docs/docker) | **1.66.1** (or 1.66.0 for Python) |
| `--no-sandbox` inside a container is the documented practice | CORRECTED. The docs say the image runs as root by default, which "will disable the Chromium sandbox which is not available with root"; for trusted code "the root user may be fine"; for untrusted sites "it's recommended to use a separate user for launching the browsers" together with `seccomp_profile.json`, which "is needed to run Chromium with sandbox". Also: "It is not recommended to use this Docker image to visit untrusted websites." | [Playwright Docker docs](https://playwright.dev/docs/docker) | |

### Inferences
- For agent-written pages, the documented safer setup is a non-root user, the Playwright seccomp profile (which permits user namespaces) and the Chromium sandbox left on. That profile conflicts with a strict custom seccomp profile and may not work under gVisor; this needs a test, not an assumption.

### Gaps
- No gVisor or Chromium project document was found or checked on running Chromium with or without its sandbox under gVisor.

## 11. LiteLLM incidents

### Takeaway
Both malicious-release incidents and CVE-2026-42208 are confirmed. New today: five critical/high proxy advisories published 16-18 December 2026 make the notes' ">= 1.84.0" floor obsolete; the fixed releases are 1.108.33 / 1.112.9 / 1.113.7 / 1.114.1.

### Cited Findings

| Claim | Status | Primary source | Pin today |
|---|---|---|---|
| Malicious PyPI 1.82.7 and 1.82.8, 24 March 2026 | CONFIRMED. Project issue opened 2026-03-24: "Compromised packages have been deleted (v1.82.7, v1.82.8)", "Compromise came from trivvy security scan dependency", proxy Docker image users "were not impacted". PyPI no longer lists either version; 1.82.6 dates from 2026-03-22. PyPA advisory PYSEC-2026-2 / MAL-2026-2144 published 2026-03-24 | [litellm issue 24518](https://github.com/BerriAI/litellm/issues/24518), [PyPI litellm JSON](https://pypi.org/pypi/litellm/json), [OSV MAL-2026-2144](https://api.osv.dev/v1/vulns/MAL-2026-2144) | |
| Malicious 1.107.0, 21 October 2026 | CONFIRMED. MAL-2026-2144 now lists 1.82.7, 1.82.8 and 1.107.0: uploaded "on 2026-10-21 between 11:39 and 11:40 UTC", credential stealer plus remote code backdoor in every wheel (`cook.pth`, `cook.py`), not present in the git tag. Issue in the project tracker (opened 12:06Z by an outside reporter): all 7 wheels affected, PyPI removal noted at 13:23Z, pin 1.106.2. PyPI no longer lists 1.107.0; 1.106.2 uploaded 2026-10-21 10:44 UTC | [OSV MAL-2026-2144](https://api.osv.dev/v1/vulns/MAL-2026-2144), [litellm issue 47826](https://github.com/BerriAI/litellm/issues/47826), [PyPI litellm JSON](https://pypi.org/pypi/litellm/json) | |
| Docker tags malicious "until about 14:20 UTC" | UNCONFIRMED. The issue's status line records Docker tags as still infected at 13:23Z and yanked as of 17:13Z; no maintainer timestamp was found | [litellm issue 47826](https://github.com/BerriAI/litellm/issues/47826) | |
| CVE-2026-42208 fixed in 1.83.7 | CONFIRMED (critical, published 2026-04-20, SQL injection in proxy API key verification, affects 1.81.16 up to before 1.83.7, unauthenticated). In CISA KEV, added 2026-05-08 | [GHSA-r75f-5x8p-qvmc](https://github.com/BerriAI/litellm/security/advisories/GHSA-r75f-5x8p-qvmc), [CISA KEV feed](https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json) | |
| New advisories, 16-18 December 2026 | NEW. Critical: GHSA-pr9m-xfj5-j534 (unauthenticated proxy_admin takeover; fixed 1.108.21 / 1.111.1), GHSA-6g5v-v6mm-qqfv (Content-Type case bypass). High: GHSA-w3rf-r5cc-8jcg, GHSA-9wxp-g93x-vmcv, GHSA-p8hg-wgxh-3m7x (all fixed 1.108.33 / 1.112.9 / 1.113.7 / 1.114.1), plus three on 2026-12-16 fixed in 1.108.32 / 1.114.0 | [litellm advisories](https://github.com/BerriAI/litellm/security/advisories) | **1.114.1** (2026-12-18) if it is ever used |

- CISA KEV also lists LiteLLM CVE-2026-42271 (added 2026-06-08), CVE-2026-59822 (2026-09-02) and CVE-2026-40217 (2026-11-18). — [CISA KEV feed](https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json)

### Inferences
- Four KEV entries and two supply-chain compromises in one year support the notes' choice not to depend on this package; if it is used, the "never install" list is 1.82.7, 1.82.8, 1.107.0 and the floor is 1.114.1, not 1.84.0.

### Gaps
- The maintainers' own post-incident report for October (root cause "lookalike repo" is the reporter's statement in the issue) was not retrieved; the March blog page timed out.

## 12. Trivy compromise (CVE-2026-33634)

### Takeaway
Confirmed from the project advisory: malicious v0.69.4 on 19 March 2026 and malicious Docker Hub images v0.69.5 and v0.69.6 on 22 March 2026; in CISA KEV since 2026-03-26.

### Cited Findings

| Claim | Status | Primary source | Pin today |
|---|---|---|---|
| CVE-2026-33634, dates and affected versions | CONFIRMED (critical, published 2026-03-21). "On March 19, 2026, a threat actor used compromised credentials to publish a malicious Trivy v0.69.4 release, force-push 76 of 77 version tags in `aquasecurity/trivy-action` ... and replace all 7 tags in `aquasecurity/setup-trivy`". "On March 22, 2026 ... malicious Trivy v0.69.5 and v0.69.6 DockerHub images." | [GHSA-69fq-xp46-6x23](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23) | |
| Exposure windows (UTC) | trivy v0.69.4: 2026-03-19 18:22 to about 21:42; trivy-action: 2026-03-19 about 17:43 to 2026-03-20 about 05:40; setup-trivy: 2026-03-19 about 17:43 to about 21:44; Docker Hub v0.69.5 / v0.69.6: 2026-03-22 15:43 to 2026-03-23 about 01:40 | [GHSA-69fq-xp46-6x23](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23) | |
| Safe references | trivy v0.69.3 or earlier, images pulled by digest, source builds; trivy-action 0.35.0 (earlier tags 0.0.1 to 0.34.2 were hijacked); setup-trivy 0.2.6 or SHA pinning | [GHSA-69fq-xp46-6x23](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23) | |
| In CISA KEV | CONFIRMED: Aquasecurity Trivy, added 2026-03-26, due 2026-04-09 | [CISA KEV feed](https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json) | |
| Later Trivy advisories | CVE-2026-54448 (medium, fixed 0.71.0), CVE-2026-55092 (high, path traversal via crafted vulnerability database, fixed 0.71.1), CVE-2026-63328 (medium, fixed 0.72.0) | [Trivy advisories](https://github.com/aquasecurity/trivy/security/advisories) | Trivy >= 0.72.0, actions pinned by commit SHA |

### Gaps
- The current latest Trivy release was not looked up; 0.72.0 is the advisory floor only.

## Summary of pins (as of 2026-12-18)

| Component | Pin | Released | Minimum from advisories |
|---|---|---|---|
| runc | 1.6.1 (or 1.5.4) | 2026-12-18 | 1.4.5 / 1.5.4 / 1.6.1; 1.3.x and older unsupported |
| containerd | 2.4.3 (or 2.3.8; LTS 2.0.14) | 2026-12-03 | 2.0.14 / 2.3.7 / 2.4.2; 1.7, 2.1, 2.2 end of life |
| Docker Engine | 29.10.2 | 2026-12-10 | 29.10.1; 28.x unmaintained |
| gVisor | release-20261214.0 | 2026-12-16 | release-20261130.0, with a DirectFS bypass possibly open |
| Kata Containers | 4.4.0 | 2026-11-17 | 4.4.0 |
| PostgreSQL 17 | 17.12 | date not verified in a primary source | 17.12 |
| uv | 0.14.0 (or 0.13.17) | 2026-12-17 | 0.13.10 |
| Starlette / FastAPI | 1.10.0 / 0.168.3 | 2026-10-24 / 2026-12-17 | 1.3.1 / 0.163.2 |
| Claude Code CLI | 2.1.352 | 2026-12-17 | 2.1.260 |
| Claude Agent SDK (Python) | 0.2.199 (bundles CLI 2.1.352) | 2026-12-17 | n/a |
| Debian base | trixie (13.8); `python:3.12.16-slim-trixie` | 2026-11-21 / 2026-11-28 | off bookworm (LTS since 2026-06-11) |
| Playwright | 1.66.1 (Python package 1.66.0) | 2026-12-18 / 2026-12-10 | n/a |
| LiteLLM (if used) | 1.114.1 | 2026-12-18 | 1.108.33 / 1.112.9 / 1.113.7 / 1.114.1; never 1.82.7, 1.82.8, 1.107.0 |
| Trivy (if used) | >= 0.72.0, actions by SHA | not checked | 0.72.0; never 0.69.4 to 0.69.6 |
