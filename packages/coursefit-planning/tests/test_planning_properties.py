"""Step 13: properties P-U5-1 to 6 (business-logic-model.md §8; NFR Design §6.6).

P-U5-1 to 3 run against Postgres with DB_SETTINGS; P-U5-4 to 6 are pure (or in memory)
and use the shared profiles. PBT-03 invariants, PBT-07 domain generators, PBT-08 oracle,
PBT-09 shared profiles with reproducible seeds.
"""

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from u5_support import DB_SETTINGS, RULES, new_plan, pg_client, pg_plan, pg_roster

from coursefit_contracts import (
    BusySet,
    Course,
    DatedBlock,
    Plan,
    SayInput,
    SelectCourseInput,
    SetBusyBlocksInput,
    UpdateGoalInput,
    WeeklyBlock,
)
from coursefit_contracts.fixtures import CLIENT_ID, COURSES
from coursefit_contracts.testing import strategies as cs
from coursefit_contracts.values import NEW_YORK, SP27_WINDOW, Weekday
from coursefit_cornell.roster import InMemoryRosterRepository, PostgresRosterRepository
from coursefit_planning import BusyBlocksOutsideTerm, GoalBelowSelections, PlanningServices
from coursefit_planning._shared import (
    MAX_NOTE_LENGTH,
    MAX_NOTES,
    count_outside_term,
    merge_notes,
    within_term,
)
from coursefit_planning.plan import PlanService
from coursefit_platform.db.database import Database
from coursefit_platform.plans import PostgresPlanRepository
from coursefit_platform.testing import InMemoryPlanRepository
from coursefit_recommend import FakeModelGateway, ModelUnavailable
from coursefit_recommend.model_types import Interpretation
from coursefit_schedule import (
    SP27_CALENDAR,
    InvalidSelection,
    allowed_credits,
    apply_selection,
    blocked_time,
    check_combination,
    enumerate_combinations,
)

# ---------------------------------------------------------------- generators (PBT-07)

_NEAR_TERM = st.dates(date(2026, 6, 1), date(2027, 12, 31))


@st.composite
def any_weekly_blocks(draw: st.DrawFn) -> WeeklyBlock:
    """Weekly blocks whose dates may fall before, across or after the term."""
    start, end = draw(cs.local_time_ranges())
    first = draw(st.none() | _NEAR_TERM)
    last = draw(st.none() | _NEAR_TERM)
    if first is not None and last is not None and first > last:
        first, last = last, first
    return WeeklyBlock(
        day=draw(st.sampled_from(list(Weekday))),
        start=start,
        end=end,
        from_date=first,
        until_date=last,
    )


@st.composite
def edge_dated_blocks(draw: st.DrawFn) -> DatedBlock:
    """Dated blocks across U0's whole accepted range: the term plus or minus 7 days."""
    first = datetime.combine(SP27_WINDOW.first_day - timedelta(days=7), time(0), NEW_YORK)
    minutes = draw(
        st.integers(0, (SP27_WINDOW.last_day - SP27_WINDOW.first_day).days * 1440 + 13 * 1440)
    )
    start = first + timedelta(minutes=minutes)
    end = start + timedelta(minutes=draw(st.integers(1, 600)))
    latest = datetime.combine(SP27_WINDOW.last_day + timedelta(days=8), time(0), NEW_YORK)
    return DatedBlock(start=start, end=min(end, latest))


def term_busy_sets() -> st.SearchStrategy[BusySet]:
    """U0's busy sets, minus the rare one that lands outside the term in New York time.

    U0 draws dated blocks on term days in several UTC offsets, so one can convert to
    Jan 24 in New York; BR-BUSY-3 rightly rejects it.
    """
    return cs.busy_sets().filter(lambda busy: count_outside_term(busy) == 0)


def mixed_busy_sets() -> st.SearchStrategy[BusySet]:
    return st.builds(
        BusySet,
        weekly=st.lists(any_weekly_blocks(), max_size=4).map(tuple),
        dated=st.lists(edge_dated_blocks(), max_size=4).map(tuple),
    )


def _picks() -> list[tuple[Course, str, Decimal]]:
    """Every fixture (course, combination, credits) that fits an empty plan."""
    empty = blocked_time(
        Plan(
            id="00000000-0000-4000-8000-00000000ffff",  # type: ignore[arg-type]
            client_id=CLIENT_ID,
            goal={"target_credits": Decimal(30)},  # type: ignore[arg-type]
            created_at=datetime(2026, 12, 1, tzinfo=UTC),
            last_activity=datetime(2026, 12, 1, tzinfo=UTC),
        ),
        SP27_CALENDAR,
    )
    found = []
    for course in COURSES:
        for combination in enumerate_combinations(course):
            if check_combination(combination, empty).ok:
                group = course.groups[combination.group_index]
                found += [(course, combination.id, c) for c in allowed_credits(group)]
    return found


