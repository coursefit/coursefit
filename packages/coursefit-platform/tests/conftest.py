"""Disposable PostgreSQL 17 for U1's database tests (Code Generation Step 8.1; U1-NFR-Q2).

One ``postgres:17`` container per test session. It is set up the way production is:
``bootstrap`` runs as the superuser (standing in for the RDS master user), migrations
run as ``coursefit_migrator``, and tests connect as ``coursefit_app``, so a missing grant
fails here. Tables are emptied before each test that asks for ``app_db``.

Without Docker, database tests are skipped locally and fail in CI (where ``CI`` is set).
"""

import os
import secrets
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest

from coursefit_platform.db.bootstrap import ROLES, bootstrap
from coursefit_platform.db.database import Database, Profile
from coursefit_platform.db.migrate import run_migrations
from coursefit_platform.db.secrets import DbCredentials, SecretStr, StaticCredentials

MAX_SESSIONS = 15
"""Concurrent app sessions kept open for P2c and the concurrency tests."""


@dataclass(frozen=True)
class PgServer:
    host: str
    port: int
    dbname: str
    superuser: str
    superuser_password: str

    def credentials(self, username: str, password: str) -> DbCredentials:
        return DbCredentials(
            host=self.host,
            port=self.port,
            dbname=self.dbname,
            username=username,
            password=SecretStr(password),
        )


@dataclass
class DbEnv:
    server: PgServer
    passwords: dict[str, SecretStr]
    admin: Database
    migrator: Database
    applied_at_start: list[str]

    def credentials(self, role: str) -> DbCredentials:
        return self.server.credentials(role, self.passwords[role].get_secret_value())

    def new_db(self, role: str = "coursefit_app", profile: Profile = "request") -> Database:
        return Database(
            StaticCredentials(self.credentials(role)), profile=profile, sslmode="disable"
        )


@pytest.fixture(scope="session")
def pg_server() -> Iterator[PgServer]:
    try:
        from testcontainers.community.postgres import PostgresContainer

        container = PostgresContainer("postgres:17", driver=None).with_command(
            "postgres -c max_connections=250"
        )
        container.start()
    except Exception as error:
        if os.environ.get("CI"):
            raise
        pytest.skip(f"Docker is needed for database tests ({type(error).__name__})")
    try:
        yield PgServer(
            host=container.get_container_host_ip(),
            port=int(container.get_exposed_port(5432)),
            dbname=container.dbname,
            superuser=container.username,
            superuser_password=container.password,
        )
    finally:
        container.stop()


@pytest.fixture(scope="session")
async def db_env(pg_server: PgServer) -> AsyncIterator[DbEnv]:
    admin = Database(
        StaticCredentials(pg_server.credentials(pg_server.superuser, pg_server.superuser_password)),
        profile="bootstrap",
        sslmode="disable",
    )
    passwords = {role: SecretStr(secrets.token_urlsafe(24)) for role in ROLES}
    await bootstrap(admin, passwords)
    env = DbEnv(
        pg_server,
        passwords,
        admin,
        Database(
            StaticCredentials(
                pg_server.credentials(
                    "coursefit_migrator", passwords["coursefit_migrator"].get_secret_value()
                )
            ),
            profile="migrator",
            sslmode="disable",
        ),
        [],
    )
    env.applied_at_start = await run_migrations(env.migrator)
    yield env
    await env.migrator.close()
    await admin.close()


async def _clear(db: Database) -> None:
    await db.execute("DELETE FROM rate_limit_counters")
    await db.execute("DELETE FROM auth_failure_counters")
    await db.execute("DELETE FROM plans")
    await db.execute("DELETE FROM clients")


@pytest.fixture(scope="session")
async def _app_session(db_env: DbEnv) -> AsyncIterator[Database]:
    db = db_env.new_db()
    yield db
    await db.close()


@pytest.fixture
async def app_db(_app_session: Database) -> Database:
    """The app role's session, ready, with every U1 table emptied."""
    await _app_session.ensure_ready()
    await _clear(_app_session)
    return _app_session


@pytest.fixture(scope="session")
async def _extra_sessions(db_env: DbEnv) -> AsyncIterator[list[Database]]:
    sessions = [db_env.new_db() for _ in range(MAX_SESSIONS)]
    yield sessions
    for db in sessions:
        await db.close()


@pytest.fixture
async def app_sessions(_extra_sessions: list[Database], app_db: Database) -> list[Database]:
    """``MAX_SESSIONS`` more app-role sessions, ready, for concurrent calls."""
    for db in _extra_sessions:
        await db.ensure_ready()
    return _extra_sessions


@pytest.fixture
def make_db(db_env: DbEnv) -> Callable[..., Database]:
    """Build a new, unconnected ``Database`` for a role (closed by the test)."""

    def factory(role: str = "coursefit_app", profile: Profile = "request") -> Database:
        return db_env.new_db(role, profile)

    return factory


def pytest_collection_modifyitems(items: list[Any]) -> None:
    """Mark every test that uses the container, so ``-m "not db"`` skips them."""
    for item in items:
        callspec = getattr(item, "callspec", None)
        params = getattr(callspec, "params", {}) if callspec is not None else {}
        if "db_env" in getattr(item, "fixturenames", ()) or params.get("store") == "postgres":
            item.add_marker(pytest.mark.db)
