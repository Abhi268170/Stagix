"""Takes queued tasks and runs them, a few at a time."""
import asyncio
import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, text, update

from stagix.config import Settings
from stagix.db import get_sessionmaker
from stagix.models import Task, TaskStatus
from stagix.orchestrator.runner import run_task
from stagix.sandbox.docker import destroy_leftover_sandboxes

log = logging.getLogger("stagix.worker")

CLAIM = text(
    """
    update tasks set status = 'running', started_at = now()
    where id = (
        select id from tasks where status = 'queued'
        order by created_at for update skip locked limit 1
    )
    returning id
    """
)


async def recover_after_restart() -> None:
    """No task survives an orchestrator restart: remove their sandboxes and mark them failed."""
    removed = await destroy_leftover_sandboxes()
    async with get_sessionmaker()() as session:
        result = await session.execute(
            update(Task)
            .where(Task.status == TaskStatus.RUNNING)
            .values(
                status=TaskStatus.FAILED,
                error="The orchestrator restarted while this task was running.",
                finished_at=datetime.now(UTC),
            )
        )
        await session.commit()
    if removed or result.rowcount:
        log.warning("recovery: removed %d sandboxes, failed %d interrupted tasks", removed, result.rowcount)


async def _claim() -> uuid.UUID | None:
    async with get_sessionmaker()() as session:
        task_id = await session.scalar(CLAIM)
        await session.commit()
        return task_id


async def run_worker(settings: Settings) -> None:
    await recover_after_restart()
    running: set[asyncio.Task] = set()
    try:
        while True:
            running = {t for t in running if not t.done()}
            while len(running) < settings.max_concurrent_tasks and (task_id := await _claim()):
                log.info("starting task %s", task_id)
                running.add(asyncio.create_task(run_task(settings, task_id)))
            await asyncio.sleep(2)
    finally:
        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)


async def queued_count() -> int:
    async with get_sessionmaker()() as session:
        return len((await session.scalars(select(Task.id).where(Task.status == TaskStatus.QUEUED))).all())
