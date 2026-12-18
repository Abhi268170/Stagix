"""API for the organisation structure: units, projects, members, limits, allowed lists, requests and spend."""
import asyncio
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal

import httpx2 as httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from stagix.db import get_session
from stagix.models import (
    AccessRequest,
    Account,
    BUHead,
    BusinessUnit,
    MemberGrant,
    Membership,
    Organisation,
    OrgAdmin,
    Project,
    ProjectRepo,
    Restriction,
    Task,
    UsageEvent,
)
from stagix.config import Settings, get_settings
from stagix.orchestrator import accounts
from stagix.orchestrator import org as rules
from stagix.orchestrator.auth import current_user
from stagix.orchestrator.org import CATALOG, HandOutError, Roles, person

router = APIRouter(prefix="/api")

Session = Annotated[AsyncSession, Depends(get_session)]
Money = Annotated[Decimal, Field(ge=0, le=10_000_000, decimal_places=2)]
Name = Annotated[str, Field(min_length=1, max_length=200)]
Login = Annotated[str, Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{1,39}$")]


async def get_roles(session: Session, user: Annotated[str, Depends(current_user)]) -> Roles:
    return await rules.load_roles(session, user)


Me = Annotated[Roles, Depends(get_roles)]


def forbid(message: str = "You are not allowed to do that.") -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, message)


def bad(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def need_org(me: Roles) -> Organisation:
    if me.org is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "The organisation has not been set up yet.")
    return me.org


async def _bu(session: AsyncSession, bu_id: uuid.UUID) -> BusinessUnit:
    bu = await session.get(BusinessUnit, bu_id)
    if bu is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Business unit not found.")
    return bu


async def _project(session: AsyncSession, project_id: uuid.UUID) -> tuple[Project, BusinessUnit]:
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found.")
    return project, await _bu(session, project.bu_id)


def invite_link(settings: Settings, token: str | None) -> str | None:
    return f"{settings.public_url.rstrip('/')}/#/invite/{token}" if token else None


async def _invite(session: AsyncSession, settings: Settings, login: str, me: Roles) -> dict:
    """Give the person an account if they have none. The answer carries their invite link when one was made."""
    token = await accounts.ensure_account(session, person(login), me.login)
    return {"invite_link": invite_link(settings, token), "login": person(login)}


async def _pending(session: AsyncSession, logins: list[str]) -> set[str]:
    """Of these people, the ones who have not chosen a password yet."""
    if not logins:
        return set()
    ready = set(await session.scalars(select(Account.login).where(Account.login.in_(logins), Account.password_hash.is_not(None))))
    return set(logins) - ready


async def _people(session: AsyncSession, logins: list[str]) -> list[dict]:
    pending = await _pending(session, logins)
    return [{"login": login, "pending": login in pending} for login in logins]


Config = Annotated[Settings, Depends(get_settings)]


def can_see_project(me: Roles, project: Project) -> bool:
    return me.is_org_admin or project.bu_id in me.bu_head_of or project.id in me.member_of


async def _numbers(session: AsyncSession, **scope) -> dict:
    """Spend this month and task counts for a scope."""
    return {"spent_this_month": await rules.committed(session, since=rules.month_start(), **scope)}


# ---- Me and first-time setup --------------------------------------------------------


@router.get("/me")
async def me(me: Me, session: Session) -> dict:
    account = await session.get(Account, me.login)
    return {
        "login": me.login,
        "name": account.name if account else None,
        "organisation": {"id": str(me.org.id), "name": me.org.name} if me.org else None,
        "is_org_admin": me.is_org_admin,
        "bu_head_of": sorted(map(str, me.bu_head_of)),
        "manager_of": sorted(map(str, me.manager_of)),
        "member_of": sorted(map(str, me.member_of)),
    }


class SetupIn(BaseModel):
    name: Name
    monthly_limit_usd: Money


@router.post("/setup", status_code=status.HTTP_201_CREATED)
async def setup(body: SetupIn, me: Me, session: Session) -> dict:
    """The first person to sign in creates the organisation and becomes its admin."""
    if me.org is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "The organisation is already set up.")
    org = Organisation(name=body.name, monthly_limit_usd=body.monthly_limit_usd)
    session.add(org)
    await session.flush()
    session.add(OrgAdmin(org_id=org.id, login=me.login))
    await session.commit()
    return {"id": str(org.id)}


# ---- Organisation ----------------------------------------------------------------------


