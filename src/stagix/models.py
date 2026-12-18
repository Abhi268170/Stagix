"""Database tables.

Task and usage data live in Postgres. Transcripts and diffs are files on disk.
"""
import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TaskStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"            # finished and opened a draft PR
    FAILED = "failed"                  # the agent or the platform hit an error
    LIMIT_EXCEEDED = "limit_exceeded"  # stopped at its turn, time or token limit
    CANCELLED = "cancelled"

    @property
    def is_final(self) -> bool:
        return self not in (TaskStatus.QUEUED, TaskStatus.RUNNING)


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    repo: Mapped[str] = mapped_column(String(200))             # "owner/name"
    issue_number: Mapped[int | None]
    request: Mapped[str] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(String(100))     # None: gateway default
    status: Mapped[str] = mapped_column(String(20), default=TaskStatus.QUEUED, index=True)
    created_by: Mapped[str] = mapped_column(String(100))       # GitHub login

    max_turns: Mapped[int]
    max_seconds: Mapped[int]
    max_tokens: Mapped[int] = mapped_column(BigInteger)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    error: Mapped[str | None] = mapped_column(Text)
    branch: Mapped[str | None] = mapped_column(String(200))
    pr_url: Mapped[str | None] = mapped_column(String(500))

    # Where the task sits in the organisation. Empty for tasks from before projects existed.
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id"), index=True)
    # Money set aside for this task when it started. It is stopped if it reaches this amount.
    reserved_usd: Mapped[Decimal] = mapped_column(Numeric(10, 4), default=Decimal(0), server_default="0")
    # Where the request came from: "typed", "github_issue" or "document".
    source: Mapped[str] = mapped_column(String(30), default="typed", server_default="typed")
    document_name: Mapped[str | None] = mapped_column(String(300))
    # Tool servers switched on for this task, by name.
    tools: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")


class UsageEvent(Base):
    """One model call, as reported by the LLM gateway."""

    __tablename__ = "usage_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    model: Mapped[str] = mapped_column(String(100))
    # The provider's id for the call. Unique, so a report sent twice is stored once.
    request_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    input_tokens: Mapped[int] = mapped_column(BigInteger, default=0)
    output_tokens: Mapped[int] = mapped_column(BigInteger, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(BigInteger, default=0)
    cache_write_tokens: Mapped[int] = mapped_column(BigInteger, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), default=Decimal(0))


class ToolCall(Base):
    """One call to a tool server, as reported by the MCP gateway."""

    __tablename__ = "tool_calls"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    server: Mapped[str] = mapped_column(String(100))
    tool: Mapped[str] = mapped_column(String(200))
    arguments: Mapped[str] = mapped_column(Text)  # JSON, cut to a few thousand characters
    ok: Mapped[bool] = mapped_column(Boolean)
    duration_ms: Mapped[int]


class Account(Base):
    """A person who can sign in to stagix.

    Sign-in belongs to stagix itself: a name and a password. An account is
    created when someone gives the person a place in the organisation, and it
    stays pending until they open their invite link and choose a password.
    Connections to outside systems, such as GitHub for repos, are separate.
    """

    __tablename__ = "accounts"

    login: Mapped[str] = mapped_column(String(100), primary_key=True)  # lower case
    name: Mapped[str | None] = mapped_column(String(200))
    # Never the password itself: a salted scrypt hash. Empty until the invite is accepted.
    password_hash: Mapped[str | None] = mapped_column(String(300))
    # A hash of the one-time invite (or reset) token, and when it stops working.
    invite_hash: Mapped[str | None] = mapped_column(String(100), index=True)
    invite_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invited_by: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_sign_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ---- Organisation structure ---------------------------------------------------
#
# The chain is organisation -> business unit -> project -> member. People are
# identified by their sign-in name in lower case, so someone can be invited
# before they have ever signed in.


class Organisation(Base):
    __tablename__ = "organisations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    monthly_limit_usd: Mapped[Decimal] = mapped_column(Numeric(12, 2))  # the pot
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OrgAdmin(Base):
    __tablename__ = "org_admins"

    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), primary_key=True)
    login: Mapped[str] = mapped_column(String(100), primary_key=True)


class BusinessUnit(Base):
    __tablename__ = "business_units"
    __table_args__ = (UniqueConstraint("org_id", "name"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    monthly_limit_usd: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal(0))


class BUHead(Base):
    __tablename__ = "bu_heads"

    bu_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business_units.id", ondelete="CASCADE"), primary_key=True)
    login: Mapped[str] = mapped_column(String(100), primary_key=True)


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("bu_id", "name"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    bu_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("business_units.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    limit_period: Mapped[str] = mapped_column(String(10), default="monthly")  # "monthly" or "fixed"
    limit_usd: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal(0))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProjectRepo(Base):
    """A repo the agent may work on. It belongs to one project only."""

    __tablename__ = "project_repos"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    full_name: Mapped[str] = mapped_column(String(200), unique=True)  # "owner/name" on GitHub
    sandbox_image: Mapped[str] = mapped_column(String(200))
    is_client: Mapped[bool] = mapped_column(Boolean, default=False)
    # For a client repo: who confirmed that the client agreed to its code being processed.
    consent_by: Mapped[str | None] = mapped_column(String(100))
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Membership(Base):
    """A person on a project: their role there, their label, and their share of its money."""

    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("project_id", "login"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    login: Mapped[str] = mapped_column(String(100), index=True)
    role: Mapped[str] = mapped_column(String(20), default="member")  # "manager" or "member"
    designation: Mapped[str | None] = mapped_column(String(100))
    limit_usd: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal(0))
    # The member's own choices, inside what is open to them.
    tools_off: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    preferred_model: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Restriction(Base):
    """An item (a model or a tool) switched off at one level. It is then off for everything below."""

    __tablename__ = "restrictions"
    __table_args__ = (UniqueConstraint("scope", "scope_id", "kind", "item"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    scope: Mapped[str] = mapped_column(String(20))  # "org", "bu", "project" or "membership"
    scope_id: Mapped[uuid.UUID] = mapped_column(index=True)
    kind: Mapped[str] = mapped_column(String(10))  # "model" or "tool"
    item: Mapped[str] = mapped_column(String(100))
    set_by: Mapped[str] = mapped_column(String(100))


class MemberGrant(Base):
    """An item approved for one person although their project's list does not include it."""

    __tablename__ = "member_grants"
    __table_args__ = (UniqueConstraint("membership_id", "kind", "item"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    membership_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("memberships.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10))
    item: Mapped[str] = mapped_column(String(100))
    granted_by: Mapped[str] = mapped_column(String(100))


class AccessRequest(Base):
    """A request for more: a higher limit, or a model or tool that is not open to the requester."""

    __tablename__ = "requests"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(10))  # "budget", "model" or "tool"
    requester: Mapped[str] = mapped_column(String(100), index=True)
    # What the request is about: a membership, a project or a business unit.
    target: Mapped[str] = mapped_column(String(20))
    target_id: Mapped[uuid.UUID]
    # Who can grant it: the "project" (its manager), the "bu" (its head) or the "org" (an admin).
    approver_scope: Mapped[str] = mapped_column(String(20))
    approver_id: Mapped[uuid.UUID] = mapped_column(index=True)
    item: Mapped[str | None] = mapped_column(String(100))
    amount_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="open", index=True)  # open, approved, declined
    decided_by: Mapped[str | None] = mapped_column(String(100))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
