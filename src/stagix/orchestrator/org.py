"""The rules of the organisation model: who holds which role, how much money is left, and what is switched on.

The chain is organisation -> business unit -> project -> member. Money and
allowed lists are handed down it, and a level can only narrow what it received.
"""
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from stagix.models import (
    BUHead,
    BusinessUnit,
    MemberGrant,
    Membership,
    Organisation,
    OrgAdmin,
    Project,
    Restriction,
    Task,
    UsageEvent,
)
from stagix.pricing import PRICES

ACTIVE = ("queued", "running")

# Everything that can be switched on or off. Tools are the servers an agent may use.
CATALOG: dict[str, dict[str, str]] = {
    "model": {model: "" for model in sorted(PRICES)},
    "tool": {
        "context7": "Looks up current documentation for libraries and frameworks.",
        "playwright": "A browser inside the sandbox, for checking the app the agent is working on.",
    },
}


def person(login: str) -> str:
    """People are matched by sign-in name, ignoring case."""
    return login.strip().lower()


def month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(UTC)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def get_org(session: AsyncSession) -> Organisation | None:
    return await session.scalar(select(Organisation).order_by(Organisation.created_at).limit(1))


# ---- Roles ----------------------------------------------------------------------


@dataclass
class Roles:
    login: str
    org: Organisation | None = None
    is_org_admin: bool = False
    bu_head_of: set[uuid.UUID] = field(default_factory=set)
    manager_of: set[uuid.UUID] = field(default_factory=set)
    member_of: set[uuid.UUID] = field(default_factory=set)  # includes the projects they manage

    @property
    def has_any(self) -> bool:
        return self.is_org_admin or bool(self.bu_head_of or self.member_of)


async def load_roles(session: AsyncSession, login: str) -> Roles:
    who = person(login)
    roles = Roles(login=who, org=await get_org(session))
    if roles.org is None:
        return roles
    roles.is_org_admin = bool(await session.scalar(select(OrgAdmin).where(OrgAdmin.login == who)))
    roles.bu_head_of = set(await session.scalars(select(BUHead.bu_id).where(BUHead.login == who)))
    for project_id, role in await session.execute(
        select(Membership.project_id, Membership.role).where(Membership.login == who)
    ):
        roles.member_of.add(project_id)
        if role == "manager":
            roles.manager_of.add(project_id)
    return roles


# ---- Money ----------------------------------------------------------------------


async def committed(
    session: AsyncSession,
    *,
    project_id: uuid.UUID | None = None,
    bu_id: uuid.UUID | None = None,
    login: str | None = None,
    since: datetime | None = None,
) -> Decimal:
    """Money spent or set aside by tasks in a scope.

    A finished task counts for what it cost. A task that is waiting or running
    counts for the amount set aside for it, so two tasks at once cannot both
    spend the same remaining money.
    """
    usage = select(UsageEvent.task_id, func.sum(UsageEvent.cost_usd).label("cost")).group_by(UsageEvent.task_id).subquery()
    spent = func.coalesce(usage.c.cost, 0)
    amount = case((Task.status.in_(ACTIVE), func.greatest(Task.reserved_usd, spent)), else_=spent)
    query = (
        select(func.coalesce(func.sum(amount), 0))
        .select_from(Task)
        .join(Project, Project.id == Task.project_id)
        .outerjoin(usage, usage.c.task_id == Task.id)
    )
    if project_id is not None:
        query = query.where(Task.project_id == project_id)
    if bu_id is not None:
        query = query.where(Project.bu_id == bu_id)
    if login is not None:
        query = query.where(func.lower(Task.created_by) == person(login))
    if since is not None:
        query = query.where(Task.created_at >= since)
    return Decimal(await session.scalar(query)).quantize(Decimal("0.0001"))


@dataclass(frozen=True)
class Level:
    """One link of the chain, as it applies to a task: its limit and what is already used."""

    name: str  # "member", "project", "business unit" or "organisation"
    limit: Decimal
    used: Decimal
    period: str  # "monthly" or "fixed"

    @property
    def remaining(self) -> Decimal:
        return max(self.limit - self.used, Decimal(0))


def project_since(project: Project) -> datetime | None:
    return month_start() if project.limit_period == "monthly" else None


async def levels_for(
    session: AsyncSession, org: Organisation, bu: BusinessUnit, project: Project, membership: Membership
) -> list[Level]:
    """Every limit a task by this member on this project has to fit under, tightest link first."""
    month = month_start()
    since = project_since(project)
    return [
        Level("member", membership.limit_usd, await committed(session, project_id=project.id, login=membership.login, since=since), project.limit_period),
        Level("project", project.limit_usd, await committed(session, project_id=project.id, since=since), project.limit_period),
        Level("business unit", bu.monthly_limit_usd, await committed(session, bu_id=bu.id, since=month), "monthly"),
        Level("organisation", org.monthly_limit_usd, await committed(session, since=month), "monthly"),
    ]  # fmt: skip


WHO_TO_ASK = {
    "member": "Your limit on this project is used up. Ask the Project Manager for more.",
    "project": "This project's limit is used up. Its Project Manager can ask the business unit for more.",
    "business unit": "The business unit's limit for this month is used up. Its head can ask the organisation for more.",
    "organisation": "The organisation's limit for this month is used up.",
}


class HandOutError(ValueError):
    """A limit would hand out more than the level above gave, or less than is already handed out below."""


