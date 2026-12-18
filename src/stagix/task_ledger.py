"""Per-task state kept by a gateway: is the task running, and how many tokens has it used.

The gateways have no database. They keep counts in memory, ask the orchestrator
about a task they have not seen (for example after a restart), and report every
model call and tool call back to the orchestrator, which stores it.
"""
import asyncio
import logging
import time
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

import httpx2 as httpx

from stagix.pricing import Usage
from stagix.tokens import TaskClaims

log = logging.getLogger("stagix.gateway")


class TaskNotActive(Exception):
    """The task has ended, so its token is no longer accepted."""


class BudgetExhausted(Exception):
    """The task has used its token budget."""


class OrchestratorUnavailable(Exception):
    """The orchestrator could not be asked about the task. The request is refused."""


@dataclass(frozen=True)
class TaskState:
    active: bool
    tokens_used: int
    cost_used: Decimal = Decimal(0)


@dataclass(frozen=True)
class UsageReport:
    task_id: uuid.UUID
    model: str
    usage: Usage
    cost_usd: Decimal
    request_id: str | None


@dataclass(frozen=True)
class ToolCallReport:
    task_id: uuid.UUID
    server: str
    tool: str
    arguments: str
    ok: bool
    duration_ms: int


class OrchestratorLink(Protocol):
    async def task_state(self, task_id: uuid.UUID) -> TaskState: ...

    async def report_usage(self, report: UsageReport) -> None: ...

    async def report_tool_call(self, report: ToolCallReport) -> None: ...


class HttpOrchestratorLink:
    def __init__(self, base_url: str, internal_secret: str) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers={"authorization": f"Bearer {internal_secret}"},
            timeout=10,
        )

    async def task_state(self, task_id: uuid.UUID) -> TaskState:
        response = await self._client.get(f"/internal/tasks/{task_id}/gateway-state")
        response.raise_for_status()
        body = response.json()
        return TaskState(
            active=bool(body["active"]), tokens_used=int(body["tokens_used"]), cost_used=Decimal(str(body.get("cost_used", 0)))
        )

    async def report_usage(self, report: UsageReport) -> None:
        u = report.usage
        response = await self._client.post(
            "/internal/usage",
            json={
                "task_id": str(report.task_id),
                "model": report.model,
                "input_tokens": u.input_tokens,
                "output_tokens": u.output_tokens,
                "cache_read_tokens": u.cache_read_tokens,
                "cache_write_tokens": u.cache_write_tokens,
                "cost_usd": str(report.cost_usd),
                "request_id": report.request_id,
            },
        )
        response.raise_for_status()

    async def report_tool_call(self, report: ToolCallReport) -> None:
        response = await self._client.post(
            "/internal/tool-calls",
            json={
                "task_id": str(report.task_id),
                "server": report.server,
                "tool": report.tool,
                "arguments": report.arguments,
                "ok": report.ok,
                "duration_ms": report.duration_ms,
            },
        )
        response.raise_for_status()

    async def aclose(self) -> None:
        await self._client.aclose()


@dataclass
class _Entry:
    active: bool
    tokens_used: int
    checked_at: float
    cost_used: Decimal = Decimal(0)
    revoked: bool = False  # set by the orchestrator when the task ends; never checked again


class Ledger:
    def __init__(self, link: OrchestratorLink, *, recheck_seconds: float = 30) -> None:
        self._link = link
        self._recheck_seconds = recheck_seconds
        self._entries: dict[uuid.UUID, _Entry] = {}
        self._reports: set[asyncio.Task] = set()

    async def admit(self, claims: TaskClaims) -> None:
        """Raise unless the task is running and still has budget."""
        entry = self._entries.get(claims.task_id)
        if entry is None or self._is_stale(entry):
            try:
                state = await self._link.task_state(claims.task_id)
            except Exception as exc:
                raise OrchestratorUnavailable(str(exc)) from exc
            used = max(state.tokens_used, entry.tokens_used if entry else 0)
            cost = max(state.cost_used, entry.cost_used if entry else Decimal(0))
            entry = _Entry(active=state.active, tokens_used=used, checked_at=time.monotonic(), cost_used=cost)
            self._entries[claims.task_id] = entry
        if not entry.active:
            raise TaskNotActive
        if entry.tokens_used >= claims.max_tokens:
            raise BudgetExhausted
        if claims.max_cost_usd is not None and entry.cost_used >= claims.max_cost_usd:
            raise BudgetExhausted

    def _is_stale(self, entry: _Entry) -> bool:
        """A running task is re-checked now and then; one seen as not running, sooner."""
        if entry.revoked:
            return False
        max_age = self._recheck_seconds if entry.active else min(self._recheck_seconds, 5)
        return time.monotonic() - entry.checked_at > max_age

    def record(self, report: UsageReport) -> None:
        """Count a finished model call and send it to the orchestrator in the background."""
        entry = self._entries.get(report.task_id)
        if entry is not None:
            entry.tokens_used += report.usage.total_tokens
            entry.cost_used += report.cost_usd
        self._in_background(report.task_id, "usage", lambda: self._link.report_usage(report))

    def record_tool_call(self, report: ToolCallReport) -> None:
        """Send a finished tool call to the orchestrator in the background."""
        self._in_background(report.task_id, "tool call", lambda: self._link.report_tool_call(report))

    def _in_background(self, task_id: uuid.UUID, what: str, send) -> None:
        task = asyncio.create_task(self._send(task_id, what, send))
        self._reports.add(task)
        task.add_done_callback(self._reports.discard)

    def revoke(self, task_id: uuid.UUID) -> None:
        self._entries[task_id] = _Entry(active=False, tokens_used=0, checked_at=time.monotonic(), revoked=True)

    async def _send(self, task_id: uuid.UUID, what: str, send, attempts: int = 5) -> None:
        for attempt in range(attempts):
            try:
                await send()
                return
            except Exception as exc:
                log.warning("%s report for task %s failed (attempt %d): %s", what, task_id, attempt + 1, exc)
                await asyncio.sleep(2**attempt)
        log.error("%s report for task %s was dropped after %d attempts", what, task_id, attempts)

    async def drain(self) -> None:
        """Wait for reports that are still being sent."""
        if self._reports:
            await asyncio.gather(*self._reports, return_exceptions=True)
