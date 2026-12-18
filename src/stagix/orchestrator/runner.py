"""Runs one task from start to finish: clone, sandbox, agent, results, draft pull request, cleanup."""
import asyncio
import json
import logging
import os
import shutil
import uuid
from dataclasses import dataclass
from decimal import Decimal
from datetime import UTC, datetime
from pathlib import Path

import httpx2 as httpx
from sqlalchemy import func, select

from stagix.config import Settings
from stagix.db import get_sessionmaker
from stagix.github_app import BotIdentity, GitHubApp
from stagix.models import ProjectRepo, Task, TaskStatus, UsageEvent
from stagix.orchestrator.pull_request import (
    branch_name,
    clean_summary,
    commit_message,
    pr_body,
    title_from_request,
)
from stagix.sandbox.archive import pack_dir, pack_files, safe_extract
from stagix.sandbox.docker import DockerSandbox
from stagix.tokens import issue_task_token

log = logging.getLogger("stagix.runner")

# Host-side git never reads user or system config, and never runs hooks.
GIT_ENV = {
    "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
    "HOME": "/nonexistent",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_TERMINAL_PROMPT": "0",
}
GIT_SAFE = ["-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "protocol.file.allow=never"]


# Tool servers that sit behind the MCP gateway. The others run inside the sandbox.
GATEWAY_TOOL_SERVERS = ("context7",)


@dataclass(frozen=True)
class Outcome:
    status: TaskStatus
    error: str | None = None
    branch: str | None = None
    pr_url: str | None = None


def decide_outcome(
    result: dict | None,
    *,
    timed_out: bool,
    tokens_used: int,
    max_tokens: int,
    cost_used: Decimal = Decimal(0),
    max_cost: Decimal | None = None,
) -> Outcome:
    """Turn what happened in the sandbox into the task's final status."""
    if timed_out:
        return Outcome(TaskStatus.LIMIT_EXCEEDED, "Stopped at the time limit.")
    if max_cost is not None and cost_used >= max_cost:
        return Outcome(TaskStatus.LIMIT_EXCEEDED, "Stopped at its spending limit.")
    if tokens_used >= max_tokens:
        return Outcome(TaskStatus.LIMIT_EXCEEDED, "Stopped at the token budget.")
    if result is None:
        return Outcome(TaskStatus.FAILED, "The sandbox produced no result.")
    if result.get("outcome") == "success":
        return Outcome(TaskStatus.SUCCEEDED)
    if result.get("outcome") == "error_max_turns":
        return Outcome(TaskStatus.LIMIT_EXCEEDED, "Stopped at the turn limit.")
    return Outcome(TaskStatus.FAILED, str(result.get("error") or result.get("outcome"))[:2000])


async def _git(*args: str, cwd: Path, env: dict[str, str] | None = None) -> bytes:
    process = await asyncio.create_subprocess_exec(
        "git", *GIT_SAFE, *args, cwd=cwd, env={**GIT_ENV, **(env or {})},
        stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )  # fmt: skip
    stdout, stderr = await process.communicate()
    if process.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {stderr.decode(errors='replace').strip()[:500]}")
    return stdout


def _git_dirs(checkout: Path, work: Path) -> tuple[str, str]:
    """Git options that pair the host's own repository with the files that came out of the sandbox.

    The `.git` directory is the host's clone and was never in the sandbox. The
    work tree is the filtered copy of the sandbox's files. Git therefore never
    reads config or hooks that the agent could have written.
    """
    return f"--git-dir={checkout / '.git'}", f"--work-tree={work / 'tree'}"


async def collect_results(sandbox: DockerSandbox, checkout: Path, work: Path) -> tuple[dict | None, bytes]:
    """Copy the result and the changed files out of the sandbox. Returns (result, diff).

    Everything read here is untrusted. Files pass through `safe_extract`, and
    the summary loses any signature line before it is stored or shown.
    """
    result = None
    safe_extract(await sandbox.copy_out("/task/out", max_bytes=50 * 1024 * 1024), work / "out")
    result_file = work / "out/result.json"
    if result_file.is_file() and not result_file.is_symlink():
        try:
            loaded = json.loads(result_file.read_text())
        except ValueError:
            loaded = None
        if isinstance(loaded, dict):
            result = loaded
            if result.get("summary"):
                result["summary"] = clean_summary(str(result["summary"]))
            result_file.write_text(json.dumps(result, indent=2))

    safe_extract(await sandbox.copy_out("/workspace", max_bytes=200 * 1024 * 1024), work / "tree")
    git_dir, tree = _git_dirs(checkout, work)
    await _git(git_dir, tree, "add", "--all", cwd=work)
    diff = await _git(git_dir, tree, "diff", "--cached", "--binary", cwd=work)
    (work / "diff.patch").write_bytes(diff)
    return result, diff


async def commit_changes(checkout: Path, work: Path, bot: BotIdentity, message: str) -> None:
    """Commit the staged changes in the host's clone, as the app's bot."""
    git_dir, tree = _git_dirs(checkout, work)
    await _git(
        git_dir, tree, "-c", f"user.name={bot.name}", "-c", f"user.email={bot.email}",
        "commit", "--quiet", "--message", message,
        cwd=work,
    )  # fmt: skip


def task_dir(settings: Settings, task_id: uuid.UUID) -> Path:
    return settings.data_dir / "tasks" / str(task_id)


async def _usage(task_id: uuid.UUID) -> tuple[int, Decimal]:
    """Tokens and money the task has used so far."""
    total = (
        UsageEvent.input_tokens + UsageEvent.output_tokens + UsageEvent.cache_read_tokens + UsageEvent.cache_write_tokens
    )
    async with get_sessionmaker()() as session:
        tokens, cost = (
            await session.execute(
                select(func.coalesce(func.sum(total), 0), func.coalesce(func.sum(UsageEvent.cost_usd), 0)).where(
                    UsageEvent.task_id == task_id
                )
            )
        ).one()
    return int(tokens), Decimal(cost)


async def _revoke_token(settings: Settings, task_id: uuid.UUID) -> None:
    """Tell both gateways the task has ended, so its token stops working at once."""
    async with httpx.AsyncClient(timeout=10) as client:
        for gateway in (settings.llm_gateway_url, settings.mcp_gateway_url):
            try:
                response = await client.post(
                    f"{gateway}/internal/revoke/{task_id}",
                    headers={"authorization": f"Bearer {settings.stagix_internal_secret}"},
                )
                response.raise_for_status()
            except httpx.HTTPError as exc:
                # The token still stops working: the task is no longer "running", and the token expires.
                log.error("could not revoke the token of task %s at %s: %s", task_id, gateway, exc)


async def run_task(settings: Settings, task_id: uuid.UUID) -> None:
    """Run a task that is already marked as running. Always destroys the sandbox and ends the task."""
    async with get_sessionmaker()() as session:
        task = await session.get(Task, task_id)
        repo = await session.scalar(select(ProjectRepo).where(ProjectRepo.full_name == task.repo)) if task.project_id else None
    work = task_dir(settings, task_id)
    work.mkdir(parents=True, exist_ok=True)
    for leftover in ("checkout", "tree", "out"):
        shutil.rmtree(work / leftover, ignore_errors=True)
    model = task.model or settings.default_model
    in_project = task.project_id is not None
    # A project task may use only the model and tools chosen for it, and only the money set aside for it.
    tools = list(task.tools or []) if in_project else ["context7", "playwright"]
    task_token = issue_task_token(
        task_id,
        max_tokens=task.max_tokens,
        ttl_seconds=task.max_seconds + 300,
        private_key=settings.task_token_private_key_path.read_text(),
        max_cost_usd=task.reserved_usd if in_project else None,
        models=[model] if in_project else None,
        tool_servers=[t for t in tools if t in GATEWAY_TOOL_SERVERS] if in_project else None,
    )
    sandbox = DockerSandbox(
        task_id,
        repo.sandbox_image if repo else settings.sandbox_images[task.repo],
        {
            "ANTHROPIC_BASE_URL": settings.sandbox_llm_gateway_url,
            "ANTHROPIC_AUTH_TOKEN": task_token,
            "STAGIX_MCP_GATEWAY_URL": settings.sandbox_mcp_gateway_url,
            "STAGIX_TOOLS": ",".join(tools),
            "ANTHROPIC_MODEL": model,
            # Every model role is pinned to the task's one model, so the agent never asks for another.
            "ANTHROPIC_DEFAULT_OPUS_MODEL": model,
            "ANTHROPIC_DEFAULT_SONNET_MODEL": model,
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": model,
            "CLAUDE_CODE_SUBAGENT_MODEL": model,
        },
    )
    outcome = Outcome(TaskStatus.FAILED, "The task did not finish.")
    try:
        # The repo token is used here on the host only. The sandbox gets files, not credentials.
        github = GitHubApp(settings.github_app_id, settings.github_app_private_key_path.read_text())
        access = await github.repo_access(task.repo)
        checkout = work / "checkout"
        await _git(
            "clone", "--quiet", "--depth", "1", "--branch", access.default_branch,
            f"https://github.com/{task.repo}.git", str(checkout),
            cwd=work, env=access.git_env,
        )  # fmt: skip

        await sandbox.start()
        await sandbox.copy_in(pack_dir(checkout), "/workspace")
        config = {"model": model, "max_turns": task.max_turns}
        files = {"request.md": task.request.encode(), "config.json": json.dumps(config).encode()}
        if task.document_name and (work / "input" / task.document_name).is_file():
            files[f"input/{task.document_name}"] = (work / "input" / task.document_name).read_bytes()
        await sandbox.copy_in(pack_files(files), "/task")

        exit_code, output = await sandbox.run_harness(timeout=task.max_seconds)
        (work / "harness.log").write_bytes(output)

        # Collected even after a timeout, so a stopped task still shows what it did.
        try:
            result, diff = await collect_results(sandbox, checkout, work)
        except Exception:
            if exit_code is not None:
                raise
            log.exception("could not collect results of timed-out task %s", task_id)
            result, diff = None, b""
        git_dir, tree = _git_dirs(checkout, work)

        tokens_used, cost_used = await _usage(task_id)
        outcome = decide_outcome(
            result,
            timed_out=exit_code is None,
            tokens_used=tokens_used,
            max_tokens=task.max_tokens,
            cost_used=cost_used,
            max_cost=task.reserved_usd if in_project else None,
        )
        if outcome.status == TaskStatus.SUCCEEDED and diff.strip():
            summary = result.get("summary")
            if task_token.encode() in diff or task_token in (summary or ""):
                outcome = Outcome(TaskStatus.FAILED, "The changes contain the task token. No pull request was opened.")
            else:
                bot = await github.bot_identity(access)
                branch = branch_name(task_id)
                title = title_from_request(task.request)
                await commit_changes(
                    checkout, work, bot, commit_message(title, task_id=task_id, requested_by=task.created_by)
                )
                await _git(git_dir, "push", "--quiet", "origin", f"HEAD:refs/heads/{branch}", cwd=work, env=access.git_env)
                pr_url = await github.open_draft_pr(
                    task.repo,
                    access,
                    title=title,
                    head=branch,
                    body=pr_body(
                        summary,
                        task_id=task_id,
                        requested_by=task.created_by,
                        model=model,
                        issue_number=task.issue_number,
                    ),
                )
                outcome = Outcome(TaskStatus.SUCCEEDED, branch=branch, pr_url=pr_url)
    except Exception as exc:
        log.exception("task %s failed in the platform", task_id)
        outcome = Outcome(TaskStatus.FAILED, f"Platform error: {type(exc).__name__}: {exc}"[:2000])
    finally:
        await sandbox.destroy()
        # Keep the transcript, result, diff and log; drop the working copies.
        shutil.rmtree(work / "checkout", ignore_errors=True)
        shutil.rmtree(work / "tree", ignore_errors=True)
        async with get_sessionmaker()() as session:
            task = await session.get(Task, task_id)
            task.status = outcome.status
            task.error = outcome.error
            task.branch = outcome.branch
            task.pr_url = outcome.pr_url
            task.finished_at = datetime.now(UTC)
            await session.commit()
        await _revoke_token(settings, task_id)
        log.info("task %s ended: %s", task_id, outcome.status)
