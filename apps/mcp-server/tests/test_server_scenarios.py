"""Replay U5's ten planning scenarios through the actual MCP tool boundary."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import time
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest
from mcp.client.session import ClientSession
from u5_support import ACCOUNTING, FINANCE
from u6_support import DATA_QUOTE, INFO_2955, RULES, Harness, error_code, ok, ranked

from coursefit_contracts import AssumptionOverride, NoClassBeforeConstraint, SectionCombination
from coursefit_contracts.fixtures import COURSES, COURSES_BY_ID
from coursefit_contracts.values import Weekday
from coursefit_cornell.roster import PostgresRosterRepository
from coursefit_planning import PlanningServices
from coursefit_planning.recommendation import ANSWER_FIRST_NOTE
from coursefit_platform import Platform
from coursefit_platform.db.database import Database
from coursefit_recommend import FakeModelGateway
from coursefit_recommend.model_types import (
    ConstraintProposal,
    FollowUp,
    Interpretation,
    RankingPrompt,
    SearchTerms,
)
from coursefit_server.runtime import LazyServices, ServerRuntime
from coursefit_server.tools.registry import ToolServices

INFO_1265 = "900007-1"
CS_1345 = "900008-1"
INFO_4998 = "900002-1"
WORK = [
    {"day": "MO", "start": "09:05", "end": "09:55"},
    {"day": "WE", "start": "09:05", "end": "09:55"},
    {"day": "FR", "start": "10:00", "end": "12:00"},
]


@pytest.fixture
async def replay_account(server_db: Database) -> tuple[Platform, str, UUID]:
    platform = Platform.for_database(server_db)
    await PostgresRosterRepository(server_db).replace_snapshot("SP27", [*COURSES, ACCOUNTING])
    issued = await platform.access.issue_key("u6-scenario")
    return platform, issued.api_key.get_secret_value(), issued.client_id


@asynccontextmanager
async def replay(
    account: tuple[Platform, str, UUID], gateway: FakeModelGateway
) -> AsyncIterator[ClientSession]:
    platform, key, _ = account
    roster = PostgresRosterRepository(platform.db)

    async def factory() -> ToolServices:
        return ToolServices(PlanningServices.build(platform.plans, roster, RULES, gateway), RULES)

    runtime = ServerRuntime(platform, LazyServices(factory))
    harness = Harness(runtime, gateway, platform.plans, platform.access)
    await runtime.start()
    try:
        async with harness.session(key) as session:
            yield session
    finally:
        await runtime.stop()


async def call(session: ClientSession, tool: str, **arguments: Any) -> dict[str, Any]:
    return ok(await session.call_tool(tool, arguments))


async def start(session: ClientSession, **goal: Any) -> str:
    return str(
        (await call(session, "start_plan", **({"term": "SP27", "target_credits": 15} | goal)))[
            "plan_id"
        ]
    )


def combination(course_id: str, *codes: str) -> str:
    course = COURSES_BY_ID[course_id]
    sections = [section for section in course.groups[0].sections if section.section_code in codes]
    return SectionCombination.build(course_id, 0, sections).id


def rank_inputs(gateway: FakeModelGateway) -> list[set[str]]:
    return [
        {course.course_id for course in prompt.courses}
        for task, prompt in gateway.calls
        if task == "rank" and isinstance(prompt, RankingPrompt)
    ]


async def test_s1_schedule_and_plain_language_constraint(
    replay_account: tuple[Platform, str, UUID],
) -> None:
    friday = ConstraintProposal(
        operation="add",
        kind="blocked_time",
        days=(Weekday.FR,),
        start=time(12),
        end=time(23, 59),
        interpretation="Busy Fridays after noon",
    )
    gateway = FakeModelGateway(
        [
            ("interpret", Interpretation(interests=("data",), constraint_ops=(friday,))),
            (
                "follow_up",
                FollowUp(question="Morning or afternoon classes?", why_it_matters="Labs"),
            ),
            ("interpret", Interpretation(answered_question=True, wants_results=True)),
            ("expand_terms", SearchTerms(terms=("data analysis",))),
            ("rank", ranked(INFO_2955, DATA_QUOTE)),
        ]
    )
    async with replay(replay_account, gateway) as session:
        plan = await start(session)
        await call(session, "set_busy_blocks", plan_id=plan, weekly=WORK)
        first = await call(
            session, "say", plan_id=plan, message="I work Fridays after noon and like data"
        )
        assert first["kind"] == "question"
        second = await call(session, "say", plan_id=plan, message="Afternoons. Show me results")
        assert second["kind"] == "results"
        assert [item["course_id"] for item in second["recommendations"]] == [INFO_2955]
        detail = await call(session, "get_plan", plan_id=plan)
        assert [item["kind"] for item in detail["constraints"]] == ["blocked_time"]
    assert not {"900004-1", "900011-1"} & rank_inputs(gateway)[0]


async def test_s2_empty_schedule_no_requirement(replay_account: tuple[Platform, str, UUID]) -> None:
    gateway = FakeModelGateway(
        [
            ("interpret", Interpretation(wants_results=True)),
            ("rank", ranked(INFO_2955, DATA_QUOTE)),
        ]
    )
    async with replay(replay_account, gateway) as session:
        plan = await start(session)
        result = await call(session, "say", plan_id=plan, message="Just show me courses")
        assert result["kind"] == "results"
        assert ANSWER_FIRST_NOTE in result["interpretation_notes"]
    assert len(rank_inputs(gateway)[0]) > 5


async def test_s3_conflicting_required_lab(replay_account: tuple[Platform, str, UUID]) -> None:
    gateway = FakeModelGateway([("rank", ranked(INFO_2955, DATA_QUOTE))])
    async with replay(replay_account, gateway) as session:
        plan = await start(session)
        await call(session, "set_busy_blocks", plan_id=plan, weekly=WORK)
        before = await call(session, "get_plan", plan_id=plan)
        result = await call(session, "get_recommendations", plan_id=plan)
        recommended = result["recommendations"][0]["recommended_combination"]["sections"]
        assert "403" not in {section["section_code"] for section in recommended}
        rejected = await session.call_tool(
            "select_course",
            {
                "plan_id": plan,
                "course_id": INFO_2955,
                "combination_id": combination(INFO_2955, "001", "403"),
            },
        )
        assert error_code(rejected) == "infeasible_selection"
        assert await call(session, "get_plan", plan_id=plan) == before


async def test_s4_unsupported_requirement(replay_account: tuple[Platform, str, UUID]) -> None:
    async with replay(replay_account, FakeModelGateway()) as session:
        rejected = await session.call_tool(
            "start_plan",
            {
                "term": "SP27",
                "target_credits": 15,
                "requirement_id": "cs.major.core",
            },
        )
        assert error_code(rejected) == "invalid_input"
        assert (await call(session, "list_plans"))["items"] == []
        plan = await start(session)
        before = await call(session, "get_plan", plan_id=plan)
        rejected = await session.call_tool(
            "update_goal", {"plan_id": plan, "requirement_id": "cs.major.core"}
        )
        assert error_code(rejected) == "invalid_input"
        assert await call(session, "get_plan", plan_id=plan) == before


async def test_s5_second_selection_changes_fit(replay_account: tuple[Platform, str, UUID]) -> None:
    gateway = FakeModelGateway(
        [
            ("rank", ranked(INFO_1265, "Ethics and policy")),
            ("rank", ranked("900010-1", "How technology shapes communication")),
        ]
    )
    async with replay(replay_account, gateway) as session:
        plan = await start(session)
        first = await call(
            session,
            "select_course",
            plan_id=plan,
            course_id=INFO_2955,
            combination_id=combination(INFO_2955, "001", "402"),
        )
        second = await call(
            session,
            "select_course",
            plan_id=plan,
            course_id=INFO_1265,
            combination_id=combination(INFO_1265, "001"),
        )
        assert Decimal(first["plan"]["remaining_credits"]) == 11
        assert Decimal(second["plan"]["remaining_credits"]) == 8
        assert second["plan"]["version"] == first["plan"]["version"] + 1
    first_candidates, second_candidates = rank_inputs(gateway)
    assert CS_1345 in first_candidates and CS_1345 not in second_candidates


async def test_s6_no_course_satisfies_must_haves(
    replay_account: tuple[Platform, str, UUID],
) -> None:
    exclude = ConstraintProposal(
        operation="add",
        kind="exclude_course",
        course_id="900005-1",
        interpretation="Exclude INFO 3465",
    )
    gateway = FakeModelGateway(
        [
            ("interpret", Interpretation(constraint_ops=(exclude,), wants_results=True)),
        ]
    )
    async with replay(replay_account, gateway) as session:
        plan = await start(session)
        all_week = [{"day": day.value, "start": "07:00", "end": "23:00"} for day in Weekday]
        await call(session, "set_busy_blocks", plan_id=plan, weekly=all_week)
        first = await call(
            session, "say", plan_id=plan, message="Exclude INFO 3465 and show me courses"
        )
        assert first["kind"] == "conflict"
        before = await call(session, "get_plan", plan_id=plan)
        result = await call(session, "get_recommendations", plan_id=plan)
        assert result["kind"] == "conflict" and result["blocking_constraints"]
        assert await call(session, "get_plan", plan_id=plan) == before
    assert [task for task, _ in gateway.calls] == ["interpret"]


async def test_s7_correct_misread_constraint(replay_account: tuple[Platform, str, UUID]) -> None:
    gateway = FakeModelGateway(
        [
            (
                "interpret",
                Interpretation(
                    constraint_ops=(
                        ConstraintProposal(
                            operation="edit",
                            reference=1,
                            kind="no_class_before",
                            time=time(9),
                            interpretation="No class before 09:00",
                        ),
                    )
                ),
            ),
            ("rank", ranked(INFO_2955, DATA_QUOTE)),
        ]
    )
    platform, _, client_id = replay_account
    async with replay(replay_account, gateway) as session:
        plan_id = await start(session)
        plan = await platform.plans.get(client_id, UUID(plan_id))
        assert plan is not None
        misread = NoClassBeforeConstraint(
            id=UUID("00000000-0000-4000-8000-0000000000b1"),
            source_text="nothing before 9",
            interpretation="No class before 10:00",
            time=time(10),
        )
        await platform.plans.save(plan.model_copy(update={"constraints": (misread,)}), plan.version)
        result = await call(session, "say", plan_id=plan_id, message="I said 9, not 10")
        assert result["kind"] == "results"
        corrected = (await call(session, "get_plan", plan_id=plan_id))["constraints"]
        assert len(corrected) == 1
        assert corrected[0]["id"] == str(misread.id)
        assert corrected[0]["time"] == "09:00:00"


async def test_s8_double_count_assumption_override(
    replay_account: tuple[Platform, str, UUID],
) -> None:
    ranking = FakeModelGateway([("rank", ranked(ACCOUNTING.id, "read financial statements"))])
    async with replay(replay_account, ranking) as session:
        plan = await start(session, requirement_id=FINANCE)
        before = await call(session, "get_recommendations", plan_id=plan)
        assumptions = before["recommendations"][0]["assumptions"]
        key = next(item["key"] for item in assumptions if item["overridable"])
    override = AssumptionOverride(key=key, holds=False)
    gateway = FakeModelGateway([("interpret", Interpretation(assumption_overrides=(override,)))])
    async with replay(replay_account, gateway) as session:
        after = await call(session, "say", plan_id=plan, message="It would double count")
        assert after["kind"] == "conflict"
        detail = await call(session, "get_plan", plan_id=plan)
        assert detail["assumption_overrides"] == [override.model_dump(mode="json")]
    assert [name for name, _ in gateway.calls] == ["interpret"]


async def test_s9_select_lower_variable_credits(replay_account: tuple[Platform, str, UUID]) -> None:
    gateway = FakeModelGateway([("rank", ranked(INFO_2955, DATA_QUOTE))])
    async with replay(replay_account, gateway) as session:
        plan = await start(session)
        result = await call(
            session,
            "select_course",
            plan_id=plan,
            course_id=INFO_4998,
            combination_id=combination(INFO_4998, "001"),
            credits=2,
        )
        detail = await call(session, "get_plan", plan_id=plan)
        assert Decimal(result["plan"]["remaining_credits"]) == 13
        assert Decimal(detail["selections"][0]["credits"]) == 2


async def test_s10_resume_plan_in_later_session(replay_account: tuple[Platform, str, UUID]) -> None:
    gateway = FakeModelGateway(
        [
            ("interpret", Interpretation(interests=("ethics",))),
            ("follow_up", FollowUp(question="Lab courses okay?", why_it_matters="Time")),
            ("expand_terms", SearchTerms(terms=("ethics",))),
            ("rank", ranked(INFO_1265, "Ethics and policy")),
        ]
    )
    async with replay(replay_account, gateway) as session:
        plan = await start(session, target_credits=12)
        await call(session, "set_busy_blocks", plan_id=plan, weekly=WORK)
        assert (await call(session, "say", plan_id=plan, message="I like ethics"))[
            "kind"
        ] == "question"
        await call(
            session,
            "select_course",
            plan_id=plan,
            course_id=INFO_2955,
            combination_id=combination(INFO_2955, "001", "402"),
        )
    later = FakeModelGateway(
        [
            ("interpret", Interpretation(answered_question=True)),
            ("follow_up", FollowUp(question="Any career goals?", why_it_matters="Ranking")),
        ]
    )
    async with replay(replay_account, later) as session:
        (item,) = (await call(session, "list_plans"))["items"]
        assert item["plan_id"] == plan and item["selection_count"] == 1
        detail = await call(session, "get_plan", plan_id=plan)
        assert Decimal(detail["summary"]["goal"]["target_credits"]) == 12
        assert detail["summary"]["weekly_block_count"] == len(WORK)
        assert detail["preferences"]["interests"] == ["ethics"]
        assert detail["selections"][0]["course_id"] == INFO_2955
        assert detail["pending_question"]["question"] == "Lab courses okay?"
        answer = await call(session, "say", plan_id=plan, message="Yes, labs are fine")
        assert answer["kind"] == "question" and answer["questions_asked"] == 2
