"""Factories for outside systems (the database; later the roster API and AWS).

Production defaults live here; tests pass their own ``Deps`` to ``main``. Fields are added
by the steps that need them.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass

import psycopg

from coursefit_admin.config import LocalMode
from coursefit_admin.errors import AdminError
from coursefit_platform.access.service import Access, PostgresAccess
from coursefit_platform.db.database import Database
from coursefit_platform.db.secrets import StaticCredentials


@asynccontextmanager
async def local_database(mode: LocalMode) -> AsyncIterator[Database]:
    """An app-role (``request`` profile) connection; ``db_unavailable`` if it can't connect.

    The message never includes the host, user or driver text (FD §7).
    """
    db = Database(StaticCredentials(mode.credentials()), profile="request", sslmode=mode.sslmode)
    try:
        await db.ensure_ready()
    except (psycopg.Error, OSError):
        await db.close()
        raise AdminError("db_unavailable") from None
    try:
        yield db
    finally:
        await db.close()


@asynccontextmanager
async def postgres_access(mode: LocalMode) -> AsyncIterator[Access]:
    async with local_database(mode) as db:
        yield PostgresAccess(db)


@dataclass
class Deps:
    open_access: Callable[[LocalMode], AbstractAsyncContextManager[Access]] = postgres_access