@router.get("/org")
async def get_organisation(me: Me, session: Session) -> dict:
    org = need_org(me)
    if not me.is_org_admin:
        return {"id": str(org.id), "name": org.name}
    units = []
    for bu in await session.scalars(select(BusinessUnit).where(BusinessUnit.org_id == org.id).order_by(BusinessUnit.name)):
        heads = await _people(session, list(await session.scalars(select(BUHead.login).where(BUHead.bu_id == bu.id).order_by(BUHead.login))))
        projects = await session.scalar(select(func.count()).select_from(Project).where(Project.bu_id == bu.id))
        units.append({"id": str(bu.id), "name": bu.name, "monthly_limit_usd": bu.monthly_limit_usd, "heads": heads,
                      "projects": projects, **await _numbers(session, bu_id=bu.id)})  # fmt: skip
    handed = sum((u["monthly_limit_usd"] for u in units), Decimal(0))
    admins = await _people(session, list(await session.scalars(select(OrgAdmin.login).where(OrgAdmin.org_id == org.id).order_by(OrgAdmin.login))))
    off = {(r.kind, r.item) for r in await session.scalars(select(Restriction).where(Restriction.scope == "org", Restriction.scope_id == org.id))}
    catalog = [{"kind": kind, "item": item, "about": about, "off": (kind, item) in off} for kind, items in CATALOG.items() for item, about in items.items()]
    return {"id": str(org.id), "name": org.name, "monthly_limit_usd": org.monthly_limit_usd, "handed_out_usd": handed,
            "admins": admins, "business_units": units, "catalog": catalog, **await _numbers(session)}  # fmt: skip


class OrgPatch(BaseModel):
    name: Name | None = None
    monthly_limit_usd: Money | None = None


@router.patch("/org")
async def update_organisation(body: OrgPatch, me: Me, session: Session) -> dict:
    org = need_org(me)
    if not me.is_org_admin:
        raise forbid()
    try:
        if body.monthly_limit_usd is not None:
            await rules.check_org_limit(session, org, body.monthly_limit_usd)
            org.monthly_limit_usd = body.monthly_limit_usd
    except HandOutError as exc:
        raise bad(str(exc)) from exc
    if body.name:
        org.name = body.name
    await session.commit()
    return {"ok": True}


@router.put("/org/admins/{login}")
async def add_admin(login: Login, me: Me, session: Session, settings: Config) -> dict:
    org = need_org(me)
    if not me.is_org_admin:
        raise forbid()
    if not await session.get(OrgAdmin, (org.id, person(login))):
        session.add(OrgAdmin(org_id=org.id, login=person(login)))
    invite = await _invite(session, settings, login, me)
    await session.commit()
    return invite


@router.delete("/org/admins/{login}")
async def remove_admin(login: Login, me: Me, session: Session) -> dict:
    org = need_org(me)
    if not me.is_org_admin:
        raise forbid()
    if person(login) == me.login:
        raise bad("You cannot remove yourself. Ask another admin.")
    await session.execute(delete(OrgAdmin).where(OrgAdmin.org_id == org.id, OrgAdmin.login == person(login)))
    await session.commit()
    return {"ok": True}


# ---- Business units ---------------------------------------------------------------------


class UnitIn(BaseModel):
    name: Name
    monthly_limit_usd: Money = Decimal(0)


class UnitPatch(BaseModel):
    name: Name | None = None
    monthly_limit_usd: Money | None = None


@router.post("/business-units", status_code=status.HTTP_201_CREATED)
async def create_unit(body: UnitIn, me: Me, session: Session) -> dict:
    org = need_org(me)
    if not me.is_org_admin:
        raise forbid()
    if await session.scalar(select(BusinessUnit).where(BusinessUnit.org_id == org.id, func.lower(BusinessUnit.name) == body.name.lower())):
        raise bad("A business unit with that name already exists.")
    try:
        await rules.check_bu_limit(session, org, None, body.monthly_limit_usd)
    except HandOutError as exc:
        raise bad(str(exc)) from exc
    bu = BusinessUnit(org_id=org.id, name=body.name, monthly_limit_usd=body.monthly_limit_usd)
    session.add(bu)
    await session.commit()
    return {"id": str(bu.id)}


@router.patch("/business-units/{bu_id}")
async def update_unit(bu_id: uuid.UUID, body: UnitPatch, me: Me, session: Session) -> dict:
    org = need_org(me)
    if not me.is_org_admin:
        raise forbid("Only an organisation admin can change a business unit's limit.")
    bu = await _bu(session, bu_id)
    try:
        if body.monthly_limit_usd is not None:
            await rules.check_bu_limit(session, org, bu.id, body.monthly_limit_usd)
            bu.monthly_limit_usd = body.monthly_limit_usd
    except HandOutError as exc:
        raise bad(str(exc)) from exc
    if body.name:
        bu.name = body.name
    await session.commit()
    return {"ok": True}


@router.put("/business-units/{bu_id}/heads/{login}")
async def add_head(bu_id: uuid.UUID, login: Login, me: Me, session: Session, settings: Config) -> dict:
    if not me.is_org_admin:
        raise forbid()
    bu = await _bu(session, bu_id)
    if not await session.get(BUHead, (bu.id, person(login))):
        session.add(BUHead(bu_id=bu.id, login=person(login)))
    invite = await _invite(session, settings, login, me)
    await session.commit()
    return invite


