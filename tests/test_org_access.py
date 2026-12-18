"""Models and tools: handed down the chain, narrowed at each level, chosen by the member, requested when missing."""
from tests.conftest import ok


def access(client, world, key="mine"):
    project = ok(client.get(f"/api/projects/{world['project']}"))
    items = project["mine"]["access"] if key == "mine" else project["access"]
    return {a["item"]: a for a in items}


def switch(client, scope, scope_id, kind, item, off=True):
    return client.put("/api/restrictions", json={"scope": scope, "scope_id": scope_id, "kind": kind, "item": item, "off": off})


def org_id(client):
    return ok(client.get("/api/org"))["id"]


def test_everything_in_the_catalogue_is_open_by_default(world, act):
    mine = access(act("mo"), world)

    assert all(a["open"] and a["chosen"] for a in mine.values())
    assert {"context7", "playwright", "claude-opus-5-5"} <= set(mine)


def test_switching_off_higher_up_closes_it_for_everyone_below(world, act):
    ok(switch(act("ada"), "org", org_id(act("ada")), "tool", "playwright"))  # same person on both sides
    assert access(act("mo"), world)["playwright"]["blocked_by"] == "org"

    ok(switch(act("ada"), "org", org_id(act("ada")), "tool", "playwright", off=False))
    ok(switch(act("bea"), "bu", world["bu"], "model", "claude-fable-5-2"))
    assert access(act("mo"), world)["claude-fable-5-2"]["blocked_by"] == "bu"

    ok(switch(act("pam"), "project", world["project"], "tool", "context7"))
    assert access(act("mo"), world)["context7"]["blocked_by"] == "project"
    assert access(act("mo"), world)["playwright"]["open"] is True


def test_the_project_manager_can_switch_something_off_for_one_member(world, act):
    ok(switch(act("pam"), "membership", world["mo"], "tool", "playwright"))

    assert access(act("mo"), world)["playwright"]["blocked_by"] == "manager"
    assert access(act("pam"), world)["playwright"]["open"] is True


def test_each_level_can_only_switch_things_for_what_it_manages(world, act):
    organisation = org_id(act("ada"))
    assert switch(act("pam"), "org", organisation, "tool", "playwright").status_code == 403
    assert switch(act("pam"), "bu", world["bu"], "tool", "playwright").status_code == 403
    assert switch(act("mo"), "project", world["project"], "tool", "playwright").status_code == 403
    assert switch(act("mo"), "membership", world["mo"], "tool", "playwright").status_code == 403
    assert switch(act("pam"), "project", world["project"], "tool", "no-such-tool").status_code == 422


def test_a_member_chooses_their_own_tools_and_model_from_what_is_open(world, act):
    mo = act("mo")
    ok(mo.patch(f"/api/memberships/{world['mo']}/choices", json={"tools_off": ["playwright"], "preferred_model": "claude-haiku-5-5"}))

    mine = access(mo, world)
    assert (mine["playwright"]["open"], mine["playwright"]["chosen"]) == (True, False)
    assert mine["context7"]["chosen"] is True

    ok(switch(act("pam"), "project", world["project"], "model", "claude-fable-5-2"))
    closed = act("mo").patch(f"/api/memberships/{world['mo']}/choices", json={"preferred_model": "claude-fable-5-2"})
    assert closed.status_code == 422
    assert act("pam").patch(f"/api/memberships/{world['mo']}/choices", json={"tools_off": []}).status_code == 403


def ask(client, world, kind, item):
    return client.post("/api/requests", json={"kind": kind, "target": "membership", "target_id": world["mo"], "item": item})


def test_a_request_goes_to_the_level_that_switched_it_off(world, act):
    ok(switch(act("ada"), "org", org_id(act("ada")), "tool", "playwright"))  # same person on both sides
    ok(switch(act("bea"), "bu", world["bu"], "model", "claude-fable-5-2"))
    ok(switch(act("pam"), "project", world["project"], "tool", "context7"))

    assert ok(ask(act("mo"), world, "tool", "playwright"), 201)["sent_to"] == "org"
    assert ok(ask(act("mo"), world, "model", "claude-fable-5-2"), 201)["sent_to"] == "bu"
    assert ok(ask(act("mo"), world, "tool", "context7"), 201)["sent_to"] == "project"

    assert [r["item"] for r in ok(act("ada").get("/api/requests")) if r["can_decide"]] == ["playwright"]
    assert [r["item"] for r in ok(act("bea").get("/api/requests")) if r["can_decide"]] == ["claude-fable-5-2"]
    assert [r["item"] for r in ok(act("pam").get("/api/requests")) if r["can_decide"]] == ["context7"]
    assert len(ok(act("mo").get("/api/requests"))) == 3


