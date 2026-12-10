"""Sign-in with GitHub for the web UI.

The GitHub App doubles as the sign-in provider. GitHub's token for the user is
used once, to learn who they are, and is then thrown away. The browser keeps a
signed session cookie that holds only the user's GitHub id and login.
"""
import secrets
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import urlencode

import httpx2 as httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from stagix.config import Settings, get_settings
from stagix.db import get_session
from stagix.models import User

router = APIRouter(prefix="/auth")


class GitHubOAuth:
    """The two GitHub calls sign-in needs."""

    def __init__(self, client_id: str, client_secret: str, *, transport: httpx.AsyncBaseTransport | None = None):
        self._client_id = client_id
        self._client_secret = client_secret
        self._transport = transport

    def authorize_url(self, *, redirect_uri: str, state: str) -> str:
        query = urlencode({"client_id": self._client_id, "redirect_uri": redirect_uri, "state": state})
        return f"https://github.com/login/oauth/authorize?{query}"

    async def user_for_code(self, code: str, *, redirect_uri: str) -> dict:
        """Exchange the code GitHub sent back for the user's profile."""
        async with httpx.AsyncClient(timeout=20, transport=self._transport) as client:
            token = await client.post(
                "https://github.com/login/oauth/access_token",
                headers={"accept": "application/json"},
                data={
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    "code": code,
                    "redirect_uri": redirect_uri,
                },
            )
            token.raise_for_status()
            access_token = token.json().get("access_token")
            if not access_token:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "GitHub did not accept the sign-in.")
            user = await client.get(
                "https://api.github.com/user",
                headers={"authorization": f"Bearer {access_token}", "accept": "application/vnd.github+json"},
            )
            user.raise_for_status()
        return user.json()


def get_oauth(settings: Annotated[Settings, Depends(get_settings)]) -> GitHubOAuth:
    if not (settings.github_client_id and settings.github_client_secret):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "GitHub sign-in is not configured.")
    return GitHubOAuth(settings.github_client_id, settings.github_client_secret)


def current_user(request: Request) -> str:
    """The GitHub login of the signed-in engineer."""
    user = request.session.get("user")
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in first.")
    return user["login"]


def _callback_url(settings: Settings) -> str:
    return f"{settings.public_url.rstrip('/')}/auth/github/callback"


@router.get("/github/login")
async def login(
    request: Request,
    oauth: Annotated[GitHubOAuth, Depends(get_oauth)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RedirectResponse:
    state = secrets.token_urlsafe(24)
    request.session["oauth_state"] = state
    return RedirectResponse(oauth.authorize_url(redirect_uri=_callback_url(settings), state=state))


@router.get("/github/callback")
async def callback(
    request: Request,
    oauth: Annotated[GitHubOAuth, Depends(get_oauth)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_session)],
    code: str = "",
    state: str = "",
) -> RedirectResponse:
    expected = request.session.pop("oauth_state", None)
    if not code or not expected or not secrets.compare_digest(state, expected):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The sign-in could not be completed. Start again.")
    profile = await oauth.user_for_code(code, redirect_uri=_callback_url(settings))
    values = {
        "github_id": profile["id"],
        "login": profile["login"],
        "name": profile.get("name"),
        "avatar_url": profile.get("avatar_url"),
    }
    await session.execute(
        insert(User)
        .values(**values)
        .on_conflict_do_update(index_elements=["github_id"], set_={**values, "last_login_at": datetime.now(UTC)})
    )
    await session.commit()
    request.session["user"] = {"id": profile["id"], "login": profile["login"]}
    return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request) -> None:
    request.session.clear()
