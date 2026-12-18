"""The gateway against a fake provider and a fake orchestrator. No network, no real keys."""
import json
import time
import uuid
from decimal import Decimal

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient

from stagix.config import LLMGatewaySettings
from stagix.llm_gateway.app import create_app
from stagix.task_ledger import TaskState
from stagix.tokens import issue_task_token
from tests.test_tokens_and_pricing import keypair

REAL_KEY = "sk-ant-the-real-provider-key"
INTERNAL = "internal-secret"

MESSAGE = {
    "id": "msg_1",
    "type": "message",
    "role": "assistant",
    "model": "claude-opus-5-5",
    "content": [{"type": "text", "text": "hi"}],
    "stop_reason": "end_turn",
    "usage": {
        "input_tokens": 100,
        "output_tokens": 50,
        "cache_read_input_tokens": 1000,
        "cache_creation_input_tokens": 200,
        "cache_creation": {"ephemeral_5m_input_tokens": 200, "ephemeral_1h_input_tokens": 0},
    },
}

STREAM = (
    b'event: message_start\ndata: {"type":"message_start","message":{"id":"msg_2","model":"claude-opus-5-5",'
    b'"usage":{"input_tokens":30,"output_tokens":1,"cache_read_input_tokens":500,"cache_creation_input_tokens":0}}}\n\n'
    b'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"hi"}}\n\n'
    b'event: message_delta\ndata: {"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":70}}\n\n'
    b'event: message_stop\ndata: {"type":"message_stop"}\n\n'
)


async def in_chunks(data: bytes, size: int = 37):
    """Deliver a stream in pieces that cut events and lines at arbitrary points."""
    for start in range(0, len(data), size):
        yield data[start : start + size]


class FakeProvider:
    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.status != 200:
            return httpx.Response(self.status, json={"type": "error"}, headers={"retry-after": "7"})
        if request.url.path == "/v1/messages/count_tokens":
            return httpx.Response(200, json={"input_tokens": 12})
        if request.method == "GET":
            return httpx.Response(200, json={"data": []})
        if json.loads(request.content).get("stream"):
            return httpx.Response(200, content=in_chunks(STREAM), headers={"content-type": "text/event-stream"})
        return httpx.Response(200, json=MESSAGE, headers={"request-id": "req_1"})


class FakeOrchestrator:
    def __init__(self):
        self.active = True
        self.tokens_used = 0
        self.cost_used = Decimal(0)
        self.down = False
        self.reports = []

    async def task_state(self, task_id):
        if self.down:
            raise ConnectionError("orchestrator is down")
        return TaskState(active=self.active, tokens_used=self.tokens_used, cost_used=self.cost_used)

    async def report_usage(self, report):
        self.reports.append(report)

    async def report_tool_call(self, report):
        self.reports.append(report)

    def wait_for_reports(self, count=1):
        deadline = time.monotonic() + 2
        while len(self.reports) < count and time.monotonic() < deadline:
            time.sleep(0.01)
        return self.reports


@pytest.fixture
def gateway(tmp_path):
    private, public = keypair()
    public_path = tmp_path / "public.pem"
    public_path.write_text(public)
    settings = LLMGatewaySettings(
        anthropic_api_key=REAL_KEY,
        stagix_internal_secret=INTERNAL,
        task_token_public_key_path=public_path,
        anthropic_base_url="https://provider.invalid",
    )
    provider, orchestrator = FakeProvider(), FakeOrchestrator()
    app = create_app(settings, link=orchestrator, upstream_transport=httpx.MockTransport(provider))

    def token(max_tokens=1_000_000, ttl_seconds=60, task_id=None, **claims):
        return issue_task_token(
            task_id or uuid.uuid4(), max_tokens=max_tokens, ttl_seconds=ttl_seconds, private_key=private, **claims
        )

    with TestClient(app) as client:
        yield client, provider, orchestrator, token


def ask(client, token, **body):
    payload = {"model": "claude-opus-5-5", "max_tokens": 10, "messages": [{"role": "user", "content": "hi"}], **body}
    return client.post("/v1/messages", json=payload, headers={"x-api-key": token})


def test_request_without_a_token_is_refused(gateway):
    client, provider, _, _ = gateway

    assert client.post("/v1/messages", json={}).status_code == 401
    assert provider.requests == []


def test_a_provider_key_is_not_a_task_token(gateway):
    client, provider, _, _ = gateway

    assert ask(client, REAL_KEY).status_code == 401
    assert provider.requests == []


def test_expired_token_is_refused(gateway):
    client, provider, _, token = gateway

    assert ask(client, token(ttl_seconds=-1)).status_code == 401
    assert provider.requests == []


def test_the_real_key_replaces_the_task_token_on_the_way_out(gateway):
    client, provider, _, token = gateway
    task_token = token()

    response = ask(client, task_token)

    assert response.status_code == 200
    assert response.json() == MESSAGE
    sent = provider.requests[0]
    assert sent.headers["x-api-key"] == REAL_KEY
    assert "authorization" not in sent.headers
    assert task_token not in str(sent.headers)


def test_bearer_token_is_accepted(gateway):
    client, _, _, token = gateway
    payload = {"model": "claude-opus-5-5", "max_tokens": 10, "messages": []}

    response = client.post("/v1/messages", json=payload, headers={"authorization": f"Bearer {token()}"})

    assert response.status_code == 200