def test_you_cannot_ask_for_what_is_already_open_or_ask_twice(world, act):
    assert ask(act("mo"), world, "tool", "playwright").status_code == 422

    ok(switch(act("pam"), "project", world["project"], "tool", "playwright"))
    ok(ask(act("mo"), world, "tool", "playwright"), 201)
    assert ask(act("mo"), world, "tool", "playwright").status_code == 422


def test_the_project_manager_approves_for_one_person_or_for_the_whole_project(world, act):
    pam = act("pam")
    zed = ok(pam.post(f"/api/projects/{world['project']}/members", json={"login": "zed", "limit_usd": "5"}), 201)["id"]
    ok(switch(pam, "project", world["project"], "tool", "playwright"))
    ok(switch(pam, "project", world["project"], "tool", "context7"))

    first = ok(ask(act("mo"), world, "tool", "playwright"), 201)["id"]
    ok(act("pam").post(f"/api/requests/{first}/decision", json={"approve": True, "for_whole_project": False}))
    assert access(act("mo"), world)["playwright"]["open"] is True
    assert access(act("zed"), world)["playwright"]["open"] is False

    second = ok(ask(act("mo"), world, "tool", "context7"), 201)["id"]
    ok(act("pam").post(f"/api/requests/{second}/decision", json={"approve": True, "for_whole_project": True}))
    assert access(act("zed"), world)["context7"]["open"] is True
    assert zed


def test_a_declined_request_changes_nothing_and_nobody_decides_their_own(world, act):
    ok(switch(act("pam"), "project", world["project"], "tool", "playwright"))
    request = ok(ask(act("mo"), world, "tool", "playwright"), 201)["id"]

    assert act("mo").post(f"/api/requests/{request}/decision", json={"approve": True}).status_code == 403
    assert act("bea").post(f"/api/requests/{request}/decision", json={"approve": True}).status_code == 403
    assert ok(act("pam").post(f"/api/requests/{request}/decision", json={"approve": False, "note": "Not needed"}))["status"] == "declined"

    assert access(act("mo"), world)["playwright"]["open"] is False
    assert act("pam").post(f"/api/requests/{request}/decision", json={"approve": True}).status_code == 404


def test_a_request_for_more_money_goes_one_level_up(world, act):
    more = {"kind": "budget", "amount_usd": "30"}

    mine = ok(act("mo").post("/api/requests", json={**more, "target": "membership", "target_id": world["mo"]}), 201)
    assert mine["sent_to"] == "project"
    ok(act("pam").post(f"/api/requests/{mine['id']}/decision", json={"approve": True}))
    assert ok(act("mo").get(f"/api/projects/{world['project']}"))["mine"]["limit_usd"] == "50.00"

    projects = ok(act("pam").post("/api/requests", json={**more, "target": "project", "target_id": world["project"]}), 201)
    assert projects["sent_to"] == "bu"
    ok(act("bea").post(f"/api/requests/{projects['id']}/decision", json={"approve": True}))
    assert ok(act("pam").get(f"/api/projects/{world['project']}"))["limit_usd"] == "130.00"

    units = ok(act("bea").post("/api/requests", json={**more, "target": "bu", "target_id": world["bu"]}), 201)
    assert units["sent_to"] == "org"
    ok(act("ada").post(f"/api/requests/{units['id']}/decision", json={"approve": True}))
    assert ok(act("bea").get("/api/business-units"))[0]["monthly_limit_usd"] == "430.00"


def test_a_top_up_cannot_give_more_than_the_approver_has_spare(world, act):
    request = ok(act("mo").post("/api/requests", json={"kind": "budget", "amount_usd": "81", "target": "membership", "target_id": world["mo"]}), 201)["id"]

    refused = act("pam").post(f"/api/requests/{request}/decision", json={"approve": True})

    assert refused.status_code == 422 and "not enough to give" in refused.json()["detail"]
    assert ok(act("mo").get(f"/api/projects/{world['project']}"))["mine"]["limit_usd"] == "20.00"


def test_you_can_only_ask_for_more_for_what_you_hold(world, act):
    more = {"kind": "budget", "amount_usd": "5"}

    assert act("pam").post("/api/requests", json={**more, "target": "membership", "target_id": world["mo"]}).status_code == 403
    assert act("mo").post("/api/requests", json={**more, "target": "project", "target_id": world["project"]}).status_code == 403
    assert act("pam").post("/api/requests", json={**more, "target": "bu", "target_id": world["bu"]}).status_code == 403
