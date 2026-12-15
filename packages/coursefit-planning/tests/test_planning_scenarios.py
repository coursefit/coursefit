"""Step 11: demo scenarios S1-S10, U5's "Done when" (business-logic-model.md §7).

Each runs the services against a disposable Postgres (plans and roster), the U0 fixture
courses, the verified rule file and a scripted FakeModelGateway. Each asserts the turn
kinds, the stored plan, the version changes and the order of model calls. Every
recommended combination is checked against the plan's hard constraints (Evaluation 1).
"""

from dataclasses import dataclass
from datetime import time
from decimal import Decimal
from uuid import UUID

import pytest
from u5_support import ACCOUNTING, FINANCE, RULES, pg_client, pg_plan, pg_roster, ranked

from coursefit_contracts import (
    AssumptionOverride,
    BusySet,
    ClientId,
    ConflictTurn,
    NoClassBeforeConstraint,
    Plan,
    QuestionTurn,
    ResultsTurn,
    SayInput,
    SectionCombination,
    SelectCourseInput,
    SetBusyBlocksInput,
    StartPlanInput,
    TurnResult,
    UpdateGoalInput,
    WeeklyBlock,
)
from coursefit_contracts.fixtures import COURSES, COURSES_BY_ID
from coursefit_contracts.values import Weekday
from coursefit_cornell.roster import PostgresRosterRepository
from coursefit_planning import PlanningServices, RequirementNotSupported
from coursefit_planning.recommendation import ANSWER_FIRST_NOTE
from coursefit_platform.db.database import Database
from coursefit_platform.plans import PostgresPlanRepository
from coursefit_recommend import FakeModelGateway
from coursefit_recommend.model_types import (
    ConstraintProposal,
    FollowUp,
    Interpretation,
    RankingPrompt,
    SearchTerms,
)
from coursefit_schedule import SP27_CALENDAR, InfeasibleSelection, blocked_time, check_combination

DEADLINE = 1e12
MO, TU, WE, TH, FR = Weekday.MO, Weekday.TU, Weekday.WE, Weekday.TH, Weekday.FR
INFO_2955, INFO_4998, INFO_4996 = "900001-1", "900002-1", "900004-1"
INFO_1265, CS_1345, INFO_3450 = "900007-1", "900008-1", "900011-1"
DATA_QUOTE = "data analysis in Python"


@dataclass
class Env:
    db: Database
    client_id: ClientId
    plans: PostgresPlanRepository
    roster: PostgresRosterRepository

    def services(self, gateway: FakeModelGateway) -> PlanningServices:
        return PlanningServices.build(self.plans, self.roster, RULES, gateway)

    async def stored(self, plan_id: UUID) -> Plan:
        plan = await self.plans.get(self.client_id, plan_id)
        assert plan is not None
        return plan


@pytest.fixture
async def env(planning_db: Database) -> Env:
    roster = await pg_roster(planning_db, [*COURSES, ACCOUNTING])
    return Env(
        planning_db, await pg_client(planning_db), PostgresPlanRepository(planning_db), roster
    )


def tasks(gateway: FakeModelGateway) -> list[str]:
    return [task for task, _ in gateway.calls]


def combo(course_id: str, *codes: str) -> str:
    course = COURSES_BY_ID[course_id]
    sections = [s for s in course.groups[0].sections if s.section_code in codes]
    return SectionCombination.build(course_id, 0, sections).id


def assert_hard_constraints(plan: Plan, turn: TurnResult) -> None:
    """Every recommended combination fits the plan's busy time, constraints and picks."""
    assert isinstance(turn, ResultsTurn)
    for rec in turn.recommendations:
        blocked = blocked_time(plan, SP27_CALENDAR, ignore_course=rec.course_id)
        assert check_combination(rec.recommended_combination, blocked).ok, rec.course_id


def ranked_ids(gateway: FakeModelGateway, index: int = -1) -> set[str]:
    prompts = [p for t, p in gateway.calls if t == "rank"]
    prompt = prompts[index]
    assert isinstance(prompt, RankingPrompt)
    return {c.course_id for c in prompt.courses}


async def say(services: PlanningServices, env: Env, plan: Plan, message: str) -> TurnResult:
    return await services.conversation.say(
        env.client_id, SayInput(plan_id=plan.id, message=message), deadline=DEADLINE
    )


