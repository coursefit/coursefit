"""Property-based tests (business-logic-model.md section 4): PBT-02, 03, 04, 05.

Generators: ``coursefit_contracts.testing.strategies`` and ``coursefit_schedule.testing``
(PBT-07). Profiles, seeds, and replay blobs come from the root conftest.py (PBT-08).
"""

import itertools
from decimal import Decimal

from hypothesis import assume, given
from hypothesis import strategies as st

from coursefit_contracts import Course, Plan, Weekday, WeeklyBlock
from coursefit_contracts.testing import strategies as cs
from coursefit_schedule import (
    SP27_CALENDAR,
    InfeasibleSelection,
    Interval,
    InvalidSelection,
    TermCalendar,
    allowed_credits,
    apply_selection,
    blocked_time,
    check_combination,
    credit_fit,
    enumerate_combinations,
    expand_meetings,
    explain_infeasibility,
    feasible_combinations,
    feasible_options,
    overlaps,
    remaining_credits,
    remove_selection,
)
from coursefit_schedule.blocked import without
from coursefit_schedule.expansion import WEEKDAY_INDEX
from coursefit_schedule.testing import strategies as ss

CAL = SP27_CALENDAR


@given(ss.intervals(), ss.intervals())
def test_overlap_is_symmetric(a: Interval, b: Interval) -> None:  # PBT-03
    assert overlaps(a, b) == overlaps(b, a)
    assert overlaps(a, a)


