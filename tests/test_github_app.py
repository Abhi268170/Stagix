import asyncio
import base64
import json

import httpx2 as httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from stagix.github_app import GitHubApp, RepoAccess

REPO = "someone/project"


def rsa_keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()
    ).decode()
    public = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()
    return private, public


class FakeGitHub:
    def __init__(self, public_key):
        self.public_key = public_key
        self.requests = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path, token = request.url.path, request.headers["authorization"].removeprefix("Bearer ")
        if path == f"/repos/{REPO}/installation":
            jwt.decode(token, self.public_key, algorithms=["RS256"], issuer="12345")  # must be a valid app JWT
            return httpx.Response(200, json={"id": 99})
        if path == "/app/installations/99/access_tokens":
            return httpx.Response(201, json={"token": "ghs_repo_token"})
        if path == f"/repos/{REPO}" and token == "ghs_repo_token":
            return httpx.Response(200, json={"default_branch": "trunk"})
        if path == "/app":
            return httpx.Response(200, json={"slug": "stagix-agent"})
        if path in ("/users/stagix-agent[bot]", "/users/stagix-agent%5Bbot%5D") and token == "ghs_repo_token":
            return httpx.Response(200, json={"id": 4242})
        if path == f"/repos/{REPO}/pulls" and token == "ghs_repo_token":
            return httpx.Response(201, json={"html_url": f"https://github.com/{REPO}/pull/3"})
        return httpx.Response(404, json={"path": path})


def make_app():
    private, public = rsa_keypair()
    github = FakeGitHub(public)
    return GitHubApp("12345", private, transport=httpx.MockTransport(github)), github


def test_repo_token_is_limited_to_one_repo_and_two_permissions():
    app, github = make_app()

    access = asyncio.run(app.repo_access(REPO))

    assert access == RepoAccess(token="ghs_repo_token", default_branch="trunk")
    asked = json.loads(github.requests[1].content)
    assert asked == {"repositories": ["project"], "permissions": {"contents": "write", "pull_requests": "write"}}


def test_git_env_carries_the_token_as_a_header_not_in_a_url():
    env = RepoAccess(token="ghs_repo_token", default_branch="main").git_env

    assert env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraheader"
    encoded = env["GIT_CONFIG_VALUE_0"].removeprefix("AUTHORIZATION: basic ")
    assert base64.b64decode(encoded) == b"x-access-token:ghs_repo_token"


def test_bot_identity_uses_the_apps_noreply_address():
    app, _ = make_app()

    identity = asyncio.run(app.bot_identity(RepoAccess(token="ghs_repo_token", default_branch="main")))

    assert identity.name == "stagix-agent[bot]"
    assert identity.email == "4242+stagix-agent[bot]@users.noreply.github.com"


def test_pull_request_is_opened_as_a_draft_against_the_default_branch():
    app, github = make_app()
    access = RepoAccess(token="ghs_repo_token", default_branch="trunk")

    url = asyncio.run(app.open_draft_pr(REPO, access, title="T", body="B", head="stagix/task-1"))

    assert url == f"https://github.com/{REPO}/pull/3"
    sent = json.loads(github.requests[-1].content)
    assert sent == {"title": "T", "body": "B", "head": "stagix/task-1", "base": "trunk", "draft": True}