WORK = (
    WeeklyBlock(day=MO, start=time(9, 5), end=time(9, 55)),
    WeeklyBlock(day=WE, start=time(9, 5), end=time(9, 55)),
    WeeklyBlock(day=FR, start=time(10), end=time(12)),
)


# ---------------------------------------------------------------- S1


async def test_s1_busy_schedule_plus_plain_language_constraint(env: Env) -> None:
    plan = await pg_plan(env.plans, env.client_id)
    friday = ConstraintProposal(
        operation="add",
        kind="blocked_time",
        days=(FR,),
        start=time(12),
        end=time(23, 59),
        interpretation="Busy every Friday from 12:00 to 23:59",
    )
    gateway = FakeModelGateway(
        [
            (
                "interpret",
                Interpretation(
                    interests=("data",),
                    constraint_ops=(friday,),
                    notes=("Read as: busy every Friday from 12:00",),
                ),
            ),
            (
                "follow_up",
                FollowUp(question="Morning or afternoon classes?", why_it_matters="Labs"),
            ),
            ("interpret", Interpretation(answered_question=True, wants_results=True)),
            ("expand_terms", SearchTerms(terms=("data analysis",))),
            ("rank", ranked(INFO_2955, DATA_QUOTE)),
        ]
    )
    services = env.services(gateway)
    await services.plan.set_busy_blocks(
        env.client_id, SetBusyBlocksInput(plan_id=plan.id, weekly=WORK)
    )
    first = await say(services, env, plan, "I work Fridays after noon and like data")
    assert isinstance(first, QuestionTurn)
    assert first.interpretation_notes == ("Read as: busy every Friday from 12:00",)  # Q3
    second = await say(services, env, plan, "Afternoons. Show me results")
    stored = await env.stored(plan.id)
    assert [c.kind for c in stored.constraints] == ["blocked_time"]
    assert_hard_constraints(stored, second)
    assert isinstance(second, ResultsTurn)
    assert [r.course_id for r in second.recommendations] == [INFO_2955]
    # The Friday seminar (12:20) and the MWF 11:00 lecture never reach the model.
    assert not {INFO_4996, INFO_3450} & ranked_ids(gateway)
    assert tasks(gateway) == ["interpret", "follow_up", "interpret", "expand_terms", "rank"]


# ---------------------------------------------------------------- S2


async def test_s2_empty_schedule_no_requirement(env: Env) -> None:
    plan = await pg_plan(env.plans, env.client_id)
    gateway = FakeModelGateway(
        [
            ("interpret", Interpretation(wants_results=True)),
            ("rank", ranked(INFO_2955, DATA_QUOTE)),
        ]
    )
    turn = await say(env.services(gateway), env, plan, "Just show me courses")
    assert isinstance(turn, ResultsTurn)
    assert ANSWER_FIRST_NOTE in turn.interpretation_notes
    candidates = ranked_ids(gateway)
    assert len(candidates) > 5 and candidates <= {c.id for c in COURSES} | {ACCOUNTING.id}
    assert tasks(gateway) == ["interpret", "rank"]


# ---------------------------------------------------------------- S3


async def test_s3_lecture_fits_but_one_required_lab_conflicts(env: Env) -> None:
    plan = await pg_plan(env.plans, env.client_id)
    gateway = FakeModelGateway([("rank", ranked(INFO_2955, DATA_QUOTE))])
    services = env.services(gateway)
    await services.plan.set_busy_blocks(
        env.client_id, SetBusyBlocksInput(plan_id=plan.id, weekly=WORK)
    )
    plan = await env.stored(plan.id)
    turn = await services.recommendation.get_recommendations(
        env.client_id, plan.id, deadline=DEADLINE
    )
    assert isinstance(turn, ResultsTurn)
    (rec,) = turn.recommendations
    assert "403" not in {s.section_code for s in rec.recommended_combination.sections}
    assert_hard_constraints(plan, turn)
    with pytest.raises(InfeasibleSelection):
        await services.selection.select_course(
            env.client_id,
            SelectCourseInput(
                plan_id=plan.id, course_id=INFO_2955, combination_id=combo(INFO_2955, "001", "403")
            ),
            deadline=DEADLINE,
        )
    assert (await env.stored(plan.id)).version == plan.version


# ---------------------------------------------------------------- S4


