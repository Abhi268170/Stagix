"""Runs one task inside the sandbox.

The orchestrator puts the repo in /workspace and the task in /task, then starts
this script. It runs the agent and leaves a transcript and a result in
/task/out. The only credential here is the per-task token, and the only hosts
the sandbox can reach are the two gateways.
"""
import asyncio
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

TASK = Path("/task")
WORKSPACE = Path("/workspace")
OUT = TASK / "out"

TOOLS = ["Read", "Write", "Edit", "Glob", "Grep", "Bash"]
TOOL_NOTES = {
    "context7": "Context7 looks up current documentation for libraries and frameworks; use it when you are unsure how a library behaves in the version this project uses.",
    "playwright": "Playwright drives a browser inside this sandbox; when a task changes what a user sees or does in the web app, start the app here and check the change in the browser at its local address. The browser cannot open sites on the internet.",
}


def enabled_tools() -> list[str]:
    """The tool servers switched on for this task. Without the setting, all of them."""
    setting = os.environ.get("STAGIX_TOOLS")
    if setting is None:
        return list(TOOL_NOTES)
    return [name for name in setting.split(",") if name in TOOL_NOTES]


def mcp_servers() -> dict:
    """Tool servers for the agent.

    Context7 is outside the sandbox and is reached through the MCP gateway with
    the task token. The Playwright browser runs here in the sandbox, so it can
    open only what the sandbox can reach: the app under test.
    """
    servers = {}
    wanted = enabled_tools()
    if "playwright" in wanted:
        servers["playwright"] = {
            "command": "playwright-mcp",
            "args": ["--headless", "--isolated", "--no-sandbox", "--browser", "chromium", "--output-dir", "/tmp/playwright"],
        }
    gateway = os.environ.get("STAGIX_MCP_GATEWAY_URL")
    if "context7" in wanted and gateway:
        servers["context7"] = {
            "type": "http",
            "url": f"{gateway}/mcp/context7",
            "headers": {"Authorization": f"Bearer {os.environ['ANTHROPIC_AUTH_TOKEN']}"},
        }
    return servers


def instructions() -> str:
    """The standing instructions, with a note on each extra tool that is switched on."""
    notes = [TOOL_NOTES[name] for name in enabled_tools()]
    tools = ("\n\nExtra tools are available. " + " ".join(notes)) if notes else ""
    return INSTRUCTIONS.replace("{tools}", tools)


INSTRUCTIONS = """\
You are working unattended on a task from an engineer, in a sandbox that holds a copy of their repository at /workspace.

Nobody can answer questions while you work, so when something is unclear, make the most reasonable choice and say which choice you made in your final message.

The sandbox has no internet access and no package registry. The project's dependencies are already installed. If the task cannot be done without a new dependency, stop and explain that instead of working around it.{tools}

Make your changes directly in /workspace and run the project's tests before you finish. Do not commit, push or open a pull request: when you finish, the platform collects your changes and opens a draft pull request for a human to review. A git repository exists here only so you can inspect your own changes with `git status` and `git diff`.

Your final message becomes the description of that pull request, so end with a short summary written for the reviewer: what you changed and why, how you checked it, and anything that is unfinished or that they should look at closely. Write it as plain Markdown with no signature, attribution or "generated with" line; the platform adds its own reference to the task.
"""


def to_jsonable(obj):
    """Turn an SDK message into plain JSON types."""
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(item) for item in obj]
    if isinstance(obj, dict):
        return {str(key): to_jsonable(value) for key, value in obj.items()}
    if hasattr(obj, "__dict__"):
        fields = {key: to_jsonable(value) for key, value in vars(obj).items() if not key.startswith("_")}
        return {"_type": type(obj).__name__, **fields}
    return str(obj)


def make_baseline_commit() -> None:
    """Give the agent a git history to diff against. This repository never leaves the sandbox."""
    identity = ["-c", "user.name=stagix", "-c", "user.email=stagix@sandbox.invalid"]
    for command in (
        ["git", "init", "--quiet", "--initial-branch=main"],
        ["git", "add", "--all"],
        ["git", *identity, "commit", "--quiet", "--message", "Baseline", "--allow-empty"],
    ):
        subprocess.run(command, cwd=WORKSPACE, check=True, capture_output=True)


async def run(config: dict, request: str) -> dict:
    options = ClaudeAgentOptions(
        cwd=str(WORKSPACE),
        system_prompt={"type": "preset", "preset": "claude_code", "append": instructions()},
        setting_sources=["project"],  # the repository's own CLAUDE.md
        model=config["model"],
        max_turns=config["max_turns"],
        permission_mode="dontAsk",
        tools=TOOLS,
        allowed_tools=TOOLS + [f"mcp__{name}__*" for name in enabled_tools()],
        mcp_servers=mcp_servers(),
        disallowed_tools=["WebSearch", "WebFetch"],
        stderr=lambda line: print(line, file=sys.stderr, flush=True),
    )
    final: ResultMessage | None = None
    error: str | None = None
    with (OUT / "transcript.jsonl").open("a", encoding="utf-8") as transcript:
        try:
            async for message in query(prompt=request, options=options):
                transcript.write(json.dumps(to_jsonable(message)) + "\n")
                transcript.flush()
                if isinstance(message, ResultMessage):
                    final = message
        except Exception as exc:  # the SDK raises after an error result, such as the turn limit
            error = f"{type(exc).__name__}: {exc}"
            transcript.write(json.dumps({"_type": "HarnessError", "error": error}) + "\n")

    if final is None:
        return {"outcome": "error", "error": error or "The agent ended without a result.", "summary": None}
    return {
        "outcome": final.subtype,  # "success", "error_max_turns", "error_during_execution", ...
        "is_error": bool(final.is_error),
        "error": error,
        "summary": final.result,
        "num_turns": final.num_turns,
        "duration_ms": final.duration_ms,
        "stop_reason": getattr(final, "stop_reason", None),
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        config = json.loads((TASK / "config.json").read_text())
        request = (TASK / "request.md").read_text()
        make_baseline_commit()
        result = asyncio.run(run(config, request))
    except Exception:
        result = {"outcome": "error", "error": traceback.format_exc(limit=5), "summary": None}
    (OUT / "result.json").write_text(json.dumps(result, indent=2))
    return 0 if result["outcome"] == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
