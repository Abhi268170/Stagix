"""Sign-in. Stagix keeps its own accounts: a name and a password.

People do not register themselves. An account appears when someone gives the
person a place in the organisation, and the person finishes it by opening their
invite link and choosing a password. The one exception is the very first
account, which is created on the empty system and sets up the organisation.

Who a person is comes from here; what they may do comes from their roles in the
organisation. Outside systems, such as GitHub for repos or a company directory
for sign-in later, connect separately and do not change roles or history.
"""
import asyncio
import time
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from stagix.db import get_session
from stagix.models import Account
from stagix.orchestrator import accounts

router = APIRouter(prefix="/auth")
Session = Annotated[AsyncSession, Depends(get_session)]

# Too many wrong passwords for one name: that name waits before it can try again.
MAX_FAILURES, LOCK_SECONDS = 5, 60
_failures: dict[str, tuple[int, float]] = {}


def current_user(request: Request) -> str:
    """The sign-in name of the person making the request."""
    user = request.session.get("user")
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in first.")
    return user["login"]


class Credentials(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=300)


class FirstAccount(Credentials):
    name: str | None = Field(default=None, max_length=200)


class AcceptInvite(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(max_length=300)
    name: str | None = Field(default=None, max_length=200)


class ChangePassword(BaseModel):
    current: str = Field(max_length=300)
    new: str = Field(max_length=300)


def _weak(exc: accounts.WeakPassword) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


@router.get("/state")
async def state(session: Session) -> dict:
    """Whether anyone has an account yet. On an empty system the first person creates theirs."""
    return {"has_accounts": bool(await session.scalar(select(func.count()).select_from(Account)))}


@router.post("/first-account", status_code=status.HTTP_201_CREATED)
async def first_account(body: FirstAccount, request: Request, session: Session) -> dict:
    """Create the very first account. Works only while no account exists."""
    if await session.scalar(select(func.count()).select_from(Account)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Accounts already exist. Ask an admin for an invite.")
    login = accounts.normalise(body.username)
    if not accounts.valid_login(login):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Use 2 to 40 letters, digits, dots, dashes or underscores for the name.")
    try:
        account = Account(login=login, name=body.name, password_hash=accounts.hash_password(body.password), last_sign_in_at=datetime.now(UTC))
    except accounts.WeakPassword as exc:
        raise _weak(exc) from exc
    session.add(account)
    await session.commit()
    request.session["user"] = {"login": login}
    return {"login": login}


@router.post("/sign-in")
async def sign_in(body: Credentials, request: Request, session: Session) -> dict:
    login = accounts.normalise(body.username)
    count, locked_until = _failures.get(login, (0, 0.0))
    if locked_until > time.monotonic():
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many wrong passwords. Wait a minute and try again.")
    account = await session.get(Account, login)
    matches = await asyncio.to_thread(accounts.check_password, body.password, account.password_hash if account else None)
    if not matches:
        count += 1
        _failures[login] = (0, time.monotonic() + LOCK_SECONDS) if count >= MAX_FAILURES else (count, 0.0)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "That name and password do not match.")
    _failures.pop(login, None)
    account.last_sign_in_at = datetime.now(UTC)
    await session.commit()
    request.session["user"] = {"login": login}
    return {"login": login}


async def _by_token(session: AsyncSession, token: str) -> Account:
    account = await session.scalar(select(Account).where(Account.invite_hash == accounts.token_hash(token)))
    if account is None or not accounts.invite_is_live(account):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This link is not valid any more. Ask for a new one.")
    return account


@router.get("/invite/{token}")
async def invite_info(token: str, session: Session) -> dict:
    """Who an invite link is for, so the page can greet them."""
    account = await _by_token(session, token)
    return {"login": account.login, "is_reset": account.password_hash is not None, "invited_by": account.invited_by}


@router.post("/invite")
async def accept_invite(body: AcceptInvite, request: Request, session: Session) -> dict:
    """Finish an invite, or a password reset, by choosing a password. The link works once."""
    account = await _by_token(session, body.token)
    try:
        account.password_hash = await asyncio.to_thread(accounts.hash_password, body.password)
    except accounts.WeakPassword as exc:
        raise _weak(exc) from exc
    if body.name:
        account.name = body.name
    account.invite_hash = None
    account.invite_expires_at = None
    account.last_sign_in_at = datetime.now(UTC)
    await session.commit()
    _failures.pop(account.login, None)
    request.session["user"] = {"login": account.login}
    return {"login": account.login}


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(body: ChangePassword, request: Request, session: Session) -> None:
    account = await session.get(Account, current_user(request))
    if account is None or not await asyncio.to_thread(accounts.check_password, body.current, account.password_hash):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your current password is not right.")
    try:
        account.password_hash = await asyncio.to_thread(accounts.hash_password, body.new)
    except accounts.WeakPassword as exc:
        raise _weak(exc) from exc
    await session.commit()


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request) -> None:
    request.session.clear()
