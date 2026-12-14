from datetime import time

from coursefit_contracts.fixtures import BUSY_PLAN, EMPTY_PLAN
from coursefit_recommend import (
    Ask,
    FakeModelGateway,
    InterviewEngine,
    Stop,
    TurnBudget,
    record_question,
)
from coursefit_recommend.model_types import ConstraintProposal, FollowUp, Interpretation


async def test_ambiguous_edit_and_results_on_demand_keep_confirmed_constraints() -> None:
    parsed = Interpretation(
        clarification="Which work block did you mean?",
        wants_results=True,
        constraint_ops=(ConstraintProposal(operation="remove", reference=1),),
    )
    gateway = FakeModelGateway([("interpret", parsed)])
    engine = InterviewEngine(gateway)
    budget = TurnBudget()
    turn = await engine.interpret(BUSY_PLAN, "Move work later and show results", budget=budget)
    assert engine.apply(BUSY_PLAN, turn).constraints == BUSY_PLAN.constraints
    assert turn.notes == (parsed.clarification,)
    assert isinstance(await engine.decide_next(BUSY_PLAN, interpretation=turn, budget=budget), Stop)
    assert len(gateway.calls) == 1
    payload = gateway.calls[0][1].model_dump_json()
    assert str(BUSY_PLAN.client_id) not in payload
    assert str(BUSY_PLAN.id) not in payload
    assert '"busy"' not in payload


async def test_confirmed_add_and_follow_up() -> None:
    engine = InterviewEngine(
        FakeModelGateway(
            [
                (
                    "interpret",
                    Interpretation(
                        must_haves=("hands-on projects",),
                        inferred=("design",),
                        constraint_ops=(
                            ConstraintProposal(
                                operation="add", kind="no_class_before", time=time(10)
                            ),
                        ),
                    ),
                ),
                (
                    "follow_up",
                    FollowUp(
                        question="Which design area?", why_it_matters="It changes the search."
                    ),
                ),
            ]
        )
    )
    budget = TurnBudget()
    new_plan = engine.apply(
        EMPTY_PLAN, await engine.interpret(EMPTY_PLAN, "Nothing before 10", budget=budget)
    )
    assert new_plan.constraints[0].kind == "no_class_before"
    assert new_plan.preferences.must_haves[0].source == "student"
    assert new_plan.preferences.inferred[0].source == "model"
    ask = await engine.decide_next(new_plan, budget=budget)
    assert isinstance(ask, Ask)
    advanced = record_question(new_plan, ask)
    assert advanced.interview.questions_asked == 1
    assert advanced.interview.pending_question is not None
    assert not EMPTY_PLAN.constraints


async def test_question_limit_stops_without_calling_model() -> None:
    gateway = FakeModelGateway()
    plan = EMPTY_PLAN.model_copy(
        update={"interview": EMPTY_PLAN.interview.model_copy(update={"questions_asked": 4})}
    )
    assert isinstance(await InterviewEngine(gateway).decide_next(plan, budget=TurnBudget()), Stop)
    assert not gateway.calls
