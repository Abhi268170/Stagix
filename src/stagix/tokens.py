"""Per-task tokens.

The orchestrator signs a token when a task starts and hands it to the sandbox.
It is the only credential a sandbox holds. The gateways verify it with the
public key, so a gateway cannot mint tokens.
"""
import time
import uuid
from dataclasses import dataclass

import jwt

ALGORITHM = "EdDSA"
AUDIENCE = "stagix-gateways"


class InvalidTaskToken(Exception):
    """The token is malformed, wrongly signed or expired."""


@dataclass(frozen=True)
class TaskClaims:
    task_id: uuid.UUID
    max_tokens: int
    expires_at: int


def issue_task_token(task_id: uuid.UUID, *, max_tokens: int, ttl_seconds: int, private_key: str) -> str:
    now = int(time.time())
    claims = {
        "sub": str(task_id),
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + ttl_seconds,
        "max_tokens": max_tokens,
    }
    return jwt.encode(claims, private_key, algorithm=ALGORITHM)


def verify_task_token(token: str, *, public_key: str) -> TaskClaims:
    try:
        claims = jwt.decode(
            token,
            public_key,
            algorithms=[ALGORITHM],
            audience=AUDIENCE,
            options={"require": ["sub", "exp", "aud", "max_tokens"]},
        )
        return TaskClaims(
            task_id=uuid.UUID(claims["sub"]),
            max_tokens=int(claims["max_tokens"]),
            expires_at=int(claims["exp"]),
        )
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise InvalidTaskToken(str(exc)) from exc
