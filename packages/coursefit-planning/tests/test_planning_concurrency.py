"""Step 12: two requests on one plan, as two Lambda instances (NFR-U5-R2, NFR Design §6.4)."""

import asyncio
from typing import Any

from u5_db import open_app_db
from u5_support import RULES, GatedGateway, pg_client, pg_plan, pg_roster, ranked

from coursefit_contracts import ClientId, Plan, SayInput, SectionCombination, SelectCourseInput
from coursefit_contracts.fixtures import ASYNC_ONLY, LECTURE_WITH_LAB
from coursefit_cornell.roster import PostgresRosterRepository
from coursefit_planning import PlanningServices
from coursefit_platform import VersionConflict
from coursefit_platform.db.database import Database
from coursefit_platform.plans import PostgresPlanRepository
from coursefit_recommend import FakeModelGateway
from coursefit_recommend.model_types import FollowUp, Interpretation

ASK = [
    ("interpret", Interpretation(interests=("data",))),
    ("follow_up", FollowUp(question="Mornings?", why_it_matters="Labs")),
]


def _instance(db: Database, gateway: FakeModelGateway) -> PlanningServices:
    return PlanningServices.build(
        PostgresPlanRepository(db), PostgresRosterRepository(db), RULES, gateway
    )


async def _arrival(arrived: asyncio.Semaphore, tasks: list[asyncio.Task[Any]]) -> None:
    """Wait for a request to reach the gateway; surface its error if it fails first."""
    waiter = asyncio.create_task(arrived.acquire())
    done, _ = await asyncio.wait([waiter, *tasks], timeout=20, return_when=asyncio.FIRST_COMPLETED)
    if waiter not in done:
        waiter.cancel()
        for task in done:
            task.result()  # re-raises the request's error
        raise AssertionError("a request never reached the model gateway")


async def _setup(planning_db: Database) -> tuple[ClientId, Plan]:
    await pg_roster(planning_db, [LECTURE_WITH_LAB, ASYNC_ONLY])
    client_id = await pg_client(planning_db)
    return client_id, await pg_plan(PostgresPlanRepository(planning_db), client_id)


async def test_two_says_on_one_version_exactly_one_saves(
    planning_db: Database, planning_db_env: dict[str, Any]
) -> None:
    client_id, plan = await _setup(planning_db)
    arrived, release = asyncio.Semaphore(0), asyncio.Event()
    first_db = await open_app_db(planning_db_env)
    second_db = await open_app_db(planning_db_env)
    try:
        a = _instance(first_db, GatedGateway(ASK, arrived, release))  # type: ignore[arg-type]
        b = _instance(second_db, GatedGateway(ASK, arrived, release))  # type: ignore[arg-type]
        request = SayInput(plan_id=plan.id, message="I like data")
        tasks = [
            asyncio.create_task(s.conversation.say(client_id, request, deadline=1e12))
            for s in (a, b)
        ]
        for _ in range(2):  # both have loaded version N before either saves
            await _arrival(arrived, tasks)
        release.set()
        results = await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        await first_db.close()
        await second_db.close()
    conflicts = [r for r in results if isinstance(r, VersionConflict)]
    assert len(conflicts) == 1 and len(results) == 2
    stored = await PostgresPlanRepository(planning_db).get(client_id, plan.id)
    assert stored is not None and stored.version == plan.version + 1
    assert stored.interview.pending_question is not None


async def test_a_selection_saved_during_a_say_wins(
    planning_db: Database, planning_db_env: dict[str, Any]
) -> None:
    client_id, plan = await _setup(planning_db)
    arrived, release = asyncio.Semaphore(0), asyncio.Event()
    say_db = await open_app_db(planning_db_env)
    select_db = await open_app_db(planning_db_env)
    try:
        talker = _instance(say_db, GatedGateway(ASK, arrived, release))  # type: ignore[arg-type]
        picker = _instance(
            select_db, FakeModelGateway([("rank", ranked(ASYNC_ONLY.id, "online communities"))])
        )
        say = asyncio.create_task(
            talker.conversation.say(
                client_id, SayInput(plan_id=plan.id, message="I like data"), deadline=1e12
            )
        )
        await _arrival(arrived, [say])  # the say has loaded version N
        lab = LECTURE_WITH_LAB.groups[0].sections
        selected = await picker.selection.select_course(
            client_id,
            SelectCourseInput(
                plan_id=plan.id,
                course_id=LECTURE_WITH_LAB.id,
                combination_id=SectionCombination.build(
                    LECTURE_WITH_LAB.id, 0, [lab[0], lab[2]]
                ).id,
            ),
            deadline=1e12,
        )
        release.set()
        (outcome,) = await asyncio.gather(say, return_exceptions=True)
    finally:
        await say_db.close()
        await select_db.close()
    assert isinstance(outcome, VersionConflict)  # passed through, never retried (Q10)
    stored = await PostgresPlanRepository(planning_db).get(client_id, plan.id)
    assert stored is not None and stored.version == selected.plan.version
    assert [s.course_id for s in stored.selections] == [LECTURE_WITH_LAB.id]
    assert stored.interview.pending_question is None  # the say's changes were not saved
