"""The MCP gateway against a fake tool server and a fake orchestrator."""
import json
import uuid

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient

from stagix.config import MCPGatewaySettings, MCPServer
from stagix.mcp_gateway.app import create_app
from stagix.tokens import issue_task_token
from tests.test_llm_gateway import FakeOrchestrator
from tests.test_tokens_and_pricing import keypair

TOOLS = [{"name": "search"}, {"name": "delete-everything"}]


class Settings(MCPGatewaySettings):
    @property
    def servers(self):
        return {
            "docs": MCPServer(
                url="https://tools.invalid/mcp", allowed_tools=["search"], headers={"X-Upstream-Key": "upstream-secret"}
            )
        }


class FakeToolServer:
    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.as_event_stream = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        message = json.loads(request.content)
        if message["method"] == "tools/list":
            answer = {"jsonrpc": "2.0", "id": message["id"], "result": {"tools": TOOLS}}
        elif message["params"]["arguments"].get("fail"):
            answer = {"jsonrpc": "2.0", "id": message["id"], "result": {"isError": True, "content": []}}
        else:
            answer = {"jsonrpc": "2.0", "id": message["id"], "result": {"content": [{"type": "text", "text": "found"}]}}
        if self.as_event_stream:
            body = f"event: message\ndata: {json.dumps(answer)}\n\n".encode()
            return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})
        return httpx.Response(200, json=answer)


@pytest.fixture
def gateway(tmp_path):
    private, public = keypair()
    (tmp_path / "public.pem").write_text(public)
    settings = Settings(stagix_internal_secret="internal", task_token_public_key_path=tmp_path / "public.pem")
    server, orchestrator = FakeToolServer(), FakeOrchestrator()
    app = create_app(settings, link=orchestrator, upstream_transport=httpx.MockTransport(server))
    task_id = uuid.uuid4()
    token = issue_task_token(task_id, max_tokens=1000, ttl_seconds=60, private_key=private)
    with TestClient(app) as client:
        client.private_key = private
        yield client, server, orchestrator, token, task_id


def call(client, token, tool="search", arguments=None, server="docs"):
    message = {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": tool, "arguments": arguments or {"q": "flask"}}}
    return client.post(f"/mcp/{server}", json=message, headers={"authorization": f"Bearer {token}"})


def test_a_task_token_is_required(gateway):
    client, server, _, _, _ = gateway

    assert client.post("/mcp/docs", json={}).status_code == 401
    assert client.post("/mcp/docs", json={}, headers={"authorization": "Bearer nonsense"}).status_code == 401
    assert server.requests == []


def test_allowed_tool_is_forwarded_with_the_upstream_credential_and_logged(gateway):
    client, server, orchestrator, token, task_id = gateway

    response = call(client, token)

    assert response.json()["result"]["content"][0]["text"] == "found"
    sent = server.requests[0]
    assert sent.headers["x-upstream-key"] == "upstream-secret"
    assert "authorization" not in sent.headers  # the task token stays at the gateway
    (report,) = orchestrator.wait_for_reports()
    assert (report.task_id, report.server, report.tool, report.ok) == (task_id, "docs", "search", True)
    assert json.loads(report.arguments) == {"q": "flask"}


def test_tool_outside_the_allowlist_is_refused_and_logged(gateway):
    client, server, orchestrator, token, _ = gateway

    response = call(client, token, tool="delete-everything")

    assert response.status_code == 200
    assert response.json()["error"]["message"] == "Tool 'delete-everything' is not available."
    assert server.requests == []
    (report,) = orchestrator.wait_for_reports()
    assert (report.tool, report.ok) == ("delete-everything", False)


@pytest.mark.parametrize("as_event_stream", [False, True])
def test_tool_list_shows_only_allowed_tools(gateway, as_event_stream):
    client, server, _, token, _ = gateway
    server.as_event_stream = as_event_stream

    response = client.post(
        "/mcp/docs",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers={"authorization": f"Bearer {token}"},
    )

    text = response.text
    payload = json.loads(text.split("data: ", 1)[1].split("\n")[0]) if as_event_stream else response.json()
    assert [tool["name"] for tool in payload["result"]["tools"]] == ["search"]


def test_a_tool_error_is_logged_as_failed(gateway):
    client, _, orchestrator, token, _ = gateway

    call(client, token, arguments={"fail": True})

    assert orchestrator.wait_for_reports()[0].ok is False


def test_unknown_server_and_other_methods_are_refused(gateway):
    client, _, _, token, _ = gateway

    assert call(client, token, server="internal-wiki").status_code == 404
    assert client.get("/mcp/docs").status_code == 405


def test_token_of_a_finished_or_revoked_task_is_refused(gateway):
    client, server, orchestrator, token, task_id = gateway
    assert call(client, token).status_code == 200

    assert client.post(f"/internal/revoke/{task_id}").status_code == 401
    assert client.post(f"/internal/revoke/{task_id}", headers={"authorization": "Bearer internal"}).status_code == 204

    assert call(client, token).status_code == 401
    assert len(server.requests) == 1


def test_a_task_may_use_only_the_tool_servers_switched_on_for_it(gateway):
    client, server, _, _, _ = gateway
    without = issue_task_token(uuid.uuid4(), max_tokens=1000, ttl_seconds=60, private_key=client.private_key, tool_servers=[])
    with_docs = issue_task_token(uuid.uuid4(), max_tokens=1000, ttl_seconds=60, private_key=client.private_key, tool_servers=["docs"])

    assert call(client, without).status_code == 403
    assert server.requests == []
    assert call(client, with_docs).status_code == 200
