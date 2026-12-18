"""Sign-in with stagix's own accounts: the first account, invites, passwords."""
import pytest

from stagix.orchestrator import auth
from tests.conftest import ok

GOOD = "a-long-password"


@pytest.fixture(autouse=True)
def no_lockouts():
    auth._failures.clear()
    yield
    auth._failures.clear()


def first(client, username="ada", password=GOOD):
    return client.post("/auth/first-account", json={"username": username, "password": password, "name": "Ada"})


def token_of(link):
    return link.rsplit("/", 1)[1]


def test_the_first_account_is_created_on_an_empty_system_and_only_then(anonymous):
    assert anonymous.get("/auth/state").json() == {"has_accounts": False}

    ok(first(anonymous), 201)

    assert anonymous.get("/auth/state").json() == {"has_accounts": True}
    assert anonymous.get("/api/me").json()["login"] == "ada"  # signed in straight away
    assert first(anonymous, username="eve").status_code == 409


def test_first_account_needs_a_sensible_name_and_password(anonymous):
    assert first(anonymous, username="a b").status_code == 422
    assert first(anonymous, password="short").status_code == 422
    assert anonymous.get("/auth/state").json() == {"has_accounts": False}


def test_sign_in_with_name_and_password(anonymous):
    ok(first(anonymous), 201)
    anonymous.post("/auth/logout")
    assert anonymous.get("/api/me").status_code == 401

    assert anonymous.post("/auth/sign-in", json={"username": "ada", "password": "wrong-password"}).status_code == 401
    assert anonymous.post("/auth/sign-in", json={"username": "nobody", "password": GOOD}).status_code == 401
    ok(anonymous.post("/auth/sign-in", json={"username": "ADA", "password": GOOD}))
    assert anonymous.get("/api/me").json()["name"] == "Ada"


def test_too_many_wrong_passwords_lock_the_name_for_a_while(anonymous):
    ok(first(anonymous), 201)
    anonymous.post("/auth/logout")
    for _ in range(auth.MAX_FAILURES):
        assert anonymous.post("/auth/sign-in", json={"username": "ada", "password": "wrong-password"}).status_code == 401

    locked = anonymous.post("/auth/sign-in", json={"username": "ada", "password": GOOD})

    assert locked.status_code == 429


def test_the_password_itself_is_never_stored(anonymous, db):
    ok(first(anonymous), 201)

    stored = db("select password_hash from accounts where login = 'ada'")[0][0]

    assert stored.startswith("scrypt$") and GOOD not in stored


def test_adding_a_new_person_gives_an_invite_link_once(world, act):
    pam = act("pam")

    added = ok(pam.post(f"/api/projects/{world['project']}/members", json={"login": "Zed"}), 201)
    assert added["login"] == "zed"
    assert added["invite_link"].startswith("http://localhost:8700/#/invite/")

    members = {m["login"]: m for m in ok(pam.get(f"/api/projects/{world['project']}"))["members"]}
    assert members["zed"]["pending"] is True


def test_an_invite_link_lets_the_person_choose_a_password_and_works_once(world, act, anonymous):
    link = ok(act("pam").post(f"/api/projects/{world['project']}/members", json={"login": "zed"}), 201)["invite_link"]
    token = token_of(link)

    info = ok(anonymous.get(f"/auth/invite/{token}"))
    assert (info["login"], info["is_reset"], info["invited_by"]) == ("zed", False, "pam")
    assert anonymous.post("/auth/invite", json={"token": token, "password": "short"}).status_code == 422
    ok(anonymous.post("/auth/invite", json={"token": token, "password": GOOD, "name": "Zed"}))

    assert anonymous.get(f"/auth/invite/{token}").status_code == 404  # used up
    assert anonymous.post("/auth/invite", json={"token": token, "password": "another-password"}).status_code == 404
    anonymous.post("/auth/logout")
    ok(anonymous.post("/auth/sign-in", json={"username": "zed", "password": GOOD}))


def test_an_expired_or_made_up_link_does_not_work(world, act, anonymous, db):
    link = ok(act("pam").post(f"/api/projects/{world['project']}/members", json={"login": "zed"}), 201)["invite_link"]
    db("update accounts set invite_expires_at = now() - interval '1 minute' where login = 'zed'")

    assert anonymous.get(f"/auth/invite/{token_of(link)}").status_code == 404
    assert anonymous.get("/auth/invite/not-a-real-token-at-all-0000000000").status_code == 404


def test_who_can_make_a_fresh_link(world, act, anonymous):
    ok(act("pam").post(f"/api/projects/{world['project']}/members", json={"login": "zed"}), 201)

    # The Project Manager and the unit's head can, while the person has not signed up yet. Others cannot.
    assert act("mo").post("/api/accounts/zed/invite").status_code == 403
    ok(act("bea").post("/api/accounts/zed/invite"))
    fresh = ok(act("pam").post("/api/accounts/zed/invite"))
    ok(anonymous.post("/auth/invite", json={"token": token_of(fresh["invite_link"]), "password": GOOD}))

    # Once they have a password, only an organisation admin can reset it.
    assert act("pam").post("/api/accounts/zed/invite").status_code == 403
    reset = ok(act("ada").post("/api/accounts/zed/invite"))
    assert reset["is_reset"] is True
    assert act("ada").post("/api/accounts/nobody/invite").status_code == 404


def test_a_reset_link_replaces_the_password(world, act, anonymous):
    link = ok(act("pam").post(f"/api/projects/{world['project']}/members", json={"login": "zed"}), 201)["invite_link"]
    ok(anonymous.post("/auth/invite", json={"token": token_of(link), "password": GOOD}))
    reset = ok(act("ada").post("/api/accounts/zed/invite"))["invite_link"]

    ok(anonymous.post("/auth/invite", json={"token": token_of(reset), "password": "a-brand-new-password"}))
    anonymous.post("/auth/logout")

    assert anonymous.post("/auth/sign-in", json={"username": "zed", "password": GOOD}).status_code == 401
    ok(anonymous.post("/auth/sign-in", json={"username": "zed", "password": "a-brand-new-password"}))


def test_changing_your_own_password_needs_the_current_one(anonymous):
    ok(first(anonymous), 201)

    assert anonymous.post("/auth/password", json={"current": "wrong-password", "new": "another-long-one"}).status_code == 403
    assert anonymous.post("/auth/password", json={"current": GOOD, "new": "short"}).status_code == 422
    assert anonymous.post("/auth/password", json={"current": GOOD, "new": "another-long-one"}).status_code == 204

    anonymous.post("/auth/logout")
    assert anonymous.post("/auth/sign-in", json={"username": "ada", "password": GOOD}).status_code == 401
    ok(anonymous.post("/auth/sign-in", json={"username": "ada", "password": "another-long-one"}))


def test_people_added_higher_up_get_links_too(world, act):
    head = ok(act("ada").put(f"/api/business-units/{world['bu']}/heads/dan"))
    admin = ok(act("ada").put("/api/org/admins/eve"))
    again = ok(act("ada").put("/api/org/admins/eve"))

    assert head["invite_link"] and admin["invite_link"]
    assert again["invite_link"] is None  # they already have an account; no second link by accident
    admins = {a["login"]: a["pending"] for a in ok(act("ada").get("/api/org"))["admins"]}
    assert admins["eve"] is True
