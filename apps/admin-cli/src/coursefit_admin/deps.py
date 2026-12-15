"""Factories for outside systems: the database, the roster API and the AWS Lambdas.

Production defaults live here; tests pass their own ``Deps`` to ``main``. Fields are added
by the steps that need them.
"""

from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from typing import Any, Protocol

import psycopg

from coursefit_admin.config import LocalMode
from coursefit_admin.errors import AdminError
from coursefit_admin.transport import (
    AdminTransport,
    Boto3RefreshStarter,
    Boto3Transport,
    RefreshStarter,
)
from coursefit_cornell.roster import (
    AdvisoryLock,
    PostgresRosterRepository,
    RosterClient,
    RosterRepository,
)
from coursefit_cornell.roster.refresher import RefreshLock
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


class RosterFetch(Protocol):
    """What the roster commands need from ``RosterClient`` (a scripted fake in tests)."""

    requests_made: int

    async def subjects(self, roster: str) -> list[str]: ...

    async def search_classes(self, roster: str, subject: str) -> list[Mapping[str, Any]]: ...

    async def aclose(self) -> None: ...


@dataclass(frozen=True)
class SnapshotStore:
    repository: RosterRepository
    lock: RefreshLock


@asynccontextmanager
async def postgres_snapshot_store(mode: LocalMode) -> AsyncIterator[SnapshotStore]:
    """The production store: C5's Postgres repository and the advisory lock (FD RS-4).

    The lock is held on this connection, and Postgres releases it if the connection closes,
    so an interrupted run never leaves a stale lock (BR-U7-RS-7).
    """
    async with local_database(mode) as db:
        yield SnapshotStore(PostgresRosterRepository(db), AdvisoryLock(db))


@dataclass
class Deps:
    open_access: Callable[[LocalMode], AbstractAsyncContextManager[Access]] = postgres_access
    roster_client: Callable[[], RosterFetch] = RosterClient  # C5: 1 request/s, retries, caps
    snapshot_store: Callable[[LocalMode], AbstractAsyncContextManager[SnapshotStore]] = (
        postgres_snapshot_store
    )
    # AWS mode (NFR A1, A6): built from the function name; boto3 is imported on first use.
    admin_transport: Callable[[str], AdminTransport] = Boto3Transport
    refresh_starter: Callable[[str], RefreshStarter] = Boto3RefreshStarter
