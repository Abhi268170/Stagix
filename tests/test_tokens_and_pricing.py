import uuid
from decimal import Decimal

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from stagix.pricing import Usage, cost_usd
from stagix.tokens import InvalidTaskToken, issue_task_token, verify_task_token


def keypair() -> tuple[str, str]:
    key = Ed25519PrivateKey.generate()
    private = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    public = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()
    return private, public


def test_token_round_trip_carries_the_task_and_budget():
    private, public = keypair()
    task_id = uuid.uuid4()

    claims = verify_task_token(
        issue_task_token(task_id, max_tokens=1234, ttl_seconds=60, private_key=private), public_key=public
    )

    assert claims.task_id == task_id
    assert claims.max_tokens == 1234


def test_expired_token_is_rejected():
    private, public = keypair()
    token = issue_task_token(uuid.uuid4(), max_tokens=1, ttl_seconds=-1, private_key=private)

    with pytest.raises(InvalidTaskToken):
        verify_task_token(token, public_key=public)


def test_token_signed_by_another_key_is_rejected():
    other_private, _ = keypair()
    _, public = keypair()
    token = issue_task_token(uuid.uuid4(), max_tokens=1, ttl_seconds=60, private_key=other_private)

    with pytest.raises(InvalidTaskToken):
        verify_task_token(token, public_key=public)


def test_garbage_is_rejected():
    _, public = keypair()

    with pytest.raises(InvalidTaskToken):
        verify_task_token("sk-ant-not-a-task-token", public_key=public)


def test_cost_uses_each_token_kind_at_its_own_price():
    usage = Usage(
        input_tokens=1_000_000,
        output_tokens=1_000_000,
        cache_read_tokens=1_000_000,
        cache_write_5m_tokens=1_000_000,
        cache_write_1h_tokens=1_000_000,
    )

    # Opus 5.5: 4 input + 20 output + 0.20 cache read + 4*1.25 + 4*2 cache writes
    assert cost_usd("claude-opus-5-5", usage) == Decimal("37.200000")
    assert usage.total_tokens == 5_000_000


def test_haiku_costs_more_for_a_long_prompt():
    short = Usage(input_tokens=100_000, output_tokens=1_000)
    long = Usage(input_tokens=100_002, output_tokens=1_000)

    assert cost_usd("claude-haiku-5-5", short) == Decimal("0.010500")
    assert cost_usd("claude-haiku-5-5", long) == Decimal("0.052501")


def test_token_carries_the_money_cap_and_what_the_task_may_use():
    private, public = keypair()
    token = issue_task_token(
        uuid.uuid4(), max_tokens=10, ttl_seconds=60, private_key=private,
        max_cost_usd=Decimal("1.2500"), models=["claude-opus-5-5"], tool_servers=[],
    )  # fmt: skip

    claims = verify_task_token(token, public_key=public)

    assert claims.max_cost_usd == Decimal("1.25")
    assert claims.models == {"claude-opus-5-5"}
    assert claims.tool_servers == frozenset()


def test_a_token_without_those_claims_has_no_such_restriction():
    private, public = keypair()

    claims = verify_task_token(issue_task_token(uuid.uuid4(), max_tokens=10, ttl_seconds=60, private_key=private), public_key=public)

    assert (claims.max_cost_usd, claims.models, claims.tool_servers) == (None, None, None)