@given(ss.intervals(), st.data())
def test_back_to_back_never_overlaps_and_any_overlap_is_found(
    a: Interval, data: st.DataObject
) -> None:
    length = int((a.end - a.start).total_seconds() // 60)
    assert not overlaps(a, ss.shifted(a, length))  # touches at the end: back-to-back
    assert not overlaps(a, ss.shifted(a, -length))  # touches at the start
    k = data.draw(st.integers(1, length - 1)) if length > 1 else None
    if k is not None:
        assert overlaps(a, ss.shifted(a, k)) and overlaps(a, ss.shifted(a, -k))


@given(cs.courses(), ss.calendars())
def test_expansion_is_sound(course: Course, calendar: TermCalendar) -> None:  # PBT-03
    for group in course.groups:
        for section in group.sections:
            for occurrence in expand_meetings(section, calendar):
                day = occurrence.start.date()
                assert day not in calendar.no_class_dates
                assert day in calendar.window
                assert not section.is_async
                matching = [
                    m
                    for m in section.meetings
                    if not m.time_tba
                    and m.start_date <= day <= m.end_date
                    and day.weekday() in {WEEKDAY_INDEX[d] for d in m.days}
                    and m.start_time == occurrence.start.time()
                    and m.end_time == occurrence.end.time()
                ]
                assert matching


def _brute_force(course: Course, plan: Plan) -> set[str]:
    blocked = blocked_time(plan, CAL)
    return {c.id for c in enumerate_combinations(course) if check_combination(c, blocked).ok}


@given(cs.courses(), ss.plans_without_selections())
def test_pruned_enumeration_matches_brute_force(course: Course, plan: Plan) -> None:  # PBT-05
    result = feasible_combinations(course, blocked_time(plan, CAL))
    assert {c.id for c in result.combinations} == _brute_force(course, plan)
    assert result.total == len(result.combinations)


@given(cs.courses(), ss.plans_without_selections())
def test_feasible_combinations_are_sound(course: Course, plan: Plan) -> None:  # PBT-03
    blocked = blocked_time(plan, CAL)
    for combo in feasible_combinations(course, blocked).combinations:
        course.check_combination(combo)
        for section in combo.sections:
            for occurrence in expand_meetings(section, CAL):
                assert not any(True for _ in blocked.sources_for(occurrence))
        for a, b in itertools.combinations(combo.sections, 2):
            for x in expand_meetings(a, CAL):
                assert not any(overlaps(x, y) for y in expand_meetings(b, CAL))


@given(cs.courses(), ss.plans_without_selections(), cs.weekly_blocks())
def test_adding_busy_time_never_grows_the_feasible_set(
    course: Course, plan: Plan, extra: WeeklyBlock
) -> None:  # PBT-03 (metamorphic)
    assume(len(plan.busy.weekly) < 100)
    busier = plan.model_copy(
        update={"busy": plan.busy.model_copy(update={"weekly": (*plan.busy.weekly, extra)})}
    )
    before = {c.id for c in feasible_combinations(course, blocked_time(plan, CAL)).combinations}
    after = {c.id for c in feasible_combinations(course, blocked_time(busier, CAL)).combinations}
    assert after <= before


@given(cs.courses())
def test_empty_plan_everything_schedulable_fits(course: Course) -> None:  # PBT-03
    plan = cs.plans().example() if False else None
    from coursefit_contracts.fixtures import EMPTY_PLAN

    blocked = blocked_time(EMPTY_PLAN, CAL)
    assert {c.id for c in feasible_combinations(course, blocked).combinations} == _brute_force(
        course, EMPTY_PLAN
    )
    _ = plan


@given(cs.courses(), cs.credits("0", "30"), st.none() | cs.credits("0.25", "12"))
def test_credit_fit_invariants(course: Course, remaining: Decimal, limit: Decimal | None) -> None:
    for group in course.groups:
        fit = credit_fit(group, remaining, limit)
        cap = remaining if limit is None else min(remaining, limit)
        allowed = allowed_credits(group)
        assert all(group.credits_min <= v <= group.credits_max for v in allowed)
        if fit.fits:
            assert fit.assumed_credits in allowed and fit.assumed_credits is not None
            assert fit.assumed_credits <= cap
            assert not any(fit.assumed_credits < v <= cap for v in allowed)
        else:
            assert all(v > cap for v in allowed)


@given(cs.courses(), ss.plans_without_selections())
def test_apply_then_remove_round_trips_and_is_idempotent(course: Course, plan: Plan) -> None:
    # PBT-02 (inverse pair) and PBT-04 (idempotence)
    options = feasible_options(course, plan, blocked_time(plan, CAL), limit=1)
    assume(options.total > 0)
    combo = options.combinations[0]
    group = course.groups[combo.group_index]
    fit = credit_fit(group, remaining_credits(plan), plan.goal.per_course_credit_limit)
    try:
        selected = apply_selection(plan, course, combo.id, fit.assumed_credits, CAL)
    except (InvalidSelection, InfeasibleSelection) as exc:  # pragma: no cover - must not happen
        raise AssertionError(f"feasible option rejected: {exc}") from exc
    assert apply_selection(selected, course, combo.id, fit.assumed_credits, CAL) == selected
    assert remove_selection(selected, course.id) == plan
    assert Decimal(0) <= remaining_credits(selected) <= plan.goal.target_credits


@given(ss.course_lists(max_size=3), ss.plans_without_selections())
def test_explanation_counts_are_exact(courses: list[Course], plan: Plan) -> None:  # PBT-03
    blocked = blocked_time(plan, CAL)
    blocked_now = [c for c in courses if feasible_options(c, plan, blocked).total == 0]
    result = explain_infeasibility(courses, plan, CAL)
    assert result  # never empty
    for item in result:
        if "would fit if you relaxed" not in item.description:
            continue
        if item.source in ("busy_blocks", "constraint"):
            key = next(
                k
                for k in blocked.keys()
                if (item.constraint_id is not None and k == f"constraint:{item.constraint_id}")
                or (item.constraint_id is None and blocked.source(k).label in item.description)
                or (k == "dated" and "one-off" in item.description)
            )
            relaxed = without(blocked, key)
            opened = sum(1 for c in blocked_now if feasible_options(c, plan, relaxed).total > 0)
            assert opened == item.affected_course_count


@given(st.sampled_from(list(Weekday)))
def test_weekday_index_matches_python(day: Weekday) -> None:
    assert list(Weekday).index(day) == WEEKDAY_INDEX[day]
