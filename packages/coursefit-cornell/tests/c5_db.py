"""C5 database fixtures: a disposable Postgres 17 with U1's bootstrap and migrations
(same pattern as U1's tests). Without Docker, database tests are skipped locally and fail
in CI (where ``CI`` is set). Re-exported by ``conftest.py``; kept here so strict mypy
checks them (a second ``conftest`` module name would clash with U1's).
"""

import os
import secrets
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
from c5_support import new_app_db
from c5_support import pg_credentials as _creds

from coursefit_platform.db.bootstrap import ROLES, bootstrap
from coursefit_platform.db.database import Database
from coursefit_platform.db.migrate import run_migrations
from coursefit_platform.db.secrets import SecretStr, StaticCredentials


@pytest.fixture(scope="session")
def roster_pg() -> Iterator[dict[str, Any]]:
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
async def roster_db_env(roster_pg: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
    admin = Database(
        StaticCredentials(_creds(roster_pg, roster_pg["user"], roster_pg["password"])),
        profile="bootstrap",
        sslmode="disable",
    )
    passwords = {role: SecretStr(secrets.token_urlsafe(24)) for role in ROLES}
    await bootstrap(admin, passwords)
    migrator = Database(
        StaticCredentials(
            _creds(
                roster_pg, "coursefit_migrator", passwords["coursefit_migrator"].get_secret_value()
            )
        ),
        profile="migrator",
        sslmode="disable",
    )
    await run_migrations(migrator)
    yield {"pg": roster_pg, "passwords": passwords, "admin": admin}
    await migrator.close()
    await admin.close()


@pytest.fixture
async def roster_db(roster_db_env: dict[str, Any]) -> AsyncIterator[Database]:
    """An app-role session with the roster tables emptied."""
    db = new_app_db(roster_db_env)
    await db.ensure_ready()
    await db.execute("DELETE FROM roster_active")
    await db.execute("DELETE FROM roster_snapshot")
    yield db
    await db.close()
