"""Tests run against a throwaway database on the compose Postgres."""
import os

os.environ["POSTGRES_DB"] = "stagix_test"  # must be set before stagix reads its settings

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from stagix.config import get_settings

REPO = "Abhi268170/Qualys-WAS-Report-Converter"
IMAGE = "stagix-sandbox:test"
TABLES = (
    "requests, member_grants, restrictions, memberships, project_repos, tool_calls, usage_events, tasks, "
    "projects, bu_heads, business_units, org_admins, organisations, accounts"
)


class FakeGitHubApp:
    """Stands in for GitHub: which repos the app can reach, and what an issue says."""

    def __init__(self):
        self.unreachable: set[str] = set()

    async def issue_text(self, repo, number):
        return f"# Issue {number} title\n\nIssue {number} body"


@pytest.fixture(scope="session")
def database():
    """Create an empty stagix_test database and bring it to the latest migration."""
    url = get_settings().database_url
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text("drop database if exists stagix_test with (force)"))
        conn.execute(text("create database stagix_test"))
    command.upgrade(Config("alembic.ini"), "head")
    yield
    with admin.connect() as conn:
        conn.execute(text("drop database if exists stagix_test with (force)"))
    admin.dispose()


@pytest.fixture(scope="session")
def engine(database):
    engine = create_engine(get_settings().database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine):
    """Run SQL against the test database. Every test starts with empty tables."""
    with engine.begin() as conn:
        conn.execute(text(f"truncate {TABLES} cascade"))

    def run(statement, **params):
        with engine.begin() as conn:
            result = conn.execute(text(statement), params)
            return result.fetchall() if result.returns_rows else None

    return run


@pytest.fixture(scope="session")
def app(database, tmp_path_factory):
    from stagix.orchestrator.app import app

    get_settings().data_dir = tmp_path_factory.mktemp("data")
    return app


@pytest.fixture
def github(app):
    from stagix.orchestrator import org_api
    from stagix.orchestrator.api import get_github_app

    fake = FakeGitHubApp()

    async def images():
        return [IMAGE]

    async def reachable(full_name):
        return full_name not in fake.unreachable

    app.dependency_overrides[get_github_app] = lambda: fake
    app.dependency_overrides[org_api.get_images] = lambda: images
    app.dependency_overrides[org_api.get_repo_checker] = lambda: reachable
    yield fake
    for dependency in (get_github_app, org_api.get_images, org_api.get_repo_checker):
        app.dependency_overrides.pop(dependency, None)


@pytest.fixture
def act(app, db, github):
    """Returns a function that gives a client signed in as the named person."""
    from stagix.orchestrator.auth import current_user

    with TestClient(app) as test_client:

        def as_user(login):
            app.dependency_overrides[current_user] = lambda: login
            return test_client

        yield as_user
    app.dependency_overrides.pop(current_user, None)


@pytest.fixture
def anonymous(app, db, github):
    """A client with no session."""
    with TestClient(app) as test_client:
        yield test_client


def ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


@pytest.fixture
def world(act):
    """A small company.

    ada is the organisation admin, bea heads Engineering, pam manages the
    Converter project (monthly, $100), and mo is a member with $20 of it.
    """
    ada = act("ada")
    ok(ada.post("/api/setup", json={"name": "Acme", "monthly_limit_usd": "1000"}), 201)
    bu = ok(ada.post("/api/business-units", json={"name": "Engineering", "monthly_limit_usd": "400"}), 201)["id"]
    ok(ada.put(f"/api/business-units/{bu}/heads/bea"))
    bea = act("bea")
    project = ok(bea.post(f"/api/business-units/{bu}/projects", json={"name": "Converter", "limit_usd": "100", "manager": "pam"}), 201)["id"]
    pam = act("pam")
    mo = ok(pam.post(f"/api/projects/{project}/members", json={"login": "mo", "designation": "Tester", "limit_usd": "20"}), 201)["id"]
    repo = ok(pam.post(f"/api/projects/{project}/repos", json={"full_name": REPO, "sandbox_image": IMAGE}), 201)["id"]
    return {"bu": bu, "project": project, "mo": mo, "repo": repo}


def start_task(client, world, **fields):
    data = {"project_id": world["project"], "repo_id": world["repo"], "request": "Fix the bug", **fields}
    return client.post("/api/tasks", data=data)