@router.delete("/business-units/{bu_id}/heads/{login}")
async def remove_head(bu_id: uuid.UUID, login: Login, me: Me, session: Session) -> dict:
    if not me.is_org_admin:
        raise forbid()
    await session.execute(delete(BUHead).where(BUHead.bu_id == bu_id, BUHead.login == person(login)))
    await session.commit()
    return {"ok": True}


@router.get("/business-units")
async def list_units(me: Me, session: Session) -> list[dict]:
    """The units this person heads (all of them, for an organisation admin), with their projects."""
    org = need_org(me)
    query = select(BusinessUnit).where(BusinessUnit.org_id == org.id).order_by(BusinessUnit.name)
    if not me.is_org_admin:
        query = query.where(BusinessUnit.id.in_(me.bu_head_of))
    out = []
    for bu in await session.scalars(query):
        projects = []
        for project in await session.scalars(select(Project).where(Project.bu_id == bu.id).order_by(Project.name)):
            projects.append(await _project_numbers(session, project))
        monthly = sum((p["limit_usd"] for p in projects if p["limit_period"] == "monthly"), Decimal(0))
        off = await rules._off(session, {"org": org.id, "bu": bu.id})
        catalog = [
            {"kind": kind, "item": item, "about": about, "off": (kind, item) in off["bu"], "off_above": (kind, item) in off["org"]}
            for kind, items in CATALOG.items()
            for item, about in items.items()
        ]
        out.append({"id": str(bu.id), "name": bu.name, "monthly_limit_usd": bu.monthly_limit_usd, "handed_out_usd": monthly,
                    "is_head": bu.id in me.bu_head_of, "projects": projects, "catalog": catalog,
                    **await _numbers(session, bu_id=bu.id)})  # fmt: skip
    return out


# ---- Projects ---------------------------------------------------------------------------


async def _project_numbers(session: AsyncSession, project: Project) -> dict:
    used = await rules.committed(session, project_id=project.id, since=rules.project_since(project))
    members = await session.scalar(select(func.count()).select_from(Membership).where(Membership.project_id == project.id))
    return {"id": str(project.id), "name": project.name, "bu_id": str(project.bu_id), "limit_period": project.limit_period,
            "limit_usd": project.limit_usd, "used_usd": used, "member_count": members}  # fmt: skip


class ProjectIn(BaseModel):
    name: Name
    limit_period: Literal["monthly", "fixed"] = "monthly"
    limit_usd: Money = Decimal(0)
    manager: Login


class ProjectPatch(BaseModel):
    name: Name | None = None
    limit_usd: Money | None = None


@router.post("/business-units/{bu_id}/projects", status_code=status.HTTP_201_CREATED)
async def create_project(bu_id: uuid.UUID, body: ProjectIn, me: Me, session: Session, settings: Config) -> dict:
    if bu_id not in me.bu_head_of:
        raise forbid("Only the head of this business unit can create projects in it.")
    bu = await _bu(session, bu_id)
    if await session.scalar(select(Project).where(Project.bu_id == bu.id, func.lower(Project.name) == body.name.lower())):
        raise bad("This unit already has a project with that name.")
    try:
        await rules.check_project_limit(session, bu, None, body.limit_period, body.limit_usd)
    except HandOutError as exc:
        raise bad(str(exc)) from exc
    project = Project(bu_id=bu.id, name=body.name, limit_period=body.limit_period, limit_usd=body.limit_usd)
    session.add(project)
    await session.flush()
    session.add(Membership(project_id=project.id, login=person(body.manager), role="manager", designation="Project Manager"))
    invite = await _invite(session, settings, body.manager, me)
    await session.commit()
    return {"id": str(project.id), **invite}


@router.patch("/projects/{project_id}")
async def update_project(project_id: uuid.UUID, body: ProjectPatch, me: Me, session: Session) -> dict:
    project, bu = await _project(session, project_id)
    if bu.id not in me.bu_head_of:
        raise forbid("Only the head of the business unit can change a project's limit.")
    try:
        if body.limit_usd is not None:
            await rules.check_project_limit(session, bu, project.id, project.limit_period, body.limit_usd)
            project.limit_usd = body.limit_usd
    except HandOutError as exc:
        raise bad(str(exc)) from exc
    if body.name:
        project.name = body.name
    await session.commit()
    return {"ok": True}


