"""Step 6: S3 RecommendationService (US-3.3, US-4.1, US-4.3, US-4.6; BR-REC, BR-REQ)."""

from datetime import time

import pytest
from u5_support import ACCOUNTING, FINANCE, OTHER_CLIENT, RULES, new_plan, ranked

from coursefit_contracts import BusySet, ConflictTurn, Course, Plan, ResultsTurn, WeeklyBlock
from coursefit_contracts.fixtures import (
    CLIENT_ID,
    LECTURE_WITH_LAB,
    PLAN_WITH_SELECTION,
    TBA_SECTION,
)
from coursefit_contracts.values import Weekday
from coursefit_cornell.roster import InMemoryRosterRepository
from coursefit_planning.errors import RequirementNotSupported
from coursefit_planning.recommendation import ANSWER_FIRST_NOTE, RecommendationService
from coursefit_platform import NotFound
from coursefit_platform.testing import InMemoryPlanRepository
from coursefit_recommend import (
    FakeModelGateway,
    ModelUnavailable,
    Recommender,
    TurnBudget,
    UnsupportedRequirement,
)

DEADLINE = 1e12  # far away: these tests aren't about time


def _service(
    plans: InMemoryPlanRepository,
    courses: list[Course],
    gateway: FakeModelGateway,
) -> RecommendationService:
    roster = InMemoryRosterRepository(courses)
    return RecommendationService(plans, roster, RULES, Recommender(roster, RULES, gateway))


async def test_results_without_answers_get_the_us33_note_and_nothing_is_saved() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans, requirement=FINANCE)
    gateway = FakeModelGateway([("rank", ranked(ACCOUNTING.id, "read financial statements"))])
    turn = await _service(plans, [ACCOUNTING], gateway).get_recommendations(
        CLIENT_ID, plan.id, deadline=DEADLINE
    )
    assert isinstance(turn, ResultsTurn)
    assert [r.course_id for r in turn.recommendations] == [ACCOUNTING.id]
    assert ANSWER_FIRST_NOTE in turn.interpretation_notes
    assert turn.can_refine
    assert [task for task, _ in gateway.calls] == ["rank"]
    assert await plans.get(CLIENT_ID, plan.id) == plan  # read only (BR-TX-6)


async def test_conflict_passes_through_with_warnings_as_suggestions() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    picked = Plan.model_validate(
        {
            **plan.model_dump(),
            "selections": PLAN_WITH_SELECTION.model_dump()["selections"],
            # LAB 402 meets Wednesday 14:30-16:25, so this makes the pick clash.
            "busy": BusySet(weekly=(WeeklyBlock(day=Weekday.WE, start=time(15), end=time(16)),)),
        }
    )
    plan = await plans.save(picked, plan.version)
    service = _service(plans, [LECTURE_WITH_LAB, TBA_SECTION], FakeModelGateway())
    turn = await service.get_recommendations(CLIENT_ID, plan.id, deadline=DEADLINE)
    assert isinstance(turn, ConflictTurn)
    assert any("INFO 2955 (your pick) now conflicts" in s for s in turn.suggestions)
    assert ANSWER_FIRST_NOTE not in turn.suggestions


async def test_stored_unsupported_requirement_fails_before_any_model_call() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    stale = Plan.model_validate(
        {**plan.model_dump(), "goal": {**plan.goal.model_dump(), "requirement_id": "cs.major.core"}}
    )
    plan = await plans.save(stale, plan.version)
    gateway = FakeModelGateway()
    service = _service(plans, [ACCOUNTING], gateway)
    with pytest.raises(RequirementNotSupported):
        await service.get_recommendations(CLIENT_ID, plan.id, deadline=DEADLINE)
    with pytest.raises(RequirementNotSupported):
        await service.list_section_options(CLIENT_ID, plan.id, ACCOUNTING.id)
    assert gateway.calls == []
    assert await plans.get(CLIENT_ID, plan.id) == plan


class _RacingRecommender(Recommender):
    async def recommend(self, plan: Plan, *, budget: TurnBudget, limit: int = 5) -> ResultsTurn:
        raise UnsupportedRequirement()


async def test_a_catalog_race_is_translated() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans, requirement=FINANCE)
    roster = InMemoryRosterRepository([ACCOUNTING])
    service = RecommendationService(
        plans, roster, RULES, _RacingRecommender(roster, RULES, FakeModelGateway())
    )
    with pytest.raises(RequirementNotSupported) as raised:
        await service.get_recommendations(CLIENT_ID, plan.id, deadline=DEADLINE)
    assert FINANCE in raised.value.supported_ids


async def test_model_failure_passes_through() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    gateway = FakeModelGateway([("rank", ModelUnavailable())])
    with pytest.raises(ModelUnavailable):
        await _service(plans, [LECTURE_WITH_LAB], gateway).get_recommendations(
            CLIENT_ID, plan.id, deadline=DEADLINE
        )


async def test_section_options_pass_through_and_unknown_course_is_not_found() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    service = _service(plans, [LECTURE_WITH_LAB, TBA_SECTION], FakeModelGateway())
    options = await service.list_section_options(CLIENT_ID, plan.id, LECTURE_WITH_LAB.id)
    assert options.total == 3 and len(options.combinations) == 3  # one lecture x three labs
    tba = await service.list_section_options(CLIENT_ID, plan.id, TBA_SECTION.id)
    assert tba.total == 0 and tba.combinations == ()
    with pytest.raises(NotFound):
        await service.list_section_options(CLIENT_ID, plan.id, "999999-1")
    with pytest.raises(NotFound):
        await service.list_section_options(OTHER_CLIENT, plan.id, LECTURE_WITH_LAB.id)
    with pytest.raises(NotFound):
        await service.get_recommendations(OTHER_CLIENT, plan.id, deadline=DEADLINE)
