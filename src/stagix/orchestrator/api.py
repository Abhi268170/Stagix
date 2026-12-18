"""Tasks: starting them, listing them and reading their results."""
import re
import uuid
from datetime import datetime
from decimal import Decimal
from functools import lru_cache
from typing import Annotated

import httpx2 as httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from stagix.config import Settings, get_settings
from stagix.db import get_session
from stagix.github_app import GitHubApp
from stagix.models import BusinessUnit, Membership, Project, ProjectRepo, Task, ToolCall, UsageEvent
from stagix.orchestrator import org as rules
from stagix.orchestrator.org import Roles
from stagix.orchestrator.org_api import Me, need_org
from stagix.orchestrator.pull_request import title_from_request
from stagix.orchestrator.runner import task_dir

router = APIRouter(prefix="/api")

Session = Annotated[AsyncSession, Depends(get_session)]
Config = Annotated[Settings, Depends(get_settings)]

DOCUMENT_TYPES = (".md", ".txt", ".pdf", ".docx")
MAX_DOCUMENT_BYTES = 5 * 1024 * 1024


@lru_cache
def get_github_app() -> GitHubApp:
    settings = get_settings()
    if not settings.github_app_id:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The GitHub App is not configured.")
    return GitHubApp(settings.github_app_id, settings.github_app_private_key_path.read_text())


GitHub = Annotated[GitHubApp, Depends(get_github_app)]


class TaskOut(BaseModel):
    id: uuid.UUID
    # Whether the viewer may open the request, transcript and changes. Without it they get numbers only.
    can_view_content: bool
    title: str | None
    request: str | None
    project_id: uuid.UUID | None
    project_name: str | None
    repo: str
    source: str
    issue_number: int | None
    document_name: str | None
    model: str | None
    tools: list[str]
    status: str
    created_by: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error: str | None
    branch: str | None
    pr_url: str | None
    max_tokens: int
    reserved_usd: Decimal
    tokens_used: int
    cost_usd: Decimal
    model_calls: int


class ToolCallOut(BaseModel):
    created_at: datetime
    server: str
    tool: str
    arguments: str
    ok: bool
    duration_ms: int


TOTAL_TOKENS = (
    UsageEvent.input_tokens + UsageEvent.output_tokens + UsageEvent.cache_read_tokens + UsageEvent.cache_write_tokens
)


def _sees_content(me: Roles, task: Task) -> bool:
    """Content is for the person who ran the task and the Project Manager of its project."""
    return task.created_by.lower() == me.login or (task.project_id is not None and task.project_id in me.manager_of)


def _sees_numbers(me: Roles, task: Task, project: Project | None) -> bool:
    return me.is_org_admin or (project is not None and project.bu_id in me.bu_head_of)


async def _present(session: AsyncSession, me: Roles, tasks: list[Task]) -> list[TaskOut]:
    rows = await session.execute(
        select(UsageEvent.task_id, func.coalesce(func.sum(TOTAL_TOKENS), 0), func.coalesce(func.sum(UsageEvent.cost_usd), 0), func.count())
        .where(UsageEvent.task_id.in_([t.id for t in tasks]))
        .group_by(UsageEvent.task_id)
    )  # fmt: skip
    usage = {task_id: (int(tokens), Decimal(cost), calls) for task_id, tokens, cost, calls in rows}
    project_ids = {t.project_id for t in tasks if t.project_id}
    projects = {p.id: p for p in await session.scalars(select(Project).where(Project.id.in_(project_ids)))} if project_ids else {}
    out = []
    for task in tasks:
        tokens, cost, calls = usage.get(task.id, (0, Decimal(0), 0))
        project = projects.get(task.project_id)
        content = _sees_content(me, task)
        out.append(
            TaskOut(
                id=task.id, can_view_content=content,
                title=title_from_request(task.request) if content else None,
                request=task.request if content else None,
                project_id=task.project_id, project_name=project.name if project else None,
                repo=task.repo, source=task.source, issue_number=task.issue_number if content else None,
                document_name=task.document_name if content else None, model=task.model, tools=task.tools or [],
                status=task.status, created_by=task.created_by, created_at=task.created_at, started_at=task.started_at,
                finished_at=task.finished_at, error=task.error if content else None, branch=task.branch if content else None,
                pr_url=task.pr_url if content else None, max_tokens=task.max_tokens, reserved_usd=task.reserved_usd,
                tokens_used=tokens, cost_usd=cost, model_calls=calls,
            )
        )  # fmt: skip
    return out


@router.get("/config")
async def config(me: Me, settings: Config) -> dict:
    return {"default_model": settings.default_model, "document_types": list(DOCUMENT_TYPES), "max_task_cost_usd": settings.task_max_cost_usd}


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]).strip("._")
    return cleaned[:120] or "document"