@router.get("/projects")
async def list_projects(me: Me, session: Session) -> list[dict]:
    """Every project this person can see, with their role in it."""
    org = need_org(me)
    query = select(Project, BusinessUnit.name).join(BusinessUnit, BusinessUnit.id == Project.bu_id).where(BusinessUnit.org_id == org.id)
    if not me.is_org_admin:
        query = query.where(Project.bu_id.in_(me.bu_head_of) | Project.id.in_(me.member_of))
    out = []
    for project, bu_name in await session.execute(query.order_by(BusinessUnit.name, Project.name)):
        role = "manager" if project.id in me.manager_of else "member" if project.id in me.member_of else None
        out.append({**await _project_numbers(session, project), "bu_name": bu_name, "my_role": role})
    return out


@router.get("/projects/{project_id}")
async def get_project(project_id: uuid.UUID, me: Me, session: Session) -> dict:
    org = need_org(me)
    project, bu = await _project(session, project_id)
    if not can_see_project(me, project):
        raise forbid("You are not on this project.")
    manages = project.id in me.manager_of
    heads = bu.id in me.bu_head_of
    out = {**await _project_numbers(session, project), "bu_name": bu.name, "my_role": "manager" if manages else "member" if project.id in me.member_of else None,
           "can_manage_members": manages or heads, "can_manage_project": manages, "can_set_limit": heads}  # fmt: skip
    since = rules.project_since(project)

    memberships = list(await session.scalars(select(Membership).where(Membership.project_id == project.id).order_by(Membership.role, Membership.login)))
    mine = next((m for m in memberships if m.login == me.login), None)
    if manages or heads or me.is_org_admin:
        waiting = await _pending(session, [m.login for m in memberships])
        out["members"] = [
            {"id": str(m.id), "login": m.login, "role": m.role, "designation": m.designation, "limit_usd": m.limit_usd,
             "pending": m.login in waiting,
             "used_usd": await rules.committed(session, project_id=project.id, login=m.login, since=since)}
            for m in memberships
        ]  # fmt: skip
        out["handed_out_usd"] = sum((m.limit_usd for m in memberships), Decimal(0))
    repos = list(await session.scalars(select(ProjectRepo).where(ProjectRepo.project_id == project.id).order_by(ProjectRepo.full_name)))
    out["repos"] = [
        {"id": str(r.id), "full_name": r.full_name, "sandbox_image": r.sandbox_image, "is_client": r.is_client,
         "consent_by": r.consent_by, "consent_at": r.consent_at}
        for r in repos
    ]  # fmt: skip
    out["access"] = await rules.access_for_project(session, org, bu, project)
    if mine is not None:
        levels = await rules.levels_for(session, org, bu, project, mine)
        out["mine"] = {
            "membership_id": str(mine.id), "designation": mine.designation, "limit_usd": mine.limit_usd,
            "used_usd": levels[0].used, "remaining_usd": min(level.remaining for level in levels),
            "preferred_model": mine.preferred_model,
            "access": await rules.access_for_member(session, org, bu, project, mine),
        }  # fmt: skip
    if manages:
        out["member_access"] = {
            str(m.id): [a for a in await rules.access_for_member(session, org, bu, project, m)] for m in memberships
        }
    return out


# ---- Members ------------------------------------------------------------------------------


class MemberIn(BaseModel):
    login: Login
    role: Literal["manager", "member"] = "member"
    designation: str | None = Field(default=None, max_length=100)
    limit_usd: Money = Decimal(0)


class MemberPatch(BaseModel):
    role: Literal["manager", "member"] | None = None
    designation: str | None = Field(default=None, max_length=100)
    limit_usd: Money | None = None


def _may_set_limit(me: Roles, project: Project, bu: BusinessUnit, target_login: str) -> bool:
    """A Project Manager sets members' limits but never their own; the unit's head can set anyone's."""
    if bu.id in me.bu_head_of:
        return True
    return project.id in me.manager_of and target_login != me.login


@router.post("/projects/{project_id}/members", status_code=status.HTTP_201_CREATED)
async def add_member(project_id: uuid.UUID, body: MemberIn, me: Me, session: Session, settings: Config) -> dict:
    project, bu = await _project(session, project_id)
    if not (project.id in me.manager_of or bu.id in me.bu_head_of):
        raise forbid("Only the Project Manager can add members.")
    if body.role == "manager" and bu.id not in me.bu_head_of:
        raise forbid("Only the head of the business unit can appoint a Project Manager.")
    who = person(body.login)
    if await session.scalar(select(Membership).where(Membership.project_id == project.id, Membership.login == who)):
        raise bad(f"{body.login} is already on this project.")
    if body.limit_usd and not _may_set_limit(me, project, bu, who):
        raise forbid("You cannot set your own limit.")
    try:
        await rules.check_member_limit(session, project, None, body.limit_usd)
    except HandOutError as exc:
        raise bad(str(exc)) from exc
    member = Membership(project_id=project.id, login=who, role=body.role, designation=body.designation, limit_usd=body.limit_usd)
    session.add(member)
    invite = await _invite(session, settings, who, me)
    await session.commit()
    return {"id": str(member.id), **invite}


