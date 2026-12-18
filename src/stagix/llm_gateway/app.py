"""LLM gateway: the only route from a sandbox to a model provider.

It accepts per-task tokens, never provider keys. For each request it checks the
token, the task and its budget, routes by model name, adds the real provider
key, streams the response back unchanged, and counts the tokens used.

This is a pass-through proxy, so it forwards request and response bytes over
plain HTTP instead of rebuilding calls with a provider SDK.
"""
import hmac
import json
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2 as httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

from stagix.config import LLMGatewaySettings, get_llm_gateway_settings
from stagix.task_ledger import (
    BudgetExhausted,
    HttpOrchestratorLink,
    Ledger,
    OrchestratorLink,
    OrchestratorUnavailable,
    TaskNotActive,
    UsageReport,
)
from stagix.llm_gateway.sse import UsageReader
from stagix.pricing import PRICES, cost_usd, is_known_model
from stagix.tokens import InvalidTaskToken, verify_task_token

log = logging.getLogger("stagix.llm_gateway")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

# Request headers passed to the provider. Credentials are never forwarded.
FORWARDED_REQUEST_HEADERS = ("content-type", "accept", "anthropic-version", "anthropic-beta", "user-agent")
FORWARDED_RESPONSE_HEADERS = ("content-type", "request-id", "retry-after")


def error(status: int, kind: str, message: str) -> JSONResponse:
    """An error in the provider's own format, so client SDKs report it properly."""
    return JSONResponse({"type": "error", "error": {"type": kind, "message": message}}, status_code=status)


def _is_allowed(method: str, path: str) -> bool:
    if method == "POST":
        return path in ("messages", "messages/count_tokens")
    if method == "GET":
        return path == "models" or (path.startswith("models/") and path.count("/") == 1)
    return False


def _task_token(request: Request) -> str | None:
    if key := request.headers.get("x-api-key"):
        return key
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    return value if scheme.lower() == "bearer" and value else None


def create_app(
    settings: LLMGatewaySettings | None = None,
    *,
    link: OrchestratorLink | None = None,
    upstream_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    settings = settings or get_llm_gateway_settings()
    public_key = settings.task_token_public_key_path.read_text()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        own_link = link or HttpOrchestratorLink(settings.orchestrator_url, settings.stagix_internal_secret)
        app.state.ledger = Ledger(own_link)
        app.state.upstream = httpx.AsyncClient(
            base_url=settings.anthropic_base_url,
            timeout=httpx.Timeout(600, connect=10),
            transport=upstream_transport,
        )
        yield
        await app.state.ledger.drain()
        await app.state.upstream.aclose()
        if link is None:
            await own_link.aclose()

    app = FastAPI(title="stagix LLM gateway", lifespan=lifespan)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/internal/revoke/{task_id}")
    async def revoke(task_id: uuid.UUID, request: Request) -> Response:
        """Called by the orchestrator when a task ends, so its token stops working at once."""
        given = request.headers.get("authorization", "")
        if not hmac.compare_digest(given, f"Bearer {settings.stagix_internal_secret}"):
            return error(401, "authentication_error", "Invalid internal credential.")
        app.state.ledger.revoke(task_id)
        return Response(status_code=204)

    @app.api_route("/v1/{path:path}", methods=["GET", "POST"])
    async def proxy(path: str, request: Request) -> Response:
        token = _task_token(request)
        if token is None:
            return error(401, "authentication_error", "A task token is required.")
        try:
            claims = verify_task_token(token, public_key=public_key)
        except InvalidTaskToken:
            return error(401, "authentication_error", "The task token is invalid or has expired.")

        if not _is_allowed(request.method, path):
            return error(404, "not_found_error", "This endpoint is not available through the gateway.")

        ledger: Ledger = app.state.ledger
        try:
            await ledger.admit(claims)
        except TaskNotActive:
            return error(401, "authentication_error", "The task for this token has ended.")
        except BudgetExhausted:
            return error(403, "permission_error", "The budget for this task is used up.")
        except OrchestratorUnavailable:
            log.error("orchestrator unavailable; refusing request for task %s", claims.task_id)
            return error(503, "api_error", "The gateway cannot confirm the task right now.")

        body = await request.body()
        requested_model = None
        if request.method == "POST":
            try:
                payload = json.loads(body)
            except ValueError:
                payload = None
            if not isinstance(payload, dict):
                return error(400, "invalid_request_error", "The request body must be a JSON object.")
            requested_model = payload.get("model")
            if requested_model is None:
                requested_model = payload["model"] = settings.default_model
                body = json.dumps(payload).encode()
            if not isinstance(requested_model, str) or not is_known_model(requested_model):
                allowed = ", ".join(sorted(PRICES))
                return error(400, "invalid_request_error", f"Model not available here. Available: {allowed}.")
            if claims.models is not None and requested_model not in claims.models:
                allowed = ", ".join(sorted(claims.models))
                return error(403, "permission_error", f"This task may not use that model. Allowed: {allowed}.")

        headers = {name: request.headers[name] for name in FORWARDED_REQUEST_HEADERS if name in request.headers}
        headers["x-api-key"] = settings.anthropic_api_key
        headers["accept-encoding"] = "identity"
        upstream: httpx.AsyncClient = app.state.upstream
        try:
            upstream_request = upstream.build_request(
                request.method, f"/v1/{path}", params=request.query_params, content=body, headers=headers
            )
            upstream_response = await upstream.send(upstream_request, stream=True)
        except httpx.HTTPError as exc:
            log.error("provider request failed for task %s: %s", claims.task_id, type(exc).__name__)
            return error(502, "api_error", "The model provider could not be reached.")

        response_headers = {
            name: value
            for name, value in upstream_response.headers.items()
            if name in FORWARDED_RESPONSE_HEADERS or name.startswith("anthropic-ratelimit-")
        }
        counts_usage = request.method == "POST" and path == "messages" and upstream_response.status_code == 200
        reader = UsageReader()

        def record() -> None:
            if not counts_usage:
                return
            model = reader.model if reader.model in PRICES else requested_model
            usage = reader.usage
            ledger.record(
                UsageReport(
                    task_id=claims.task_id,
                    model=model,
                    usage=usage,
                    cost_usd=cost_usd(model, usage),
                    request_id=upstream_response.headers.get("request-id") or reader.message_id,
                )
            )

        if upstream_response.headers.get("content-type", "").startswith("text/event-stream"):

            async def relay() -> AsyncIterator[bytes]:
                try:
                    async for chunk in upstream_response.aiter_raw():
                        reader.feed_stream(chunk)
                        yield chunk
                finally:
                    await upstream_response.aclose()
                    record()  # also runs if the client goes away mid-stream

            return StreamingResponse(relay(), status_code=upstream_response.status_code, headers=response_headers)

        content = await upstream_response.aread()
        await upstream_response.aclose()
        reader.feed_json(content)
        record()
        return Response(content, status_code=upstream_response.status_code, headers=response_headers)

    return app


def app() -> FastAPI:
    """Entry point for `uvicorn stagix.llm_gateway.app:app --factory`."""
    return create_app()
