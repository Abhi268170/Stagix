"""Sign-in against a fake GitHub."""
from urllib.parse import parse_qs, urlparse

import httpx2 as httpx
import pytest

from stagix.orchestrator.auth import GitHubOAuth, get_oauth


class FakeGitHubSignIn:
    def __init__(self):
        self.requests = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.host == "github.com":
            form = parse_qs(request.content.decode())
            if form["code"] == ["good-code"] and form["client_secret"] == ["the-secret"]:
                return httpx.Response(200, json={"access_token": "ghu_user"})
            return httpx.Response(200, json={"error": "bad_verification_code"})
        assert request.headers["authorization"] == "Bearer ghu_user"
        return httpx.Response(200, json={"id": 77, "login": "octo", "name": "Octo Cat", "avatar_url": "https://a/x.png"})


@pytest.fixture
def signin(app, anonymous):
    fake = FakeGitHubSignIn()
    app.dependency_overrides[get_oauth] = lambda: GitHubOAuth("the-client", "the-secret", transport=httpx.MockTransport(fake))
    yield anonymous, fake
    app.dependency_overrides.pop(get_oauth, None)


def start(client):
    response = client.get("/auth/github/login", follow_redirects=False)
    target = urlparse(response.headers["location"])
    return response, target, parse_qs(target.query)


def test_login_sends_the_browser_to_github(signin):
    client, _ = signin

    response, target, query = start(client)

    assert response.status_code == 307
    assert (target.netloc, target.path) == ("github.com", "/login/oauth/authorize")
    assert query["client_id"] == ["the-client"]
    assert query["redirect_uri"] == ["http://localhost:8700/auth/github/callback"]
    assert len(query["state"][0]) >= 20


def test_callback_signs_the_user_in(signin, github):
    client, _ = signin
    github.writers.add("octo")
    _, _, query = start(client)

    response = client.get(f"/auth/github/callback?code=good-code&state={query['state'][0]}", follow_redirects=False)

    assert (response.status_code, response.headers["location"]) == (303, "/")
    assert client.get("/api/me").json() == {"login": "octo", "name": "Octo Cat", "avatar_url": "https://a/x.png"}

    client.post("/auth/logout")
    assert client.get("/api/me").status_code == 401


def test_callback_with_the_wrong_state_is_refused(signin):
    client, fake = signin
    start(client)

    response = client.get("/auth/github/callback?code=good-code&state=forged", follow_redirects=False)

    assert response.status_code == 400
    assert fake.requests == []
    assert client.get("/api/me").status_code == 401


def test_callback_without_starting_a_login_is_refused(signin):
    client, _ = signin

    assert client.get("/auth/github/callback?code=good-code&state=anything").status_code == 400


def test_a_code_github_rejects_does_not_sign_in(signin):
    client, _ = signin
    _, _, query = start(client)

    response = client.get(f"/auth/github/callback?code=bad-code&state={query['state'][0]}", follow_redirects=False)

    assert response.status_code == 401
    assert client.get("/api/me").status_code == 401
