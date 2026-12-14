"""U7 database fixtures (Code Generation Q3 A): a disposable Postgres 17 with U1's bootstrap
and migrations, like C5's ``c5_db.py``. Without Docker, database tests are skipped locally
and fail in CI (where ``CI`` is set). Registered by ``conftest.py``; kept here so strict
mypy checks them (a third ``conftest`` module name would clash).

``local_env`` yields the ``COURSEFIT_DB_*`` variables for the app role, so tests drive the
CLI through its real local-mode connection path. The passwords are random per run and
never leave the process.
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
def admin_pg() -> Iterator[dict[str, Any]]:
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
async def admin_db_env(admin_pg: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
    master = Database(
        StaticCredentials(_creds(admin_pg, admin_pg["user"], admin_pg["password"])),
        profile="bootstrap",
        sslmode="disable",
    )
    passwords = {role: SecretStr(secrets.token_urlsafe(24)) for role in ROLES}
    await bootstrap(master, passwords)
    migrator = Database(
        StaticCredentials(
            _creds(
                admin_pg, "coursefit_migrator", passwords["coursefit_migrator"].get_secret_value()
            )
        ),
        profile="migrator",
        sslmode="disable",
    )
    await run_migrations(migrator)
    yield {"pg": admin_pg, "app_password": passwords["coursefit_app"].get_secret_value()}
    await migrator.close()
    await master.close()


def app_db(env: dict[str, Any]) -> Database:
    pg = env["pg"]
    return Database(
        StaticCredentials(_creds(pg, "coursefit_app", env["app_password"])),
        profile="request",
        sslmode="disable",
    )


@pytest.fixture
async def admin_db(admin_db_env: dict[str, Any]) -> AsyncIterator[Database]:
    """An app-role session with the clients, plans and roster tables emptied."""
    db = app_db(admin_db_env)
    await db.ensure_ready()
    for table in ("plans", "clients", "roster_active", "roster_snapshot"):
        await db.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed table names
    yield db
    await db.close()


@pytest.fixture
def local_env(admin_db: Database, admin_db_env: dict[str, Any]) -> dict[str, str]:
    """``COURSEFIT_DB_*`` for the app role against the container (local mode)."""
    pg = admin_db_env["pg"]
    host = "127.0.0.1" if pg["host"] == "localhost" else pg["host"]
    return {
        "COURSEFIT_DB_HOST": host,
        "COURSEFIT_DB_PORT": str(pg["port"]),
        "COURSEFIT_DB_NAME": pg["dbname"],
        "COURSEFIT_DB_USER": "coursefit_app",
        "COURSEFIT_DB_PASSWORD": admin_db_env["app_password"],
    }
