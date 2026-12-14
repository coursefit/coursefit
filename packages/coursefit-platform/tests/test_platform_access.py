"""C2 Access against Postgres (Steps 5.5, 9.1, 9.2): P2, P2c, P7, throttling, ownership."""

import asyncio
import hashlib
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from hypothesis import given
from hypothesis import strategies as st
from u1_support import DB_SETTINGS, P2C_SETTINGS, avoid_window_edge, captured_logs

from coursefit_contracts import TOOL_INPUTS, Goal
from coursefit_platform.access.rate_limit import simulate
from coursefit_platform.access.service import PostgresAccess
from coursefit_platform.access.throttle import THRESHOLD, address_key
from coursefit_platform.db.database import Database
from coursefit_platform.errors import NotFound, RateLimited, Unauthenticated
from coursefit_platform.plans.postgres import PostgresPlanRepository

IP = "203.0.113.7"
_labels = st.text(
    alphabet=st.characters(codec="utf-8", exclude_categories=["Cc", "Cs"]), min_size=1, max_size=64
).filter(lambda s: s.strip() == s and s != "")


async def _count(db: Database, table: str) -> int:
    row = await db.fetch_one(f"SELECT count(*) AS n FROM {table}")  # noqa: S608 - fixed names
    assert row is not None
    return int(row["n"])


# ------------------------------------------------------------------ keys (P7, 9.2)
@DB_SETTINGS
@given(label=_labels)
async def test_p7_issued_key_authenticates_until_revoked(app_db: Database, label: str) -> None:
    access = PostgresAccess(app_db)
    issued = await access.issue_key(label)
    key = issued.api_key.get_secret_value()
    assert issued.label == label
    assert await access.authenticate(key, None) == issued.client_id
    await access.revoke_key(issued.client_id)
    with pytest.raises(Unauthenticated):
        await access.authenticate(key, None)
    await access.revoke_key(issued.client_id)  # revoking twice is fine


async def test_keys_stored_only_as_hashes(app_db: Database) -> None:
    """Step 9.2: no column of the client row holds the plaintext key."""
    issued = await PostgresAccess(app_db).issue_key("laptop")
    key = issued.api_key.get_secret_value()
    row = await app_db.fetch_one("SELECT * FROM clients WHERE id = %s", [issued.client_id])
    assert row is not None
    assert bytes(row["key_hash"]) == hashlib.sha256(key.encode()).digest()
    for value in row.values():
        raw = bytes(value) if isinstance(value, bytes | memoryview) else str(value).encode()
        assert key.encode() not in raw and key[4:].encode() not in raw


async def test_revoke_unknown_client(app_db: Database) -> None:
    with pytest.raises(NotFound):
        await PostgresAccess(app_db).revoke_key(uuid4())


