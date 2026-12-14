"""Database plumbing against a disposable Postgres 17 (Steps 4.8 and 9.4)."""

import asyncio
from collections.abc import Callable
from datetime import timedelta

import psycopg
import pytest
from conftest import DbEnv
from u1_support import captured_logs

from coursefit_platform.db.database import Database
from coursefit_platform.db.migrate import load_migrations, run_migrations
from coursefit_platform.db.secrets import SecretStr, StaticCredentials
from coursefit_platform.db.timeouts import JobTimeouts

JOB = JobTimeouts(
    statement=timedelta(seconds=30),
    lock=timedelta(seconds=4),
    idle_in_transaction=timedelta(seconds=20),
)


async def _setting(db: Database, name: str) -> str:
    row = await db.fetch_one("SELECT current_setting(%s) AS value", [name])
    assert row is not None
    return str(row["value"])


# ------------------------------------------------------------------ migrations (9.4)
async def test_migrations_applied_from_empty_and_idempotent(db_env: DbEnv) -> None:
    assert db_env.applied_at_start == [m.version for m in load_migrations()]
    assert db_env.applied_at_start == ["0001", "0002", "0003", "0004", "0005"]  # 0005: U2 C5 roster
    assert await run_migrations(db_env.migrator) == []
    rows = await db_env.migrator.fetch_all("SELECT version FROM schema_migrations ORDER BY 1")
    assert [r["version"] for r in rows] == db_env.applied_at_start


async def test_app_role_cannot_change_schema_or_read_migrations(app_db: Database) -> None:
    for statement in (
        "CREATE TABLE sneaky (id int)",
        "DROP TABLE plans",
        "SELECT * FROM schema_migrations",
        "TRUNCATE clients",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            async with app_db.transaction():
                await app_db.execute(statement)


async def test_app_role_defaults_and_search_path(app_db: Database) -> None:
    assert await _setting(app_db, "search_path") == "coursefit"
    assert await _setting(app_db, "statement_timeout") == "2s"
    assert await _setting(app_db, "lock_timeout") == "1s"
    assert await _setting(app_db, "idle_in_transaction_session_timeout") == "5s"


async def test_bootstrap_runs_again(db_env: DbEnv) -> None:
    from coursefit_platform.db.bootstrap import bootstrap

    await bootstrap(db_env.admin, db_env.passwords)
    db = db_env.new_db()
    await db.ensure_ready()
    await db.close()


# ------------------------------------------------------------------ timeouts
async def test_request_path_statement_timeout(app_db: Database) -> None:
    with pytest.raises(psycopg.errors.QueryCanceled):
        await app_db.execute("SELECT pg_sleep(3)")
    await app_db.ensure_ready()  # the session is still usable


async def test_job_timeouts_are_local_to_the_transaction(app_db: Database) -> None:
    async with app_db.transaction(JOB, deadline=timedelta(minutes=1)):
        assert await _setting(app_db, "statement_timeout") == "30s"
        assert await _setting(app_db, "lock_timeout") == "4s"
        assert await _setting(app_db, "idle_in_transaction_session_timeout") == "20s"
    assert await _setting(app_db, "statement_timeout") == "2s"
    assert await _setting(app_db, "lock_timeout") == "1s"


async def test_job_timeouts_end_on_rollback(app_db: Database) -> None:
    with pytest.raises(RuntimeError):
        async with app_db.transaction(JOB, deadline=timedelta(minutes=1)):
            raise RuntimeError("boom")
    assert await _setting(app_db, "statement_timeout") == "2s"


async def test_job_timeouts_checked_against_deadline(app_db: Database) -> None:
    with pytest.raises(ValueError):
        async with app_db.transaction(JOB, deadline=timedelta(seconds=10)):
            pass
    with pytest.raises(ValueError):
        async with app_db.transaction(JOB):
            pass


async def test_transaction_rolls_back_on_error(app_db: Database) -> None:
    from uuid import uuid4

    with pytest.raises(RuntimeError):
        async with app_db.transaction():
            await app_db.execute(
                "INSERT INTO clients (id, key_hash, label) VALUES (%s, %s, 'x')",
                [uuid4(), bytes(32)],
            )
            raise RuntimeError("boom")
    row = await app_db.fetch_one("SELECT count(*) AS n FROM clients")
    assert row is not None and row["n"] == 0


# ------------------------------------------------------------------ connection lifecycle
async def test_use_before_ensure_ready_is_refused(make_db: Callable[..., Database]) -> None:
    db = make_db()
    with pytest.raises(RuntimeError, match="ensure_ready"):
        await db.execute("SELECT 1")


async def test_reconnects_after_the_server_drops_the_connection(
    db_env: DbEnv, make_db: Callable[..., Database]
) -> None:
    db = make_db()
    await db.ensure_ready()
    first = await db.fetch_one("SELECT pg_backend_pid() AS pid")
    assert first is not None
    await db_env.admin.ensure_ready()
    await db_env.admin.execute("SELECT pg_terminate_backend(%s)", [first["pid"]])
    await asyncio.sleep(0.2)
    await db.ensure_ready()  # the SELECT 1 check fails, so it reconnects once
    second = await db.fetch_one("SELECT pg_backend_pid() AS pid")
    assert second is not None and second["pid"] != first["pid"]
    await db.close()


def test_new_event_loop_gets_a_new_connection(db_env: DbEnv) -> None:
    """Two ``asyncio.run`` calls: the second must not reuse the first loop's connection."""
    db = db_env.new_db()
    pids: list[int] = []

    async def invocation() -> None:
        await db.ensure_ready()
        row = await db.fetch_one("SELECT pg_backend_pid() AS pid")
        assert row is not None
        pids.append(int(row["pid"]))

    asyncio.run(invocation())
    with captured_logs() as logs:
        asyncio.run(invocation())
    assert pids[0] != pids[1]
    assert "db_loop_changed" in logs.events()


async def test_password_reread_after_authentication_failure(db_env: DbEnv) -> None:
    good = db_env.credentials("coursefit_app")
    stale = good.__class__(
        host=good.host,
        port=good.port,
        dbname=good.dbname,
        username=good.username,
        password=SecretStr("rotated-away"),
    )
    source = StaticCredentials(stale)
    source.on_refresh = lambda: good
    db = Database(source, sslmode="disable")
    with captured_logs() as logs:
        await db.ensure_ready()
    assert source.reads == 2
    assert "db_auth_retry" in logs.events()
    assert "rotated-away" not in logs.text and good.password.get_secret_value() not in logs.text
    await db.close()


async def test_wrong_password_without_rotation_fails(db_env: DbEnv) -> None:
    good = db_env.credentials("coursefit_app")
    stale = good.__class__(
        host=good.host,
        port=good.port,
        dbname=good.dbname,
        username=good.username,
        password=SecretStr("still-wrong"),
    )
    db = Database(StaticCredentials(stale), sslmode="disable")
    with pytest.raises(psycopg.OperationalError):
        await db.ensure_ready()


async def test_verify_full_refuses_a_server_without_tls(db_env: DbEnv) -> None:
    """Production mode never falls back to an unencrypted connection (U1-NFR-S1)."""
    db = Database(StaticCredentials(db_env.credentials("coursefit_app")))
    with captured_logs():
        with pytest.raises(psycopg.OperationalError):
            await db.ensure_ready()