async def _membership(session: AsyncSession, membership_id: uuid.UUID) -> tuple[Membership, Project, BusinessUnit]:
    member = await session.get(Membership, membership_id)
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found.")
    project, bu = await _project(session, member.project_id)
    return member, project, bu


@router.patch("/memberships/{membership_id}")
async def update_member(membership_id: uuid.UUID, body: MemberPatch, me: Me, session: Session) -> dict:
    member, project, bu = await _membership(session, membership_id)
    if not (project.id in me.manager_of or bu.id in me.bu_head_of):
        raise forbid("Only the Project Manager can change members.")
    if body.limit_usd is not None and body.limit_usd != member.limit_usd:
        if not _may_set_limit(me, project, bu, member.login):
            raise forbid("You cannot change your own limit. Ask the head of the business unit.")
        try:
            await rules.check_member_limit(session, project, member.id, body.limit_usd)
        except HandOutError as exc:
            raise bad(str(exc)) from exc
        member.limit_usd = body.limit_usd
    if body.role is not None and body.role != member.role:
        if bu.id not in me.bu_head_of:
            raise forbid("Only the head of the business unit can change who manages a project.")
        member.role = body.role
    if body.designation is not None:
        member.designation = body.designation or None
    await session.commit()
    return {"ok": True}


@router.delete("/memberships/{membership_id}")
async def remove_member(membership_id: uuid.UUID, me: Me, session: Session) -> dict:
    member, project, bu = await _membership(session, membership_id)
    if not (project.id in me.manager_of or bu.id in me.bu_head_of):
        raise forbid("Only the Project Manager can remove members.")
    if member.role == "manager" and bu.id not in me.bu_head_of:
        raise forbid("Only the head of the business unit can remove a Project Manager.")
    await session.delete(member)
    await session.commit()
    return {"ok": True}


class ChoicesIn(BaseModel):
    tools_off: list[str] | None = None
    preferred_model: str | None = None


@router.patch("/memberships/{membership_id}/choices")
async def set_choices(membership_id: uuid.UUID, body: ChoicesIn, me: Me, session: Session) -> dict:
    """A member switches their own tools on or off and picks their usual model, inside what is open to them."""
    member, project, bu = await _membership(session, membership_id)
    if member.login != me.login:
        raise forbid("These are another person's choices.")
    access = await rules.access_for_member(session, need_org(me), bu, project, member)
    if body.tools_off is not None:
        member.tools_off = sorted({tool for tool in body.tools_off if tool in CATALOG["tool"]})
    if body.preferred_model is not None:
        model = body.preferred_model or None
        if model and not any(a["kind"] == "model" and a["item"] == model and a["open"] for a in access):
            raise bad("That model is not open to you on this project.")
        member.preferred_model = model
    await session.commit()
    return {"ok": True}


@router.post("/accounts/{login}/invite")
async def fresh_invite(login: Login, me: Me, session: Session, settings: Config) -> dict:
    """A new one-time link for someone to choose their password.

    An organisation admin can make one for anybody, which is also how a
    forgotten password is reset. A unit head or Project Manager can make one for
    a person they brought in who has not finished signing up yet.
    """
    who = person(login)
    account = await session.get(Account, who)
    if account is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such account.")
    if not me.is_org_admin:
        theirs = await rules.load_roles(session, who)
        shared = (theirs.bu_head_of & me.bu_head_of) or (theirs.member_of & me.manager_of)
        in_my_units = bool(me.bu_head_of) and await session.scalar(
            select(func.count()).select_from(Membership).join(Project, Project.id == Membership.project_id)
            .where(Membership.login == who, Project.bu_id.in_(me.bu_head_of))
        )  # fmt: skip
        if account.password_hash is not None or not (shared or in_my_units):
            raise forbid("Only an organisation admin can reset this person's password.")
    token = accounts.new_invite(account, me.login)
    await session.commit()
    return {"login": who, "invite_link": invite_link(settings, token), "is_reset": account.password_hash is not None}


# ---- Repos ----------------------------------------------------------------------------------


async def _docker(*args: str) -> str:
    process = await asyncio.create_subprocess_exec(
        "docker", *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL
    )
    out, _ = await process.communicate()
    return out.decode() if process.returncode == 0 else ""


async def sandbox_images() -> list[str]:
    """Sandbox images built on this machine. Each repo needs one with its dependencies inside."""
    try:
        listed = await _docker("images", "stagix-sandbox", "--format", "{{.Repository}}:{{.Tag}}")
    except OSError:
        return []
    return sorted(line for line in listed.split() if not line.endswith(":<none>"))


def get_images():
    return sandbox_images


