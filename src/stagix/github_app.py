"""GitHub access through the platform's GitHub App.

The app's private key stays in the orchestrator. For each task it is exchanged
for a token that lasts an hour, covers one repository, and can only write
contents and pull requests. That token is used on the host and never enters a
sandbox.
"""
import base64
import time
from dataclasses import dataclass

import httpx2 as httpx
import jwt

API = "https://api.github.com"
HEADERS = {"accept": "application/vnd.github+json", "x-github-api-version": "2022-11-28"}


@dataclass(frozen=True)
class RepoAccess:
    token: str
    default_branch: str

    @property
    def git_env(self) -> dict[str, str]:
        """Environment that authenticates git to github.com without writing the token to disk or argv."""
        basic = base64.b64encode(f"x-access-token:{self.token}".encode()).decode()
        return {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
            "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {basic}",
        }


@dataclass(frozen=True)
class BotIdentity:
    name: str
    email: str


class GitHubApp:
    def __init__(self, app_id: str, private_key: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._app_id = app_id
        self._private_key = private_key
        self._transport = transport

    def _client(self, token: str) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=API,
            headers={**HEADERS, "authorization": f"Bearer {token}"},
            timeout=30,
            transport=self._transport,
        )

    def _app_jwt(self) -> str:
        now = int(time.time())
        return jwt.encode({"iat": now - 60, "exp": now + 540, "iss": self._app_id}, self._private_key, algorithm="RS256")

    async def repo_access(self, repo: str) -> RepoAccess:
        """A short-lived token for this one repository."""
        token = await self._installation_token(repo, {"contents": "write", "pull_requests": "write"})
        async with self._client(token) as client:
            details = await client.get(f"/repos/{repo}")
            details.raise_for_status()
        return RepoAccess(token=token, default_branch=details.json()["default_branch"])

    async def _installation_token(self, repo: str, permissions: dict[str, str]) -> str:
        async with self._client(self._app_jwt()) as client:
            installation = await client.get(f"/repos/{repo}/installation")
            installation.raise_for_status()
            granted = await client.post(
                f"/app/installations/{installation.json()['id']}/access_tokens",
                json={"repositories": [repo.split("/", 1)[1]], "permissions": permissions},
            )
            granted.raise_for_status()
        return granted.json()["token"]

    async def can_write(self, repo: str, login: str) -> bool:
        """Whether this GitHub user may push to the repo. Checked for every task they submit."""
        token = await self._installation_token(repo, {"metadata": "read"})
        async with self._client(token) as client:
            response = await client.get(f"/repos/{repo}/collaborators/{login}/permission")
        if response.status_code == 404:
            return False
        response.raise_for_status()
        return response.json().get("permission") in ("admin", "write")

    async def issue_text(self, repo: str, number: int) -> str:
        """An issue as a task request: its title as a heading, then its body."""
        token = await self._installation_token(repo, {"issues": "read"})
        async with self._client(token) as client:
            response = await client.get(f"/repos/{repo}/issues/{number}")
            response.raise_for_status()
        issue = response.json()
        return f"# {issue['title']}\n\n{issue.get('body') or ''}".strip()

    async def bot_identity(self, access: RepoAccess) -> BotIdentity:
        """The name and address GitHub attributes to the app's commits."""
        async with self._client(self._app_jwt()) as client:
            app = await client.get("/app")
            app.raise_for_status()
        login = f"{app.json()['slug']}[bot]"
        async with self._client(access.token) as client:  # the app's own JWT is not accepted here
            user = await client.get(f"/users/{login}")
            user.raise_for_status()
        return BotIdentity(name=login, email=f"{user.json()['id']}+{login}@users.noreply.github.com")

    async def open_draft_pr(self, repo: str, access: RepoAccess, *, title: str, body: str, head: str) -> str:
        async with self._client(access.token) as client:
            response = await client.post(
                f"/repos/{repo}/pulls",
                json={"title": title, "body": body, "head": head, "base": access.default_branch, "draft": True},
            )
            response.raise_for_status()
        return response.json()["html_url"]
