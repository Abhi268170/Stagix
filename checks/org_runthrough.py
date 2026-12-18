"""A full run-through of the organisation model on the running platform, with a temporary organisation.

Run from the repo root, only while no organisation has been set up yet:

    uv run python checks/org_runthrough.py

It uses made-up people (check-*), runs four small real agent tasks (about ten
cents in total) that change nothing in the repo, and removes everything it
created at the end. It refuses to start if an organisation already exists.
"""
import base64, io, json, sys, time

import httpx2 as httpx
from itsdangerous import TimestampSigner
from sqlalchemy import create_engine, text

from stagix.config import get_settings

BASE = "http://127.0.0.1:8700"
REPO = "Abhi268170/Qualys-WAS-Report-Converter"
IMAGE = "stagix-sandbox:qualys-was-report-converter"
settings = get_settings()
engine = create_engine(settings.database_url)
results = []


def sql(statement, **params):
    with engine.begin() as conn:
        result = conn.execute(text(statement), params)
        return result.fetchall() if result.returns_rows else None


def client(login):
    data = base64.b64encode(json.dumps({"user": {"id": 1, "login": login}}).encode())
    cookie = TimestampSigner(settings.stagix_session_secret).sign(data).decode()
    return httpx.Client(base_url=BASE, cookies={"stagix_session": cookie}, timeout=60)


def ok(response, code=None):
    assert (response.status_code == code) if code else response.status_code < 300, (str(response.request.url), response.status_code, response.text[:300])
    return response.json()


def check(name, passed, detail=""):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}" + (f"\n       {detail}" if detail else ""), flush=True)


def wait(mo, task_id, seconds=420):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        task = ok(mo.get(f"/api/tasks/{task_id}"))
        if task["status"] not in ("queued", "running"):
            return task
        time.sleep(4)
    return task


def cleanup():
    ids = [row[0] for row in sql("select id from projects where name = 'Run-through'")]
    for project_id in ids:
        sql("delete from tasks where project_id = :p", p=project_id)
    sql("delete from requests where requester like 'check-%'")
    sql("delete from restrictions where set_by like 'check-%'")
    sql("delete from organisations where name = 'Run-through (temporary)'")