def get_repo_checker():
    """Returns a function that says whether the platform's GitHub App can reach a repo."""
    from stagix.orchestrator.api import get_github_app

    async def check(full_name: str) -> bool:
        try:
            await get_github_app().repo_access(full_name)
            return True
        except httpx.HTTPError:
            return False

    return check


@router.get("/sandbox-images")
async def list_sandbox_images(me: Me, images: Annotated[object, Depends(get_images)]) -> list[str]:
    return await images()


class RepoIn(BaseModel):
    full_name: str = Field(pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", max_length=200)
    sandbox_image: str = Field(min_length=1, max_length=200)
    is_client: bool = False
    client_agreed: bool = False


@router.post("/projects/{project_id}/repos", status_code=status.HTTP_201_CREATED)
async def connect_repo(
    project_id: uuid.UUID,
    body: RepoIn,
    me: Me,
    session: Session,
    images: Annotated[object, Depends(get_images)],
    reachable: Annotated[object, Depends(get_repo_checker)],
) -> dict:
    project, _ = await _project(session, project_id)
    if project.id not in me.manager_of:
        raise forbid("Only the Project Manager can connect a repo.")
    if body.is_client and not body.client_agreed:
        raise bad("For a client repo, confirm that the client has agreed to its code being processed by the model provider.")
    if await session.scalar(select(ProjectRepo).where(func.lower(ProjectRepo.full_name) == body.full_name.lower())):
        raise bad("This repo is already connected to a project. A repo belongs to one project only.")
    if body.sandbox_image not in await images():
        raise bad("That sandbox image does not exist on this machine.")
    if not await reachable(body.full_name):
        raise bad("Stagix cannot reach that repo. Install the stagix GitHub App on it first.")
    repo = ProjectRepo(
        project_id=project.id, full_name=body.full_name, sandbox_image=body.sandbox_image, is_client=body.is_client,
        consent_by=me.login if body.is_client else None, consent_at=datetime.now(UTC) if body.is_client else None,
    )  # fmt: skip
    session.add(repo)
    await session.commit()
    return {"id": str(repo.id)}


@router.delete("/repos/{repo_id}")
async def disconnect_repo(repo_id: uuid.UUID, me: Me, session: Session) -> dict:
    repo = await session.get(ProjectRepo, repo_id)
    if repo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Repo not found.")
    if repo.project_id not in me.manager_of:
        raise forbid("Only the Project Manager can disconnect a repo.")
    await session.delete(repo)
    await session.commit()
    return {"ok": True}


# ---- Switching models and tools on and off ---------------------------------------------------


class RestrictionIn(BaseModel):
    scope: Literal["org", "bu", "project", "membership"]
    scope_id: uuid.UUID
    kind: Literal["model", "tool"]
    item: str
    off: bool


async def _may_restrict(session: AsyncSession, me: Roles, scope: str, scope_id: uuid.UUID) -> None:
    """Each level switches things off for the level it manages."""
    if scope == "org":
        allowed = me.is_org_admin and me.org is not None and scope_id == me.org.id
    elif scope == "bu":
        allowed = scope_id in me.bu_head_of
    elif scope == "project":
        allowed = scope_id in me.manager_of
    else:
        member = await session.get(Membership, scope_id)
        allowed = member is not None and member.project_id in me.manager_of
    if not allowed:
        raise forbid("You do not manage that level.")


@router.put("/restrictions")
async def set_restriction(body: RestrictionIn, me: Me, session: Session) -> dict:
    """Switch an item off at a level, or back on. Switching it back on never widens what the level above allows."""
    if body.item not in CATALOG[body.kind]:
        raise bad("There is no such item in the catalogue.")
    await _may_restrict(session, me, body.scope, body.scope_id)
    where = (Restriction.scope == body.scope, Restriction.scope_id == body.scope_id, Restriction.kind == body.kind, Restriction.item == body.item)
    existing = await session.scalar(select(Restriction).where(*where))
    if body.off and existing is None:
        session.add(Restriction(scope=body.scope, scope_id=body.scope_id, kind=body.kind, item=body.item, set_by=me.login))
    elif not body.off and existing is not None:
        await session.delete(existing)
    await session.commit()
    return {"ok": True}


# ---- Requests for more ------------------------------------------------------------------------


class RequestIn(BaseModel):
    kind: Literal["budget", "model", "tool"]
    # A budget request is for a membership (your own limit), a project or a business unit.
    target: Literal["membership", "project", "bu"]
    target_id: uuid.UUID
    item: str | None = None
    amount_usd: Money | None = None
    note: str | None = Field(default=None, max_length=1000)


class DecisionIn(BaseModel):
    approve: bool
    # For a model or tool approved by a Project Manager: the whole project, or only the person who asked.
    for_whole_project: bool = True
    note: str | None = Field(default=None, max_length=1000)


async def _route(session: AsyncSession, me: Roles, body: RequestIn) -> tuple[str, uuid.UUID]:
    """Who can grant this request: the level above the thing it is about."""
    org = need_org(me)
    if body.kind == "budget":
        if body.target == "membership":
            member, project, _ = await _membership(session, body.target_id)
            if member.login != me.login:
                raise forbid("You can only ask for a higher limit for yourself.")
            return "project", project.id
        if body.target == "project":
            project, bu = await _project(session, body.target_id)
            if project.id not in me.manager_of:
                raise forbid("Only the Project Manager can ask for more for a project.")
            return "bu", bu.id
        bu = await _bu(session, body.target_id)
        if bu.id not in me.bu_head_of:
            raise forbid("Only the head of a business unit can ask for more for it.")
        return "org", org.id
    # A model or tool: sent to the highest level that has it switched off.
    if body.target != "membership" or body.item not in CATALOG[body.kind]:
        raise bad("Ask for a model or tool from your own place on a project.")
    member, project, bu = await _membership(session, body.target_id)
    if member.login != me.login:
        raise forbid("You can only ask for yourself.")
    state = next(a for a in await rules.access_for_member(session, org, bu, project, member) if (a["kind"], a["item"]) == (body.kind, body.item))
    if state["open"]:
        raise bad("That is already open to you.")
    return {"org": ("org", org.id), "bu": ("bu", bu.id)}.get(state["blocked_by"], ("project", project.id))


@router.post("/requests", status_code=status.HTTP_201_CREATED)
async def create_request(body: RequestIn, me: Me, session: Session) -> dict:
    if body.kind == "budget" and not body.amount_usd:
        raise bad("Say how much more you need.")
    scope, approver_id = await _route(session, me, body)
    duplicate = await session.scalar(
        select(AccessRequest).where(AccessRequest.requester == me.login, AccessRequest.status == "open", AccessRequest.kind == body.kind,
                                    AccessRequest.target_id == body.target_id, AccessRequest.item == body.item)
    )  # fmt: skip
    if duplicate is not None:
        raise bad("You already have an open request for this.")
    request = AccessRequest(kind=body.kind, requester=me.login, target=body.target, target_id=body.target_id, approver_scope=scope,
                            approver_id=approver_id, item=body.item, amount_usd=body.amount_usd, note=body.note)  # fmt: skip
    session.add(request)
    await session.commit()
    return {"id": str(request.id), "sent_to": scope}


def _can_decide(me: Roles, request: AccessRequest) -> bool:
    if request.requester == me.login:
        return False  # nobody grants their own request
    if request.approver_scope == "org":
        return me.is_org_admin
    if request.approver_scope == "bu":
        return request.approver_id in me.bu_head_of
    return request.approver_id in me.manager_of


async def _describe(session: AsyncSession, request: AccessRequest, me: Roles) -> dict:
    where = ""
    if request.target == "membership":
        member = await session.get(Membership, request.target_id)
        project = await session.get(Project, member.project_id) if member else None
        where = project.name if project else "a removed project"
    elif request.target == "project":
        project = await session.get(Project, request.target_id)
        where = project.name if project else "a removed project"
    else:
        bu = await session.get(BusinessUnit, request.target_id)
        where = bu.name if bu else "a removed unit"
    return {"id": str(request.id), "kind": request.kind, "requester": request.requester, "target": request.target, "where": where,
            "item": request.item, "amount_usd": request.amount_usd, "note": request.note, "status": request.status,
            "sent_to": request.approver_scope, "decided_by": request.decided_by, "decision_note": request.decision_note,
            "created_at": request.created_at, "decided_at": request.decided_at, "can_decide": request.status == "open" and _can_decide(me, request),
            "mine": request.requester == me.login}  # fmt: skip


@router.get("/requests")
async def list_requests(me: Me, session: Session) -> list[dict]:
    """Requests this person made, and requests waiting for them to decide."""
    need_org(me)
    rows = await session.scalars(select(AccessRequest).order_by(AccessRequest.created_at.desc()).limit(300))
    return [await _describe(session, r, me) for r in rows if r.requester == me.login or _can_decide(me, r)
            or (r.status != "open" and r.decided_by == me.login)]  # fmt: skip


@router.post("/requests/{request_id}/decision")
async def decide(request_id: uuid.UUID, body: DecisionIn, me: Me, session: Session) -> dict:
    org = need_org(me)
    request = await session.get(AccessRequest, request_id)
    if request is None or request.status != "open":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no open request with that id.")
    if not _can_decide(me, request):
        raise forbid("This request is not yours to decide.")
    if body.approve:
        try:
            await _grant(session, org, request, me, body.for_whole_project)
        except HandOutError as exc:
            raise bad(f"There is not enough to give. {exc}") from exc
    request.status = "approved" if body.approve else "declined"
    request.decided_by = me.login
    request.decided_at = datetime.now(UTC)
    request.decision_note = body.note
    await session.commit()
    return {"status": request.status}


async def _grant(session: AsyncSession, org: Organisation, request: AccessRequest, me: Roles, whole_project: bool) -> None:
    """Carry out an approved request."""
    if request.kind == "budget":
        amount = request.amount_usd or Decimal(0)
        if request.target == "membership":
            member, project, _ = await _membership(session, request.target_id)
            await rules.check_member_limit(session, project, member.id, member.limit_usd + amount)
            member.limit_usd += amount
        elif request.target == "project":
            project, bu = await _project(session, request.target_id)
            await rules.check_project_limit(session, bu, project.id, project.limit_period, project.limit_usd + amount)
            project.limit_usd += amount
        else:
            bu = await _bu(session, request.target_id)
            await rules.check_bu_limit(session, org, bu.id, bu.monthly_limit_usd + amount)
            bu.monthly_limit_usd += amount
        return
    member, project, bu = await _membership(session, request.target_id)
    pair = (Restriction.kind == request.kind, Restriction.item == request.item)
    if request.approver_scope == "org":
        await session.execute(delete(Restriction).where(Restriction.scope == "org", Restriction.scope_id == org.id, *pair))
    elif request.approver_scope == "bu":
        await session.execute(delete(Restriction).where(Restriction.scope == "bu", Restriction.scope_id == bu.id, *pair))
    else:
        # The Project Manager decides how far it goes: everyone on the project, or this one person.
        await session.execute(delete(Restriction).where(Restriction.scope == "membership", Restriction.scope_id == member.id, *pair))
        if whole_project:
            await session.execute(delete(Restriction).where(Restriction.scope == "project", Restriction.scope_id == project.id, *pair))
        elif not await session.scalar(select(MemberGrant).where(MemberGrant.membership_id == member.id, MemberGrant.kind == request.kind, MemberGrant.item == request.item)):
            session.add(MemberGrant(membership_id=member.id, kind=request.kind, item=request.item, granted_by=me.login))


# ---- Spend ---------------------------------------------------------------------------------------


@router.get("/spend")
async def spend(me: Me, session: Session, month: str | None = None) -> dict:
    """Spend for one month, as rows of (business unit, project, person).

    Each person gets the rows they are allowed to see: an admin everything, a
    unit head their units, a Project Manager their projects, a member their own.
    The page adds the rows up for each level.
    """
    org = need_org(me)
    try:
        start = datetime.strptime(month, "%Y-%m").replace(tzinfo=UTC) if month else rules.month_start()
    except ValueError as exc:
        raise bad("Give the month as YYYY-MM.") from exc
    end = (start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1))

    usage = select(UsageEvent.task_id, func.sum(UsageEvent.cost_usd).label("cost")).group_by(UsageEvent.task_id).subquery()
    cost = func.coalesce(func.sum(usage.c.cost), 0)
    who = func.lower(Task.created_by)
    base = (
        select(BusinessUnit.id, BusinessUnit.name, Project.id, Project.name, who, func.count(Task.id), func.count(Task.pr_url), cost)
        .select_from(Task)
        .join(Project, Project.id == Task.project_id)
        .join(BusinessUnit, BusinessUnit.id == Project.bu_id)
        .outerjoin(usage, usage.c.task_id == Task.id)
        .where(BusinessUnit.org_id == org.id, Task.created_at >= start, Task.created_at < end)
        .group_by(BusinessUnit.id, BusinessUnit.name, Project.id, Project.name, who)
    )
    if not me.is_org_admin:
        base = base.where(Project.bu_id.in_(me.bu_head_of) | Project.id.in_(me.manager_of) | (who == me.login))
    rows = [
        {"bu_id": str(bu_id), "bu": bu, "project_id": str(project_id), "project": project, "login": login, "tasks": tasks, "pull_requests": prs, "cost_usd": amount}
        for bu_id, bu, project_id, project, login, tasks, prs, amount in await session.execute(base)
    ]  # fmt: skip

    day = func.date_trunc("day", Task.created_at)
    daily = (
        select(day, cost)
        .select_from(Task)
        .join(Project, Project.id == Task.project_id)
        .outerjoin(usage, usage.c.task_id == Task.id)
        .where(Task.created_at >= start, Task.created_at < end)
        .group_by(day)
        .order_by(day)
    )
    if not me.is_org_admin:
        daily = daily.where(Project.bu_id.in_(me.bu_head_of) | Project.id.in_(me.manager_of) | (who == me.login))
    days = [{"day": d.date().isoformat(), "cost_usd": amount} for d, amount in await session.execute(daily)]
    return {"month": start.strftime("%Y-%m"), "rows": rows, "days": days,
            "organisation_limit_usd": org.monthly_limit_usd if me.is_org_admin else None}  # fmt: skip
