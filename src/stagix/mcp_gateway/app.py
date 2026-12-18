"""MCP gateway: the only route from a sandbox to tool servers outside it.

One endpoint per upstream server, at /mcp/<name>. For each request the gateway
checks the task token and the task, lets through only the tools on that
server's allowlist, adds the upstream credential itself, and reports every tool
call to the orchestrator.

It speaks the MCP "streamable HTTP" transport as a pass-through: JSON-RPC
messages are POSTed, and the answer is JSON or a short event stream.
"""
import hmac
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2 as httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from stagix.config import MCPGatewaySettings, MCPServer, get_mcp_gateway_settings
from stagix.task_ledger import (
    BudgetExhausted,
    HttpOrchestratorLink,
    Ledger,
    OrchestratorLink,
    OrchestratorUnavailable,
    TaskNotActive,
    ToolCallReport,
)
from stagix.tokens import InvalidTaskToken, verify_task_token

log = logging.getLogger("stagix.mcp_gateway")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

FORWARDED_REQUEST_HEADERS = ("content-type", "accept", "mcp-session-id", "mcp-protocol-version")
FORWARDED_RESPONSE_HEADERS = ("content-type", "mcp-session-id")
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
MAX_LOGGED_ARGUMENTS = 4000


def denied(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def rpc_error(request_id, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32602, "message": message}}


def _rewrite_messages(body: bytes, content_type: str, rewrite) -> bytes:
    """Apply `rewrite` to every JSON-RPC message in a JSON or event-stream body."""
    if content_type.startswith("text/event-stream"):
        lines = []
        for line in body.split(b"\n"):
            if line.startswith(b"data:"):
                try:
                    line = b"data: " + json.dumps(rewrite(json.loads(line[5:]))).encode()
                except ValueError:
                    pass
            lines.append(line)
        return b"\n".join(lines)
    try:
        return json.dumps(rewrite(json.loads(body))).encode()
    except ValueError:
        return body


def _messages(body: bytes, content_type: str) -> list[dict]:
    found: list[dict] = []

    def collect(message):
        found.extend(m for m in (message if isinstance(message, list) else [message]) if isinstance(m, dict))
        return message

    _rewrite_messages(body, content_type, collect)
    return found


def create_app(
    settings: MCPGatewaySettings | None = None,
    *,
    link: OrchestratorLink | None = None,
    upstream_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    settings = settings or get_mcp_gateway_settings()
    public_key = settings.task_token_public_key_path.read_text()
    servers = settings.servers

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        own_link = link or HttpOrchestratorLink(settings.orchestrator_url, settings.stagix_internal_secret)
        app.state.ledger = Ledger(own_link)
        app.state.upstream = httpx.AsyncClient(timeout=httpx.Timeout(60, connect=10), transport=upstream_transport)
        yield
        await app.state.ledger.drain()
        await app.state.upstream.aclose()
        if link is None:
            await own_link.aclose()

    app = FastAPI(title="stagix MCP gateway", lifespan=lifespan)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/internal/revoke/{task_id}")
    async def revoke(task_id: uuid.UUID, request: Request) -> Response:
        given = request.headers.get("authorization", "")
        if not hmac.compare_digest(given, f"Bearer {settings.stagix_internal_secret}"):
            return denied(401, "Invalid internal credential.")
        app.state.ledger.revoke(task_id)
        return Response(status_code=204)

    @app.api_route("/mcp/{name}", methods=["GET", "DELETE"])
    async def no_stream(name: str) -> Response:
        """The gateway offers no server-initiated stream and keeps no sessions."""
        return Response(status_code=405, headers={"allow": "POST"})

    @app.post("/mcp/{name}")
    async def forward(name: str, request: Request) -> Response:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            return denied(401, "A task token is required.")
        try:
            claims = verify_task_token(token, public_key=public_key)
        except InvalidTaskToken:
            return denied(401, "The task token is invalid or has expired.")
        server: MCPServer | None = servers.get(name)
        if server is None:
            return denied(404, "No such tool server.")
        if claims.tool_servers is not None and name not in claims.tool_servers:
            log.warning("task %s asked for tool server %s, which is switched off for it", claims.task_id, name)
            return denied(403, "This tool server is not switched on for this task.")

        ledger: Ledger = app.state.ledger
        try:
            await ledger.admit(claims)
        except (TaskNotActive, BudgetExhausted):
            return denied(401, "The task for this token has ended.")
        except OrchestratorUnavailable:
            return denied(503, "The gateway cannot confirm the task right now.")

        body = await request.body()
        try:
            payload = json.loads(body)
        except ValueError:
            return denied(400, "The request body must be JSON.")
        requests_ = [m for m in (payload if isinstance(payload, list) else [payload]) if isinstance(m, dict)]
        calls = [m for m in requests_ if m.get("method") == "tools/call"]

        def tool_of(message: dict) -> str:
            params = message.get("params")
            return str(params.get("name")) if isinstance(params, dict) else ""

        def report(message: dict, ok: bool, started: float) -> None:
            params = message.get("params") if isinstance(message.get("params"), dict) else {}
            ledger.record_tool_call(
                ToolCallReport(
                    task_id=claims.task_id,
                    server=name,
                    tool=tool_of(message),
                    arguments=json.dumps(params.get("arguments"))[:MAX_LOGGED_ARGUMENTS],
                    ok=ok,
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
            )

        started = time.monotonic()
        refused = [m for m in calls if tool_of(m) not in server.allowed_tools]
        if refused:
            for message in refused:
                log.warning("task %s asked for tool %r on %s, which is not allowed", claims.task_id, tool_of(message), name)
                report(message, ok=False, started=started)
            errors = [rpc_error(m.get("id"), f"Tool {tool_of(m)!r} is not available.") for m in refused]
            return JSONResponse(errors if isinstance(payload, list) else errors[0])

        headers = {h: request.headers[h] for h in FORWARDED_REQUEST_HEADERS if h in request.headers}
        headers.update(server.headers)  # the upstream credential, added here and nowhere else
        try:
            upstream = await app.state.upstream.post(server.url, content=body, headers=headers)
        except httpx.HTTPError as exc:
            log.error("tool server %s failed for task %s: %s", name, claims.task_id, type(exc).__name__)
            for message in calls:
                report(message, ok=False, started=started)
            return denied(502, "The tool server could not be reached.")
        content = upstream.content
        if len(content) > MAX_RESPONSE_BYTES:
            return denied(502, "The tool server's answer was too large.")
        content_type = upstream.headers.get("content-type", "")

        if any(m.get("method") == "tools/list" for m in requests_):

            def only_allowed(message):
                for item in message if isinstance(message, list) else [message]:
                    result = item.get("result") if isinstance(item, dict) else None
                    if isinstance(result, dict) and isinstance(result.get("tools"), list):
                        result["tools"] = [t for t in result["tools"] if t.get("name") in server.allowed_tools]
                return message

            content = _rewrite_messages(content, content_type, only_allowed)

        if calls:
            answers = {m.get("id"): m for m in _messages(content, content_type)}
            for message in calls:
                answer = answers.get(message.get("id"), {})
                failed = "error" in answer or (answer.get("result") or {}).get("isError") or upstream.status_code >= 400
                report(message, ok=not failed, started=started)

        response_headers = {h: upstream.headers[h] for h in FORWARDED_RESPONSE_HEADERS if h in upstream.headers}
        return Response(content, status_code=upstream.status_code, headers=response_headers)

    return app


def app() -> FastAPI:
    """Entry point for `uvicorn stagix.mcp_gateway.app:app --factory`."""
    return create_app()
