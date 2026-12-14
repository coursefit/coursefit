"""The single connection per Lambda instance (NFR Design sections 1-3; Q1-Q6, Q10).

No pool and no background work: Lambda can freeze the instance between invocations, so
nothing here runs on a timer. ``ensure_ready`` runs first in every invocation, on the
running event loop. It reconnects if the loop changed or the connection is closed, and
otherwise runs ``SELECT 1`` with a 1-second client-side limit, reconnecting once if that
fails. A statement is never retried once it has been sent.
"""

import asyncio
import contextlib
from collections.abc import AsyncIterator, Iterable, Sequence
from datetime import timedelta
from importlib.resources import files
from pathlib import Path
from typing import Any, Final, Literal

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from coursefit_platform.db.secrets import CredentialSource, DbCredentials
from coursefit_platform.db.timeouts import (
    CHECK_TIMEOUT_SECONDS,
    CONNECT_TIMEOUT_SECONDS,
    JobTimeouts,
    request_startup_options,
)
from coursefit_platform.observability.logs import get_logger

Row = dict[str, Any]
Profile = Literal["request", "migrator", "bootstrap"]
SslMode = Literal["verify-full", "disable"]

RDS_CA_BUNDLE: Final = Path(
    str(files("coursefit_platform.db").joinpath("certs/rds-global-bundle.pem"))
)
"""The AWS RDS global certificate bundle shipped in the package (U1-NFR-S1, S2)."""

RDS_CA_BUNDLE_SHA256: Final = "90a6f1a7978a1b1b096dca6c57511ca48d3b8cf052f8e704baf358f34ea2f21b"
"""SHA-256 of ``RDS_CA_BUNDLE`` as downloaded from AWS on 2026-12-12. Checked by a test."""

_AUTH_SQLSTATES: Final = frozenset({"28P01", "28000"})

_log = get_logger("coursefit.db")


def _is_auth_failure(error: psycopg.OperationalError) -> bool:
    if getattr(error, "sqlstate", None) in _AUTH_SQLSTATES:
        return True
    # Connection-time errors often carry no SQLSTATE; libpq's text is the only signal.
    return "authentication failed" in str(error).lower()


