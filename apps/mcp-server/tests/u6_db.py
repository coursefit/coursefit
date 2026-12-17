"""U6 database fixtures (NFR Design §3, the U5 pattern): a disposable Postgres 17 with U1's bootstrap,
migrations and production roles, like C5's ``c5_db.py`` and U7's ``u7_db.py``. Without
Docker, database tests are skipped locally and fail in CI (where ``CI`` is set).
Registered by ``conftest.py``; kept here so strict mypy checks them.

Tests connect as ``coursefit_app``, so a missing privilege fails a test (U1-NFR-Q2).
``app_db`` opens further sessions, so the concurrency test can act as two Lambda instances.
"""

import os
import secrets
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest

from coursefit_platform.db.bootstrap import ROLES, bootstrap
from coursefit_platform.db.database import Database
from coursefit_platform.db.migrate import run_migrations
from coursefit_platform.db.secrets import DbCredentials, SecretStr, StaticCredentials


def _creds(pg: dict[str, Any], user: str, password: str) -> DbCredentials:
    return DbCredentials(
        host=pg["host"],
        port=pg["port"],
        dbname=pg["dbname"],
        username=user,
        password=SecretStr(password),
    )


@pytest.fixture(scope="session")
def server_pg() -> Iterator[dict[str, Any]]:
    try:
        from testcontainers.community.postgres import PostgresContainer

        container = PostgresContainer("postgres:17", driver=None)
        container.start()
    except Exception as error:
        if os.environ.get("CI"):
            raise
        pytest.skip(f"Docker is needed for database tests ({type(error).__name__})")
    try:
        yield {
            "host": container.get_container_host_ip(),
            "port": int(container.get_exposed_port(5432)),
            "dbname": container.dbname,
            "user": container.username,
            "password": container.password,
        }
    finally:
        container.stop()


@pytest.fixture(scope="session")
async def server_db_env(server_pg: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
    master = Database(
        StaticCredentials(_creds(server_pg, server_pg["user"], server_pg["password"])),
        profile="bootstrap",
        sslmode="disable",
    )
    passwords = {role: SecretStr(secrets.token_urlsafe(24)) for role in ROLES}
    await bootstrap(master, passwords)
    migrator = Database(
        StaticCredentials(
            _creds(
                server_pg,
                "coursefit_migrator",
                passwords["coursefit_migrator"].get_secret_value(),
            )
        ),
        profile="migrator",
        sslmode="disable",
    )
    await run_migrations(migrator)
    yield {"pg": server_pg, "app_password": passwords["coursefit_app"].get_secret_value()}
    await migrator.close()
    await master.close()


def app_db(env: dict[str, Any]) -> Database:
    """A new request-profile session as ``coursefit_app``."""
    return Database(
        StaticCredentials(_creds(env["pg"], "coursefit_app", env["app_password"])),
        profile="request",
        sslmode="disable",
    )


async def open_app_db(env: dict[str, Any]) -> Database:
    """A ready session, as a separate Lambda instance would hold (U1 begin-invocation check)."""
    db = app_db(env)
    await db.ensure_ready()
    return db


async def reset_tables(db: Database) -> None:
    for table in ("plans", "rate_limit_counters", "clients", "roster_active", "roster_snapshot"):
        await db.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed table names


@pytest.fixture
async def server_db(server_db_env: dict[str, Any]) -> AsyncIterator[Database]:
    """An app-role session with the plans, clients and roster tables emptied."""
    db = app_db(server_db_env)
    await db.ensure_ready()
    await reset_tables(db)
    yield db
    await db.close()
