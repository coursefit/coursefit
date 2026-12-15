"""Hypothesis strategies for every public U0 model (PBT-07).

They generate valid values only: every business rule holds. Other units reuse them by
depending on ``coursefit-contracts[testing]``::

    from coursefit_contracts.testing import strategies as cs

    @given(cs.courses())
    def test_something(course): ...
"""

from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any

from hypothesis import strategies as st

from coursefit_contracts.busy import BusySet, DatedBlock, WeeklyBlock
from coursefit_contracts.course import Course, Meeting, Section, SectionCombination, SectionGroup
from coursefit_contracts.errors import ErrorCode, ToolError
from coursefit_contracts.planning import (
    Assumption,
    AssumptionOverride,
    BlockedTimeConstraint,
    ExcludeCourseConstraint,
    Goal,
    InterviewAnswer,
    InterviewState,
    NoClassAfterConstraint,
    NoClassBeforeConstraint,
    PendingQuestion,
    Plan,
    PreferenceItem,
    Preferences,
    Selection,
)
from coursefit_contracts.tools.inputs import (
    EndPlanInput,
    GetPlanInput,
    GetRecommendationsInput,
    ListPlansInput,
    ListRequirementsInput,
    ListSectionOptionsInput,
    RemoveCourseInput,
    SayInput,
    SelectCourseInput,
    SetBusyBlocksInput,
    StartPlanInput,
    UpdateGoalInput,
)
from coursefit_contracts.tools.outputs import (
    AckTurn,
    BlockingConstraint,
    BusyBlocksSummary,
    ConflictTurn,
    EndPlanResult,
    PlanDetail,
    PlanListItem,
    PlanSummary,
    QuestionTurn,
    Recommendation,
    RequirementSummary,
    ResultsTurn,
    SelectionResult,
)
from coursefit_contracts.values import SP27_WINDOW, CourseKey, Weekday

# ---------------------------------------------------------------- primitives
_TEXT_ALPHABET = st.characters(
    codec="utf-8",
    exclude_categories=("Cc", "Cs"),  # no control characters or surrogates (BR-GEN-4)
)


def text(max_size: int = 60, min_size: int = 1) -> st.SearchStrategy[str]:
    """Non-blank text without control characters, already trimmed and collapsed."""
    return (
        st.text(_TEXT_ALPHABET, min_size=min_size, max_size=max_size)
        .map(lambda s: " ".join(s.split()))
        .filter(lambda s: len(s) >= min_size)
    )


def credits(low: str = "0", high: str = "30") -> st.SearchStrategy[Decimal]:
    """Multiples of 0.25 within [low, high] (BR-CR-1)."""
    lo, hi = int(Decimal(low) * 4), int(Decimal(high) * 4)
    return st.integers(lo, hi).map(lambda q: Decimal(q) / 4)


def course_ids() -> st.SearchStrategy[str]:
    return st.builds(lambda c, o: f"{c}-{o}", st.integers(1, 9_999_999_999), st.integers(1, 999))


def requirement_ids() -> st.SearchStrategy[str]:
    return st.from_regex(r"[a-z0-9][a-z0-9._-]{0,30}", fullmatch=True)


def weekdays_sets(min_size: int = 0) -> st.SearchStrategy[tuple[Weekday, ...]]:
    return st.lists(st.sampled_from(list(Weekday)), min_size=min_size, max_size=7).map(tuple)