PICKS = _picks()


# ---------------------------------------------------------------- P-U5-1 fail closed (Postgres)


def _failing_say(step: str) -> list[tuple[str, object]]:
    if step == "interpret":
        return [("interpret", ModelUnavailable())]
    if step == "follow_up":
        return [
            ("interpret", Interpretation(interests=("data",))),
            ("follow_up", ModelUnavailable()),
        ]
    if step == "expand_terms":
        return [
            ("interpret", Interpretation(interests=("data",), wants_results=True)),
            ("expand_terms", ModelUnavailable()),
        ]
    return [("interpret", Interpretation(wants_results=True)), ("rank", ModelUnavailable())]


@DB_SETTINGS
@given(
    busy=term_busy_sets(),
    step=st.sampled_from(["interpret", "follow_up", "expand_terms", "rank", "selection"]),
    pick=st.sampled_from(PICKS),
)
async def test_p_u5_1_fail_closed(
    planning_db: Database, busy: BusySet, step: str, pick: tuple[Course, str, Decimal]
) -> None:
    roster = PostgresRosterRepository(planning_db)
    if await roster.snapshot_info("SP27") is None:
        await pg_roster(planning_db, list(COURSES))
    plans = PostgresPlanRepository(planning_db)
    client_id = await pg_client(planning_db)
    plan = await pg_plan(plans, client_id)
    gateway = FakeModelGateway(_failing_say(step))  # type: ignore[arg-type]
    services = PlanningServices.build(plans, roster, RULES, gateway)
    await services.plan.set_busy_blocks(
        client_id, SetBusyBlocksInput(plan_id=plan.id, weekly=busy.weekly, dated=busy.dated)
    )
    before = await plans.get(client_id, plan.id)
    if step == "selection":
        course, combination_id, _ = pick
        with pytest.raises(InvalidSelection):  # a credit value no group allows
            await services.selection.select_course(
                client_id,
                SelectCourseInput(
                    plan_id=plan.id,
                    course_id=course.id,
                    combination_id=combination_id,
                    credits=Decimal(29),
                ),
                deadline=1e12,
            )
    else:
        with pytest.raises(ModelUnavailable):
            await services.conversation.say(
                client_id, SayInput(plan_id=plan.id, message="hello"), deadline=1e12
            )
    assert await plans.get(client_id, plan.id) == before


# ---------------------------------------------------------------- P-U5-2 idempotent selection


@DB_SETTINGS
@given(pick=st.sampled_from(PICKS))
async def test_p_u5_2_selecting_twice_equals_selecting_once(
    planning_db: Database, pick: tuple[Course, str, Decimal]
) -> None:
    course, combination_id, credits = pick
    plans = PostgresPlanRepository(planning_db)
    client_id = await pg_client(planning_db)
    plan = await pg_plan(plans, client_id, target=30)
    # The refresh may or may not call the model; an outage keeps the selection either way.
    gateway = FakeModelGateway([("rank", ModelUnavailable()), ("rank", ModelUnavailable())])
    services = PlanningServices.build(
        plans, InMemoryRosterRepository(list(COURSES)), RULES, gateway
    )
    request = SelectCourseInput(
        plan_id=plan.id, course_id=course.id, combination_id=combination_id, credits=credits
    )
    await services.selection.select_course(client_id, request, deadline=1e12)
    once = await plans.get(client_id, plan.id)
    await services.selection.select_course(client_id, request, deadline=1e12)
    twice = await plans.get(client_id, plan.id)
    assert once is not None and twice is not None
    assert twice.model_dump() == once.model_dump()  # same picks, same version
    assert once.version == plan.version + 1


# ---------------------------------------------------------------- P-U5-3 busy replace


