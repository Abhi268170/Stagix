"""The chain, the money handed down it, and who may change what."""
from tests.conftest import IMAGE, REPO, ok


def test_the_first_person_sets_up_the_organisation_and_becomes_admin(act):
    ada = act("ada")
    assert ok(ada.get("/api/me"))["organisation"] is None

    ok(ada.post("/api/setup", json={"name": "Acme", "monthly_limit_usd": "1000"}), 201)

    me = ok(ada.get("/api/me"))
    assert (me["organisation"]["name"], me["is_org_admin"]) == ("Acme", True)
    assert act("eve").post("/api/setup", json={"name": "Other", "monthly_limit_usd": "1"}).status_code == 409


def test_roles_follow_the_chain(world, act):
    assert ok(act("ada").get("/api/me"))["is_org_admin"] is True
    assert ok(act("bea").get("/api/me"))["bu_head_of"] == [world["bu"]]
    assert ok(act("pam").get("/api/me"))["manager_of"] == [world["project"]]
    mo = ok(act("mo").get("/api/me"))
    assert (mo["member_of"], mo["manager_of"], mo["is_org_admin"]) == ([world["project"]], [], False)


def test_each_level_is_managed_only_by_the_level_above(world, act):
    bu, project = world["bu"], world["project"]

    # Only the admin creates units and sets their limits.
    assert act("bea").post("/api/business-units", json={"name": "Sales"}).status_code == 403
    assert act("bea").patch(f"/api/business-units/{bu}", json={"monthly_limit_usd": "900"}).status_code == 403
    # Only the unit's head creates projects and sets their limits; not even the admin.
    assert act("ada").post(f"/api/business-units/{bu}/projects", json={"name": "X", "manager": "pam"}).status_code == 403
    assert act("pam").patch(f"/api/projects/{project}", json={"limit_usd": "300"}).status_code == 403
    # Only the Project Manager adds members and connects repos.
    assert act("mo").post(f"/api/projects/{project}/members", json={"login": "zed"}).status_code == 403
    assert act("bea").post(f"/api/projects/{project}/repos", json={"full_name": "a/b", "sandbox_image": IMAGE}).status_code == 403


def test_a_level_cannot_hand_out_more_than_it_was_given(world, act):
    bu, project = world["bu"], world["project"]

    # Organisation 1000, Engineering already holds 400.
    over = act("ada").post("/api/business-units", json={"name": "Sales", "monthly_limit_usd": "700"})
    assert over.status_code == 422 and "$600.00" in over.json()["detail"]
    ok(act("ada").post("/api/business-units", json={"name": "Sales", "monthly_limit_usd": "600"}), 201)

    # Engineering 400, Converter already holds 100.
    over = act("bea").post(f"/api/business-units/{bu}/projects", json={"name": "Big", "limit_usd": "301", "manager": "pam"})
    assert over.status_code == 422
    ok(act("bea").post(f"/api/business-units/{bu}/projects", json={"name": "Big", "limit_usd": "300", "manager": "pam"}), 201)

    # Converter 100, mo already holds 20.
    over = act("pam").post(f"/api/projects/{project}/members", json={"login": "zed", "limit_usd": "81"})
    assert over.status_code == 422
    ok(act("pam").post(f"/api/projects/{project}/members", json={"login": "zed", "limit_usd": "80"}), 201)


def test_a_limit_cannot_drop_below_what_is_already_handed_out(world, act):
    assert act("ada").patch("/api/org", json={"monthly_limit_usd": "399"}).status_code == 422
    assert act("ada").patch(f"/api/business-units/{world['bu']}", json={"monthly_limit_usd": "99"}).status_code == 422
    assert act("bea").patch(f"/api/projects/{world['project']}", json={"limit_usd": "19"}).status_code == 422
    ok(act("bea").patch(f"/api/projects/{world['project']}", json={"limit_usd": "20"}))


def test_a_fixed_total_project_is_not_carved_out_of_the_monthly_limit(world, act):
    body = {"name": "Client job", "limit_period": "fixed", "limit_usd": "5000", "manager": "pam"}

    created = act("bea").post(f"/api/business-units/{world['bu']}/projects", json=body)

    assert created.status_code == 201  # its spend is checked against the unit's month as it happens


def test_nobody_sets_their_own_limit(world, act):
    project = ok(act("pam").get(f"/api/projects/{world['project']}"))
    pam_membership = next(m["id"] for m in project["members"] if m["login"] == "pam")

    assert act("pam").patch(f"/api/memberships/{pam_membership}", json={"limit_usd": "50"}).status_code == 403
    ok(act("bea").patch(f"/api/memberships/{pam_membership}", json={"limit_usd": "50"}))
    ok(act("pam").patch(f"/api/memberships/{world['mo']}", json={"limit_usd": "30"}))


def test_only_the_unit_head_appoints_a_project_manager(world, act):
    body = {"login": "zed", "role": "manager"}

    assert act("pam").post(f"/api/projects/{world['project']}/members", json=body).status_code == 403
    ok(act("bea").post(f"/api/projects/{world['project']}/members", json=body), 201)


def test_people_are_matched_whatever_the_case_of_their_name(world, act):
    assert ok(act("MO").get("/api/me"))["member_of"] == [world["project"]]


def test_a_repo_belongs_to_one_project_and_must_be_reachable(world, act, github):
    project = world["project"]
    again = act("pam").post(f"/api/projects/{project}/repos", json={"full_name": REPO.upper(), "sandbox_image": IMAGE})
    assert again.status_code == 422 and "one project only" in again.json()["detail"]

    github.unreachable.add("acme/private")
    unreachable = act("pam").post(f"/api/projects/{project}/repos", json={"full_name": "acme/private", "sandbox_image": IMAGE})
    assert unreachable.status_code == 422 and "GitHub App" in unreachable.json()["detail"]

    missing_image = act("pam").post(f"/api/projects/{project}/repos", json={"full_name": "acme/other", "sandbox_image": "nope"})
    assert missing_image.status_code == 422


def test_a_client_repo_needs_the_consent_tick_and_records_who_gave_it(world, act):
    body = {"full_name": "client/app", "sandbox_image": IMAGE, "is_client": True}

    assert act("pam").post(f"/api/projects/{world['project']}/repos", json=body).status_code == 422
    ok(act("pam").post(f"/api/projects/{world['project']}/repos", json={**body, "client_agreed": True}), 201)

    repo = next(r for r in ok(act("pam").get(f"/api/projects/{world['project']}"))["repos"] if r["full_name"] == "client/app")
    assert (repo["is_client"], repo["consent_by"]) == (True, "pam")
    assert repo["consent_at"] is not None


def test_what_each_role_sees_of_a_project(world, act):
    project = world["project"]

    manager = ok(act("pam").get(f"/api/projects/{project}"))
    assert [m["login"] for m in manager["members"]] == ["pam", "mo"]
    assert manager["handed_out_usd"] == "20.00"

    member = ok(act("mo").get(f"/api/projects/{project}"))
    assert "members" not in member  # a member does not see what others were given
    assert (member["mine"]["limit_usd"], member["mine"]["remaining_usd"]) == ("20.00", "20.0000")

    assert act("zed").get(f"/api/projects/{project}").status_code == 403
    assert [p["name"] for p in ok(act("mo").get("/api/projects"))] == ["Converter"]
    assert ok(act("zed").get("/api/projects")) == []