@router.post("/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    me: Me,
    session: Session,
    settings: Config,
    github: GitHub,
    project_id: Annotated[uuid.UUID, Form()],
    repo_id: Annotated[uuid.UUID, Form()],
    source: Annotated[str, Form()] = "typed",
    request: Annotated[str, Form(max_length=20_000)] = "",
    issue_number: Annotated[int | None, Form(ge=1)] = None,
    model: Annotated[str | None, Form(max_length=100)] = None,
    document: Annotated[UploadFile | None, File()] = None,
) -> TaskOut:
    org = need_org(me)
    project = await session.get(Project, project_id)
    member = await session.scalar(
        select(Membership).where(Membership.project_id == project_id, Membership.login == me.login).with_for_update()
    )
    if project is None or member is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are not on this project.")
    bu = await session.get(BusinessUnit, project.bu_id)
    repo = await session.get(ProjectRepo, repo_id)
    if repo is None or repo.project_id != project.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "That repo is not connected to this project.")

    # What the member may use, and what they chose.
    access = await rules.access_for_member(session, org, bu, project, member)
    open_models = [a["item"] for a in access if a["kind"] == "model" and a["open"]]
    chosen_model = model or member.preferred_model or (settings.default_model if settings.default_model in open_models else None)
    if chosen_model is None and open_models:
        chosen_model = open_models[0]
    if chosen_model not in open_models:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "That model is not open to you on this project. You can request it from the project page.")
    tools = [a["item"] for a in access if a["kind"] == "tool" and a["chosen"]]

    # What the agent is asked to do, from one of the three sources.
    text = request.strip()
    document_bytes, document_name = None, None
    if source == "github_issue":
        if not issue_number:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Give the issue number.")
        try:
            issue = await github.issue_text(repo.full_name, issue_number)
        except httpx.HTTPError as exc:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Issue #{issue_number} could not be read from GitHub.") from exc
        text = f"{issue}\n\n{text}".strip()
    elif source == "document":
        if document is None or not document.filename:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Attach the document.")
        document_name = _safe_name(document.filename)
        if not document_name.lower().endswith(DOCUMENT_TYPES):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Documents can be {', '.join(DOCUMENT_TYPES)}.")
        document_bytes = await document.read(MAX_DOCUMENT_BYTES + 1)
        if len(document_bytes) > MAX_DOCUMENT_BYTES:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The document is larger than 5 MB.")
        heading = text or f"Do the work described in {document_name}"
        text = f"{heading}\n\nThe specification for this task is the file /task/input/{document_name}. Read it in full before you start."
    elif source != "typed":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown source.")
    if not text:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Describe the task.")

    # Money: the task has to fit under every limit in the chain, and sets its share aside.
    levels = await rules.levels_for(session, org, bu, project, member)
    for level in levels:
        if level.remaining < settings.task_min_cost_usd:
            raise HTTPException(status.HTTP_403_FORBIDDEN, rules.WHO_TO_ASK[level.name])
    reserved = min([level.remaining for level in levels] + [settings.task_max_cost_usd])

    task = Task(
        project_id=project.id, repo=repo.full_name, request=text, source=source,
        issue_number=issue_number if source == "github_issue" else None, document_name=document_name,
        model=chosen_model, tools=tools, created_by=me.login, reserved_usd=reserved,
        max_turns=settings.task_max_turns, max_seconds=settings.task_max_seconds, max_tokens=settings.task_max_tokens,
    )  # fmt: skip
    session.add(task)
    await session.flush()
    if document_bytes is not None:
        folder = task_dir(settings, task.id) / "input"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / document_name).write_bytes(document_bytes)
    await session.commit()
    await session.refresh(task)
    return (await _present(session, me, [task]))[0]


@router.get("/tasks", response_model=list[TaskOut])
async def list_tasks(me: Me, session: Session, project_id: uuid.UUID | None = None, limit: int = 100) -> list[TaskOut]:
    """The tasks this person may see: their own, their projects' if they manage them, and numbers further up."""
    query = select(Task).outerjoin(Project, Project.id == Task.project_id)
    if not me.is_org_admin:
        query = query.where(
            (func.lower(Task.created_by) == me.login) | Task.project_id.in_(me.manager_of) | Project.bu_id.in_(me.bu_head_of)
        )
    if project_id is not None:
        query = query.where(Task.project_id == project_id)
    tasks = await session.scalars(query.order_by(Task.created_at.desc()).limit(min(limit, 300)))
    return await _present(session, me, list(tasks))


async def _task(task_id: uuid.UUID, session: AsyncSession, me: Roles, *, content: bool) -> Task:
    task = await session.get(Task, task_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found.")
    project = await session.get(Project, task.project_id) if task.project_id else None
    if _sees_content(me, task) or (not content and _sees_numbers(me, task, project)):
        return task
    raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the person who ran this task and its Project Manager can open it.")


@router.get("/tasks/{task_id}", response_model=TaskOut)
async def get_task(task_id: uuid.UUID, session: Session, me: Me) -> TaskOut:
    return (await _present(session, me, [await _task(task_id, session, me, content=False)]))[0]


@router.get("/tasks/{task_id}/tool-calls", response_model=list[ToolCallOut])
async def tool_calls(task_id: uuid.UUID, session: Session, me: Me) -> list[ToolCall]:
    """Calls the task made through the MCP gateway."""
    await _task(task_id, session, me, content=True)
    return list(await session.scalars(select(ToolCall).where(ToolCall.task_id == task_id).order_by(ToolCall.id)))


ARTIFACTS = {
    "diff": ("diff.patch", "text/plain"),
    "transcript": ("out/transcript.jsonl", "application/x-ndjson"),
    "result": ("out/result.json", "application/json"),
}


@router.get("/tasks/{task_id}/{artifact}")
async def get_artifact(task_id: uuid.UUID, artifact: str, session: Session, settings: Config, me: Me) -> FileResponse:
    """The diff, transcript or result of a task, once it has run."""
    if artifact not in ARTIFACTS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found.")
    await _task(task_id, session, me, content=True)
    name, media_type = ARTIFACTS[artifact]
    path = task_dir(settings, task_id) / name
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This task has no such file yet.")
    return FileResponse(path, media_type=media_type)
