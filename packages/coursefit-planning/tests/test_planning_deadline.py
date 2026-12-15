"""Step 12: the 3 s save reserve (NFR-U5-P2, NFR Design §6.3)."""

import pytest
from u5_support import RULES, FakeClock, RecordingGateway, new_plan, ranked

from coursefit_contracts import SayInput
from coursefit_contracts.fixtures import CLIENT_ID, LECTURE_WITH_LAB
from coursefit_cornell.roster import InMemoryRosterRepository
from coursefit_planning import SAVE_RESERVE, PlanningServices
from coursefit_platform.testing import InMemoryPlanRepository
from coursefit_recommend import ModelUnavailable
from coursefit_recommend.model_types import Interpretation


async def test_u4_gets_a_deadline_three_seconds_before_the_callers() -> None:
    clock = FakeClock(1000.0)
    gateway = RecordingGateway(
        [
            ("interpret", Interpretation(wants_results=True)),
            ("rank", ranked(LECTURE_WITH_LAB.id, "data analysis in Python")),
        ]
    )
    plans = InMemoryPlanRepository()
    services = PlanningServices.build(
        plans, InMemoryRosterRepository([LECTURE_WITH_LAB]), RULES, gateway, clock=clock
    )
    plan = await new_plan(plans)
    await services.conversation.say(
        CLIENT_ID, SayInput(plan_id=plan.id, message="results"), deadline=1030.0
    )
    first, second = gateway.budgets
    assert first is second  # one budget per request (BR-TURN-5)
    # 30 s to the caller's deadline, minus the reserve; less than U4's 45 s allowance.
    assert first.remaining(ranking=True) == 30.0 - SAVE_RESERVE == 27.0
    clock.now = 1027.0
    assert first.remaining(ranking=True) == 0


async def test_no_time_left_fails_fast_and_saves_nothing() -> None:
    clock = FakeClock(1000.0)
    gateway = RecordingGateway([("interpret", Interpretation(wants_results=True))])
    plans = InMemoryPlanRepository()
    services = PlanningServices.build(
        plans, InMemoryRosterRepository([LECTURE_WITH_LAB]), RULES, gateway, clock=clock
    )
    plan = await new_plan(plans)
    with pytest.raises(ModelUnavailable):
        # The model deadline (999) has already passed at 1000.
        await services.conversation.say(
            CLIENT_ID, SayInput(plan_id=plan.id, message="results"), deadline=1002.0
        )
    assert await plans.get(CLIENT_ID, plan.id) == plan
