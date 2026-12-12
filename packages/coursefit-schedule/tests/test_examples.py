"""The 15 required example cases (business-logic-model.md section 3; NFR-4.4; stories; S1-S9)."""

from datetime import date
from decimal import Decimal

import pytest

from coursefit_contracts import BusySet, Course, Plan
from coursefit_contracts.fixtures import (
    ASYNC_ONLY,
    BACK_TO_BACK_A,
    BACK_TO_BACK_B,
    COURSES,
    EMPTY_PLAN,
    LECTURE_WITH_LAB,
    MULTI_GROUP,
    ONE_MINUTE_OVERLAP,
    PARTIAL_TERM,
    PLAN_WITH_SELECTION,
    TBA_SECTION,
    VARIABLE_CREDIT,
)
from coursefit_schedule import (
    SP27_CALENDAR,
    InvalidSelection,
    SelectionNotFound,
    apply_selection,
    blocked_time,
    enumerate_combinations,
    expand_busy,
    explain_infeasibility,
    feasible_options,
    remaining_credits,
    remove_selection,
    selection_conflicts,
)
from coursefit_schedule.combinations import FeasibleSet, is_tba
from coursefit_schedule.testing.builders import dated, plan_with, weekly

CAL = SP27_CALENDAR
D = Decimal


def options(course: Course, plan: Plan) -> FeasibleSet:
    return feasible_options(course, plan, blocked_time(plan, CAL))


def test_01_empty_calendar_every_schedulable_course_fits() -> None:  # US-2.2, S2
    for course in COURSES:
        expected = 0 if any(is_tba(s) for g in course.groups for s in g.sections) else 1
        assert (options(course, EMPTY_PLAN).total > 0) == bool(expected), course.id


def test_02_same_selection_retried() -> None:  # US-5.2
    once = apply_selection(EMPTY_PLAN, LECTURE_WITH_LAB, "90101+90103", None, CAL)
    assert apply_selection(once, LECTURE_WITH_LAB, "90101+90103", None, CAL) == once
    assert remaining_credits(once) == D(11)


def test_03_lecture_fits_but_every_lab_conflicts() -> None:  # US-4.1, S3
    plan = plan_with(
        weekly=[
            weekly("MO", "12:00", "15:00"),
            weekly("WE", "14:00", "17:00"),
            weekly("FR", "10:00", "12:30"),
        ]
    )
    lecture_only = plan_with(plan, weekly=plan.busy.model_dump(mode="json")["weekly"])
    assert options(LECTURE_WITH_LAB, lecture_only).total == 0


def test_04_back_to_back_fits() -> None:  # US-4.1
    plan = apply_selection(EMPTY_PLAN, BACK_TO_BACK_A, "91001", None, CAL)
    assert options(BACK_TO_BACK_B, plan).total == 1


def test_05_one_minute_overlap_conflicts() -> None:  # US-4.1
    plan = apply_selection(EMPTY_PLAN, BACK_TO_BACK_B, "91101", None, CAL)
    assert options(ONE_MINUTE_OVERLAP, plan).total == 0


def test_06_partial_term_section_has_ended() -> None:  # FR-5.3
    plan = plan_with(
        weekly=[
            weekly("TU", "15:00", "17:00", from_date="2027-03-29"),
            weekly("TH", "15:00", "17:00", from_date="2027-03-29"),
        ]
    )
    assert options(PARTIAL_TERM, plan).total == 1


def test_07_async_ignores_listed_meeting() -> None:  # FR-5.4
    plan = plan_with(weekly=[weekly("MO", "09:00", "11:00"), weekly("WE", "09:00", "11:00")])
    assert options(ASYNC_ONLY, plan).total == 1


def test_08_tba_is_not_feasible() -> None:  # FR-5.2, FD Q3
    assert options(TBA_SECTION, EMPTY_PLAN).total == 0
    assert len(list(enumerate_combinations(TBA_SECTION))) == 1  # still listed


def test_09_spring_break_trip_does_not_block_classes() -> None:  # FD Q2
    trip = plan_with(dated=[dated("2027-03-27T00:00", "2027-04-04T23:59")])
    assert all(options(c, trip).total > 0 for c in COURSES if c is not TBA_SECTION)
    week_before = plan_with(dated=[dated("2027-03-20T00:00", "2027-03-26T23:59")])
    assert options(LECTURE_WITH_LAB, week_before).total == 0


def test_10_daylight_saving_keeps_wall_clock() -> None:  # BR-CAL-1
    plan = plan_with(weekly=[weekly("TU", "10:00", "10:30")])
    occurrences = [
        b.interval
        for b in expand_busy(plan.busy, CAL)
        if b.interval.start.date() in (date(2027, 3, 9), date(2027, 3, 16))
    ]
    assert [o.start.hour for o in occurrences] == [10, 10]
    assert options(LECTURE_WITH_LAB, plan).total == 0  # TR 10:10 lecture clashes every week


def test_11_variable_credit() -> None:  # US-5.3, S9
    plan = plan_with(target=3)
    blocked = blocked_time(plan, CAL)
    assert feasible_options(VARIABLE_CREDIT, plan, blocked).total == 1
    chosen = apply_selection(plan, VARIABLE_CREDIT, "90201", D(2), CAL)
    assert remaining_credits(chosen) == D(1)
    for bad in (D(5), D("0.5")):
        with pytest.raises(InvalidSelection):
            apply_selection(plan, VARIABLE_CREDIT, "90201", bad, CAL)


def test_12_remove_frees_credits_and_meetings() -> None:  # US-5.4
    removed = remove_selection(PLAN_WITH_SELECTION, LECTURE_WITH_LAB.id)
    assert remaining_credits(removed) == remaining_credits(PLAN_WITH_SELECTION) + 4
    assert not any(b.source.kind.value == "selection" for b in blocked_time(removed, CAL).intervals)
    with pytest.raises(SelectionNotFound):
        remove_selection(removed, LECTURE_WITH_LAB.id)


def test_13_second_selection_changes_what_fits() -> None:  # S5
    assert options(ONE_MINUTE_OVERLAP, EMPTY_PLAN).total == 1
    plan = apply_selection(EMPTY_PLAN, BACK_TO_BACK_B, "91101", None, CAL)
    assert options(ONE_MINUTE_OVERLAP, plan).total == 0


def test_14_nothing_fits_names_the_block() -> None:  # US-4.6, S6
    plan = plan_with(weekly=[weekly("TU", "12:00", "18:00"), weekly("TH", "12:00", "18:00")])
    assert options(MULTI_GROUP, plan).total == 0
    result = explain_infeasibility([MULTI_GROUP], plan, CAL)
    assert "Tue/Thu 12:00–18:00" in result[0].description
    assert result[0].affected_course_count == 1


def test_15_constraint_after_selection_is_reported() -> None:  # FD Q4
    plan = apply_selection(EMPTY_PLAN, BACK_TO_BACK_A, "91001", None, CAL)
    later = plan_with(plan, constraints=[{"kind": "no_class_before", "time": "11:00"}])
    assert len(later.selections) == 1
    assert [c.course_id for c in selection_conflicts(later, CAL)] == [BACK_TO_BACK_A.id]


def test_plan_builder_keeps_u0_types() -> None:
    assert isinstance(
        plan_with(dated=[dated("2027-03-05T13:00", "2027-03-05T14:00")]).busy, BusySet
    )
