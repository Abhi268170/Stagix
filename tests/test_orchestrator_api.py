import uuid

import pytest

from tests.conftest import REPO


def test_healthz_checks_the_database(anonymous):
    assert anonymous.get("/healthz").json() == {"status": "ok", "database": "ok"}


@pytest.mark.parametrize("path", ["/api/me", "/api/config", "/api/tasks", f"/api/tasks/{uuid.uuid4()}"])
def test_api_needs_a_signed_in_user(anonymous, path):
    assert anonymous.get(path).status_code == 401


def test_creating_a_task_needs_a_signed_in_user(anonymous):
    assert anonymous.post("/api/tasks", json={"repo": REPO, "request": "x"}).status_code == 401


def test_the_page_itself_is_public(anonymous):
    response = anonymous.get("/")

    assert response.status_code == 200
    assert "Sign in with GitHub" in response.text


def test_create_task_is_queued_with_the_platform_limits(client):
    response = client.post("/api/tasks", json={"repo": REPO, "request": "# Fix issue 7\n\nDetails", "issue_number": 7})

    assert response.status_code == 201
    task = response.json()
    assert task["status"] == "queued"
    assert task["title"] == "Fix issue 7"
    assert task["created_by"] == "tester"
    assert (task["issue_number"], task["model"], task["pr_url"]) == (7, None, None)
    assert (task["max_turns"], task["max_seconds"], task["max_tokens"]) == (60, 1800, 5_000_000)
    assert (task["tokens_used"], task["model_calls"]) == (0, 0)

    assert client.get(f"/api/tasks/{task['id']}").json() == task
    assert task["id"] in [t["id"] for t in client.get("/api/tasks").json()]


def test_limits_can_be_lowered_for_a_task_but_not_raised(client):
    body = {"repo": REPO, "request": "x", "max_turns": 3, "max_seconds": 999_999, "max_tokens": 50_000}

    task = client.post("/api/tasks", json=body).json()

    assert (task["max_turns"], task["max_seconds"], task["max_tokens"]) == (3, 1800, 50_000)


def test_an_issue_number_alone_uses_the_issue_text(client):
    task = client.post("/api/tasks", json={"repo": REPO, "issue_number": 9}).json()

    assert task["request"] == "# Issue 9 title\n\nIssue 9 body"
    assert task["title"] == "Issue 9 title"


def test_a_task_needs_a_request_or_an_issue(client):
    assert client.post("/api/tasks", json={"repo": REPO, "request": "  "}).status_code == 422


def test_user_without_write_access_to_the_repo_is_refused(client, github):
    github.writers.clear()

    response = client.post("/api/tasks", json={"repo": REPO, "request": "x"})

    assert response.status_code == 403
    assert "write access" in response.json()["detail"]


def test_repo_outside_the_allowlist_is_refused(client):
    assert client.post("/api/tasks", json={"repo": "someone/else", "request": "x"}).status_code == 403


def test_unknown_model_is_refused(client):
    assert client.post("/api/tasks", json={"repo": REPO, "request": "x", "model": "gpt-x"}).status_code == 422


def test_unknown_task_and_missing_files_are_404(client):
    task = client.post("/api/tasks", json={"repo": REPO, "request": "x"}).json()

    assert client.get(f"/api/tasks/{uuid.uuid4()}").status_code == 404
    assert client.get(f"/api/tasks/{task['id']}/diff").status_code == 404
    assert client.get(f"/api/tasks/{task['id']}/secrets").status_code == 404


def test_config_lists_what_the_form_offers(client):
    config = client.get("/api/config").json()

    assert config["repos"] == [REPO]
    assert config["default_model"] in config["models"]