def local_time_ranges() -> st.SearchStrategy[tuple[time, time]]:
    """A (start, end) pair of naive minute-precision times with start < end."""
    return (
        st.tuples(st.integers(0, 23 * 60 + 58), st.integers(1, 12 * 60))
        .map(lambda t: (t[0], min(t[0] + t[1], 23 * 60 + 59)))
        .map(lambda t: (time(t[0] // 60, t[0] % 60), time(t[1] // 60, t[1] % 60)))
    )


def term_dates() -> st.SearchStrategy[date]:
    return st.dates(SP27_WINDOW.first_day, SP27_WINDOW.last_day)


def date_ranges() -> st.SearchStrategy[tuple[date, date]]:
    return st.tuples(term_dates(), term_dates()).map(lambda d: (min(d), max(d)))


def aware_datetimes() -> st.SearchStrategy[datetime]:
    return st.datetimes(
        min_value=datetime(2026, 1, 1), max_value=datetime(2027, 12, 31), timezones=st.just(UTC)
    )


def course_keys() -> st.SearchStrategy[CourseKey]:
    return st.builds(
        CourseKey,
        subject=st.from_regex(r"[A-Z]{2,8}", fullmatch=True),
        catalog_number=st.from_regex(r"[0-9]{4}[A-Z]?", fullmatch=True),
    )


# ---------------------------------------------------------------- course models
@st.composite
def meetings(draw: st.DrawFn, within: tuple[date, date] | None = None) -> Meeting:
    first, last = within or draw(date_ranges())
    start_date = draw(st.dates(first, last))
    end_date = draw(st.dates(start_date, last))
    if draw(st.integers(0, 9)) == 0:  # about 1 in 10 meetings is TBA
        return Meeting(time_tba=True, start_date=start_date, end_date=end_date)
    start, end = draw(local_time_ranges())
    return Meeting(
        days=draw(weekdays_sets(min_size=1)),
        start_time=start,
        end_time=end,
        start_date=start_date,
        end_date=end_date,
    )


@st.composite
def sections(draw: st.DrawFn, class_number: int, component: str) -> Section:
    first, last = draw(date_ranges())
    is_async = draw(st.integers(0, 9)) == 0
    min_meetings = 0 if is_async else 1
    return Section(
        class_number=class_number,
        component=component,
        section_code=draw(st.from_regex(r"[0-9A-Z]{1,4}", fullmatch=True)),
        is_async=is_async,
        instruction_mode=draw(st.none() | st.sampled_from(["In Person", "Hybrid"])),
        start_date=first,
        end_date=last,
        meetings=tuple(
            draw(st.lists(meetings(within=(first, last)), min_size=min_meetings, max_size=3))
        ),
    )


_COMPONENTS = ["LEC", "DIS", "LAB", "SEM", "IND"]


@st.composite
def section_groups(draw: st.DrawFn, index: int, class_numbers: list[int]) -> SectionGroup:
    """A group whose sections consume class numbers from ``class_numbers``."""
    required = draw(st.lists(st.sampled_from(_COMPONENTS), min_size=1, max_size=3, unique=True))
    group_sections: list[Section] = []
    for component in required:
        for _ in range(draw(st.integers(1, 3))):
            group_sections.append(draw(sections(class_numbers.pop(), component)))
    low = draw(credits("0", "8"))
    high = draw(credits(str(low), "12"))
    return SectionGroup(
        index=index,
        credits_min=low,
        credits_max=high,
        required_components=tuple(required),
        session_code=draw(st.sampled_from(["1", "7W1", "7W2", "PR1"])),
        sections=tuple(group_sections),
    )


@st.composite
def courses(draw: st.DrawFn) -> Course:
    group_count = draw(st.integers(1, 3))
    class_numbers = draw(st.lists(st.integers(1, 999_999), min_size=27, max_size=27, unique=True))
    subject = draw(st.from_regex(r"[A-Z]{2,8}", fullmatch=True))
    number = draw(st.from_regex(r"[0-9]{4}[A-Z]?", fullmatch=True))
    own = CourseKey(subject=subject, catalog_number=number)
    return Course(
        id=draw(course_ids()),
        subject=subject,
        catalog_number=number,
        cross_listings=tuple(
            draw(st.lists(course_keys().filter(lambda k: k != own), max_size=3, unique=True))
        ),
        title=draw(text(80)),
        description=draw(text(300, min_size=0)),
        groups=tuple(draw(section_groups(i, class_numbers)) for i in range(group_count)),
        prerequisite_text=draw(st.none() | text(120)),
        restriction_text=draw(st.none() | text(120)),
    )


@st.composite
def combinations_for(draw: st.DrawFn, course: Course) -> SectionCombination:
    """A valid combination for ``course``: one section per required component of a group."""
    group = draw(st.sampled_from(course.groups))
    chosen = [
        draw(st.sampled_from([s for s in group.sections if s.component == component]))
        for component in group.required_components
    ]
    return SectionCombination.build(course.id, group.index, chosen)


@st.composite
def section_combinations(draw: st.DrawFn) -> SectionCombination:
    return draw(combinations_for(draw(courses())))


# ---------------------------------------------------------------- busy time
@st.composite
def weekly_blocks(draw: st.DrawFn) -> WeeklyBlock:
    start, end = draw(local_time_ranges())
    dates = draw(st.none() | date_ranges())
    return WeeklyBlock(
        day=draw(st.sampled_from(list(Weekday))),
        start=start,
        end=end,
        from_date=dates[0] if dates else None,
        until_date=dates[1] if dates else None,
    )


_OFFSETS = st.sampled_from([None, -5, -4, 0, 1, 9])


@st.composite
def dated_blocks(draw: st.DrawFn) -> DatedBlock:
    """Naive or offset datetimes inside the term (the model converts to New York)."""
    day = draw(term_dates())
    start = datetime.combine(day, time(0)) + timedelta(minutes=draw(st.integers(0, 22 * 60)))
    end = start + timedelta(minutes=draw(st.integers(1, 180)))
    offset = draw(_OFFSETS)
    if offset is not None:
        tz = timezone(timedelta(hours=offset))
        start, end = start.replace(tzinfo=tz), end.replace(tzinfo=tz)
    return DatedBlock(start=start, end=end)


def busy_sets() -> st.SearchStrategy[BusySet]:
    return st.builds(
        BusySet,
        weekly=st.lists(weekly_blocks(), max_size=6).map(tuple),
        dated=st.lists(dated_blocks(), max_size=6).map(tuple),
    )


# ---------------------------------------------------------------- planning
def goals() -> st.SearchStrategy[Goal]:
    return st.builds(
        Goal,
        target_credits=credits("1", "30"),
        per_course_credit_limit=st.none() | credits("0.25", "12"),
        requirement_id=st.none() | requirement_ids(),
    )


def _constraint_common() -> dict[str, Any]:
    return {"id": st.uuids(version=4), "source_text": text(100), "interpretation": text(100)}


@st.composite
def blocked_time_constraints(draw: st.DrawFn) -> BlockedTimeConstraint:
    start, end = draw(local_time_ranges())
    return draw(
        st.builds(
            BlockedTimeConstraint,
            days=weekdays_sets(min_size=1),
            start=st.just(start),
            end=st.just(end),
            **_constraint_common(),
        )
    )


def constraints() -> st.SearchStrategy[Any]:
    times = local_time_ranges().map(lambda r: r[0])
    return st.one_of(
        blocked_time_constraints(),
        st.builds(
            NoClassBeforeConstraint, time=times, days=weekdays_sets(), **_constraint_common()
        ),
        st.builds(NoClassAfterConstraint, time=times, days=weekdays_sets(), **_constraint_common()),
        st.builds(ExcludeCourseConstraint, course_id=course_ids(), **_constraint_common()),
    )


def preference_items() -> st.SearchStrategy[PreferenceItem]:
    return st.builds(PreferenceItem, text=text(80), source=st.sampled_from(["student", "model"]))


def preferences() -> st.SearchStrategy[Preferences]:
    items = st.lists(text(80), max_size=5).map(tuple)
    return st.builds(
        Preferences,
        interests=items,
        learning_objectives=items,
        career_goals=items,
        time_of_day=st.sampled_from(["morning", "afternoon", "evening", "none"]),
        avoid_days=weekdays_sets(),
        must_haves=st.lists(preference_items(), max_size=4).map(tuple),
        inferred=st.lists(preference_items(), max_size=4).map(tuple),
    )


def assumption_keys() -> st.SearchStrategy[str]:
    return st.from_regex(r"[a-z][a-z0-9_]{0,20}", fullmatch=True)


def assumptions() -> st.SearchStrategy[Assumption]:
    return st.builds(
        Assumption,
        key=assumption_keys(),
        statement=text(120),
        course_id=st.none() | course_ids(),
        requirement_id=st.none() | requirement_ids(),
        overridable=st.booleans(),
    )


@st.composite
def selections(draw: st.DrawFn) -> Selection:
    combination = draw(section_combinations())
    return Selection(
        course_id=combination.course_id, combination=combination, credits=draw(credits("0", "8"))
    )


def pending_questions() -> st.SearchStrategy[PendingQuestion]:
    return st.builds(PendingQuestion, question=text(120), why_it_matters=text(120))


def interview_states() -> st.SearchStrategy[InterviewState]:
    return st.builds(
        InterviewState,
        answers=st.lists(
            st.builds(InterviewAnswer, question=text(80), answer=text(200)), max_size=4
        ).map(tuple),
        pending_question=st.none() | pending_questions(),
        questions_asked=st.integers(0, 10),
    )


@st.composite
def plans(draw: st.DrawFn) -> Plan:
    created = draw(aware_datetimes())
    picked = draw(st.lists(selections(), max_size=3, unique_by=lambda s: s.course_id))
    return Plan(
        id=draw(st.uuids(version=4)),
        client_id=draw(st.uuids(version=4)),
        version=draw(st.integers(0, 1000)),
        goal=draw(goals()),
        busy=draw(busy_sets()),
        constraints=tuple(draw(st.lists(constraints(), max_size=4, unique_by=lambda c: c.id))),
        preferences=draw(preferences()),
        assumption_overrides=tuple(
            draw(
                st.lists(
                    st.builds(AssumptionOverride, key=assumption_keys(), holds=st.booleans()),
                    max_size=3,
                    unique_by=lambda o: o.key,
                )
            )
        ),
        interview=draw(interview_states()),
        selections=tuple(picked),
        created_at=created,
        last_activity=created + timedelta(minutes=draw(st.integers(0, 60 * 24 * 30))),
    )


# ---------------------------------------------------------------- tool I/O
def tool_errors() -> st.SearchStrategy[ToolError]:
    return st.builds(ToolError, code=st.sampled_from(list(ErrorCode)), message=text(120))


def requirement_summaries() -> st.SearchStrategy[RequirementSummary]:
    return st.builds(
        RequirementSummary,
        id=requirement_ids(),
        program=text(60),
        category=text(60),
        catalog_year=st.just("2026-27"),
        source_url=st.from_regex(r"https://courses\.cornell\.edu/[a-z0-9/-]{1,30}", fullmatch=True),
    )


def plan_summaries() -> st.SearchStrategy[PlanSummary]:
    return st.builds(
        PlanSummary,
        plan_id=st.uuids(version=4),
        version=st.integers(0, 1000),
        term=st.just("SP27"),
        goal=goals(),
        selected_credits=credits(),
        remaining_credits=credits(),
        weekly_block_count=st.integers(0, 100),
        dated_block_count=st.integers(0, 300),
        constraint_count=st.integers(0, 20),
        selection_count=st.integers(0, 10),
    )


@st.composite
def busy_blocks_summaries(draw: st.DrawFn) -> BusyBlocksSummary:
    active = draw(st.none() | date_ranges())
    return BusyBlocksSummary(
        weekly_count=draw(st.integers(0, 100)),
        dated_count=draw(st.integers(0, 300)),
        active_from=active[0] if active else None,
        active_until=active[1] if active else None,
    )


def plan_list_items() -> st.SearchStrategy[PlanListItem]:
    return st.builds(
        PlanListItem,
        plan_id=st.uuids(version=4),
        term=st.just("SP27"),
        requirement_id=st.none() | requirement_ids(),
        selection_count=st.integers(0, 10),
        last_activity=aware_datetimes(),
    )


@st.composite
def plan_details(draw: st.DrawFn) -> PlanDetail:
    return PlanDetail(
        summary=draw(plan_summaries()),
        constraints=tuple(draw(st.lists(constraints(), max_size=3))),
        preferences=draw(preferences()),
        selections=tuple(draw(st.lists(selections(), max_size=2))),
        pending_question=draw(st.none() | pending_questions()),
    )


@st.composite
def recommendations(draw: st.DrawFn) -> Recommendation:
    course = draw(courses())
    combination = draw(combinations_for(course))
    group = course.groups[combination.group_index]
    assumed = draw(credits(str(group.credits_min), str(group.credits_max)))
    return Recommendation(
        course_id=course.id,
        subject=course.subject,
        number=course.catalog_number,
        title=course.title,
        credits_min=group.credits_min,
        credits_max=group.credits_max,
        assumed_credits=assumed,
        recommended_combination=combination,
        other_feasible_count=draw(st.integers(0, 50)),
        matched_requirement=draw(st.none() | requirement_summaries()),
        explanation=draw(text(200)),
        evidence_quotes=tuple(draw(st.lists(text(100), max_size=3))),
        tradeoffs=tuple(draw(st.lists(text(100), max_size=3))),
        assumptions=tuple(draw(st.lists(assumptions(), max_size=2))),
        prerequisite_text=course.prerequisite_text,
        restriction_text=course.restriction_text,
        is_async=any(s.is_async for s in combination.sections),
    )


def blocking_constraints() -> st.SearchStrategy[BlockingConstraint]:
    return st.builds(
        BlockingConstraint,
        source=st.sampled_from(
            ["busy_blocks", "constraint", "credits", "requirement", "selections"]
        ),
        constraint_id=st.none() | st.uuids(version=4),
        description=text(120),
        affected_course_count=st.integers(0, 500),
    )


def turn_results() -> st.SearchStrategy[Any]:
    notes = st.lists(text(80), max_size=3).map(tuple)
    return st.one_of(
        st.builds(
            QuestionTurn,
            question=text(120),
            why_it_matters=text(120),
            questions_asked=st.integers(0, 10),
            interpretation_notes=notes,
        ),
        st.builds(
            ResultsTurn,
            recommendations=st.lists(recommendations(), max_size=2).map(tuple),
            interpretation_notes=notes,
            can_refine=st.booleans(),
        ),
        st.builds(
            ConflictTurn,
            blocking_constraints=st.lists(blocking_constraints(), min_size=1, max_size=3).map(
                tuple
            ),
            suggestions=notes,
        ),
        st.builds(AckTurn, interpretation_notes=notes),
    )


def selection_results() -> st.SearchStrategy[SelectionResult]:
    return st.builds(SelectionResult, plan=plan_summaries(), turn=turn_results())


@st.composite
def update_goal_inputs(draw: st.DrawFn) -> UpdateGoalInput:
    fields: dict[str, Any] = {}
    if draw(st.booleans()):
        fields["target_credits"] = draw(credits("1", "30"))
    if draw(st.booleans()):
        fields["per_course_credit_limit"] = draw(st.none() | credits("0.25", "12"))
    if draw(st.booleans()) or not fields:
        fields["requirement_id"] = draw(st.none() | requirement_ids())
    return UpdateGoalInput(plan_id=draw(st.uuids(version=4)), **fields)


@st.composite
def select_course_inputs(draw: st.DrawFn) -> SelectCourseInput:
    combination = draw(section_combinations())
    return SelectCourseInput(
        plan_id=draw(st.uuids(version=4)),
        course_id=combination.course_id,
        combination_id=combination.id,
        credits=draw(st.none() | credits("0", "8")),
    )


def tool_inputs() -> st.SearchStrategy[Any]:
    """Any of the 12 tool input models."""
    plan_ids = st.uuids(version=4)
    return st.one_of(
        st.builds(ListRequirementsInput),
        st.builds(
            StartPlanInput,
            term=st.just("SP27"),
            target_credits=credits("1", "30"),
            per_course_credit_limit=st.none() | credits("0.25", "12"),
            requirement_id=st.none() | requirement_ids(),
        ),
        update_goal_inputs(),
        st.builds(
            SetBusyBlocksInput,
            plan_id=plan_ids,
            weekly=st.lists(weekly_blocks(), max_size=5).map(tuple),
            dated=st.lists(dated_blocks(), max_size=5).map(tuple),
        ),
        st.builds(SayInput, plan_id=plan_ids, message=text(300)),
        st.builds(GetRecommendationsInput, plan_id=plan_ids),
        st.builds(ListSectionOptionsInput, plan_id=plan_ids, course_id=course_ids()),
        select_course_inputs(),
        st.builds(RemoveCourseInput, plan_id=plan_ids, course_id=course_ids()),
        st.builds(ListPlansInput),
        st.builds(GetPlanInput, plan_id=plan_ids),
        st.builds(EndPlanInput, plan_id=plan_ids),
    )


def end_plan_results() -> st.SearchStrategy[EndPlanResult]:
    return st.builds(EndPlanResult)
