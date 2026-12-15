"""Step 9: PlanningServices.build wires one gateway into both U4 objects."""

from decimal import Decimal

from u5_support import RULES, ranked

from coursefit_contracts import ResultsTurn, SayInput, StartPlanInput
from coursefit_contracts.fixtures import CLIENT_ID, LECTURE_WITH_LAB
from coursefit_cornell.roster import InMemoryRosterRepository
from coursefit_planning import SAVE_RESERVE, PlanningServices
from coursefit_platform.testing import InMemoryPlanRepository
from coursefit_recommend import FakeModelGateway
from coursefit_recommend.model_types import Interpretation


async def test_build_shares_one_gateway_and_the_recommendation_service() -> None:
    gateway = FakeModelGateway(
        [
            ("interpret", Interpretation(wants_results=True)),
            ("rank", ranked(LECTURE_WITH_LAB.id, "data analysis in Python")),
        ]
    )
    services = PlanningServices.build(
        InMemoryPlanRepository(), InMemoryRosterRepository([LECTURE_WITH_LAB]), RULES, gateway
    )
    assert services.conversation._recommendations is services.recommendation
    assert services.selection._recommendations is services.recommendation
    summary = await services.plan.start_plan(
        CLIENT_ID, StartPlanInput(term="SP27", target_credits=Decimal(12))
    )
    turn = await services.conversation.say(
        CLIENT_ID, SayInput(plan_id=summary.plan_id, message="results please"), deadline=1e12
    )
    assert isinstance(turn, ResultsTurn)
    assert [task for task, _ in gateway.calls] == ["interpret", "rank"]  # interview and ranking
    assert SAVE_RESERVE == 3.0