async def test_malformed_token_skips_the_lookup(
    app_db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    lookups: list[str] = []
    original = app_db.fetch_one

    async def spy(sql: str, params: Any = ()) -> Any:
        lookups.append(sql)
        return await original(sql, params)

    monkeypatch.setattr(app_db, "fetch_one", spy)
    access = PostgresAccess(app_db)
    for token in (None, "", "Bearer x", "cfk_short", "cfk_" + "!" * 43):
        with pytest.raises(Unauthenticated):
            await access.authenticate(token, None)
    assert not any("FROM clients" in sql for sql in lookups)


# ------------------------------------------------------------------ failed-login throttle
async def test_21st_attempt_is_blocked_even_with_a_valid_key(app_db: Database) -> None:
    await avoid_window_edge(seconds=300, margin=15)
    access = PostgresAccess(app_db)
    issued = await access.issue_key("victim")
    with captured_logs() as logs:
        for _ in range(THRESHOLD):
            with pytest.raises(Unauthenticated):
                await access.authenticate("cfk_" + "A" * 43, IP)
        with pytest.raises(RateLimited) as refused:
            await access.authenticate(issued.api_key.get_secret_value(), IP)
    assert refused.value.bucket == "auth_failures"
    assert logs.events().count("auth_failure") == THRESHOLD
    assert "auth_ip_blocked" in logs.events()
    # Another address is not affected.
    assert await access.authenticate(issued.api_key.get_secret_value(), "198.51.100.1")


async def test_ended_failure_windows_are_deleted(app_db: Database) -> None:
    old = address_key("192.0.2.1")
    await app_db.execute(
        "INSERT INTO auth_failure_counters (ip_hash, window_start, count) "
        "VALUES (%s, now() - interval '10 minutes', 5)",
        [old],
    )
    with pytest.raises(Unauthenticated):
        await PostgresAccess(app_db).authenticate(None, IP)
    rows = await app_db.fetch_all("SELECT ip_hash FROM auth_failure_counters")
    assert [bytes(r["ip_hash"]) for r in rows] == [address_key(IP)]


async def test_no_source_address_records_nothing(app_db: Database) -> None:
    with pytest.raises(Unauthenticated):
        await PostgresAccess(app_db).authenticate("cfk_" + "A" * 43, None)
    assert await _count(app_db, "auth_failure_counters") == 0


# ------------------------------------------------------------------ rate limits
_tools = st.sampled_from(sorted(TOOL_INPUTS))


@DB_SETTINGS
@given(tools=st.lists(_tools, min_size=1, max_size=15))
async def test_p2_postgres_matches_the_pure_rules(app_db: Database, tools: list[str]) -> None:
    """P2 on Postgres, for a short sequence within one minute."""
    await avoid_window_edge()
    access = PostgresAccess(app_db)
    client = (await access.issue_key("p2")).client_id
    decisions: list[bool] = []
    for tool in tools:
        try:
            await access.check_rate_limit(client, tool)
            decisions.append(True)
        except RateLimited:
            decisions.append(False)
    now = datetime.now(UTC)
    assert decisions == simulate([(now, tool) for tool in tools])


async def _concurrent_calls(sessions: list[Database], client: UUID, tool: str, n: int) -> int:
    async def one(db: Database) -> bool:
        try:
            await PostgresAccess(db).check_rate_limit(client, tool)
            return True
        except RateLimited:
            return False

    results = await asyncio.gather(*(one(sessions[i % len(sessions)]) for i in range(n)))
    return sum(results)


@P2C_SETTINGS
@given(start=st.none() | st.integers(0, 10), n=st.integers(1, 15))
async def test_p2c_concurrent_calls_accept_exactly_the_room_left(
    app_db: Database, app_sessions: list[Database], start: int | None, n: int
) -> None:
    """P2c: with no row yet or any starting count, concurrent calls never overshoot."""
    await avoid_window_edge()
    client = (await PostgresAccess(app_db).issue_key("p2c")).client_id
    if start is not None:
        await app_db.execute(
            "INSERT INTO rate_limit_counters (client_id, bucket, window_start, count) "
            "VALUES (%s, 'model_minute', date_trunc('minute', now(), 'UTC'), %s)",
            [client, start],
        )
    accepted = await _concurrent_calls(app_sessions[:n], client, "say", n)
    room = 10 - (start or 0)
    assert accepted == min(n, room)
    row = await app_db.fetch_one(
        "SELECT count FROM rate_limit_counters WHERE client_id = %s AND bucket = 'model_minute'",
        [client],
    )
    assert row is not None and row["count"] == (start or 0) + accepted


async def test_100_concurrent_calls_accept_exactly_60(app_db: Database, db_env: Any) -> None:
    await avoid_window_edge(margin=20)
    client = (await PostgresAccess(app_db).issue_key("burst")).client_id
    sessions = [db_env.new_db() for _ in range(100)]
    await asyncio.gather(*(db.ensure_ready() for db in sessions))
    try:
        with captured_logs() as logs:
            accepted = await _concurrent_calls(sessions, client, "get_plan", 100)
    finally:
        await asyncio.gather(*(db.close() for db in sessions))
    assert accepted == 60
    assert logs.events().count("rate_limited") == 40


async def test_refused_call_increments_nothing(app_db: Database) -> None:
    await avoid_window_edge()
    access = PostgresAccess(app_db)
    client = (await access.issue_key("model")).client_id
    for _ in range(10):
        await access.check_rate_limit(client, "say")
    with pytest.raises(RateLimited) as refused:
        await access.check_rate_limit(client, "say")
    assert refused.value.bucket == "model_minute"
    rows = await app_db.fetch_all(
        "SELECT bucket, count FROM rate_limit_counters WHERE client_id = %s ORDER BY bucket",
        [client],
    )
    assert {r["bucket"]: r["count"] for r in rows} == {
        "all_minute": 10,
        "model_day": 10,
        "model_minute": 10,
    }
    await access.check_rate_limit(client, "get_plan")  # non-model tools still pass


async def test_ended_rate_windows_are_deleted(app_db: Database) -> None:
    access = PostgresAccess(app_db)
    client = (await access.issue_key("old")).client_id
    await app_db.execute(
        "INSERT INTO rate_limit_counters (client_id, bucket, window_start, count) VALUES "
        "(%s, 'all_minute', date_trunc('minute', now(), 'UTC') - interval '5 minutes', 60), "
        "(%s, 'model_day', date_trunc('day', now(), 'UTC') - interval '1 day', 300)",
        [client, client],
    )
    await access.check_rate_limit(client, "say")
    rows = await app_db.fetch_all(
        "SELECT count FROM rate_limit_counters WHERE client_id = %s", [client]
    )
    assert sorted(r["count"] for r in rows) == [1, 1, 1]


# ------------------------------------------------------------------ ownership (9.1)
async def test_require_plan_owner_records_activity_and_denies_others(app_db: Database) -> None:
    access = PostgresAccess(app_db)
    owner = (await access.issue_key("owner")).client_id
    other = (await access.issue_key("other")).client_id
    plan = await PostgresPlanRepository(app_db).create(owner, Goal(target_credits=Decimal("15")))
    await asyncio.sleep(0.01)
    await access.require_plan_owner(owner, plan.id)
    row = await app_db.fetch_one(
        "SELECT version, last_activity FROM plans WHERE id = %s", [plan.id]
    )
    assert row is not None and row["version"] == 1 and row["last_activity"] > plan.last_activity
    with captured_logs() as logs:
        with pytest.raises(NotFound):
            await access.require_plan_owner(other, plan.id)
        with pytest.raises(NotFound):
            await access.require_plan_owner(other, uuid4())
    denied = [line for line in logs.lines if line["event"] == "authz_denied"]
    assert len(denied) == 1  # an unknown plan is not an authorization failure
    assert denied[0]["client_id"] == str(other) and denied[0]["plan_id"] == str(plan.id)


# ------------------------------------------------------------------ list_clients (U7 FD Q5)
async def test_list_clients_oldest_first_with_revoked_and_no_hash(app_db: Database) -> None:
    access = PostgresAccess(app_db)
    first = await access.issue_key("first")
    second = await access.issue_key("second")
    await access.revoke_key(first.client_id)
    clients = await access.list_clients()
    assert [c.client_id for c in clients] == [first.client_id, second.client_id]
    assert [c.label for c in clients] == ["first", "second"]
    assert clients[0].revoked_at is not None and clients[1].revoked_at is None
    assert clients[0].created_at <= clients[1].created_at
    keys = (first.api_key.get_secret_value(), second.api_key.get_secret_value())
    for client in clients:
        assert not hasattr(client, "key_hash")
        assert not any(key in repr(client) for key in keys)


async def test_list_clients_empty(app_db: Database) -> None:
    assert await PostgresAccess(app_db).list_clients() == []
