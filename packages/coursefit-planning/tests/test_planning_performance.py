"""Step 14: U5's own work stays within 2 s (NFR-U5-P1, NFR Design §6.5).

A full-size roster (about 4,000 courses, the fixtures cloned under new IDs and subjects)
in Postgres with a warm cache; the fake gateway answers immediately. Best of 3, limit
2 s x COURSEFIT_PERF_FACTOR (2 on shared CI runners).
"""

import os
import time
from collections.abc import Awaitable, Callable
from decimal import Decimal

from u5_support import ACCOUNTING, FINANCE, RULES, pg_client, pg_plan, pg_roster, ranked

from coursefit_contracts import (
    Course,
    Plan,
    ResultsTurn,
    SayInput,
    SelectCourseInput,
    SelectionResult,
)
from coursefit_contracts._base import ContractModel
from coursefit_contracts.fixtures import COURSES
from coursefit_planning import PlanningServices
from coursefit_platform.db.database import Database
from coursefit_platform.plans import PostgresPlanRepository
from coursefit_recommend import FakeModelGateway
from coursefit_recommend.model_types import Interpretation, TaskName
from coursefit_schedule import (
    SP27_CALENDAR,
    InfeasibleSelection,
    InvalidSelection,
    allowed_credits,
    apply_selection,
    enumerate_combinations,
)

PERF_FACTOR = float(os.environ.get("COURSEFIT_PERF_FACTOR", "1"))
LIMIT_S = 2.0 * PERF_FACTOR
N_COURSES = 4000


def scaled_courses() -> list[Course]:
    """About 4,000 courses: the fixtures cloned under new IDs and subjects (C5's approach)."""
    out: list[Course] = [*COURSES, ACCOUNTING]
    i = 0
    while len(out) < N_COURSES:
        for course in COURSES:
            i += 1
            out.append(
                course.model_copy(
                    update={
                        "id": f"{800000 + i}-1",
                        "subject": f"S{chr(65 + i % 26)}{chr(65 + i // 26 % 26)}",
                    }
                )
            )
    return out[:N_COURSES]


async def _best_of_3(fn: Callable[[], Awaitable[object]]) -> float:
    best = float("inf")
    for _ in range(3):
        start = time.perf_counter()
        await fn()
        best = min(best, time.perf_counter() - start)
    return best


def _ten_picks(plan: Plan, candidates: list[Course]) -> list[tuple[Course, str, Decimal]]:
    """Ten roster picks that fit together, at their smallest credits (async clones always fit)."""
    chosen: list[tuple[Course, str, Decimal]] = []
    for course in candidates:
        for combination in enumerate_combinations(course):
            credits = min(allowed_credits(course.groups[combination.group_index]))
            try:
                plan = apply_selection(plan, course, combination.id, credits, SP27_CALENDAR)
            except (InfeasibleSelection, InvalidSelection):
                continue
            chosen.append((course, combination.id, credits))
            break
        if len(chosen) == 10:
            break
    assert len(chosen) == 10
    return chosen


async def test_u5_own_work_within_two_seconds(
    planning_db: Database, record_property: Callable[[str, object], None]
) -> None:
    courses = scaled_courses()
    roster = await pg_roster(planning_db, courses)
    await roster.all_courses("SP27")  # warm the cache
    plans = PostgresPlanRepository(planning_db)
    client_id = await pg_client(planning_db)

    # A say that ends with results, on a plan with a requirement.
    plan = await pg_plan(plans, client_id, target=30, requirement=FINANCE)
    turn: list[tuple[TaskName, ContractModel | Exception]] = [
        ("interpret", Interpretation(wants_results=True)),
        ("rank", ranked(ACCOUNTING.id, "read financial statements")),
    ]
    script = turn * 3
    services = PlanningServices.build(plans, roster, RULES, FakeModelGateway(script))

    async def say() -> None:
        turn = await services.conversation.say(
            client_id, SayInput(plan_id=plan.id, message="show me results"), deadline=1e12
        )
        assert isinstance(turn, ResultsTurn) and turn.recommendations

    say_s = await _best_of_3(say)
    record_property("u5_say_results_s", round(say_s, 3))

    # A tenth selection: warnings check every pick, then the refresh.
    picks_plan = await pg_plan(plans, client_id, target=30)
    picks = _ten_picks(picks_plan, courses[:300])
    for course, combination_id, credits in picks[:9]:
        picks_plan = apply_selection(picks_plan, course, combination_id, credits, SP27_CALENDAR)
    nine = await plans.save(picks_plan, picks_plan.version)
    course, combination_id, credits = picks[9]
    select_gateway = FakeModelGateway(
        [("rank", ranked(ACCOUNTING.id, "read financial statements"))] * 3
    )
    select_services = PlanningServices.build(plans, roster, RULES, select_gateway)

    async def select() -> None:
        current = await plans.get(client_id, nine.id)
        assert current is not None
        if len(current.selections) == 10:  # undo the last run's pick, untimed below
            raise AssertionError("not reset")
        result: SelectionResult = await select_services.selection.select_course(
            client_id,
            SelectCourseInput(
                plan_id=nine.id, course_id=course.id, combination_id=combination_id, credits=credits
            ),
            deadline=1e12,
        )
        assert result.plan.selection_count == 10

    best = float("inf")
    for _ in range(3):
        start = time.perf_counter()
        await select()
        best = min(best, time.perf_counter() - start)
        current = await plans.get(client_id, nine.id)
        assert current is not None
        restored = Plan.model_validate(
            {**current.model_dump(), "selections": nine.model_dump()["selections"]}
        )
        await plans.save(restored, current.version)
    record_property("u5_select_tenth_s", round(best, 3))

    assert say_s < LIMIT_S, f"say {say_s:.2f}s"
    assert best < LIMIT_S, f"select {best:.2f}s"
