"""Step 7: S2 ConversationService.say (US-2.4, 2.5, 3.1, 3.2, 3.3, 4.5; BR-TURN, BR-ASM)."""

from datetime import time
from uuid import UUID

import pytest
from u5_support import ACCOUNTING, FINANCE, OTHER_CLIENT, RULES, new_plan, ranked

from coursefit_contracts import (
    AssumptionOverride,
    Course,
    NoClassBeforeConstraint,
    Plan,
    QuestionTurn,
    ResultsTurn,
    SayInput,
)
from coursefit_contracts.fixtures import CLIENT_ID, LECTURE_WITH_LAB
from coursefit_cornell.roster import InMemoryRosterRepository
from coursefit_planning.conversation import ConversationService, is_edit_only
from coursefit_planning.errors import RequirementNotSupported
from coursefit_planning.recommendation import ANSWER_FIRST_NOTE, RecommendationService
from coursefit_platform import NotFound
from coursefit_platform.testing import InMemoryPlanRepository
from coursefit_recommend import (
    FakeModelGateway,
    InterpretedTurn,
    InterviewEngine,
    ModelUnavailable,
    Recommender,
)
from coursefit_recommend.model_types import (
    ConstraintProposal,
    FollowUp,
    Interpretation,
    InterpretPrompt,
    SearchTerms,
)

DEADLINE = 1e12
DATA_QUOTE = "data analysis in Python"


def _say_service(
    plans: InMemoryPlanRepository, gateway: FakeModelGateway, courses: list[Course]
) -> ConversationService:
    roster = InMemoryRosterRepository(courses)
    recommendations = RecommendationService(
        plans, roster, RULES, Recommender(roster, RULES, gateway)
    )
    return ConversationService(plans, roster, RULES, InterviewEngine(gateway), recommendations)


async def _say(service: ConversationService, plan: Plan, message: str = "hello") -> object:
    return await service.say(
        CLIENT_ID, SayInput(plan_id=plan.id, message=message), deadline=DEADLINE
    )


async def test_asking_for_results_returns_a_shortlist_and_saves_preferences() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    gateway = FakeModelGateway(
        [
            (
                "interpret",
                Interpretation(interests=("data",), wants_results=True, notes=("Read: data",)),
            ),
            ("expand_terms", SearchTerms(terms=("data analysis",))),
            ("rank", ranked(LECTURE_WITH_LAB.id, DATA_QUOTE)),
        ]
    )
    turn = await _say(
        _say_service(plans, gateway, [LECTURE_WITH_LAB]), plan, "show me data courses"
    )
    assert isinstance(turn, ResultsTurn)
    # BR-NOTE-1: U4's own note, then the interpretation, then the US-3.3 note.
    notes = turn.interpretation_notes
    assert notes[0].startswith("Fewer relevant courses")
    assert notes[1:] == ("Read: data", ANSWER_FIRST_NOTE)
    stored = await plans.get(CLIENT_ID, plan.id)
    assert stored is not None and stored.version == plan.version + 1
    assert stored.preferences.interests == ("data",)


async def test_follow_up_question_carries_the_interpretation_notes() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    gateway = FakeModelGateway(
        [
            (
                "interpret",
                Interpretation(interests=("design",), notes=("Read: interest in design",)),
            ),
            ("follow_up", FollowUp(question="Mornings or afternoons?", why_it_matters="Lab times")),
        ]
    )
    turn = await _say(_say_service(plans, gateway, [LECTURE_WITH_LAB]), plan)
    assert isinstance(turn, QuestionTurn)
    assert turn.question == "Mornings or afternoons?" and turn.questions_asked == 1
    assert turn.interpretation_notes == ("Read: interest in design",)
    stored = await plans.get(CLIENT_ID, plan.id)
    assert stored is not None and stored.interview.pending_question is not None


async def test_clarification_is_asked_without_counting_or_a_follow_up_call() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    gateway = FakeModelGateway(
        [("interpret", Interpretation(clarification="Which Friday do you mean?"))]
    )
    turn = await _say(_say_service(plans, gateway, [LECTURE_WITH_LAB]), plan)
    assert isinstance(turn, QuestionTurn)
    assert turn.question == "Which Friday do you mean?" and turn.questions_asked == 0
    assert turn.interpretation_notes == ()  # the clarification isn't repeated as a note
    assert [task for task, _ in gateway.calls] == ["interpret"]


