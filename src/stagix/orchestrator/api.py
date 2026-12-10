"""The API behind the web UI. Every endpoint needs a signed-in engineer."""
import uuid
from datetime import datetime
from decimal import Decimal
from functools import lru_cache
from typing import Annotated

import httpx2 as httpx
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from stagix.config import Settings, get_settings
from stagix.db import get_session
from stagix.github_app import GitHubApp
from stagix.models import Task, ToolCall, UsageEvent, User
from stagix.orchestrator.auth import current_user
from stagix.orchestrator.pull_request import title_from_request
from stagix.orchestrator.runner import task_dir
from stagix.pricing import PRICES

router = APIRouter(prefix="/api")

Session = Annotated[AsyncSession, Depends(get_session)]
Config = Annotated[Settings, Depends(get_settings)]
CurrentUser = Annotated[str, Depends(current_user)]


@lru_cache
def get_github_app() -> GitHubApp:
    settings = get_settings()
    if not settings.github_app_id:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The GitHub App is not configured.")
    return GitHubApp(settings.github_app_id, settings.github_app_private_key_path.read_text())


GitHub = Annotated[GitHubApp, Depends(get_github_app)]


class TaskCreate(BaseModel):
    repo: str
    request: str = Field(default="", max_length=20_000)
    issue_number: int | None = Field(default=None, ge=1)
    model: str | None = Field(default=None, max_length=100)
    # Optional lower limits for this task. They can never exceed the platform's own.
    max_turns: int | None = Field(default=None, ge=1)
    max_seconds: int | None = Field(default=None, ge=10)
    max_tokens: int | None = Field(default=None, ge=1000)


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    repo: str
    issue_number: int | None
    request: str
    model: str | None
    status: str
    created_by: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error: str | None
    branch: str | None
    pr_url: str | None
    max_turns: int
    max_seconds: int
    max_tokens: int
    tokens_used: int
    cost_usd: Decimal
    model_calls: int


class ToolCallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    created_at: datetime
    server: str
    tool: str
    arguments: str
    ok: bool
    duration_ms: int


TOTAL_TOKENS = (
    UsageEvent.input_tokens + UsageEvent.output_tokens + UsageEvent.cache_read_tokens + UsageEvent.cache_write_tokens
)


async def _with_usage(session: AsyncSession, tasks: list[Task]) -> list[TaskOut]:
    rows = await session.execute(
        select(
            UsageEvent.task_id,
            func.coalesce(func.sum(TOTAL_TOKENS), 0),
            func.coalesce(func.sum(UsageEvent.cost_usd), 0),
            func.count(),
        )
        .where(UsageEvent.task_id.in_([t.id for t in tasks]))
        .group_by(UsageEvent.task_id)
    )
    usage = {task_id: (int(tokens), Decimal(cost), calls) for task_id, tokens, cost, calls in rows}
    out = []
    for task in tasks:
        tokens, cost, calls = usage.get(task.id, (0, Decimal(0), 0))
        fields = {c.name: getattr(task, c.name) for c in Task.__table__.columns}
        out.append(
            TaskOut(**fields, title=title_from_request(task.request), tokens_used=tokens, cost_usd=cost, model_calls=calls)
        )
    return out


@router.get("/me")
async def me(user: CurrentUser, session: Session) -> dict:
    row = await session.scalar(select(User).where(User.login == user))
    return {"login": user, "name": row.name if row else None, "avatar_url": row.avatar_url if row else None}


@router.get("/config")
async def config(user: CurrentUser, settings: Config) -> dict:
    """What the task form offers."""
    return {
        "repos": settings.allowed_repos,
        "models": sorted(PRICES),
        "default_model": settings.default_model,
        "limits": {
            "max_turns": settings.task_max_turns,
            "max_seconds": settings.task_max_seconds,
            "max_tokens": settings.task_max_tokens,
        },
    }


@router.post("/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(body: TaskCreate, session: Session, settings: Config, user: CurrentUser, github: GitHub) -> TaskOut:
    if body.repo not in settings.allowed_repos:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Repo {body.repo!r} is not available on this platform.")
    if body.model is not None and body.model not in PRICES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Model {body.model!r} is not available.")
    try:
        if not await github.can_write(body.repo, user):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"You do not have write access to {body.repo}.")
        request = body.request.strip()
        if not request and body.issue_number:
            request = await github.issue_text(body.repo, body.issue_number)
    except httpx.HTTPError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"GitHub could not be asked: {type(exc).__name__}.") from exc
    if not request:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Describe the task or give an issue number.")

    task = Task(
        repo=body.repo,
        request=request,
        issue_number=body.issue_number,
        model=body.model,
        created_by=user,
        max_turns=min(body.max_turns or settings.task_max_turns, settings.task_max_turns),
        max_seconds=min(body.max_seconds or settings.task_max_seconds, settings.task_max_seconds),
        max_tokens=min(body.max_tokens or settings.task_max_tokens, settings.task_max_tokens),
    )
    session.add(task)
    await session.commit()
    await session.refresh(task)
    return (await _with_usage(session, [task]))[0]


@router.get("/tasks", response_model=list[TaskOut])
async def list_tasks(session: Session, user: CurrentUser, limit: int = 50) -> list[TaskOut]:
    tasks = await session.scalars(select(Task).order_by(Task.created_at.desc()).limit(min(limit, 200)))
    return await _with_usage(session, list(tasks))


async def _task(task_id: uuid.UUID, session: AsyncSession) -> Task:
    task = await session.get(Task, task_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found.")
    return task


@router.get("/tasks/{task_id}", response_model=TaskOut)
async def get_task(task_id: uuid.UUID, session: Session, user: CurrentUser) -> TaskOut:
    return (await _with_usage(session, [await _task(task_id, session)]))[0]


@router.get("/tasks/{task_id}/tool-calls", response_model=list[ToolCallOut])
async def tool_calls(task_id: uuid.UUID, session: Session, user: CurrentUser) -> list[ToolCall]:
    """Calls the task made through the MCP gateway."""
    await _task(task_id, session)
    return list(await session.scalars(select(ToolCall).where(ToolCall.task_id == task_id).order_by(ToolCall.id)))


ARTIFACTS = {
    "diff": ("diff.patch", "text/plain"),
    "transcript": ("out/transcript.jsonl", "application/x-ndjson"),
    "result": ("out/result.json", "application/json"),
}


@router.get("/tasks/{task_id}/{artifact}")
async def get_artifact(
    task_id: uuid.UUID, artifact: str, session: Session, settings: Config, user: CurrentUser
) -> FileResponse:
    """The diff, transcript or result of a task, once it has run."""
    if artifact not in ARTIFACTS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found.")
    await _task(task_id, session)
    name, media_type = ARTIFACTS[artifact]
    path = task_dir(settings, task_id) / name
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This task has no such file yet.")
    return FileResponse(path, media_type=media_type)