class Database:
    """Holds one ``AsyncConnection`` (autocommit) and opens transactions on it.

    ``sslmode`` is ``verify-full`` in production; only tests against a local container
    pass ``disable``.
    """

    def __init__(
        self,
        credentials: CredentialSource,
        *,
        profile: Profile = "request",
        sslmode: SslMode = "verify-full",
        ca_file: Path = RDS_CA_BUNDLE,
    ) -> None:
        self._credentials = credentials
        self._profile = profile
        self._sslmode = sslmode
        self._ca_file = ca_file
        self._conn: psycopg.AsyncConnection[Any] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    # ------------------------------------------------------------------ lifecycle
    async def ensure_ready(self) -> None:
        """Make the connection usable on the running loop. Call first in every invocation."""
        loop = asyncio.get_running_loop()
        if self._conn is not None and self._loop is not loop:
            self._drop()
            _log.warning("db_loop_changed")
        conn = self._conn
        if conn is None or conn.closed or conn.broken:
            self._drop()
            await self._connect()
            return
        try:
            await asyncio.wait_for(conn.execute("SELECT 1"), timeout=CHECK_TIMEOUT_SECONDS)
        except (psycopg.Error, TimeoutError, OSError):
            _log.warning("db_reconnect")
            self._drop()
            await self._connect()

    async def close(self) -> None:
        conn, self._conn, self._loop = self._conn, None, None
        if conn is not None and not conn.closed:
            await conn.close()

    def _drop(self) -> None:
        """Forget the connection without awaiting it (it may belong to another loop)."""
        conn, self._conn, self._loop = self._conn, None, None
        if conn is not None:
            with contextlib.suppress(Exception):
                conn.pgconn.finish()

    def _connect_kwargs(self, creds: DbCredentials) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "host": creds.host,
            "port": creds.port,
            "dbname": creds.dbname,
            "user": creds.username,
            "password": creds.password.get_secret_value(),
            "connect_timeout": CONNECT_TIMEOUT_SECONDS,
            "sslmode": self._sslmode,
            "keepalives": 1,
            "keepalives_idle": 30,
            "keepalives_interval": 10,
            "keepalives_count": 3,
            "application_name": f"coursefit-{self._profile}",
            "autocommit": True,
        }
        if self._sslmode == "verify-full":
            kwargs["sslrootcert"] = str(self._ca_file)
        if self._profile == "request":
            kwargs["options"] = request_startup_options()
        return kwargs

    async def _connect(self) -> None:
        creds = await self._credentials.get()
        try:
            conn = await psycopg.AsyncConnection.connect(**self._connect_kwargs(creds))
        except psycopg.OperationalError as error:
            if not _is_auth_failure(error):
                _log.error("db_connect_failed", exc=error)
                raise
            _log.warning("db_auth_retry")
            creds = await self._credentials.get(force_refresh=True)
            conn = await psycopg.AsyncConnection.connect(**self._connect_kwargs(creds))
        self._conn = conn
        self._loop = asyncio.get_running_loop()

    def _require(self) -> psycopg.AsyncConnection[Any]:
        if self._conn is None or self._loop is not asyncio.get_running_loop():
            raise RuntimeError("Database.ensure_ready() must run first in this invocation")
        return self._conn

    # ------------------------------------------------------------------ transactions
    @contextlib.asynccontextmanager
    async def transaction(
        self, timeouts: JobTimeouts | None = None, deadline: timedelta | None = None
    ) -> AsyncIterator[None]:
        """A transaction: commit on success, roll back on any exception (NFR Design Q4).

        A job passes both ``timeouts`` and ``deadline`` (the Lambda's remaining time). The
        limits are set with ``set_config(..., true)``, the parameterized form of ``SET
        LOCAL``, so they end with the transaction (Q3).
        """
        if (timeouts is None) != (deadline is None):
            raise ValueError("pass timeouts and deadline together")
        if timeouts is not None and deadline is not None:
            timeouts.check_deadline(deadline)
        conn = self._require()
        async with conn.transaction():
            if timeouts is not None:
                settings = timeouts.as_settings()
                await conn.execute(
                    "SELECT set_config(%s, %s, true), set_config(%s, %s, true), "
                    "set_config(%s, %s, true)",
                    [part for pair in settings for part in pair],
                )
            yield

    # ------------------------------------------------------------------ statements
    async def execute(self, sql: str, params: Sequence[object] = ()) -> int:
        """Run one statement with bound parameters; return the row count."""
        conn = self._require()
        async with conn.cursor() as cur:
            await cur.execute(sql, params)
            return cur.rowcount

    async def fetch_one(self, sql: str, params: Sequence[object] = ()) -> Row | None:
        conn = self._require()
        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(sql, params)
            return await cur.fetchone()

    async def fetch_all(self, sql: str, params: Sequence[object] = ()) -> list[Row]:
        conn = self._require()
        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(sql, params)
            return await cur.fetchall()

    async def copy_rows(
        self, table: str, columns: Sequence[str], rows: Iterable[Sequence[object]]
    ) -> int:
        """Bulk-load ``rows`` into ``table`` with ``COPY ... FROM STDIN``; return the row count.

        Added for U2 C5's roster snapshot swap (C5 NFR Design 2.2, reviewed by U1). It runs
        on the current connection, so inside ``transaction()`` it is part of that
        transaction. Identifiers are quoted with ``psycopg.sql``; values travel as COPY data,
        never as SQL text (SECURITY-05).
        """
        conn = self._require()
        statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
            sql.Identifier(table), sql.SQL(", ").join(sql.Identifier(c) for c in columns)
        )
        count = 0
        async with conn.cursor() as cur, cur.copy(statement) as copy:
            for row in rows:
                await copy.write_row(row)
                count += 1
        return count

    async def execute_script(self, script: str | sql.Composed) -> None:
        """Run trusted SQL from the package (migrations, bootstrap) with no bound parameters."""
        conn = self._require()
        query = script if isinstance(script, sql.Composed) else sql.SQL(script)
        await conn.execute(query)