async def test_s4_unsupported_requirement(env: Env) -> None:
    services = env.services(FakeModelGateway())
    with pytest.raises(RequirementNotSupported) as raised:
        await services.plan.start_plan(
            env.client_id,
            StartPlanInput(term="SP27", target_credits=Decimal(15), requirement_id="cs.major.core"),
        )
    assert FINANCE in raised.value.public_message
    assert await services.plan.list_plans(env.client_id) == ()
    plan = await pg_plan(env.plans, env.client_id)
    with pytest.raises(RequirementNotSupported):
        await services.plan.update_goal(
            env.client_id, UpdateGoalInput(plan_id=plan.id, requirement_id="cs.major.core")
        )
    assert await env.stored(plan.id) == plan


# ---------------------------------------------------------------- S5


async def test_s5_second_selection_changes_what_fits(env: Env) -> None:
    plan = await pg_plan(env.plans, env.client_id)
    gateway = FakeModelGateway(
        [
            ("rank", ranked(INFO_1265, "Ethics and policy")),
            ("rank", ranked("900010-1", "How technology shapes communication")),
        ]
    )
    services = env.services(gateway)
    first = await services.selection.select_course(
        env.client_id,
        SelectCourseInput(
            plan_id=plan.id, course_id=INFO_2955, combination_id=combo(INFO_2955, "001", "402")
        ),
        deadline=DEADLINE,
    )
    assert first.plan.remaining_credits == Decimal(11)
    assert CS_1345 in ranked_ids(gateway, 0)
    second = await services.selection.select_course(
        env.client_id,
        SelectCourseInput(
            plan_id=plan.id, course_id=INFO_1265, combination_id=combo(INFO_1265, "001")
        ),
        deadline=DEADLINE,
    )
    assert second.plan.remaining_credits == Decimal(8)
    # CS 1345 meets at the same time as the new pick, so it no longer fits.
    assert CS_1345 not in ranked_ids(gateway, 1)
    assert_hard_constraints(await env.stored(plan.id), second.turn)
    assert second.plan.version == plan.version + 2


# ---------------------------------------------------------------- S6


async def test_s6_nothing_satisfies_the_must_haves(env: Env) -> None:
    plan = await pg_plan(env.plans, env.client_id)
    all_week = tuple(WeeklyBlock(day=d, start=time(7), end=time(23)) for d in Weekday)
    blocked = Plan.model_validate(
        {
            **plan.model_dump(),
            "busy": BusySet(weekly=all_week),
            "constraints": [
                {
                    "kind": "exclude_course",
                    "id": "00000000-0000-4000-8000-0000000000e1",
                    "source_text": "no online courses",
                    "interpretation": "Exclude INFO 3465",
                    "course_id": "900005-1",
                }
            ],
        }
    )
    plan = await env.plans.save(blocked, plan.version)
    gateway = FakeModelGateway()
    turn = await env.services(gateway).recommendation.get_recommendations(
        env.client_id, plan.id, deadline=DEADLINE
    )
    assert isinstance(turn, ConflictTurn) and turn.blocking_constraints
    assert gateway.calls == []
    assert await env.stored(plan.id) == plan


# ---------------------------------------------------------------- S7


async def test_s7_misread_constraint_corrected_in_one_turn(env: Env) -> None:
    plan = await pg_plan(env.plans, env.client_id)
    misread = NoClassBeforeConstraint(
        id=UUID("00000000-0000-4000-8000-0000000000b1"),
        source_text="nothing before 9",
        interpretation="No class before 10:00",
        time=time(10),
    )
    plan = await env.plans.save(
        Plan.model_validate({**plan.model_dump(), "constraints": (misread,)}), plan.version
    )
    fix = ConstraintProposal(
        operation="edit",
        reference=1,
        kind="no_class_before",
        time=time(9),
        interpretation="No class before 09:00",
    )
    gateway = FakeModelGateway(
        [
            ("interpret", Interpretation(constraint_ops=(fix,))),
            ("rank", ranked(INFO_2955, DATA_QUOTE)),
        ]
    )
    turn = await say(env.services(gateway), env, plan, "I said 9, not 10")
    assert isinstance(turn, ResultsTurn)  # edit-only: refreshed in the same turn (Q2)
    stored = await env.stored(plan.id)
    (constraint,) = stored.constraints
    assert constraint.id == misread.id and constraint.kind == "no_class_before"
    assert constraint.time == time(9)
    assert_hard_constraints(stored, turn)
    assert tasks(gateway) == ["interpret", "rank"]


