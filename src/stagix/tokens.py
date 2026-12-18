"""Per-task tokens.

The orchestrator signs a token when a task starts and hands it to the sandbox.
It is the only credential a sandbox holds. The gateways verify it with the
public key, so a gateway cannot mint tokens.
"""
import time
import uuid
from dataclasses import dataclass
from decimal import Decimal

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
    # The money set aside for the task. None means no money cap (tasks from before projects).
    max_cost_usd: Decimal | None = None
    # The models and tool servers the task may use. None means no restriction beyond the gateway's own.
    models: frozenset[str] | None = None
    tool_servers: frozenset[str] | None = None


def issue_task_token(
    task_id: uuid.UUID,
    *,
    max_tokens: int,
    ttl_seconds: int,
    private_key: str,
    max_cost_usd: Decimal | None = None,
    models: list[str] | None = None,
    tool_servers: list[str] | None = None,
) -> str:
    now = int(time.time())
    claims = {
        "sub": str(task_id),
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + ttl_seconds,
        "max_tokens": max_tokens,
    }
    if max_cost_usd is not None:
        claims["max_cost_usd"] = str(max_cost_usd)
    if models is not None:
        claims["models"] = sorted(models)
    if tool_servers is not None:
        claims["tool_servers"] = sorted(tool_servers)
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
            max_cost_usd=Decimal(claims["max_cost_usd"]) if "max_cost_usd" in claims else None,
            models=frozenset(claims["models"]) if "models" in claims else None,
            tool_servers=frozenset(claims["tool_servers"]) if "tool_servers" in claims else None,
        )
    except (jwt.PyJWTError, ValueError, TypeError, ArithmeticError) as exc:
        raise InvalidTaskToken(str(exc)) from exc