async def check_org_limit(session: AsyncSession, org: Organisation, new_limit: Decimal) -> None:
    handed = await session.scalar(select(func.coalesce(func.sum(BusinessUnit.monthly_limit_usd), 0)).where(BusinessUnit.org_id == org.id))
    if new_limit < handed:
        raise HandOutError(f"The business units already hold ${handed:,.2f} between them. Lower their limits first.")


async def check_bu_limit(session: AsyncSession, org: Organisation, bu_id: uuid.UUID | None, new_limit: Decimal) -> None:
    others = select(func.coalesce(func.sum(BusinessUnit.monthly_limit_usd), 0)).where(BusinessUnit.org_id == org.id)
    if bu_id is not None:
        others = others.where(BusinessUnit.id != bu_id)
    free = org.monthly_limit_usd - await session.scalar(others)
    if new_limit > free:
        raise HandOutError(f"Only ${free:,.2f} of the organisation's ${org.monthly_limit_usd:,.2f} is not handed out yet.")
    if bu_id is not None:
        handed = await session.scalar(
            select(func.coalesce(func.sum(Project.limit_usd), 0)).where(Project.bu_id == bu_id, Project.limit_period == "monthly")
        )
        if new_limit < handed:
            raise HandOutError(f"This unit's monthly projects already hold ${handed:,.2f}. Lower their limits first.")


async def check_project_limit(
    session: AsyncSession, bu: BusinessUnit, project_id: uuid.UUID | None, period: str, new_limit: Decimal
) -> None:
    if period == "monthly":
        others = select(func.coalesce(func.sum(Project.limit_usd), 0)).where(Project.bu_id == bu.id, Project.limit_period == "monthly")
        if project_id is not None:
            others = others.where(Project.id != project_id)
        free = bu.monthly_limit_usd - await session.scalar(others)
        if new_limit > free:
            raise HandOutError(f"Only ${free:,.2f} of the unit's ${bu.monthly_limit_usd:,.2f} a month is not handed out yet.")
    if project_id is not None:
        handed = await session.scalar(select(func.coalesce(func.sum(Membership.limit_usd), 0)).where(Membership.project_id == project_id))
        if new_limit < handed:
            raise HandOutError(f"The project's members already hold ${handed:,.2f}. Lower their limits first.")


async def check_member_limit(session: AsyncSession, project: Project, membership_id: uuid.UUID | None, new_limit: Decimal) -> None:
    others = select(func.coalesce(func.sum(Membership.limit_usd), 0)).where(Membership.project_id == project.id)
    if membership_id is not None:
        others = others.where(Membership.id != membership_id)
    free = project.limit_usd - await session.scalar(others)
    if new_limit > free:
        raise HandOutError(f"Only ${free:,.2f} of the project's ${project.limit_usd:,.2f} is not handed out yet.")


# ---- Models and tools --------------------------------------------------------------


async def _off(session: AsyncSession, scopes: dict[str, uuid.UUID]) -> dict[str, set[tuple[str, str]]]:
    """For each scope name, the (kind, item) pairs switched off there."""
    found: dict[str, set[tuple[str, str]]] = {name: set() for name in scopes}
    by_id = {scope_id: name for name, scope_id in scopes.items()}
    rows = await session.execute(
        select(Restriction.scope, Restriction.scope_id, Restriction.kind, Restriction.item).where(Restriction.scope_id.in_(scopes.values()))
    )
    for scope, scope_id, kind, item in rows:
        if by_id.get(scope_id) == scope:
            found[scope].add((kind, item))
    return found


async def access_for_project(session: AsyncSession, org: Organisation, bu: BusinessUnit, project: Project) -> list[dict]:
    """Every catalogue item with where it stands for this project.

    `blocked_by` is the highest level that switched it off: "org", "bu" or
    "project". It is None when the item is on the project's list.
    """
    off = await _off(session, {"org": org.id, "bu": bu.id, "project": project.id})
    out = []
    for kind, items in CATALOG.items():
        for item, about in items.items():
            blocked = next((scope for scope in ("org", "bu", "project") if (kind, item) in off[scope]), None)
            out.append({"kind": kind, "item": item, "about": about, "blocked_by": blocked})
    return out


async def access_for_member(
    session: AsyncSession, org: Organisation, bu: BusinessUnit, project: Project, membership: Membership
) -> list[dict]:
    """What is open to one member, and what they have switched on.

    An item is open when no level above the project has switched it off, the
    project includes it (or it was granted to this person), and the Project
    Manager has not switched it off for them.
    """
    off = await _off(session, {"org": org.id, "bu": bu.id, "project": project.id, "membership": membership.id})
    grants = {
        (kind, item)
        for kind, item in await session.execute(select(MemberGrant.kind, MemberGrant.item).where(MemberGrant.membership_id == membership.id))
    }
    out = []
    for kind, items in CATALOG.items():
        for item, about in items.items():
            pair = (kind, item)
            if pair in off["org"]:
                blocked = "org"
            elif pair in off["bu"]:
                blocked = "bu"
            elif pair in off["membership"]:
                blocked = "manager"
            elif pair in off["project"] and pair not in grants:
                blocked = "project"
            else:
                blocked = None
            chosen = blocked is None and (kind != "tool" or item not in (membership.tools_off or []))
            out.append({"kind": kind, "item": item, "about": about, "open": blocked is None, "blocked_by": blocked,
                        "granted": pair in grants, "chosen": chosen})  # fmt: skip
    return out
