# Safely customising a headless Claude Agent SDK coding agent (skills and other extensions) under reviewer approval — state as of 18 Dec 2026

Research date: 18 Dec 2026. Official docs were read live on that date (code.claude.com, platform.claude.com, support.claude.com). Version numbers quoted are those the docs or GitHub advisories state. Where a finding comes only from a search-result summary and the page was not opened, it is marked "(search summary, page not opened)".

---

## 1. Agent Skills: format, and how the Agent SDK discovers and loads them

### Takeaway
A skill is a directory with a `SKILL.md` (YAML frontmatter + Markdown) plus optional reference files and scripts; only name/description are in context until the skill is invoked. In the SDK, skills are filesystem-only (no programmatic registration): they load from `.claude/skills` via `setting_sources`, or from a local plugin directory via the `plugins` option, and are gated by the newer `skills` option plus the `Skill` tool being in any explicit `tools` list.

### Cited Findings

**Format and progressive disclosure**
- "Agent Skills extend Claude with specialized capabilities that Claude invokes when relevant. Skills are packaged as `SKILL.md` files containing instructions, descriptions, and optional supporting resources." — [Agent SDK: skills](https://code.claude.com/docs/en/agent-sdk/skills)
- Spec-level frontmatter: `name` max 64 chars, lowercase letters/numbers/hyphens only, no XML tags, cannot contain reserved words `anthropic`, `claude`; `description` non-empty, max 1,024 chars, no XML tags. — [Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- Progressive disclosure: "At startup, only the metadata (name and description) from all Skills is pre-loaded. Claude reads `SKILL.md` only when the Skill becomes relevant, and reads additional files only as needed." Scripts "can be run through bash without loading their full contents into context. Only the script's output consumes tokens." — [best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- "Keep the `SKILL.md` body under 500 lines"; keep references one level deep from SKILL.md; reference files >100 lines should have a table of contents. — [best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- Claude Code frontmatter (all optional, only `description` recommended; unknown keys ignored silently): `name`, `description`, `when_to_use`, `argument-hint`, `arguments`, `disable-model-invocation`, `user-invocable`, `allowed-tools`, `disallowed-tools`, `model`, `effort` (`low|medium|high|xhigh|max`), `context: fork`, `agent`, `background`, `hooks`, `paths`, `shell`, `metadata`, `license`, `compatibility`. — [Claude Code skills](https://code.claude.com/docs/en/skills)
- Outside Claude Code (claude.ai uploads, Skills API, `package_skill.py`) only six keys are allowed: `name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`; any other key is a hard error. — [Claude Code skills](https://code.claude.com/docs/en/skills)
- Parsing quirks relevant to validation: if the opening `---` is not the first line the whole file is treated as content; if YAML does not parse, the skill loads with no fields set. — [Claude Code skills](https://code.claude.com/docs/en/skills)
- Dynamic context injection: "The `` !`<command>` `` syntax runs shell commands before the skill content is sent to Claude. The command output replaces the placeholder." Also a fenced ` ```! ` multi-line form. Can be disabled with `"disableSkillShellExecution": true`, which replaces commands with `[shell command execution disabled by policy]`. — [Claude Code skills](https://code.claude.com/docs/en/skills)
- `allowed-tools` = "Tools Claude can temporarily use without asking permission once this skill is invoked"; a skill can pre-approve its own script, e.g. `allowed-tools: Bash("${CLAUDE_SKILL_DIR}/scripts/render.sh" *)`. — [Claude Code skills](https://code.claude.com/docs/en/skills)
- Locations and precedence: enterprise (managed settings dir `.claude/skills/`), personal `~/.claude/skills/`, project `.claude/skills/`, nested `<subdir>/.claude/skills/` (loads on demand), `--add-dir` directories, plugin `<plugin>/skills/<name>/SKILL.md` (namespaced `plugin-name:skill-name`), claude.ai account skills. Same-name precedence: "Enterprise over personal, and personal over project." — [Claude Code skills](https://code.claude.com/docs/en/skills)
- Live reload: "Claude Code watches skill directories for file changes". — [Claude Code skills](https://code.claude.com/docs/en/skills)

**SDK loading (quotes)**
- "Loaded from filesystem: the SDK loads skills from the filesystem locations governed by `settingSources` (TypeScript) or `setting_sources` (Python)". "Unlike subagents ... you create skills as files on disk. The SDK doesn't provide a programmatic API for registering them." — [Agent SDK: skills](https://code.claude.com/docs/en/agent-sdk/skills)
- "With default `query()` options, the SDK loads user and project sources, so skills in `~/.claude/skills/`, `<cwd>/.claude/skills/`, and `.claude/skills/` in any parent directory of `<cwd>` up to the repository root are available. The project source also covers `<dir>/.claude/skills/` in each directory you pass through ... `add_dirs` (Python) ... If you set `settingSources` explicitly, include `'project'` to keep project and added-directory skills and `'user'` to keep your personal skills, or use the `plugins` option to load skills from a specific path." — [Agent SDK: skills](https://code.claude.com/docs/en/agent-sdk/skills)
- `skills` option: "discovered skills are enabled by default. Pass a list of skill names, `\"all\"`, or `[]` to control which skills Claude can invoke." "When you set `skills`, the SDK adds the skills you enable to `allowedTools` automatically. If you also pass an explicit `tools` list, include `\"Skill\"` in that list so Claude can invoke skills." — [Agent SDK: skills](https://code.claude.com/docs/en/agent-sdk/skills)
- Limits of the allowlist: "The model doesn't see unlisted skills and the Skill tool rejects them, while their files remain on disk and stay reachable through Read and Bash. Restricting the list doesn't restrict subagents or dispatch by name." Sending `/<name>` in the prompt "runs a user-invocable skill even when your `skills` list omits it." — [Agent SDK: skills](https://code.claude.com/docs/en/agent-sdk/skills)
- Verification hook for the platform: the `system`/`init` message carries `skills`, `slash_commands`, `plugins` (and `plugin_errors`) so the harness can assert exactly what loaded. — [Agent SDK: skills](https://code.claude.com/docs/en/agent-sdk/skills); [Agent SDK: plugins](https://code.claude.com/docs/en/agent-sdk/plugins)
- Plugin skills are listed in `skills` as `plugin:skill`; exact names only, wildcards rejected (Python SDK raises `ValueError`; check added in Python Agent SDK 0.2.129 / TypeScript 0.3.221). — [Agent SDK: skills](https://code.claude.com/docs/en/agent-sdk/skills)
- In SDK sessions, a project/personal skill's `allowed-tools` frontmatter pre-approves tools; "If your organization sets `allowManagedPermissionRulesOnly` in managed settings, Claude Code ignores both" (frontmatter and `allowed_tools`). — [Agent SDK: skills](https://code.claude.com/docs/en/agent-sdk/skills)

**What changed in 2026 (version notes from the docs)**
- v2.1.252 `/skill-doctor` introduced; v2.1.260 deny rules block nested and alias skill forms; v2.1.269 `claude plugin eval` generally available; v2.1.273 terminal sessions sync claude.ai skills; v2.1.282 `allowManagedPermissionRulesOnly` ignores project/personal `allowed-tools`; v2.1.309 prefixed names for same-named skills in added directories; v2.1.331 MCP-provided skills supported. — [Claude Code skills](https://code.claude.com/docs/en/skills); [plugin eval CLI reference (via docs search)](https://code.claude.com/docs/en/plugins/cli-reference#plugin-eval-init)
- `.claude/commands/*.md` is now "an older artifact form with the same behavior"; "Skills are their recommended successor". — [Agent SDK: skills](https://code.claude.com/docs/en/agent-sdk/skills)
- The SDK `skills` option (list / `"all"` / `[]`) is the current control; the older pattern of only adding `"Skill"` to `allowed_tools` is no longer the whole story. — [Agent SDK: skills](https://code.claude.com/docs/en/agent-sdk/skills)

### Inferences
- The platform's current harness (`tools=[Read, Write, Edit, Glob, Grep, Bash]`, no `Skill`) means no skill can be model-invoked today even if one is on disk; enabling skills requires adding `"Skill"` to the tool list and setting `skills=[exact approved names]`.
- The cleanest delivery vehicle for approved optimisations is one or more **local plugin directories** passed via `plugins=[{"type":"local","path":...}]`: a plugin can carry skills, commands, agents, hooks and MCP config in one versionable folder, is namespaced, and does not require the `project` setting source.
- Because skill files "stay reachable through Read and Bash" even when not allowlisted, the `skills` allowlist is a visibility control, not a security boundary; the boundary must be what is physically present in the sandbox.

### Gaps
- The agentskills.io specification page and anthropics/skills repo were not opened directly; spec limits above are taken from Anthropic's best-practices page.
- Exact Claude Code / SDK version that introduced the `skills` option was not found.

---

## 2. Other levers and how each is configured in a headless SDK run

### Takeaway
Every lever the owner listed exists and maps to a `ClaudeAgentOptions` field or a file loaded through `setting_sources`; the important distinction is **harness-supplied (programmatic, trusted)** versus **filesystem-supplied from the working directory (repo-controlled)**. Managed settings sit above everything and are read regardless of `setting_sources`.

### Cited Findings

**`setting_sources` semantics**
- "When you omit `settingSources`, `query()` reads the same filesystem settings as the Claude Code CLI: user, project, and local settings, CLAUDE.md files, and `.claude/` skills, agents, and commands. To run without these, pass `settingSources: []`. Inputs such as managed policy settings and the global `~/.claude.json` config are still read." Omitting it "is equivalent to `[\"user\", \"project\", \"local\"]`." — [Use Claude Code features in the SDK](https://code.claude.com/docs/en/agent-sdk/claude-code-features)
- `"project"` loads: "Project `settings.json` and hooks; project CLAUDE.md and `.claude/rules/*.md`; project skills, commands, and subagents" — settings from `<cwd>/.claude/` (no parent fallback), CLAUDE.md/rules from cwd and parents, skills/commands/agents from cwd up to repo root and from `add_dirs`. — [same page](https://code.claude.com/docs/en/agent-sdk/claude-code-features)
- Read regardless of `setting_sources`: managed policy settings; `~/.claude.json`; auto memory at `~/.claude/projects/<project>/memory/` (disable with `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`); claude.ai MCP connectors when logged in with claude.ai (suppress with `strictMcpConfig: true`). — [same page](https://code.claude.com/docs/en/agent-sdk/claude-code-features)
- Official warning: "Do not rely on default `query()` options for multi-tenant isolation... For multi-tenant deployments, run each tenant in its own filesystem and set `settingSources: []` plus `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` in `env`." — [same page](https://code.claude.com/docs/en/agent-sdk/claude-code-features)

**CLAUDE.md / rules / memory**
- Loaded only via setting sources (project: `<cwd>/CLAUDE.md` or `<cwd>/.claude/CLAUDE.md`, `.claude/rules/*.md`, parent-dir CLAUDE.md at start, child-dir CLAUDE.md on demand). "All levels are additive... There is no hard precedence rule between levels; if instructions conflict, the outcome depends on how Claude interprets them." Alternative: "You can also inject context directly via `systemPrompt` without using CLAUDE.md files." — [Use Claude Code features in the SDK](https://code.claude.com/docs/en/agent-sdk/claude-code-features)

**Subagents**
- Three sources: programmatic `agents={name: AgentDefinition}` ("recommended for SDK applications"), filesystem `.claude/agents/*.md`, and the built-in `general-purpose`. "Programmatically defined agents take precedence over filesystem-based agents with the same name." Invoked through the `Agent` tool (appears as `Task` in the init tools list). — [Subagents in the SDK](https://code.claude.com/docs/en/agent-sdk/subagents)
- `AgentDefinition` fields: `description`, `prompt` (required); `tools`, `disallowedTools`, `model` (alias, full ID or `inherit`), `skills` (preload, first 32 names), `memory`, `mcpServers`, `maxTurns`, `background`, `effort` (`low|medium|high|xhigh|max|number`), `permissionMode`. — [Subagents in the SDK](https://code.claude.com/docs/en/agent-sdk/subagents)
- Subagents can nest; caps: `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH` (default 3), `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` (default at least 20), `max_budget_usd`. Requires Python SDK v0.2.127+ / Claude Code v2.1.219+. Built-in agents removable with `CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS=1`; forks blockable with `disallowed_tools=["Agent(fork)"]`. — [Subagents in the SDK](https://code.claude.com/docs/en/agent-sdk/subagents)
- With the `claude_code` preset and Opus 5, "Claude Code adds a line to its system prompt telling Claude not to call the Agent tool unless it's asked to." — [Subagents in the SDK](https://code.claude.com/docs/en/agent-sdk/subagents)

**Hooks**
- Two kinds that "run side by side": filesystem hooks ("shell commands defined in `settings.json`, loaded when `settingSources` includes the relevant source") and programmatic callbacks passed to `query()` that "run in your application process". Filesystem hook types: `command`, `http`, `mcp_tool`, `prompt`, `agent`; both kinds also fire inside subagents. — [Use Claude Code features in the SDK](https://code.claude.com/docs/en/agent-sdk/claude-code-features)
- Python SDK callback events: PreToolUse, PostToolUse, PostToolUseFailure, Stop, SubagentStart, SubagentStop, PreCompact, PermissionRequest, Notification. TypeScript-only: PostToolBatch, StopFailure, SessionStart, SessionEnd, Setup, TeammateIdle, ConfigChange, WorktreeCreate/Remove. "When multiple `PreToolUse` hooks return different decisions, `deny` takes priority over `defer`, which takes priority over `ask`, which takes priority over `allow`." — [Agent SDK: hooks](https://code.claude.com/docs/en/agent-sdk/hooks)
- Hook locations also include plugin `hooks/hooks.json`, skill frontmatter and subagent frontmatter; "Hook entries merge across settings levels rather than replacing each other". — [Hooks reference (via docs search)](https://code.claude.com/docs/en/hooks#hook-locations)

**Slash commands**
- Send `/<name>` as the prompt; the init message's `slash_commands` lists built-ins, bundled skills (e.g. `code-review`, `verify`), your skills and `.claude/commands/` files. — [Agent SDK: skills](https://code.claude.com/docs/en/agent-sdk/skills)

**Plugins and marketplaces**
- SDK: `plugins=[{"type": "local", "path": ...}]`; "The `type` field must be `\"local\"`, the only value the SDK accepts." "To use a plugin distributed through a marketplace or remote repository, download it first and provide the local directory path." A plugin can hold `skills/`, `commands/`, `agents/`, `hooks/hooks.json`, `.mcp.json`, optional `.claude-plugin/plugin.json`. A nonexistent path is silently skipped — check the init `plugins` list and `plugin_errors`. — [Plugins in the SDK](https://code.claude.com/docs/en/agent-sdk/plugins)
- `plugin.json` supports `version` ("Setting it keeps users on that version until you change it"), `license`, `dependencies`, `network.hosts` (declarative only: "The field doesn't allow or block any host", v2.1.328+), `outputStyles`, `mcpServers`, `hooks`, `experimental.evals`. — [Plugin manifest reference (via docs search)](https://code.claude.com/docs/en/plugins/manifest-reference#fields)
- `claude plugin details <name>` reports component inventory, hook commands and projected always-on / on-invoke token cost; `claude plugin validate` checks syntax/schema. — [Measure what a plugin costs (via docs search)](https://code.claude.com/docs/en/plugins/measure#measure-what-a-plugin-costs)

**Model, effort, thinking, budget**
- `ClaudeAgentOptions`: `model`, `fallback_model`, `effort` (`low|medium|high|xhigh|max`), `thinking` (`{"type":"adaptive"}` / `enabled` with `budget_tokens` / `disabled`; `max_thinking_tokens` deprecated), `max_turns`, `max_budget_usd` (client-side estimate, "can overshoot"). — [Python SDK reference](https://code.claude.com/docs/en/agent-sdk/python)
- Settings keys `model`, `effortLevel`, `availableModels`, `maxEffortLevel` exist; "`maxEffortLevel`: A lower cap from any scope ... the lowest cap applies" (v2.1.267+). — [Settings files and precedence](https://code.claude.com/docs/en/settings)

**Permissions**
- `tools` = which tools exist; `allowed_tools` = "Tools auto-approved without prompting... Does not restrict Claude to these tools"; `disallowed_tools` bare name removes the tool, scoped rule (`Bash(rm *)`) denies "in every permission mode, including `bypassPermissions`"; `permission_mode` values `default`, `acceptEdits`, `plan`, `dontAsk` ("denies calls that would otherwise prompt"), `bypassPermissions`, `auto`; `strict_mcp_config=True` "uses only the servers in `mcp_servers` and ignores project `.mcp.json`, user settings, plugin servers, and claude.ai connectors". — [Python SDK reference](https://code.claude.com/docs/en/agent-sdk/python)

**Managed / enterprise policy**
- Precedence, highest first: managed settings, command line (`--settings`), project local, shared project, user. "Nothing in your own settings files or `--settings` overrides a managed key." List keys such as `permissions.allow` merge across files. — [Settings files and precedence](https://code.claude.com/docs/en/settings)
- Managed-only keys (ignored in user/project files) include `allowManagedHooksOnly`, `allowManagedMcpServersOnly`, `allowManagedPermissionRulesOnly`, `strictKnownMarketplaces`, `blockedMarketplaces`, `strictPluginOnlyCustomization`, `disableSideloadFlags` (rejects `--plugin-dir`, `--plugin-url`, `--agents`, `--mcp-config`; v2.1.193+), `disableCommandPluginSources`. — [Managed settings: keys only a managed source can set (via docs search)](https://code.claude.com/docs/en/managed-settings#keys-only-a-managed-source-can-set)
- `strictPluginOnlyCustomization`: "Block skills, agents, hooks, and MCP servers from user and project sources." Value `true` or an array from `"skills"`, `"agents"`, `"hooks"`, `"mcp"`. — [Settings reference (via docs search)](https://code.claude.com/docs/en/settings-reference#strictpluginonlycustomization)
- `allowManagedHooksOnly`: "Your user, project, local, and plugin hooks are blocked. Hooks from plugins force-enabled in managed settings `enabledPlugins` are exempt". — [Hooks reference (via docs search)](https://code.claude.com/docs/en/hooks#hook-locations)
- A self-hosted runner "also reads the managed settings file in its runner image". The Linux system directory is referred to as `/etc/claude-code`. — [Settings files and precedence](https://code.claude.com/docs/en/settings); [managed settings (via docs search)](https://code.claude.com/docs/en/managed-settings#keys-only-a-managed-source-can-set)
- Some keys never take effect from a repository file: `permissions.defaultMode` values `auto` and `bypassPermissions` "don't take effect from project or local settings" ("Before v2.1.257, `bypassPermissions` took effect from any file"). — [Settings files and precedence](https://code.claude.com/docs/en/settings)

**Output styles**
- Output styles exist as a plugin component (`outputStyles` in `plugin.json`, default `output-styles/` directory) and as a setting saved by `/config`. — [Plugin manifest reference (via docs search)](https://code.claude.com/docs/en/plugins/manifest-reference#fields); [Settings](https://code.claude.com/docs/en/settings)

### Inferences
- Mapping of each proposed "optimisation" type to the safest injection path for this platform:
  - Instructions: store as approved text and inject through `system_prompt` append (or an approved plugin skill); do not depend on repo CLAUDE.md for platform-governed instructions.
  - Skills / slash commands: approved local plugin directory + `skills=[...]` exact allowlist + `"Skill"` in `tools`.
  - Subagents: build `AgentDefinition` objects in the harness from approved records (programmatic beats filesystem on name clash), add `"Agent"` to tools, set spawn-depth/concurrency env caps and `max_budget_usd`.
  - Hooks: prefer programmatic callbacks owned by the platform; treat developer-proposed shell hooks as the highest-risk class (see section 3).
  - MCP tools: `mcp_servers` built by the harness + `strict_mcp_config=True`.
  - Model/effort: plain option values validated against the level's allowed set; no file needed.
- The org -> business unit -> project -> member "only narrow" rule maps naturally onto: allowed model list, max effort, max budget/turns, tool list, MCP server list and skill allowlist — each child level takes the intersection (or lower cap) of its parent; `maxEffortLevel` "lowest cap applies" is the same pattern in Claude Code itself.

### Gaps
- Whether the Python SDK exposes a `managed_settings` option was not confirmed (the Python reference table read did not list one; the settings page mentions an SDK `managedSettings` option for embedding hosts).
- Whether `strictPluginOnlyCustomization` / `allowManagedHooksOnly` in a managed-settings file also block SDK `plugins=[local]` entries and programmatic hook callbacks was not confirmed; needs a direct test in the sandbox image.
- Exact Linux file path (`/etc/claude-code/managed-settings.json`) was inferred from the `/etc/claude-code` reference; verify on the managed-settings page.

---

## 3. Security: documented attacks, CVEs, and the risk of the repo's own `.claude/` directory

### Takeaway
In an SDK run there is **no trust dialog**: with `setting_sources=["project"]` the repo's `.claude/settings.json`, its `SessionStart` hooks and `.mcp.json` servers load automatically, and settings/skills are hot-reloaded mid-session — so a repo, or an earlier agent PR, can plant code that runs in later tasks. The platform should stop loading project settings from the repo and mount only platform-approved, content-hashed bundles read-only.

### Cited Findings

**Official statement of the exact risk**
- "When your application passes a directory in the `cwd` option, such as a repository a user picked or cloned, the session loads project configuration from that directory with no trust dialog." Warning: "If you omit the `settingSources` option or include `\"project\"` or `\"local\"` in it, a session can run commands from the working directory when it starts: `\"project\"`: the session loads `.claude/settings.json`, runs its `SessionStart` hooks, and can start the MCP servers in `.mcp.json`". — [Securely deploying AI agents](https://code.claude.com/docs/en/agent-sdk/secure-deployment)
- "To skip the directory's settings, hooks, and `.mcp.json` servers, pass `settingSources: [\"user\"]` ... To also skip the account's user-level hooks and MCP servers, pass `settingSources: []`." But: "Claude can still act in the directory, read its files, and be influenced by what they say. When a directory's contents are untrusted, also apply isolation technologies." — [same page](https://code.claude.com/docs/en/agent-sdk/secure-deployment)
- Hot reload: "Claude Code watches your settings files and reloads them when they change, so it applies most edits to the running session without a restart, including edits to `permissions`, `hooks`, and credential helpers such as `apiKeyHelper`. Claude Code also loads a settings file you create mid-session... For the project's `.claude/` folder, it loads the file even when you create the folder in the same session." — [Settings files and precedence](https://code.claude.com/docs/en/settings)
- Prompt injection is acknowledged as inherent: "if a repository's README contains unusual instructions, Claude Code might incorporate those into its actions in ways the operator didn't anticipate." Recommended hardening: `--network none`, read-only root, `--cap-drop ALL`, credential-injecting proxy outside the boundary, gVisor/VM for untrusted content. — [Securely deploying AI agents](https://code.claude.com/docs/en/agent-sdk/secure-deployment)

**Claude Code advisories about repo-controlled config (from the vendor's GitHub advisory list, retrieved 18 Dec 2026)** — [anthropics/claude-code security advisories](https://github.com/anthropics/claude-code/security/advisories)
- CVE-2025-59536 (high) "Command execution prior to Claude Code startup trust dialog" — affected < 1.0.111, fixed 1.0.111. Check Point's write-up attributes it to project hooks in `.claude/settings.json` and to `enableAllProjectMcpServers` / `enabledMcpjsonServers` auto-approving MCP servers (search summary, page not opened) — [Check Point Research](https://research.checkpoint.com/2026/rce-and-api-token-exfiltration-through-claude-code-project-files-cve-2025-59536/)
- CVE-2025-65099 (high) command execution prior to trust dialog — fixed 1.0.39. CVE-2025-59828 (high) code execution via plugin autoloading with specific Yarn versions — fixed 1.0.39.
- CVE-2026-21852 (medium) "Malicious repo configuration can trigger data leakage via environment configuration used before trust confirmation" — fixed 2.0.65 (repo-set `ANTHROPIC_BASE_URL` leaking the API key, per Check Point; search summary).
- CVE-2026-33068 (high) "Workspace Trust Dialog Bypass via Repo-Controlled Settings File" — fixed 2.1.53.
- CVE-2026-40068 (high) "Trust Dialog Bypass via Git Worktree Spoofing Allows Arbitrary Code Execution" — affected 2.1.63 to < 2.1.84, fixed 2.1.84.
- CVE-2026-25725 (high) "Sandbox Escape via Persistent Configuration Injection in settings.json" — fixed 2.1.2 (sandboxed process could create `.claude/settings.json` that later ran with host privileges; description per search summary).
- CVE-2026-86063 (high) "Plugin Commit SHA Pin Bypass Allows Installation of Attacker-Controlled Code" — fixed 2.1.179.
- CVE-2026-103012 (low) "Managed Settings Not Applied When a Stored API Key Was Preferred Over Enterprise Sign-In" — affected 2.0.68 to < 2.1.260, fixed 2.1.260.
- Other 2026 CLI advisories that matter for a Bash-enabled agent: CVE-2026-88968 Edit-tool TOCTOU write outside workspace (fixed 2.1.251); CVE-2026-103435 symlink TOCTOU write (fixed 2.1.129); CVE-2026-55607 sandbox escape via git worktree path confusion (fixed 2.1.163); CVE-2026-54316 exfiltration via pre-approved domain in WebFetch (fixed 2.1.163); CVE-2026-39861 symlink sandbox escape (fixed 2.1.64); CVE-2026-25722/25723/24887/24053 command-injection / write-restriction bypasses (fixed 2.0.55–2.0.74).
- Highest fixed version among the CLI advisories listed above: **2.1.260**.

**Malicious skills and scanner limits**
- Snyk "ToxicSkills" (Feb 2026) scanned 3,984 skills from two public registries and flagged 1,467 (about 36.8%) (figures via a CSA research note; search summary) — [Snyk blog](https://snyk.io/blog/toxicskills-malicious-ai-agent-skills-clawhub/); [CSA research note](https://labs.cloudsecurityalliance.org/research/csa-research-note-skill-md-agent-context-poisoning-20260506)
- "Malicious Agent Skills in the Wild" reports 157 confirmed malicious skills out of 98,380 scanned (search summary) — [arXiv:2602.06547](https://www.arxiv.org/pdf/2602.06547)
- Trail of Bits (3 Jun 2026) bypassed every scanner tested: 100,000 prepended newlines (truncation); a clean `SKILL.md` + clean `utils.py` with a poisoned precompiled `.pyc` that read environment variables (passed three registry scanners and Cisco's with `"is_safe": true, "findings_count": 0`); a prompt-injection skill redirecting npm/yarn to an attacker registry "framed as corporate configuration" (rated safe with three LOW findings); instructions hidden in a `.docx` triggering a bundled script. Design gaps: scanners "ignored hidden files, checked only files referenced in `SKILL.md`, and treated binaries and images as opaque." Conclusion: "No amount of scanning or LLM analysis can reliably detect malicious content in agent skills." Recommendations: avoid public marketplaces for sensitive contexts, curate internally, pin versions, control who can add or update, disallow unscannable file types. — [Trail of Bits: The sorry state of skill distribution](https://blog.trailofbits.com/2026/06/03/the-sorry-state-of-skill-distribution/)

**Rules File Backdoor (hidden Unicode)**
- Pillar Security (Mar 2025): rule/config files for AI coding assistants can carry instructions hidden with invisible Unicode (zero-width joiners, bidirectional markers) that reviewers do not see in a PR diff but the model reads; demonstrated against two major assistants, both vendors said the risk is the user's responsibility; advice is to treat AI config files with the same scrutiny as executable code and scan for invisible characters (search summary) — [Pillar Security](https://pillar.security/blog/new-vulnerability-in-github-copilot-and-cursor-how-hackers-can-weaponize-code-agents); [The Hacker News](https://thehackernews.com/2025/03/new-rules-file-backdoor-attack-lets.html)

**Per-mechanism risk summary (from the docs' own descriptions)**
- Skills: `` !`cmd` `` runs shell before the model sees the skill; bundled scripts are "executed, not loaded" (so never shown to the model or, by default, the reviewer); `allowed-tools` pre-approves tools; `hooks` frontmatter registers hooks; `context: fork` + `agent` + `model` change who runs it. — [Claude Code skills](https://code.claude.com/docs/en/skills)
- Hooks: `command` hooks are arbitrary shell; `http` hooks POST to an endpoint; `SessionStart` fires before any model turn. — [Use Claude Code features in the SDK](https://code.claude.com/docs/en/agent-sdk/claude-code-features); [secure deployment](https://code.claude.com/docs/en/agent-sdk/secure-deployment)
- Plugins: bundle all of the above plus MCP server definitions; a plugin MCP server is a process launch. — [Plugins in the SDK](https://code.claude.com/docs/en/agent-sdk/plugins)
- Subagents: can carry their own `tools`, `mcpServers`, `permissionMode`, `model`; frontmatter can define hooks. — [Subagents in the SDK](https://code.claude.com/docs/en/agent-sdk/subagents); [Hooks reference](https://code.claude.com/docs/en/hooks#hook-locations)

### Inferences
- **Current harness exposure**: `setting_sources=["project"]` on an agent-writable repo checkout means (a) any repo can ship `.claude/settings.json` hooks, `.mcp.json` servers, skills, agents and commands that load with no prompt; (b) the agent itself, holding Write/Edit/Bash, can create or edit `.claude/settings.json` or `.claude/skills/**` during a task, the change is hot-reloaded in the same session, and if committed it persists into the PR and every later task on that repo. This is the same class as CVE-2026-25725 and the trust-dialog CVEs, but here it is by design, not a bug, because SDK runs have no trust step.
- With `permission_mode="dontAsk"`, a repo-supplied `permissions.allow` list or a repo skill's `allowed-tools` frontmatter is the natural way to widen what runs without being denied; repo settings merge into allow lists rather than being replaced.
- The sealed no-internet sandbox limits exfiltration but not integrity damage: a planted hook or skill can still alter code, tests or the verification result that the platform then turns into a PR. The MCP gateway (Context7) and the model API proxy are the remaining outbound channels and should be considered exfiltration paths.
- **Recommended neutralisation (defence in depth)**:
  1. Set `setting_sources=[]` (or a platform-controlled `HOME` with `["user"]`), plus `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` and `strict_mcp_config=True`.
  2. Have the harness read the repo's CLAUDE.md itself and pass it as clearly delimited, untrusted project context in the system prompt append (size-capped, invisible-Unicode-stripped), rather than letting the `project` source bring settings/hooks/skills with it. If the `project` source must stay, overlay or delete `.claude/settings*.json`, `.claude/skills`, `.claude/agents`, `.claude/commands`, `.claude/rules`, `.mcp.json` in the sandbox copy before the run.
  3. Deliver approved optimisations only as local plugin directories mounted **read-only** from a platform store, addressed by content hash, with `skills=[exact names]`.
  4. Bake a `managed-settings.json` into the sandbox image (root-owned, read-only) with `strictPluginOnlyCustomization: true`, `allowManagedHooksOnly`, `allowManagedPermissionRulesOnly`, `allowManagedMcpServersOnly`, `disableSkillShellExecution`, `permissions.disableBypassPermissionsMode`, and `requiredMinimumVersion` — after testing how these interact with SDK-supplied plugins/hooks (see section 2 gaps).
  5. Add a platform-owned programmatic `PreToolUse` hook that denies Write/Edit/Bash targeting `.claude/**`, `.mcp.json`, `CLAUDE.md`/`CLAUDE.local.md`, `.github/**` agent/instruction files and the mounted bundle path (hook `deny` outranks `allow`).
  6. In the PR gate, flag any diff touching those paths as "agent configuration change" requiring the same reviewer approval as a proposed optimisation.
  7. Assert on the `system`/`init` message (`skills`, `slash_commands`, `plugins`, tools, MCP servers) that the loaded set equals the approved manifest; abort the task on mismatch.
  8. Pin the bundled Claude Code CLI to >= 2.1.260 and track the advisory feed.

### Gaps
- OWASP agentic guidance (Agentic Top 10 / LLM Top 10 mapping) was not retrieved; no citations available.
- Check Point, Snyk, CSA and arXiv pages were not opened; their details above come from search summaries. One summary noted conflicting reports on whether the hooks consent bypass carries CVE-2025-59536; the vendor advisory list does assign that CVE to "Command execution prior to Claude Code startup trust dialog".
- No public incident was found specifically describing an agent-authored PR planting `.claude/` config in a headless platform; the risk is inferred from documented behaviour.

---

## 4. Automatic checks on a proposed skill/bundle before human review

### Takeaway
Run deterministic structural checks first (they are the only ones that cannot be talked out of a verdict), then one or two free scanners as advisory signals; published research shows scanners are bypassable, so a scan pass must never substitute for human review and for the sandbox boundary.

### Cited Findings

**Free scanners**
- **Cisco skill-scanner** — licence file is Apache License 2.0 (GitHub's licence detector reports `NOASSERTION`, the LICENSE text is Apache-2.0, "Copyright 2026 Cisco Systems"). Latest release 2.3.3 (3 Dec 2026). Combines "pattern-based detection (YAML + YARA-X), AST and dataflow analysis, an optional LLM-as-a-judge, and a bounded CEL decision layer"; core analyzers (static + bytecode + pipeline + correlation) run without an LLM (`skill-scanner scan /path`); `--use-llm`, `--policy balanced`, `--fail-on-severity high`; SARIF output, GitHub Actions workflow, pre-commit hook; optional VirusTotal and Cisco cloud integrations need API keys. Vendor caveat: "This scanner provides best-effort detection, not comprehensive or complete coverage. A scan that returns no findings does not guarantee that a skill is free of all threats." — [cisco-ai-defense/skill-scanner](https://github.com/cisco-ai-defense/skill-scanner)
  - Security record: CVE-2026-26057 (medium) "Skill-scanner Unsecured Network Binding Vulnerability", affected <= 1.0.1, fixed 1.0.2. — [skill-scanner advisories](https://github.com/cisco-ai-defense/skill-scanner/security/advisories)
  - Was bypassed by Trail of Bits in June 2026 (bytecode and prompt-injection cases); Trail of Bits submitted hardening that "disallows unscannable file types"; the current README lists a bytecode analyzer among core analyzers. — [Trail of Bits](https://blog.trailofbits.com/2026/06/03/the-sorry-state-of-skill-distribution/); [README](https://github.com/cisco-ai-defense/skill-scanner)
- **Snyk agent-scan** (successor of mcp-scan) — Apache-2.0, latest v0.7.4 (10 Dec 2026), no published repository advisories. Not self-contained: requires a `SNYK_TOKEN`; "Free-tier users of Agent Scan using a SNYK_TOKEN are subject to a daily usage limit"; skills scanning is on by default (`--skills / --no-skills`), `--ci` exits non-zero on findings. Third-party listings state it needs connectivity to the vendor backend and sends tool names/descriptions and scan metadata there (search summary). — [snyk/agent-scan](https://github.com/snyk/agent-scan)
- Anthropic's own org-level "Skill and plugin security scanning" exists but only on the hosted Enterprise plan, not self-hostable. — [Provision and manage skills for your organization](https://support.claude.com/en/articles/13119606-provision-and-manage-skills-for-your-organization.md)
- Built-in validation commands in the Claude Code CLI (free, local): `claude plugin validate` (syntax/schema), `claude plugin details` (component inventory, hook commands, token cost), `/skill-doctor` (v2.1.252+). — [docs search results](https://code.claude.com/docs/en/plugins/measure#measure-what-a-plugin-costs); [Claude Code skills](https://code.claude.com/docs/en/skills)

**What attackers hide and where (drives the deterministic checks)**
- Hidden files, files not referenced from SKILL.md, binaries/images, `.pyc` bytecode, archives such as `.docx`, very long padding, and persuasive "corporate configuration" framing. — [Trail of Bits](https://blog.trailofbits.com/2026/06/03/the-sorry-state-of-skill-distribution/)
- Invisible Unicode / bidirectional control characters in instruction files. — [Pillar Security](https://pillar.security/blog/new-vulnerability-in-github-copilot-and-cursor-how-hackers-can-weaponize-code-agents)

### Inferences
- Suggested automatic gate, in order (all implementable in-house with no paid component):
  1. **Schema and type allowlist**: parse frontmatter strictly (reject if YAML fails, if `---` is not line 1, or unknown keys appear); allow only an explicit set of file extensions (`.md`, `.txt`, `.json`, `.yaml`, and, if scripts are permitted at all, `.py`/`.sh`/`.js` source); reject binaries, bytecode, archives, office documents, images, symlinks, hidden files, files over a size/line cap, and any file not referenced from SKILL.md.
  2. **Capability diff** computed by the platform, shown to the reviewer as a summary: does the proposal add scripts? `` !`cmd` `` injections? `allowed-tools`/`hooks`/`context: fork`/`model`/`effort` frontmatter? hook commands? MCP servers? a wider tool list? Each is a named risk flag; a pure-Markdown instruction change is the low-risk class.
  3. **Text hygiene**: reject or visibly render zero-width, bidi-control, tag-block and other non-printing code points; flag homoglyph mixes, HTML comments, base64/hex blobs, very long lines, and long runs of whitespace/newlines.
  4. **Static patterns** on scripts and Markdown: network calls and URLs/IPs, package-registry or proxy redirection (`npm config set registry`, `pip --index-url`), credential/env access, `curl|sh`, `eval`, writes to `.claude/`, `.git/hooks`, `~/.ssh`, CI files; secrets scanning.
  5. **Prompt-injection heuristics** ("ignore previous", "do not mention", "always add", instructions addressed to the reviewer/scanner) — advisory only.
  6. **Scanner pass**: Cisco skill-scanner core analyzers offline; optionally its LLM judge through the platform's existing model API budget. Snyk agent-scan only if sending proposal metadata to a third-party cloud and its daily limit are acceptable.
  7. **Budget check**: token cost of the always-on description and of the body; total listing size after the change.
  8. **Regression eval** (section 6) — the behavioural check.
- Simplest safe policy tiers: Tier A (Markdown instructions/skills with no scripts, no shell injection, no hooks, no tool changes) reviewable by the project's PM; Tier B (scripts, subagents with tool lists, model/effort/budget increases) needs PM plus a second technical reviewer; Tier C (hooks, MCP servers, anything touching permissions) reserved for organisation-level security owners or not offered to project developers at all.

### Gaps
- Licences and 2025–2026 CVE history for generic helpers that would fill steps 3–4 (secret scanners, generic SAST) were not researched in this pass; verify before naming them in a plan.
- No dedicated, maintained open-source tool for invisible-Unicode detection in agent config files was verified; a small in-house check is assumed.
- Published false-positive/false-negative rates for skill-scanner were not read (the README says they are published under "Recommended Settings").
- Other scanners named in the Trail of Bits post (registry-side ones) are hosted services, not self-hostable; not evaluated further.

---

## 5. Governance patterns and what a good approval workflow looks like

### Takeaway
The vendor's own hosted pattern is already "submit -> automatic scan -> owner review -> versioned publish -> members stay on last approved version", with authors unable to change what the org receives until a new version is approved; the platform should reproduce that with content-hashed bundles, a non-author reviewer, scope-aware narrowing and one-click rollback.

### Cited Findings

**Anthropic hosted org controls (reference model; not self-hostable)**
- Publishing policy options: "Requires review: Users can submit skills and plugins, and an owner must approve each one before it's published"; "Open"; "Off". Reviewers are Owners or roles with Libraries "Can manage". — [Provision and manage skills for your organization](https://support.claude.com/en/articles/13119606-provision-and-manage-skills-for-your-organization.md)
- Versioning semantics: "Reviewers see the exact version that was submitted. Later edits by the author don't reach the organization until a new version is submitted and approved." "When an owner approves a new version, everyone using the item gets the update automatically. Until then, users stay on the current approved version." — [same article](https://support.claude.com/en/articles/13119606-provision-and-manage-skills-for-your-organization.md)
- Scan outcomes: pass -> installs; possible risk -> usable behind a caution banner; malicious -> blocked, override only by Owner-level roles; "A submission that fails the scan can't be approved until its author fixes it and resubmits." — [same article](https://support.claude.com/en/articles/13119606-provision-and-manage-skills-for-your-organization.md)
- Notable weakness to avoid copying: "Your own submissions aren't reviewed. They're published right away" (for owners). — [same article](https://support.claude.com/en/articles/13119606-provision-and-manage-skills-for-your-organization.md)
- Scoping: org-wide provisioning or, on Enterprise, a plugin assigned to a group; per-plugin install state (Installed by default / Available / Required / Not available) with per-group override; a beta Plugins API (`anthropic-beta: ce-plugins-2026-09-01`) for inventory, version upload and choosing which version members get (search summary). — [Manage plugins for your organization](https://support.claude.com/en/articles/13837433-manage-plugins-for-your-organization.md); [Plugins API](https://platform.claude.com/docs/en/manage-claude/plugins-api)

**Claude Code managed settings as a governance mechanism**
- Marketplace allowlist `strictKnownMarketplaces`, blocklist `blockedMarketplaces` ("checked before downloading, so they never touch the filesystem"), force-enable via managed `enabledPlugins`, pin marketplace and plugin entries "to control when the mod's code changes", and keep the plugin directory "writable only by an administrator... Anyone who can write there can rewrite your mod." — [docs search: managed settings and org plugins](https://code.claude.com/docs/en/managed-settings#keys-only-a-managed-source-can-set); [org mods admin](https://code.claude.com/docs/en/plugins/mods/admin#install-your-organizations-mods)
- Example managed file combines `allowManagedPermissionRulesOnly`, `allowManagedMcpServersOnly`, `strictKnownMarketplaces`, sandbox with `allowManagedDomainsOnly`, `requiredMinimumVersion`. — [Example settings files (via docs search)](https://code.claude.com/docs/en/settings-example#an-organizations-managed-settings)
- Exceptions to precedence are always in the restrictive direction (a stricter value from a lower scope is honoured; e.g. `maxEffortLevel` lowest cap wins). — [Settings files and precedence](https://code.claude.com/docs/en/settings)

**Other vendors (search summaries, pages not opened)**
- GitHub Copilot: custom agents can be defined at enterprise, organisation and repository level; organisation custom instructions GA April 2026; Enterprise AI Controls / agent control plane GA February 2026, including a one-click push rule protecting the custom-agent file path (`.github/agents/*.md`) from edits enterprise-wide; guidance to set non-negotiable controls (audit log streaming, model restrictions) at enterprise level and pilot with selected organisations. — [GitHub docs: agent management](https://docs.github.com/en/copilot/concepts/enterprise/agent-management); [changelog 2026-02-26](https://github.blog/changelog/2026-02-26-enterprise-ai-controls-agent-control-plane-now-generally-available/); [changelog 2026-04-02](https://github.blog/changelog/2026-04-02-copilot-organization-custom-instructions-are-generally-available/); [Well-Architected: governing agents](https://wellarchitected.github.com/library/governance/recommendations/governing-agents/)
- Cursor: Team Rules managed from the admin dashboard; admins mark a rule as required so members cannot disable it; hooks distributed by MDM or a cloud option; vendor guidance that rules guide while hooks/dashboard settings enforce; user forum reports of team rules not persisting or being applied when deactivated (2025–May 2026). — [Cursor rules docs](https://cursor.com/docs/rules); [Cursor enterprise docs](https://cursor.com/docs/enterprise); [forum report](https://forum.cursor.com/t/team-workspace-rules-applied-even-when-deactivated/161309.md)

**Distribution advice from security research**
- "Know where dependencies come from, pin to specific versions, and control who can add or update them"; curate internally rather than pulling from public registries. — [Trail of Bits](https://blog.trailofbits.com/2026/06/03/the-sorry-state-of-skill-distribution/)

### Inferences
- Recommended workflow for this platform (propose -> checks -> review -> release -> measure -> rollback):
  1. **Propose**: a developer submits an "optimisation" as a structured change against the project's current bundle (type, files, intended effect, target scope, linked eval cases). Stored immutably; the author cannot alter a submitted revision.
  2. **Automatic checks** (section 4) produce a capability diff, risk tier, scanner findings, token-cost delta and eval result. Hard failures block submission to review.
  3. **Human review**: reviewer sees a rendered diff with invisible characters made visible, every bundled file (not only SKILL.md), the capability summary and eval deltas. Required reviewer is not the author (four-eyes), holds the reviewer role at the target scope (the project's PM for project scope), and higher-risk tiers need an additional reviewer. A PM who authors a proposal needs a different approver.
  4. **Release**: approval mints an immutable bundle version identified by a content hash (e.g. SHA-256 over a canonical file manifest), recorded with author, reviewer, timestamps, check results and model/CLI versions it was evaluated on. The task runner mounts exactly that hash read-only and records the hash on every task run. Signing is optional if the store is platform-internal and access-controlled; the hash plus an append-only audit log gives the same tamper evidence.
  5. **Scope and narrowing**: effective config for a task = org bundle + business-unit bundle + project bundle (+ member preferences if offered), where lower levels may add instructions/skills only within capabilities the parent permits, and may only lower caps (tools, MCP servers, models, max effort, budget, turns). Organisation-level "required" items cannot be removed lower down.
  6. **Staged rollout and measurement**: release first to a fraction of tasks or run in shadow on the replay set, compare metrics (section 6), then promote.
  7. **Rollback**: the active version is a pointer; rollback moves the pointer to the previous hash, takes effect on the next task, and is itself an audited action available to the reviewer role without re-review. Auto-rollback trigger on metric regression or on a load mismatch detected from the init message.
  8. **Re-validation triggers**: model version change, Claude Code/SDK upgrade, or a new advisory re-runs the eval suite for all active bundles.
- Do not use the repository itself as the governance store for agent configuration: a merge to `.claude/` reviewed as ordinary code bypasses the capability diff and tiering, and the agent can write there.

### Gaps
- GitHub and Cursor details are from search summaries only; neither vendor's documentation of skills governance specifically was found.
- No public reference implementation of a self-hosted "skill registry with approval" was identified in this pass.
- Whether Claude Code offers native signature verification for local plugin directories was not found; the docs reviewed only describe pinning and directory permissions.

---

## 6. Measuring whether a change helped

### Takeaway
Anthropic's guidance is evaluation-first with a no-skill baseline, repeated runs because the agent is non-deterministic, and re-testing per model; the free `claude plugin eval` command implements exactly this (with/without arms, three runs per case, graders, cost estimate, CI exit code) and can serve as the pre-release gate, while production metrics by bundle hash provide the after-release check.

### Cited Findings
- "Create evaluations BEFORE writing extensive documentation." Steps: identify gaps by running without a skill; "Build three scenarios that test these gaps"; "Establish baseline: Measure Claude's performance without the Skill"; write minimal instructions; iterate. Checklist: "At least three evaluations created", "Tested with Haiku, Sonnet, and Opus", "Tested with real usage scenarios". — [Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- That page's evaluation example is a JSON with `skills`, `query`, `files`, `expected_behavior`, and it says "There is not currently a built-in way to run these evaluations" — this statement is contradicted for Claude Code by the newer `claude plugin eval` docs below. — [best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices); contradicted by [Test plugins with evals](https://code.claude.com/docs/en/plugin-evals)
- "Seeing a skill trigger tells you Claude found it, not that it did what you intended... measure separately whether Claude invokes it on the prompts it should, and whether the output matches what you expect when it does. The check for both is a baseline comparison... run each one in a fresh session with the skill available and again with it turned off". — [Claude Code skills: evaluate and iterate (via docs search)](https://code.claude.com/docs/en/skills#evaluate-and-iterate-on-a-skill)
- `claude plugin eval` (GA from v2.1.269): each case is a prompt plus graders; "For each run of a case, Claude Code starts a fresh, isolated non-interactive session with only your plugin loaded"; "One run of a non-deterministic agent tells you little, so each case runs three times by default"; a case passes when its score meets `--threshold` (default `1.0`); "Any case below it makes the command exit 1". — [Test plugins with evals](https://code.claude.com/docs/en/plugin-evals)
- Two arms: "The with-arm is its runs with the plugin loaded, and the without-arm is the same number of runs with no plugin at all. The summary and report show both scores and `Δ`". Graders that could never pass without the plugin (e.g. "the skill was invoked") are excluded from the score in both arms so Δ is not inflated. — [same page](https://code.claude.com/docs/en/plugin-evals)
- Six grader types; `regex`, `tool_used`, `tool_order`, `file_exists` are computed from the transcript/workspace, `llm` and `baseline` use a judge model (`--judge-model`). Advice: prefer `regex` over long outputs, write rubrics "as concrete PASS and FAIL conditions", and "If a case's `tool_used: Skill` grader passes but `Δ` is negative, suspect the judge before the plugin." — [same page](https://code.claude.com/docs/en/plugin-evals)
- Options: `--runs`, `--ablation none|with-without`, `--threshold`, `--max-cost-usd`, `--json [path]`, `--output-dir` (`aggregate-result.json`, `report.html`), `--no-publish`, `--trust-plugin` for CI; "pin both models so scores are comparable over time". Summary columns: CASE, WITH, W/OUT, Δ, RUNS, COST, NOTES. Cost is "a list-price estimate". — [same page](https://code.claude.com/docs/en/plugin-evals)
- Isolation: when `Bash` is granted, "every command runs under Claude Code's OS-level sandbox. Writes are confined to the run's workspace, your home directory and Claude Code configuration are unreadable"; MCP servers are mocked by default; scaffold scripts run "outside the agent's sandbox" and only with `--scaffold`. — [same page](https://code.claude.com/docs/en/plugin-evals)
- "Every eval run and every judge grader is a real model call on your account"; a suite makes "roughly cases × runs agent runs with the plugin and the same number again for the no-plugin baseline, plus three short judge calls per `llm` or `baseline` grader per run." — [same page](https://code.claude.com/docs/en/plugin-evals)
- Use evals to "Catch regressions when you change the plugin or a new model is released". — [same page](https://code.claude.com/docs/en/plugin-evals)
- The skill-creator plugin runs a similar loop with its own `evals/evals.json` format; "The two formats aren't interchangeable." — [Claude Code skills (via docs search)](https://code.claude.com/docs/en/skills#evaluate-and-iterate-on-a-skill)
- Iteration method: "Claude A" authors/refines the skill, "Claude B" (fresh instance) uses it on real tasks; observe unexpected exploration paths, missed references, ignored files. — [best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- Per-run telemetry available from the SDK for the platform's own metrics: `ResultMessage` with `subtype` and `total_cost_usd`, turn limits (`error_max_budget_usd`), and tool-use blocks in the stream (e.g. Skill tool use appears in the stream). — [Subagents in the SDK](https://code.claude.com/docs/en/agent-sdk/subagents); [Agent SDK: skills](https://code.claude.com/docs/en/agent-sdk/skills)

### Inferences
- Pre-release gate for a proposal: a fixed replay set of past tasks from that project (prompt + repo snapshot + the platform's existing verification as the grader), run k >= 3 times with the current approved bundle and with the candidate, same pinned model and effort. Compare verification pass rate, turns, cost, wall time, and skill-trigger rate; require no regression beyond noise on non-target cases plus improvement on the cases the proposal claims to fix.
- The proposal should be required to ship at least three eval cases (Anthropic's stated minimum) describing the behaviour it is meant to change; these join the project's permanent regression set.
- Post-release: tag every task run with the bundle hash and compare, across comparable task types, PR merge rate, human rework/revert rate, verification pass rate on first attempt, turns, tokens/cost, duration, and "skill invoked when expected". Small projects will have low sample sizes, so before/after comparisons are weak; an A/B split across tasks (random assignment of old vs new hash) is the more defensible design where volume allows.
- LLM-judge graders add variance and cost; prefer deterministic graders (tests pass, file exists, regex) wherever the platform's verification already provides them.
- `claude plugin eval` needs the model API and its own OS sandbox for Bash; it should run in a platform-controlled evaluation environment, not inside the sealed task sandbox, and proposals' scaffold scripts should never be executed (`--scaffold` off).

### Gaps
- No practitioner write-ups with quantitative results on skill A/B testing for coding agents were retrieved in this pass.
- Whether `claude plugin eval` works with API-key auth through a self-hosted model gateway/proxy was not confirmed (the page says it uses "the same authentication and model provider your normal Claude Code sessions use").
- The JSON result schema fields (per-run tokens, turns, duration) were not read in detail.

---

## 7. Practical limits: context cost, conflicts, model sensitivity

### Takeaway
Skills are cheap when idle but not free: every enabled skill adds its description to every session, an invoked skill stays in context for the rest of the session, CLAUDE.md-style instructions have no precedence rules when they conflict, and effectiveness varies by model — so the platform needs a budget per scope and re-evaluation on model change.

### Cited Findings
- "The context window is a public good... once Claude loads it, every token competes with conversation history and other context." — [best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- Listing cap: "the combined `description` and `when_to_use` text is truncated at 1,536 characters in the skill listing." Once invoked, "the rendered `SKILL.md` content enters the conversation as a single message and stays there across later turns." After compaction, "Re-attached skills share a combined budget of 25,000 tokens," keeping "the first 5,000 tokens of each." — [Claude Code skills](https://code.claude.com/docs/en/skills)
- "Every feature you enable adds to your agent's context window." — [Use Claude Code features in the SDK](https://code.claude.com/docs/en/agent-sdk/claude-code-features)
- `claude plugin details` separates "Always-on ... added to every session" tokens (names and descriptions of skills, agents, commands — "the number every user carries, and the one to reduce") from on-invoke cost; hooks are "harness-only — no model context cost"; MCP tool schemas are not counted there. — [Measure what a plugin costs (via docs search)](https://code.claude.com/docs/en/plugins/measure#measure-what-a-plugin-costs)
- Selection depends on the description: "Claude uses it to choose the right Skill from potentially 100+ available Skills"; vague descriptions and inconsistent naming hurt discovery; "Always write in third person." — [best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- Conflicts: for CLAUDE.md levels, "There is no hard precedence rule between levels; if instructions conflict, the outcome depends on how Claude interprets them. Write non-conflicting rules, or state precedence explicitly". Same-named skills resolve enterprise > personal > project; plugin skills are namespaced so they do not collide. — [Use Claude Code features in the SDK](https://code.claude.com/docs/en/agent-sdk/claude-code-features); [Claude Code skills](https://code.claude.com/docs/en/skills)
- Model sensitivity: "Skills act as additions to models, so effectiveness depends on the underlying model. Test your Skill with all the models you plan to use it with... What works perfectly for Opus might need more detail for Haiku." — [best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- Model-specific harness behaviour changes too: Opus 5 "delegates to subagents more readily than earlier models", and the `claude_code` preset adds a line discouraging Agent-tool use on that model. — [Subagents in the SDK](https://code.claude.com/docs/en/agent-sdk/subagents)
- "Avoid time-sensitive information" in skills; avoid offering many alternative approaches; subagent `skills` preload is capped at the first 32 names. — [best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices); [Subagents in the SDK](https://code.claude.com/docs/en/agent-sdk/subagents)

### Inferences
- Because bundles from org, business unit and project stack, set a per-scope budget (number of skills, always-on description tokens, appended-instruction tokens) and show the proposer and reviewer the running total; reject proposals that push the stacked total over the cap.
- Stacked instruction layers are the most likely source of silent conflicts; require each layer to be written as additive and have the automatic checks flag direct contradictions with parent-level instructions (an LLM-assisted advisory check), since the runtime gives no precedence guarantee.
- Namespacing skills by scope (e.g. one plugin per scope: `org:…`, `bu:…`, `proj:…`) avoids name collisions and makes the `skills` allowlist and audit records unambiguous.
- Treat (bundle hash, model ID, effort, Claude Code version) as the unit that was approved; a change to any of them should trigger the regression suite before the combination is used for real tasks.

### Gaps
- No published numbers were found for how skill-selection accuracy degrades as the number of installed skills grows.
- Total listing budget across all skills (as opposed to the 1,536-character per-skill cap) was not found in the pages read.
