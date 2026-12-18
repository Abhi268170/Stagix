"""Starting tasks inside the organisation: membership, sources, money set aside, and who sees what."""
import io
import uuid

from stagix.config import get_settings
from tests.conftest import ok, start_task


def spend(db, task_id, cost, status="succeeded"):
    """Pretend a task ran and cost this much."""
    db(
        "insert into usage_events (task_id, model, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, cost_usd) "
        "values (:id, 'claude-opus-5-5', 1000, 100, 0, 0, :cost)", id=task_id, cost=cost,
    )  # fmt: skip
    db("update tasks set status = :s, finished_at = now() where id = :id", s=status, id=task_id)


def test_health_and_page_are_public_but_the_api_is_not(anonymous):
    assert anonymous.get("/healthz").json() == {"status": "ok", "database": "ok"}
    assert "stagix" in anonymous.get("/").text
    for path in ("/api/me", "/api/tasks", "/api/projects", "/api/org", "/api/spend", "/api/requests"):
        assert anonymous.get(path).status_code == 401
    assert anonymous.post("/api/tasks", data={"project_id": str(uuid.uuid4()), "repo_id": str(uuid.uuid4())}).status_code == 401


def test_a_member_starts_a_task_and_money_is_set_aside(world, act):
    task = ok(start_task(act("mo"), world, request="# Fix the parser\n\nDetails"), 201)

    assert (task["status"], task["title"], task["created_by"]) == ("queued", "Fix the parser", "mo")
    assert (task["project_name"], task["source"], task["model"]) == ("Converter", "typed", "claude-opus-5-5")
    assert task["tools"] == ["context7", "playwright"]
    assert task["reserved_usd"] == "2.0000"  # the most one task may set aside
    assert ok(act("mo").get(f"/api/projects/{world['project']}"))["mine"]["remaining_usd"] == "18.0000"


def test_only_members_of_the_project_can_start_tasks_on_it(world, act):
    assert start_task(act("zed"), world).status_code == 403
    assert start_task(act("bea"), world).status_code == 403  # heading the unit does not put you on the project
    assert start_task(act("mo"), world, repo_id=str(uuid.uuid4())).status_code == 422


def test_a_task_is_refused_when_the_member_has_nothing_left(world, act, db):
    ok(act("pam").patch(f"/api/memberships/{world['mo']}", json={"limit_usd": "3"}))
    first = ok(start_task(act("mo"), world), 201)
    assert first["reserved_usd"] == "2.0000"
    second = ok(start_task(act("mo"), world), 201)
    assert second["reserved_usd"] == "1.0000"  # only what is left

    refused = start_task(act("mo"), world)

    assert refused.status_code == 403
    assert refused.json()["detail"] == "Your limit on this project is used up. Ask the Project Manager for more."


def test_a_finished_task_frees_what_it_did_not_spend(world, act, db):
    ok(act("pam").patch(f"/api/memberships/{world['mo']}", json={"limit_usd": "2"}))
    task = ok(start_task(act("mo"), world), 201)
    assert start_task(act("mo"), world).status_code == 403

    spend(db, task["id"], "0.25")

    assert ok(act("mo").get(f"/api/projects/{world['project']}"))["mine"]["remaining_usd"] == "1.7500"
    assert start_task(act("mo"), world).status_code == 201


def test_every_level_of_the_chain_can_stop_a_task(world, act, db):
    task = ok(start_task(act("mo"), world), 201)
    spend(db, task["id"], "1.00")

    # The project's own limit.
    db("update projects set limit_usd = 1.02 where id = :id", id=world["project"])
    assert "project's limit" in start_task(act("mo"), world).json()["detail"]
    db("update projects set limit_usd = 100 where id = :id", id=world["project"])
    # The business unit's month.
    db("update business_units set monthly_limit_usd = 1.02 where id = :id", id=world["bu"])
    assert "business unit's limit" in start_task(act("mo"), world).json()["detail"]
    db("update business_units set monthly_limit_usd = 400 where id = :id", id=world["bu"])
    # The organisation's month.
    db("update organisations set monthly_limit_usd = 1.02")
    assert "organisation's limit" in start_task(act("mo"), world).json()["detail"]


def test_last_months_spend_does_not_count_against_a_monthly_limit(world, act, db):
    ok(act("pam").patch(f"/api/memberships/{world['mo']}", json={"limit_usd": "2"}))
    task = ok(start_task(act("mo"), world), 201)
    spend(db, task["id"], "2.00")
    assert start_task(act("mo"), world).status_code == 403

    db("update tasks set created_at = created_at - interval '40 days' where id = :id", id=task["id"])

    assert start_task(act("mo"), world).status_code == 201


def test_a_fixed_total_project_never_refills(world, act, db):
    db("update projects set limit_period = 'fixed' where id = :id", id=world["project"])
    ok(act("pam").patch(f"/api/memberships/{world['mo']}", json={"limit_usd": "2"}))
    task = ok(start_task(act("mo"), world), 201)
    spend(db, task["id"], "2.00")
    db("update tasks set created_at = created_at - interval '40 days' where id = :id", id=task["id"])

    assert start_task(act("mo"), world).status_code == 403


def test_the_task_uses_only_the_tools_the_member_left_on(world, act):
    ok(act("mo").patch(f"/api/memberships/{world['mo']}/choices", json={"tools_off": ["playwright"]}))
    ok(act("pam").put("/api/restrictions", json={"scope": "project", "scope_id": world["project"], "kind": "tool", "item": "context7", "off": True}))

    assert ok(start_task(act("mo"), world), 201)["tools"] == []


