"""Step 8: S4 SelectionService (US-5.1 to 5.4; BR-SEL, BR-WARN; FD Q4, Q5, Q7)."""

from datetime import time
from decimal import Decimal

import pytest
from u5_support import OTHER_CLIENT, RULES, new_plan, ranked

from coursefit_contracts import (
    AckTurn,
    BusySet,
    ConflictTurn,
    Course,
    Plan,
    RemoveCourseInput,
    ResultsTurn,
    SectionCombination,
    SelectCourseInput,
    WeeklyBlock,
)
from coursefit_contracts.fixtures import ASYNC_ONLY, CLIENT_ID, LECTURE_WITH_LAB
from coursefit_contracts.values import Weekday
from coursefit_cornell.roster import InMemoryRosterRepository
from coursefit_planning.recommendation import RecommendationService
from coursefit_planning.selection import NOT_REFRESHED_NOTE, SelectionService
from coursefit_platform import NotFound
from coursefit_platform.testing import InMemoryPlanRepository
from coursefit_recommend import FakeModelGateway, ModelUnavailable, Recommender
from coursefit_schedule import InfeasibleSelection, InvalidSelection, SelectionNotFound

DEADLINE = 1e12
_LAB = LECTURE_WITH_LAB.groups[0].sections
LEC_LAB_402 = SectionCombination.build(LECTURE_WITH_LAB.id, 0, [_LAB[0], _LAB[2]]).id
LEC_LAB_403 = SectionCombination.build(LECTURE_WITH_LAB.id, 0, [_LAB[0], _LAB[3]]).id
ASYNC_QUOTE = "online communities"


def _service(
    plans: InMemoryPlanRepository, gateway: FakeModelGateway, courses: list[Course] | None = None
) -> SelectionService:
    roster = InMemoryRosterRepository(courses or [LECTURE_WITH_LAB, ASYNC_ONLY])
    recommendations = RecommendationService(
        plans, roster, RULES, Recommender(roster, RULES, gateway)
    )
    return SelectionService(plans, roster, RULES, recommendations)


def _select(plan: Plan, combination_id: str = LEC_LAB_402) -> SelectCourseInput:
    return SelectCourseInput(
        plan_id=plan.id, course_id=LECTURE_WITH_LAB.id, combination_id=combination_id
    )


async def test_select_saves_then_refreshes() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    gateway = FakeModelGateway([("rank", ranked(ASYNC_ONLY.id, ASYNC_QUOTE))])
    result = await _service(plans, gateway).select_course(
        CLIENT_ID, _select(plan), deadline=DEADLINE
    )
    assert result.plan.version == plan.version + 1
    assert result.plan.selected_credits == Decimal(4) and result.plan.remaining_credits == Decimal(
        11
    )
    assert isinstance(result.turn, ResultsTurn)
    assert [r.course_id for r in result.turn.recommendations] == [ASYNC_ONLY.id]


async def test_identical_repeat_keeps_the_version_but_still_refreshes() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    gateway = FakeModelGateway(
        [("rank", ranked(ASYNC_ONLY.id, ASYNC_QUOTE)), ("rank", ranked(ASYNC_ONLY.id, ASYNC_QUOTE))]
    )
    service = _service(plans, gateway)
    first = await service.select_course(CLIENT_ID, _select(plan), deadline=DEADLINE)
    second = await service.select_course(CLIENT_ID, _select(plan), deadline=DEADLINE)
    assert second.plan.version == first.plan.version  # US-5.2
    assert second.plan.selected_credits == Decimal(4)
    assert [task for task, _ in gateway.calls] == ["rank", "rank"]


async def test_target_met_is_an_ack_with_no_model_call() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans, target=4)
    gateway = FakeModelGateway()
    result = await _service(plans, gateway).select_course(
        CLIENT_ID, _select(plan), deadline=DEADLINE
    )
    assert isinstance(result.turn, AckTurn)
    assert result.turn.interpretation_notes == (
        "Your plan meets its 4-credit target. Raise the target or remove a course to see more options.",
    )
    assert gateway.calls == []
    assert result.plan.remaining_credits == 0


async def test_an_outage_during_refresh_keeps_the_selection() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    gateway = FakeModelGateway([("rank", ModelUnavailable())])
    result = await _service(plans, gateway).select_course(
        CLIENT_ID, _select(plan), deadline=DEADLINE
    )
    assert isinstance(result.turn, AckTurn)
    assert result.turn.interpretation_notes == (NOT_REFRESHED_NOTE,)
    stored = await plans.get(CLIENT_ID, plan.id)
    assert stored is not None and [s.course_id for s in stored.selections] == [LECTURE_WITH_LAB.id]
    assert result.plan.version == stored.version == plan.version + 1


