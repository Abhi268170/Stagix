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


class FakeGitHubApp:
    """Stands in for GitHub: who may write to the repo, and what an issue says."""

    def __init__(self):
        self.writers = {"tester"}

    async def can_write(self, repo, login):
        return login in self.writers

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
def app(database):
    from stagix.orchestrator.app import app

    return app


@pytest.fixture
def github(app):
    from stagix.orchestrator.api import get_github_app

    fake = FakeGitHubApp()
    app.dependency_overrides[get_github_app] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_github_app, None)


@pytest.fixture
def client(app, github):
    """A client signed in as `tester`, who has write access to the repo."""
    from stagix.orchestrator.auth import current_user

    app.dependency_overrides[current_user] = lambda: "tester"
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(current_user, None)


@pytest.fixture
def anonymous(app, github):
    """A client with no session."""
    with TestClient(app) as test_client:
        yield test_client