# ---------------------------------------------------------------- S8


async def test_s8_double_count_assumption_overridden(env: Env) -> None:
    plan = await pg_plan(env.plans, env.client_id, requirement=FINANCE)
    quote = "read financial statements"
    gateway = FakeModelGateway([("rank", ranked(ACCOUNTING.id, quote))])
    services = env.services(gateway)
    before = await services.recommendation.get_recommendations(
        env.client_id, plan.id, deadline=DEADLINE
    )
    assert isinstance(before, ResultsTurn)
    keys = [a.key for a in before.recommendations[0].assumptions if a.overridable]
    assert keys
    # The student says the credit would be double counted, so the assumption doesn't hold.
    override = AssumptionOverride(key=keys[0], holds=False)
    gateway = FakeModelGateway([("interpret", Interpretation(assumption_overrides=(override,)))])
    after = await say(env.services(gateway), env, plan, "It would double count")
    interpret_prompt = gateway.calls[0][1]
    assert keys[0] in getattr(interpret_prompt, "assumption_keys", ())  # Q1
    # Re-evaluated in the same turn: the course no longer counts, so nothing is eligible.
    assert isinstance(after, ConflictTurn)
    assert tasks(gateway) == ["interpret"]
    assert (await env.stored(plan.id)).assumption_overrides == (override,)


# ---------------------------------------------------------------- S9


async def test_s9_variable_credit_course_at_a_lower_value(env: Env) -> None:
    plan = await pg_plan(env.plans, env.client_id)
    gateway = FakeModelGateway([("rank", ranked(INFO_2955, DATA_QUOTE))])
    result = await env.services(gateway).selection.select_course(
        env.client_id,
        SelectCourseInput(
            plan_id=plan.id,
            course_id=INFO_4998,
            combination_id=combo(INFO_4998, "001"),
            credits=Decimal(2),
        ),
        deadline=DEADLINE,
    )
    (pick,) = (await env.stored(plan.id)).selections
    assert pick.credits == Decimal(2)
    assert result.plan.remaining_credits == Decimal(13)


# ---------------------------------------------------------------- S10


async def test_s10_plan_resumed_in_a_later_session(env: Env) -> None:
    plan = await pg_plan(env.plans, env.client_id, target=12)
    gateway = FakeModelGateway(
        [
            ("interpret", Interpretation(interests=("ethics",))),
            ("follow_up", FollowUp(question="Lab courses okay?", why_it_matters="Time")),
            ("expand_terms", SearchTerms(terms=("ethics",))),
            ("rank", ranked(INFO_1265, "Ethics and policy")),
        ]
    )
    services = env.services(gateway)
    await services.plan.set_busy_blocks(
        env.client_id, SetBusyBlocksInput(plan_id=plan.id, weekly=WORK)
    )
    await say(services, env, plan, "I like ethics")
    await services.selection.select_course(
        env.client_id,
        SelectCourseInput(
            plan_id=plan.id, course_id=INFO_2955, combination_id=combo(INFO_2955, "001", "402")
        ),
        deadline=DEADLINE,
    )
    # A later session: new services over the same database.
    later_gateway = FakeModelGateway(
        [
            ("interpret", Interpretation(answered_question=True)),
            ("follow_up", FollowUp(question="Any career goals?", why_it_matters="Ranking")),
        ]
    )
    later = PlanningServices.build(
        PostgresPlanRepository(env.db), PostgresRosterRepository(env.db), RULES, later_gateway
    )
    (item,) = await later.plan.list_plans(env.client_id)
    assert item.plan_id == plan.id and item.selection_count == 1
    detail = await later.plan.get_plan(env.client_id, plan.id)
    assert detail.summary.goal.target_credits == Decimal(12)
    assert detail.summary.weekly_block_count == len(WORK)
    assert detail.preferences.interests == ("ethics",)
    assert [s.course_id for s in detail.selections] == [INFO_2955]
    assert detail.pending_question is not None
    assert detail.pending_question.question == "Lab courses okay?"
    turn = await say(later, env, plan, "Yes, labs are fine")
    assert isinstance(turn, QuestionTurn) and turn.questions_asked == 2
    stored = await env.stored(plan.id)
    assert [a.question for a in stored.interview.answers] == ["Lab courses okay?"]
