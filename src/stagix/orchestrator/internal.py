"""Endpoints the gateways call. Not for engineers or sandboxes."""
import hmac
import uuid
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from stagix.config import Settings, get_settings
from stagix.db import get_session
from stagix.models import Task, TaskStatus, ToolCall, UsageEvent


def require_internal(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str, Header()] = "",
) -> None:
    if not hmac.compare_digest(authorization, f"Bearer {settings.stagix_internal_secret}"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid internal credential.")


router = APIRouter(prefix="/internal", dependencies=[Depends(require_internal)])
Session = Annotated[AsyncSession, Depends(get_session)]

TOTAL_TOKENS = (
    UsageEvent.input_tokens
    + UsageEvent.output_tokens
    + UsageEvent.cache_read_tokens
    + UsageEvent.cache_write_tokens
)


class GatewayState(BaseModel):
    active: bool
    tokens_used: int
    cost_used: Decimal = Decimal(0)


class UsageIn(BaseModel):
    task_id: uuid.UUID
    model: str = Field(max_length=100)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cache_read_tokens: int = Field(ge=0)
    cache_write_tokens: int = Field(ge=0)
    cost_usd: Decimal = Field(ge=0)
    request_id: str | None = Field(default=None, max_length=100)


@router.get("/tasks/{task_id}/gateway-state", response_model=GatewayState)
async def gateway_state(task_id: uuid.UUID, session: Session) -> GatewayState:
    """Whether a task's token should still be accepted, and the tokens it has used so far."""
    task = await session.get(Task, task_id)
    if task is None:
        return GatewayState(active=False, tokens_used=0)
    used, cost = (
        await session.execute(
            select(func.coalesce(func.sum(TOTAL_TOKENS), 0), func.coalesce(func.sum(UsageEvent.cost_usd), 0)).where(
                UsageEvent.task_id == task_id
            )
        )
    ).one()
    return GatewayState(active=task.status == TaskStatus.RUNNING, tokens_used=int(used), cost_used=Decimal(cost))


@router.post("/usage", status_code=status.HTTP_204_NO_CONTENT)
async def record_usage(body: UsageIn, session: Session) -> Response:
    """Store one model call. A repeated report for the same request is ignored."""
    if await session.get(Task, body.task_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found.")
    await session.execute(
        insert(UsageEvent).values(**body.model_dump()).on_conflict_do_nothing(index_elements=["request_id"])
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class ToolCallIn(BaseModel):
    task_id: uuid.UUID
    server: str = Field(max_length=100)
    tool: str = Field(max_length=200)
    arguments: str = Field(max_length=10_000)
    ok: bool
    duration_ms: int = Field(ge=0)


@router.post("/tool-calls", status_code=status.HTTP_204_NO_CONTENT)
async def record_tool_call(body: ToolCallIn, session: Session) -> Response:
    """Store one tool call made through the MCP gateway."""
    if await session.get(Task, body.task_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found.")
    session.add(ToolCall(**body.model_dump()))
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
