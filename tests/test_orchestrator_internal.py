import uuid

from sqlalchemy import create_engine, text

from stagix.config import get_settings

from tests.conftest import ok, start_task


def internal():
    return {"authorization": f"Bearer {get_settings().stagix_internal_secret}"}


def set_status(task_id, status):
    engine = create_engine(get_settings().database_url)
    with engine.begin() as conn:
        conn.execute(text("update tasks set status = :s where id = :i"), {"s": status, "i": task_id})
    engine.dispose()


def usage(task_id, request_id, **tokens):
    counts = {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0, **tokens}
    return {"task_id": task_id, "model": "claude-opus-5-5", "cost_usd": "0.001", "request_id": request_id, **counts}


def test_internal_endpoints_need_the_internal_secret(anonymous):
    client = anonymous
    assert client.get(f"/internal/tasks/{uuid.uuid4()}/gateway-state").status_code == 401
    assert client.post("/internal/usage", json={}, headers={"authorization": "Bearer wrong"}).status_code == 401


def test_only_a_running_task_is_active(world, act):
    client = act("mo")
    task_id = ok(start_task(client, world), 201)["id"]
    url = f"/internal/tasks/{task_id}/gateway-state"

    assert client.get(url, headers=internal()).json() == {"active": False, "tokens_used": 0, "cost_used": "0"}
    set_status(task_id, "running")
    assert client.get(url, headers=internal()).json()["active"] is True
    set_status(task_id, "succeeded")
    assert client.get(url, headers=internal()).json()["active"] is False


def test_unknown_task_is_not_active(anonymous):
    client = anonymous
    state = client.get(f"/internal/tasks/{uuid.uuid4()}/gateway-state", headers=internal()).json()

    assert state == {"active": False, "tokens_used": 0, "cost_used": "0"}


def test_usage_adds_up_and_a_repeated_report_is_stored_once(world, act):
    client = act("mo")
    task_id = ok(start_task(client, world), 201)["id"]
    first = usage(task_id, f"req_{uuid.uuid4()}", input_tokens=100, output_tokens=50, cache_read_tokens=1000)
    second = usage(task_id, f"req_{uuid.uuid4()}", input_tokens=10, cache_write_tokens=5)

    for report in (first, first, second):
        assert client.post("/internal/usage", json=report, headers=internal()).status_code == 204

    state = client.get(f"/internal/tasks/{task_id}/gateway-state", headers=internal()).json()
    assert (state["tokens_used"], state["cost_used"]) == (1165, "0.002000")


def test_usage_for_an_unknown_task_is_refused(anonymous):
    client = anonymous
    report = usage(str(uuid.uuid4()), "req_x", input_tokens=1)

    assert client.post("/internal/usage", json=report, headers=internal()).status_code == 404


def test_usage_and_tool_calls_show_up_on_the_task(world, act):
    client = act("mo")
    task_id = ok(start_task(client, world), 201)["id"]
    client.post("/internal/usage", json=usage(task_id, f"req_{uuid.uuid4()}", input_tokens=10, output_tokens=5), headers=internal())
    call = {"task_id": task_id, "server": "context7", "tool": "query-docs", "arguments": '{"q": "flask"}', "ok": True, "duration_ms": 12}

    assert client.post("/internal/tool-calls", json=call).status_code == 401
    assert client.post("/internal/tool-calls", json=call, headers=internal()).status_code == 204

    task = client.get(f"/api/tasks/{task_id}").json()
    assert (task["tokens_used"], task["model_calls"], task["cost_usd"]) == (15, 1, "0.001000")
    (stored,) = client.get(f"/api/tasks/{task_id}/tool-calls").json()
    assert (stored["server"], stored["tool"], stored["ok"]) == ("context7", "query-docs", True)