@DB_SETTINGS
@given(first=term_busy_sets(), second=mixed_busy_sets())
async def test_p_u5_3_busy_replace_is_all_or_nothing(
    planning_db: Database, first: BusySet, second: BusySet
) -> None:
    plans = PostgresPlanRepository(planning_db)
    client_id = await pg_client(planning_db)
    plan = await pg_plan(plans, client_id)
    service = PlanService(plans, RULES)
    await service.set_busy_blocks(
        client_id, SetBusyBlocksInput(plan_id=plan.id, weekly=first.weekly, dated=first.dated)
    )
    outside = sum(not within_term(b) for b in second.weekly) + sum(
        not within_term(b) for b in second.dated
    )
    request = SetBusyBlocksInput(plan_id=plan.id, weekly=second.weekly, dated=second.dated)
    if outside:
        with pytest.raises(BusyBlocksOutsideTerm):
            await service.set_busy_blocks(client_id, request)
        expected = first
    else:
        await service.set_busy_blocks(client_id, request)
        expected = second
    stored = await plans.get(client_id, plan.id)
    assert stored is not None and stored.busy == expected


# ---------------------------------------------------------------- P-U5-4 term window (oracle)

_DAY_STARTS = [
    datetime.combine(SP27_WINDOW.first_day + timedelta(days=n), time(0), NEW_YORK)
    for n in range((SP27_WINDOW.last_day - SP27_WINDOW.first_day).days + 1)
]


def _oracle(block: WeeklyBlock | DatedBlock) -> bool:
    """Brute force: does any day of the term intersect the block?"""
    if isinstance(block, DatedBlock):
        return any(block.start < day + timedelta(days=1) and block.end > day for day in _DAY_STARTS)
    first = block.from_date or date.min
    last = block.until_date or date.max
    return any(first <= day.date() <= last for day in _DAY_STARTS)


@given(block=st.one_of(any_weekly_blocks(), edge_dated_blocks()))
def test_p_u5_4_term_window_matches_a_day_by_day_check(block: WeeklyBlock | DatedBlock) -> None:
    assert within_term(block) is _oracle(block)


# ---------------------------------------------------------------- P-U5-5 notes bound

_NOTE = st.text(st.characters(categories=["L", "N", "Zs"]), min_size=1, max_size=600)


@given(notes=st.lists(_NOTE, max_size=14), warnings=st.lists(_NOTE, max_size=14))
def test_p_u5_5_notes_stay_bounded_and_ordered(notes: list[str], warnings: list[str]) -> None:
    merged = merge_notes(notes, warnings)
    assert len(merged) <= MAX_NOTES
    assert all(0 < len(n) <= MAX_NOTE_LENGTH for n in merged)
    assert len({n.casefold() for n in merged}) == len(merged)
    # The kept notes are the ones given, in order, with notes ahead of warnings; only the
    # tenth may be the "N more selected courses" summary.
    given_order = [
        n.strip() if len(n.strip()) <= MAX_NOTE_LENGTH else "One note was too long to show."
        for n in (*notes, *warnings)
    ]
    positions = []
    for note in merged:
        if note.endswith("attention.") and note not in given_order:
            assert note is merged[-1]
            continue
        positions.append(
            next(i for i, g in enumerate(given_order) if g.casefold() == note.casefold())
        )
    assert positions == sorted(positions)


# ---------------------------------------------------------------- P-U5-6 goal guard (in memory)


@given(
    picks=st.lists(st.sampled_from(PICKS), max_size=4, unique_by=lambda p: p[0].id),
    target=st.integers(1, 30),
    limit=st.none()
    | st.sampled_from([Decimal("0.25"), Decimal(1), Decimal(2), Decimal(3), Decimal(4)]),
)
async def test_p_u5_6_an_accepted_goal_always_covers_the_picks(
    picks: list[tuple[Course, str, Decimal]], target: int, limit: Decimal | None
) -> None:
    plans = InMemoryPlanRepository()
    plan = await new_plan(plans, target=30)
    for course, combination_id, credits in picks:
        try:
            plan = apply_selection(plan, course, combination_id, credits, SP27_CALENDAR)
        except Exception:  # noqa: S112 - a pick that clashes with an earlier one is skipped
            continue
    stored = await plans.save(plan, plan.version) if plan.selections else plan
    service = PlanService(plans, RULES)
    request = UpdateGoalInput(
        plan_id=stored.id, target_credits=Decimal(target), per_course_credit_limit=limit
    )
    try:
        await service.update_goal(CLIENT_ID, request)
    except GoalBelowSelections:
        assert await plans.get(CLIENT_ID, stored.id) == stored
        return
    after = await plans.get(CLIENT_ID, stored.id)
    assert after is not None
    assert after.goal.target_credits >= after.selected_credits
    if after.goal.per_course_credit_limit is not None:
        assert all(s.credits <= after.goal.per_course_credit_limit for s in after.selections)