async def _with_constraint(plans: InMemoryPlanRepository) -> Plan:
    plan = await new_plan(plans)
    constraint = NoClassBeforeConstraint(
        id=UUID("00000000-0000-4000-8000-0000000000b1"),
        source_text="no 8ams",
        interpretation="No class before 09:00",
        time=time(9),
    )
    return await plans.save(
        Plan.model_validate({**plan.model_dump(), "constraints": (constraint,)}), plan.version
    )


async def test_an_edit_only_message_refreshes_results(  # Q2, BR-TURN-2
) -> None:
    plans = InMemoryPlanRepository()
    plan = await _with_constraint(plans)
    gateway = FakeModelGateway(
        [
            (
                "interpret",
                Interpretation(
                    constraint_ops=(ConstraintProposal(operation="remove", reference=1),)
                ),
            ),
            ("rank", ranked(LECTURE_WITH_LAB.id, DATA_QUOTE)),
        ]
    )
    turn = await _say(_say_service(plans, gateway, [LECTURE_WITH_LAB]), plan, "drop the 8am rule")
    assert isinstance(turn, ResultsTurn)
    assert [task for task, _ in gateway.calls] == ["interpret", "rank"]  # no follow_up
    stored = await plans.get(CLIENT_ID, plan.id)
    assert stored is not None and stored.constraints == ()


async def test_assumption_keys_reach_interpret_and_an_override_refreshes_results() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans, requirement=FINANCE)
    keys = await Recommender(
        InMemoryRosterRepository([ACCOUNTING]), RULES, FakeModelGateway()
    ).assumption_keys(plan)
    assert keys
    override = AssumptionOverride(key=keys[0], holds=True)
    gateway = FakeModelGateway(
        [
            ("interpret", Interpretation(assumption_overrides=(override,))),
            ("rank", ranked(ACCOUNTING.id, "read financial statements")),
        ]
    )
    turn = await _say(_say_service(plans, gateway, [ACCOUNTING]), plan, "I haven't taken it")
    prompt = gateway.calls[0][1]
    assert isinstance(prompt, InterpretPrompt) and prompt.assumption_keys == keys
    assert isinstance(turn, ResultsTurn)
    stored = await plans.get(CLIENT_ID, plan.id)
    assert stored is not None and stored.assumption_overrides == (override,)


@pytest.mark.parametrize("failing", ["interpret", "follow_up", "rank"])
async def test_a_model_failure_at_any_step_saves_nothing(failing: str) -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    script: list[tuple[str, object]] = [("interpret", Interpretation(interests=("data",)))]
    if failing == "interpret":
        script = [("interpret", ModelUnavailable())]
    elif failing == "follow_up":
        script.append(("follow_up", ModelUnavailable()))
    else:
        script = [
            ("interpret", Interpretation(interests=("data",), wants_results=True)),
            ("expand_terms", SearchTerms(terms=("data",))),
            ("rank", ModelUnavailable()),
        ]
    gateway = FakeModelGateway(script)  # type: ignore[arg-type]
    with pytest.raises(ModelUnavailable):
        await _say(_say_service(plans, gateway, [LECTURE_WITH_LAB]), plan)
    assert await plans.get(CLIENT_ID, plan.id) == plan


async def test_stored_unsupported_requirement_fails_before_any_model_call() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    stale = Plan.model_validate(
        {**plan.model_dump(), "goal": {**plan.goal.model_dump(), "requirement_id": "cs.major.core"}}
    )
    plan = await plans.save(stale, plan.version)
    gateway = FakeModelGateway()
    with pytest.raises(RequirementNotSupported):
        await _say(_say_service(plans, gateway, [LECTURE_WITH_LAB]), plan)
    assert gateway.calls == []


async def test_another_clients_plan_is_not_found() -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans)
    service = _say_service(plans, FakeModelGateway(), [LECTURE_WITH_LAB])
    with pytest.raises(NotFound):
        await service.say(OTHER_CLIENT, SayInput(plan_id=plan.id, message="hi"), deadline=DEADLINE)


def test_edit_only_definition() -> None:
    remove = ConstraintProposal(operation="remove", reference=1)
    edit = InterpretedTurn(Interpretation(), "x", constraint_operations=((remove, None),))
    assert is_edit_only(edit)
    with_interest = InterpretedTurn(
        Interpretation(interests=("art",)), "x", constraint_operations=((remove, None),)
    )
    assert not is_edit_only(with_interest)
    answered = InterpretedTurn(
        Interpretation(answered_question=True), "x", constraint_operations=((remove, None),)
    )
    assert not is_edit_only(answered)
    assert not is_edit_only(InterpretedTurn(Interpretation(), "x"))