async def test_u3_errors_pass_through_and_nothing_is_saved() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    friday = WeeklyBlock(day=Weekday.FR, start=time(10), end=time(12))  # LAB 403 is Friday 10:10
    plan = await plans.save(
        Plan.model_validate({**plan.model_dump(), "busy": BusySet(weekly=(friday,))}), plan.version
    )
    service = _service(plans, FakeModelGateway())
    with pytest.raises(InfeasibleSelection):
        await service.select_course(CLIENT_ID, _select(plan, LEC_LAB_403), deadline=DEADLINE)
    with pytest.raises(InvalidSelection):
        await service.select_course(
            CLIENT_ID,
            SelectCourseInput(
                plan_id=plan.id,
                course_id=LECTURE_WITH_LAB.id,
                combination_id=LEC_LAB_402,
                credits=Decimal(3),
            ),
            deadline=DEADLINE,
        )
    assert await plans.get(CLIENT_ID, plan.id) == plan


async def test_unknown_course_and_foreign_plan_are_not_found() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    service = _service(plans, FakeModelGateway(), [ASYNC_ONLY])
    with pytest.raises(NotFound):
        await service.select_course(CLIENT_ID, _select(plan), deadline=DEADLINE)
    with pytest.raises(NotFound):
        await service.select_course(OTHER_CLIENT, _select(plan), deadline=DEADLINE)
    with pytest.raises(NotFound):
        await service.remove_course(
            OTHER_CLIENT,
            RemoveCourseInput(plan_id=plan.id, course_id=ASYNC_ONLY.id),
            deadline=DEADLINE,
        )


async def test_remove_frees_credits_and_refreshes() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans, target=4)
    service = _service(plans, FakeModelGateway([("rank", ranked(ASYNC_ONLY.id, ASYNC_QUOTE))]))
    selected = await service.select_course(CLIENT_ID, _select(plan), deadline=DEADLINE)
    removed = await service.remove_course(
        CLIENT_ID,
        RemoveCourseInput(plan_id=plan.id, course_id=LECTURE_WITH_LAB.id),
        deadline=DEADLINE,
    )
    assert removed.plan.version == selected.plan.version + 1
    assert removed.plan.remaining_credits == Decimal(4)
    assert isinstance(removed.turn, ResultsTurn)
    with pytest.raises(SelectionNotFound):
        await service.remove_course(
            CLIENT_ID,
            RemoveCourseInput(plan_id=plan.id, course_id=LECTURE_WITH_LAB.id),
            deadline=DEADLINE,
        )


async def test_removal_works_when_the_requirement_is_no_longer_supported() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans, target=15)
    service = _service(plans, FakeModelGateway([("rank", ranked(ASYNC_ONLY.id, ASYNC_QUOTE))]))
    await service.select_course(CLIENT_ID, _select(plan), deadline=DEADLINE)
    stored = await plans.get(CLIENT_ID, plan.id)
    assert stored is not None
    stale = Plan.model_validate(
        {
            **stored.model_dump(),
            "goal": {**stored.goal.model_dump(), "requirement_id": "cs.major.core"},
        }
    )
    await plans.save(stale, stored.version)
    removed = await service.remove_course(
        CLIENT_ID,
        RemoveCourseInput(plan_id=plan.id, course_id=LECTURE_WITH_LAB.id),
        deadline=DEADLINE,
    )
    assert removed.plan.selection_count == 0  # BR-REQ-2: removal is never blocked
    assert isinstance(removed.turn, AckTurn)
    assert removed.turn.interpretation_notes == (NOT_REFRESHED_NOTE,)


async def test_a_clashing_pick_is_kept_and_reported() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans, target=8)
    service = _service(plans, FakeModelGateway([("rank", ranked(ASYNC_ONLY.id, ASYNC_QUOTE))]))
    await service.select_course(CLIENT_ID, _select(plan), deadline=DEADLINE)
    stored = await plans.get(CLIENT_ID, plan.id)
    assert stored is not None
    wednesday = WeeklyBlock(day=Weekday.WE, start=time(15), end=time(16))  # LAB 402 time
    await plans.save(
        Plan.model_validate({**stored.model_dump(), "busy": BusySet(weekly=(wednesday,))}),
        stored.version,
    )
    again = await service.select_course(
        CLIENT_ID,
        SelectCourseInput(
            plan_id=plan.id,
            course_id=ASYNC_ONLY.id,
            combination_id=SectionCombination.build(
                ASYNC_ONLY.id, 0, [ASYNC_ONLY.groups[0].sections[0]]
            ).id,
        ),
        deadline=DEADLINE,
    )
    assert again.plan.selection_count == 2
    # Both roster courses are now picked, so U4 returns a conflict; warnings go in suggestions.
    assert isinstance(again.turn, ConflictTurn)
    assert any("INFO 2955 (your pick) now conflicts" in n for n in again.turn.suggestions)
