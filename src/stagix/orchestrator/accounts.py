"""Accounts and passwords.

Passwords are stored only as salted scrypt hashes. Invite and reset links carry
a random token; the database keeps only its hash, so a copy of the database does
not let anyone use a pending link.
"""
import base64
import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from stagix.models import Account

LOGIN_PATTERN = r"^[a-z0-9][a-z0-9._-]{1,39}$"
MIN_PASSWORD = 10
INVITE_DAYS = 7
_N, _R, _P = 2**15, 8, 1


class WeakPassword(ValueError):
    pass


def normalise(login: str) -> str:
    return login.strip().lower()


def valid_login(login: str) -> bool:
    return re.fullmatch(LOGIN_PATTERN, login) is not None


def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD:
        raise WeakPassword(f"Use at least {MIN_PASSWORD} characters.")
    if len(password) > 200:
        raise WeakPassword("Use at most 200 characters.")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32, maxmem=2**27)
    return f"scrypt${_N}${_R}${_P}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def check_password(password: str, stored: str | None) -> bool:
    """True if the password matches. Takes about as long for a missing account as for a real one."""
    if not stored:
        hashlib.scrypt(password.encode(), salt=b"0" * 16, n=_N, r=_R, p=_P, dklen=32, maxmem=2**27)
        return False
    try:
        _, n, r, p, salt, digest = stored.split("$")
        found = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32, maxmem=2**27)
        return hmac.compare_digest(found, base64.b64decode(digest))
    except (ValueError, TypeError):
        return False


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_invite(account: Account, invited_by: str | None) -> str:
    """Give the account a fresh one-time token and return it. Any earlier token stops working."""
    token = secrets.token_urlsafe(32)
    account.invite_hash = token_hash(token)
    account.invite_expires_at = datetime.now(UTC) + timedelta(days=INVITE_DAYS)
    account.invited_by = invited_by
    return token


async def ensure_account(session: AsyncSession, login: str, invited_by: str) -> str | None:
    """Make sure the person has an account. Returns an invite token if one was just created for them."""
    account = await session.get(Account, login)
    if account is not None:
        return None
    account = Account(login=login)
    session.add(account)
    return new_invite(account, invited_by)


def invite_is_live(account: Account) -> bool:
    return bool(account.invite_hash and account.invite_expires_at and account.invite_expires_at > datetime.now(UTC))