def test_the_model_must_be_open_to_the_member(world, act):
    ok(act("pam").put("/api/restrictions", json={"scope": "project", "scope_id": world["project"], "kind": "model", "item": "claude-fable-5-2", "off": True}))

    assert start_task(act("mo"), world, model="claude-fable-5-2").status_code == 403
    assert ok(start_task(act("mo"), world, model="claude-haiku-5-5"), 201)["model"] == "claude-haiku-5-5"

    ok(act("mo").patch(f"/api/memberships/{world['mo']}/choices", json={"preferred_model": "claude-sonnet-5-5"}))
    assert ok(start_task(act("mo"), world), 201)["model"] == "claude-sonnet-5-5"


def test_a_github_issue_as_the_source(world, act):
    task = ok(start_task(act("mo"), world, source="github_issue", issue_number="9", request="Keep it small."), 201)

    assert task["request"] == "# Issue 9 title\n\nIssue 9 body\n\nKeep it small."
    assert (task["title"], task["issue_number"], task["source"]) == ("Issue 9 title", 9, "github_issue")
    assert start_task(act("mo"), world, source="github_issue").status_code == 422


def test_a_document_as_the_source(world, act):
    data = {"project_id": world["project"], "repo_id": world["repo"], "source": "document", "request": "Build the export feature"}
    files = {"document": ("../My Spec (v2).md", io.BytesIO(b"# Export\n\nAdd CSV export."), "text/markdown")}

    task = ok(act("mo").post("/api/tasks", data=data, files=files), 201)

    assert task["document_name"] == "My_Spec_v2_.md"  # no folders, no odd characters
    assert task["title"] == "Build the export feature"
    assert "/task/input/My_Spec_v2_.md" in task["request"]
    stored = get_settings().data_dir / "tasks" / task["id"] / "input" / "My_Spec_v2_.md"
    assert stored.read_bytes() == b"# Export\n\nAdd CSV export."


def test_documents_are_limited_in_type_and_size(world, act):
    data = {"project_id": world["project"], "repo_id": world["repo"], "source": "document"}

    assert act("mo").post("/api/tasks", data=data).status_code == 422
    wrong = act("mo").post("/api/tasks", data=data, files={"document": ("run.exe", io.BytesIO(b"x"))})
    assert wrong.status_code == 422
    big = act("mo").post("/api/tasks", data=data, files={"document": ("big.txt", io.BytesIO(b"x" * (5 * 1024 * 1024 + 1)))})
    assert big.status_code == 413


def test_a_task_needs_something_to_do(world, act):
    assert start_task(act("mo"), world, request="   ").status_code == 422


def test_who_sees_what_of_a_task(world, act):
    pam = act("pam")
    ok(pam.post(f"/api/projects/{world['project']}/members", json={"login": "zed", "limit_usd": "5"}), 201)
    task = ok(start_task(act("mo"), world, request="Secret client feature"), 201)
    url = f"/api/tasks/{task['id']}"

    # The member who ran it, and the Project Manager, see everything.
    for person in ("mo", "pam"):
        seen = ok(act(person).get(url))
        assert (seen["can_view_content"], seen["title"]) == (True, "Secret client feature")
        assert act(person).get(f"{url}/diff").status_code == 404  # allowed, but nothing has run yet

    # Another member of the same project sees nothing of it.
    assert act("zed").get(url).status_code == 403
    assert ok(act("zed").get("/api/tasks")) == []

    # The unit head and the organisation admin see numbers only.
    for person in ("bea", "ada"):
        seen = ok(act(person).get(url))
        assert (seen["can_view_content"], seen["title"], seen["request"], seen["pr_url"]) == (False, None, None, None)
        assert (seen["created_by"], seen["project_name"], seen["cost_usd"]) == ("mo", "Converter", "0")
        for part in ("diff", "transcript", "result", "tool-calls"):
            assert act(person).get(f"{url}/{part}").status_code == 403
        assert [t["id"] for t in ok(act(person).get("/api/tasks"))] == [task["id"]]


def test_spend_is_reported_to_each_person_at_their_level(world, act, db):
    pam = act("pam")
    ok(pam.post(f"/api/projects/{world['project']}/members", json={"login": "zed", "limit_usd": "5"}), 201)
    spend(db, ok(start_task(act("mo"), world), 201)["id"], "1.50")
    spend(db, ok(start_task(act("zed"), world), 201)["id"], "0.50")
    db("update tasks set pr_url = 'https://example.test/pr/1' where lower(created_by) = 'mo'")

    everything = {r["login"]: r for r in ok(act("ada").get("/api/spend"))["rows"]}
    assert (everything["mo"]["cost_usd"], everything["mo"]["tasks"], everything["mo"]["pull_requests"]) == ("1.500000", 1, 1)
    assert (everything["zed"]["cost_usd"], everything["zed"]["bu"], everything["zed"]["project"]) == ("0.500000", "Engineering", "Converter")
    assert ok(act("ada").get("/api/spend"))["organisation_limit_usd"] == "1000.00"

    assert {r["login"] for r in ok(act("bea").get("/api/spend"))["rows"]} == {"mo", "zed"}
    assert {r["login"] for r in ok(act("pam").get("/api/spend"))["rows"]} == {"mo", "zed"}
    assert {r["login"] for r in ok(act("mo").get("/api/spend"))["rows"]} == {"mo"}
    assert ok(act("mo").get("/api/spend"))["organisation_limit_usd"] is None
    assert ok(act("ada").get("/api/spend?month=2020-01"))["rows"] == []
    assert act("ada").get("/api/spend?month=nonsense").status_code == 422

    numbers = ok(act("ada").get("/api/org"))
    assert (numbers["spent_this_month"], numbers["handed_out_usd"]) == ("2.0000", "400.00")