def test_usage_and_cost_are_reported_to_the_orchestrator(gateway):
    client, _, orchestrator, token = gateway
    task_id = uuid.uuid4()

    ask(client, token(task_id=task_id))

    (report,) = orchestrator.wait_for_reports()
    assert report.task_id == task_id
    assert report.model == "claude-opus-5-5"
    assert report.request_id == "req_1"
    assert (report.usage.input_tokens, report.usage.output_tokens) == (100, 50)
    assert (report.usage.cache_read_tokens, report.usage.cache_write_5m_tokens) == (1000, 200)
    # 100*4 + 50*20 + 1000*0.20 + 200*4*1.25, per million
    assert str(report.cost_usd) == "0.002600"


def test_a_stream_passes_through_unchanged_and_is_counted(gateway):
    client, _, orchestrator, token = gateway

    response = ask(client, token(), stream=True)

    assert response.content == STREAM
    assert response.headers["content-type"].startswith("text/event-stream")
    (report,) = orchestrator.wait_for_reports()
    assert (report.usage.input_tokens, report.usage.output_tokens, report.usage.cache_read_tokens) == (30, 70, 500)
    assert report.request_id == "msg_2"


def test_task_is_stopped_once_its_token_budget_is_used(gateway):
    client, provider, _, token = gateway
    task_token = token(max_tokens=1000)  # one call uses 1350

    assert ask(client, task_token).status_code == 200
    refused = ask(client, task_token)

    assert refused.status_code == 403
    assert refused.json()["error"]["type"] == "permission_error"
    assert len(provider.requests) == 1


def test_usage_stored_before_a_gateway_restart_still_counts(gateway):
    client, provider, orchestrator, token = gateway
    orchestrator.tokens_used = 5000

    assert ask(client, token(max_tokens=5000)).status_code == 403
    assert provider.requests == []


def test_token_of_a_finished_task_is_refused(gateway):
    client, provider, orchestrator, token = gateway
    orchestrator.active = False

    assert ask(client, token()).status_code == 401
    assert provider.requests == []


def test_revoking_a_task_stops_its_token_at_once(gateway):
    client, provider, _, token = gateway
    task_id = uuid.uuid4()
    task_token = token(task_id=task_id)
    assert ask(client, task_token).status_code == 200

    assert client.post(f"/internal/revoke/{task_id}").status_code == 401
    revoked = client.post(f"/internal/revoke/{task_id}", headers={"authorization": f"Bearer {INTERNAL}"})

    assert revoked.status_code == 204
    assert ask(client, task_token).status_code == 401
    assert len(provider.requests) == 1


def test_request_is_refused_when_the_orchestrator_cannot_be_asked(gateway):
    client, provider, orchestrator, token = gateway
    orchestrator.down = True

    assert ask(client, token()).status_code == 503
    assert provider.requests == []


def test_unknown_model_is_refused(gateway):
    client, provider, _, token = gateway

    response = ask(client, token(), model="some-other-model")

    assert response.status_code == 400
    assert provider.requests == []


def test_missing_model_gets_the_default(gateway):
    client, provider, _, token = gateway
    payload = {"max_tokens": 10, "messages": []}

    client.post("/v1/messages", json=payload, headers={"x-api-key": token()})

    assert json.loads(provider.requests[0].content)["model"] == "claude-opus-5-5"


@pytest.mark.parametrize("path", ["/v1/files", "/v1/messages/batches", "/v1/organizations/api_keys"])
def test_other_provider_endpoints_are_not_reachable(gateway, path):
    client, provider, _, token = gateway

    assert client.post(path, json={}, headers={"x-api-key": token()}).status_code == 404
    assert provider.requests == []


def test_token_counting_is_forwarded_but_not_billed(gateway):
    client, _, orchestrator, token = gateway
    payload = {"model": "claude-opus-5-5", "messages": []}

    response = client.post("/v1/messages/count_tokens", json=payload, headers={"x-api-key": token()})

    assert response.json() == {"input_tokens": 12}
    assert orchestrator.wait_for_reports(0) == []


def test_provider_errors_pass_through_and_are_not_counted(gateway):
    client, provider, orchestrator, token = gateway
    provider.status = 429

    response = ask(client, token())

    assert response.status_code == 429
    assert response.headers["retry-after"] == "7"
    assert orchestrator.reports == []


def test_task_is_stopped_once_its_money_is_used(gateway):
    client, provider, _, token = gateway
    task_token = token(max_cost_usd=Decimal("0.002"))  # one call costs 0.0026

    assert ask(client, task_token).status_code == 200
    refused = ask(client, task_token)

    assert refused.status_code == 403
    assert len(provider.requests) == 1


def test_money_spent_before_a_gateway_restart_still_counts(gateway):
    client, provider, orchestrator, token = gateway
    orchestrator.cost_used = Decimal("5")

    assert ask(client, token(max_cost_usd=Decimal("5"))).status_code == 403
    assert provider.requests == []


def test_a_task_may_use_only_the_models_it_was_given(gateway):
    client, provider, _, token = gateway
    task_token = token(models=["claude-haiku-5-5"])

    refused = ask(client, task_token)  # asks for claude-opus-5-5

    assert refused.status_code == 403
    assert "claude-haiku-5-5" in refused.json()["error"]["message"]
    assert provider.requests == []
    assert ask(client, task_token, model="claude-haiku-5-5").status_code == 200
