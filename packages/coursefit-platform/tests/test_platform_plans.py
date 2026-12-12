"""C3 Plan Store (Steps 6.3, 7.3, 9.1): P1, P5, P6 on Postgres and in memory, cap, idle cleanup."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from hypothesis import given
from hypothesis import strategies as st
from u1_support import DB_SETTINGS, captured_logs

from coursefit_contracts import Goal, Plan
from coursefit_contracts.testing import strategies as cs
from coursefit_platform import Platform
from coursefit_platform.access.service import Access, PostgresAccess
from coursefit_platform.db.database import Database
from coursefit_platform.errors import (
    NotFound,
    PlanLimitReached,
    RateLimited,
    StoredPlanInvalid,
    Unauthenticated,
    VersionConflict,
)
from coursefit_platform.plans.postgres import (
    MAX_PLANS_PER_CLIENT,
    PlanRepository,
    PostgresPlanRepository,
)
from coursefit_platform.plans.rows import to_row
from coursefit_platform.testing import FakeAccess, InMemoryPlanRepository

GOAL = Goal(target_credits=Decimal("15"))


@dataclass
class Store:
    """A repository, an ``Access`` over the same data, and a way to make a client."""

    plans: PlanRepository
    access: Access
    new_client: Callable[[], Awaitable[UUID]]


def _memory_store() -> Store:
    repo = InMemoryPlanRepository()
    access = FakeAccess(plans=repo)

    async def new_client() -> UUID:
        return (await access.issue_key("client")).client_id

    return Store(repo, access, new_client)


def _postgres_store(db: Database) -> Store:
    access = PostgresAccess(db)

    async def new_client() -> UUID:
        return (await access.issue_key("client")).client_id

    return Store(PostgresPlanRepository(db), access, new_client)


@pytest.fixture(params=["memory", "postgres"])
def store(request: pytest.FixtureRequest) -> Store:
    if request.param == "memory":
        return _memory_store()
    return _postgres_store(request.getfixturevalue("app_db"))


# ------------------------------------------------------------------ P5 (both)
@DB_SETTINGS
@given(goal=cs.goals())
async def test_p5_other_clients_cannot_see_or_change_a_plan(store: Store, goal: Goal) -> None:
    owner, other = await store.new_client(), await store.new_client()
    plan = await store.plans.create(owner, goal)
    assert await store.plans.get(other, plan.id) is None
    assert plan.id not in {item.plan_id for item in await store.plans.list(other)}
    with pytest.raises(NotFound):
        await store.plans.save(plan.model_copy(update={"client_id": other}), plan.version)
    with pytest.raises(NotFound):
        await store.access.require_plan_owner(other, plan.id)
    assert await store.plans.delete(other, plan.id) is False
    assert await store.plans.get(owner, plan.id) == plan


# ------------------------------------------------------------------ P6 (both)
@DB_SETTINGS
@given(saves=st.integers(0, 5), wrong=st.integers(0, 50))
async def test_p6_versions_count_saves_and_conflicts_write_nothing(
    store: Store, saves: int, wrong: int
) -> None:
    client = await store.new_client()
    plan = await store.plans.create(client, GOAL)
    assert plan.version == 1
    for n in range(saves):
        credits = 10 + n
        plan = await store.plans.save(
            plan.model_copy(update={"goal": Goal(target_credits=Decimal(credits))}), plan.version
        )
    assert plan.version == saves + 1
    if wrong == plan.version:
        return
    stale = plan.model_copy(update={"version": wrong, "goal": Goal(target_credits=Decimal("1"))})
    with pytest.raises(VersionConflict):
        await store.plans.save(stale, wrong)
    assert await store.plans.get(client, plan.id) == plan


async def test_save_needs_matching_version_argument(store: Store) -> None:
    client = await store.new_client()
    plan = await store.plans.create(client, GOAL)
    with pytest.raises(ValueError):
        await store.plans.save(plan, plan.version + 1)


async def test_list_newest_activity_first(store: Store) -> None:
    client = await store.new_client()
    first = await store.plans.create(client, GOAL)
    await asyncio.sleep(0.01)
    second = await store.plans.create(
        client, Goal(target_credits=Decimal("12"), requirement_id="cs-major")
    )
    await asyncio.sleep(0.01)
    await store.access.require_plan_owner(client, first.id)
    items = await store.plans.list(client)
    assert [i.plan_id for i in items] == [first.id, second.id]
    assert items[1].requirement_id == "cs-major" and items[1].selection_count == 0


async def test_delete_is_scoped_and_final(store: Store) -> None:
    client = await store.new_client()
    plan = await store.plans.create(client, GOAL)
    assert await store.plans.delete(client, plan.id) is True
    assert await store.plans.delete(client, plan.id) is False
    assert await store.plans.get(client, plan.id) is None


async def test_plan_cap(store: Store) -> None:
    client = await store.new_client()
    for _ in range(MAX_PLANS_PER_CLIENT):
        await store.plans.create(client, GOAL)
    with pytest.raises(PlanLimitReached):
        await store.plans.create(client, GOAL)
    other = await store.new_client()
    await store.plans.create(other, GOAL)  # the cap is per client


async def test_idle_age_minimum(store: Store) -> None:
    with pytest.raises(ValueError):
        await store.plans.delete_idle(timedelta(hours=23))


# ------------------------------------------------------------------ Postgres only
async def test_create_for_unknown_client(app_db: Database) -> None:
    with pytest.raises(NotFound):
        await PostgresPlanRepository(app_db).create(uuid4(), GOAL)


async def test_two_concurrent_creates_at_19_give_exactly_one_plan(
    app_db: Database, app_sessions: list[Database]
) -> None:
    client = (await PostgresAccess(app_db).issue_key("cap")).client_id
    repo = PostgresPlanRepository(app_db)
    for _ in range(MAX_PLANS_PER_CLIENT - 1):
        await repo.create(client, GOAL)
    results = await asyncio.gather(
        PostgresPlanRepository(app_sessions[0]).create(client, GOAL),
        PostgresPlanRepository(app_sessions[1]).create(client, GOAL),
        return_exceptions=True,
    )
    assert sorted(type(r).__name__ for r in results) == ["Plan", "PlanLimitReached"]
    assert len(await repo.list(client)) == MAX_PLANS_PER_CLIENT


@DB_SETTINGS
@given(plan=cs.plans())
async def test_p1_any_plan_round_trips_through_postgres(app_db: Database, plan: Plan) -> None:
    client = (await PostgresAccess(app_db).issue_key("p1")).client_id
    # A fresh ID per example: Hypothesis reuses UUIDs, and the table isn't cleared per example.
    plan = plan.model_copy(
        update={"id": uuid4(), "client_id": client, "version": max(plan.version, 1)}
    )
    row = to_row(plan)
    await app_db.execute(
        "INSERT INTO plans (id, client_id, version, term, requirement_id, selection_count, "
        "state, created_at, last_activity) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)",
        [
            row.id,
            row.client_id,
            row.version,
            row.term,
            row.requirement_id,
            row.selection_count,
            row.state,
            row.created_at,
            row.last_activity,
        ],
    )
    assert await PostgresPlanRepository(app_db).get(client, plan.id) == plan


async def test_invalid_stored_plan_fails_closed(app_db: Database) -> None:
    client = (await PostgresAccess(app_db).issue_key("bad")).client_id
    repo = PostgresPlanRepository(app_db)
    plan = await repo.create(client, GOAL)
    await app_db.execute(
        "UPDATE plans SET state = jsonb_set(state, '{goal,target_credits}', '\"lots\"') "
        "WHERE id = %s",
        [plan.id],
    )
    with captured_logs() as logs:
        with pytest.raises(StoredPlanInvalid):
            await repo.get(client, plan.id)
    assert "stored_plan_invalid" in logs.events()
    assert "lots" not in logs.text


async def test_delete_idle_boundary(app_db: Database) -> None:
    client = (await PostgresAccess(app_db).issue_key("idle")).client_id
    repo = PostgresPlanRepository(app_db)
    plans = [await repo.create(client, GOAL) for _ in range(3)]
    ages = ["1 day 1 minute", "23 hours 59 minutes", "0 seconds"]
    for plan, age in zip(plans, ages, strict=True):
        await app_db.execute(
            "UPDATE plans SET created_at = now() - %s::interval, "
            "last_activity = now() - %s::interval WHERE id = %s",
            [age, age, plan.id],
        )
    with captured_logs() as logs:
        assert await repo.delete_idle(timedelta(days=1)) == 1
    assert [i.plan_id for i in await repo.list(client)] == [plans[2].id, plans[1].id]
    [line] = [line for line in logs.lines if line["event"] == "plans_deleted_idle"]
    assert line["deleted_count"] == 1


# ------------------------------------------------------------------ in memory only
async def test_memory_delete_idle_uses_its_clock() -> None:
    now = datetime(2026, 12, 12, 12, tzinfo=UTC)
    clock = [now]
    repo = InMemoryPlanRepository(clock=lambda: clock[0])
    client = uuid4()
    old = await repo.create(client, GOAL)
    clock[0] = now + timedelta(hours=20)
    kept = await repo.create(client, GOAL)
    clock[0] = now + timedelta(days=1, minutes=1)
    assert await repo.delete_idle(timedelta(days=1)) == 1
    assert await repo.get(client, old.id) is None
    assert await repo.get(client, kept.id) == kept


async def test_fake_access_tokens_revocation_and_limits() -> None:
    client = uuid4()
    access = FakeAccess({"token-1": client}, max_calls=2)
    assert await access.authenticate("token-1", None) == client
    await access.check_rate_limit(client, "say")
    await access.check_rate_limit(client, "say")
    with pytest.raises(RateLimited) as refused:
        await access.check_rate_limit(client, "say")
    assert refused.value.bucket == "all_minute"
    await access.revoke_key(client)
    with pytest.raises(Unauthenticated):
        await access.authenticate("token-1", None)


def test_platform_for_tests_needs_no_database() -> None:
    repo = InMemoryPlanRepository()
    platform = Platform.for_tests(plans=repo, access=FakeAccess(plans=repo))
    asyncio.run(platform.begin_invocation())
    with pytest.raises(RuntimeError):
        _ = platform.db


async def test_platform_for_database(app_db: Database) -> None:
    platform = Platform.for_database(app_db)
    await platform.begin_invocation()
    issued = await platform.access.issue_key("platform")
    plan = await platform.plans.create(issued.client_id, GOAL)
    await platform.access.require_plan_owner(issued.client_id, plan.id)
    assert platform.db is app_db
