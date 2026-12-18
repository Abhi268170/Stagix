"""The orchestrator: web UI, API, sign-in, and the worker that runs tasks."""
import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.sessions import SessionMiddleware

from stagix.config import get_settings
from stagix.db import get_session
from stagix.orchestrator.api import router as api_router
from stagix.orchestrator.auth import router as auth_router
from stagix.orchestrator.internal import router as internal_router
from stagix.orchestrator.org_api import router as org_router
from stagix.orchestrator.worker import run_worker

STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    worker = asyncio.create_task(run_worker(settings)) if settings.worker_enabled else None
    yield
    if worker:
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = FastAPI(title="stagix orchestrator", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    SessionMiddleware,
    secret_key=get_settings().stagix_session_secret,
    session_cookie="stagix_session",
    max_age=7 * 24 * 3600,
    same_site="lax",  # the cookie is not sent on cross-site POSTs
    https_only=get_settings().public_url.startswith("https://"),
)
app.include_router(internal_router)
app.include_router(auth_router)
app.include_router(org_router)
app.include_router(api_router)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/healthz")
async def healthz(session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, str]:
    await session.execute(text("select 1"))
    return {"status": "ok", "database": "ok"}


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC / "index.html", headers={"cache-control": "no-cache"})