assert sql("select count(*) from organisations")[0][0] == 0, "an organisation already exists; not touching it"
admin, head, pm, mo = client("check-admin"), client("check-head"), client("check-pm"), client("check-mo")
try:
    # The chain, set up through the same API the screens use.
    ok(admin.post("/api/setup", json={"name": "Run-through (temporary)", "monthly_limit_usd": "100"}))
    bu = ok(admin.post("/api/business-units", json={"name": "Checks", "monthly_limit_usd": "50"}))["id"]
    ok(admin.put(f"/api/business-units/{bu}/heads/check-head"))
    project = ok(head.post(f"/api/business-units/{bu}/projects", json={"name": "Run-through", "limit_usd": "20", "manager": "check-pm"}))["id"]
    member = ok(pm.post(f"/api/projects/{project}/members", json={"login": "check-mo", "designation": "Tester", "limit_usd": "3"}))["id"]
    repo = ok(pm.post(f"/api/projects/{project}/repos", json={"full_name": REPO, "sandbox_image": IMAGE}))["id"]
    over = pm.post(f"/api/projects/{project}/members", json={"login": "check-zed", "limit_usd": "18"})
    check("The chain is set up, and a limit cannot hand out more than the level above gave", over.status_code == 422, over.json()["detail"])

    ok(mo.patch(f"/api/memberships/{member}/choices", json={"tools_off": ["context7"]}))
    form = {"project_id": project, "repo_id": repo}

    # 1. A typed request on a cheap model, with one tool switched off by the member.
    a = ok(mo.post("/api/tasks", data={**form, "model": "claude-haiku-5-5",
           "request": "Do not change any files. Read app.py and reply with the number of routes it defines."}))
    check("A member starts a task; money is set aside and only their chosen tools are on",
          a["reserved_usd"] == "2.0000" and a["tools"] == ["playwright"], f"set aside ${a['reserved_usd']}, tools {a['tools']}")
    a = wait(mo, a["id"])
    transcript = mo.get(f"/api/tasks/{a['id']}/transcript").text
    init = next(json.loads(line) for line in transcript.splitlines() if '"subtype": "init"' in line)["data"]
    servers = sorted(s["name"] for s in init["mcp_servers"])
    check("The task ran in the sandbox with the chosen model and only the chosen tool",
          a["status"] == "succeeded" and init["model"] == "claude-haiku-5-5" and servers == ["playwright"] and a["pr_url"] is None,
          f"status {a['status']}, model {init['model']}, tool servers {servers}, cost ${a['cost_usd']}, no pull request because nothing changed")
    result = ok(mo.get(f"/api/tasks/{a['id']}/result"))
    print("       agent said:", (result.get("summary") or "")[:160].replace("\n", " "))

    # 2. A document as the source.
    spec = b"# Run-through spec\n\nDo not change any files in the repository.\n\nReply with exactly this sentence: The word in the spec is HERON.\n"
    b = ok(mo.post("/api/tasks", data={**form, "source": "document", "model": "claude-haiku-5-5", "request": "Follow the attached spec."},
                   files={"document": ("spec.md", io.BytesIO(spec), "text/markdown")}))
    b = wait(mo, b["id"])
    summary = ok(mo.get(f"/api/tasks/{b['id']}/result")).get("summary") or ""
    check("An uploaded document reaches the agent as the task's specification",
          b["status"] == "succeeded" and "HERON" in summary, f"document {b['document_name']}; agent said: {summary[:120]!r}")

    # 3. Money handed back, and seen at every level.
    mine = ok(mo.get(f"/api/projects/{project}"))["mine"]
    spent = float(a["cost_usd"]) + float(b["cost_usd"])
    check("What a task did not spend comes back to the member", abs(float(mine["remaining_usd"]) - (3 - spent)) < 0.001,
          f"limit $3.00, spent ${spent:.4f}, can still start tasks worth ${mine['remaining_usd']}")
    rows = ok(admin.get("/api/spend"))["rows"]
    row = next(r for r in rows if r["login"] == "check-mo")
    check("The spend shows up for the person, project and business unit", row["tasks"] == 2 and abs(float(row["cost_usd"]) - spent) < 0.0001,
          f"{row['bu']} / {row['project']} / {row['login']}: {row['tasks']} tasks, ${float(row['cost_usd']):.4f}")

    # 4. Who sees what.
    head_view = ok(head.get(f"/api/tasks/{a['id']}"))
    check("The unit head sees the numbers but not the content; the Project Manager sees both",
          head_view["title"] is None and head.get(f"/api/tasks/{a['id']}/transcript").status_code == 403
          and pm.get(f"/api/tasks/{a['id']}/transcript").status_code == 200,
          f"head: title hidden, cost ${head_view['cost_usd']}, transcript 403; manager: transcript 200")

    # 5. A member's limit stops a running task, and then refuses the next one.
    ok(pm.patch(f"/api/memberships/{member}", json={"limit_usd": f"{spent + 0.065:.2f}"}))
    c = ok(mo.post("/api/tasks", data={**form, "request": "Write thorough unit tests for every function in qualys_to_docx.py and run them after each file you add."}))
    reserved = c["reserved_usd"]
    c = wait(mo, c["id"])
    check("A task is stopped when it reaches the money set aside for it",
          c["status"] == "limit_exceeded" and c["error"] == "Stopped at its spending limit.",
          f"set aside ${reserved}, status {c['status']!r}, message {c['error']!r}, cost ${c['cost_usd']}")
    refused = mo.post("/api/tasks", data={**form, "request": "One more"})
    check("With the limit used up, the next task is refused and says who to ask", refused.status_code == 403, refused.json()["detail"])

    # 6. Asking for more goes to the Project Manager, who approves it.
    request = ok(mo.post("/api/requests", json={"kind": "budget", "target": "membership", "target_id": member, "amount_usd": "1"}))
    waiting = [r for r in ok(pm.get("/api/requests")) if r["can_decide"]]
    ok(pm.post(f"/api/requests/{request['id']}/decision", json={"approve": True}))
    after = mo.post("/api/tasks", data={**form, "model": "claude-haiku-5-5", "request": "Do not change any files. Reply with the word done."})
    check("A top-up request reaches the Project Manager, and once approved the member can work again",
          request["sent_to"] == "project" and len(waiting) == 1 and after.status_code == 201, f"sent to: {request['sent_to']}; next task: HTTP {after.status_code}")
    if after.status_code == 201:
        wait(mo, after.json()["id"])
finally:
    time.sleep(3)
    total = sql("select coalesce(sum(u.cost_usd), 0) from usage_events u join tasks t on t.id = u.task_id join projects p on p.id = t.project_id where p.name = 'Run-through'")[0][0]
    cleanup()
    left = sql("select (select count(*) from organisations), (select count(*) from tasks), (select count(*) from projects)")[0]
    print(f"\nSpent on this run-through: ${float(total):.3f}. Removed afterwards: organisations left {left[0]}, projects left {left[2]}, earlier tasks kept {left[1]}.")
print(f"{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)
