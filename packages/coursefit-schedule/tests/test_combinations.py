"""Combinations and feasibility (BR-CB-1 to BR-CB-5, BR-EX-4, BR-EX-5)."""

from coursefit_contracts.fixtures import (
    ASYNC_ONLY,
    BACK_TO_BACK_A,
    EMPTY_PLAN,
    LECTURE_WITH_LAB,
    MULTI_GROUP,
    TBA_SECTION,
)
from coursefit_schedule import (
    SP27_CALENDAR,
    blocked_time,
    check_combination,
    enumerate_combinations,
    feasible_combinations,
)
from coursefit_schedule.testing.builders import plan_with, weekly

CAL = SP27_CALENDAR
EMPTY = blocked_time(EMPTY_PLAN, CAL)


def test_enumeration_one_section_per_required_component() -> None:
    combos = list(enumerate_combinations(LECTURE_WITH_LAB))
    assert [c.id for c in combos] == ["90101+90102", "90101+90103", "90101+90104"]
    assert all({s.component for s in c.sections} == {"LEC", "LAB"} for c in combos)
    multi = list(enumerate_combinations(MULTI_GROUP))
    assert {c.group_index for c in multi} == {0, 1}


def test_tba_combination_is_listed_but_not_feasible() -> None:
    combo = next(enumerate_combinations(TBA_SECTION))
    fit = check_combination(combo, EMPTY)
    assert not fit.ok and fit.tba_sections == (90901,)
    assert feasible_combinations(TBA_SECTION, EMPTY).total == 0


def test_async_never_conflicts() -> None:
    plan = plan_with(weekly=[weekly("MO", "09:00", "11:00"), weekly("WE", "09:00", "11:00")])
    assert feasible_combinations(ASYNC_ONLY, blocked_time(plan, CAL)).total == 1


def test_lab_conflict_prunes_only_that_lab() -> None:
    plan = plan_with(weekly=[weekly("FR", "10:00", "12:00")])
    result = feasible_combinations(LECTURE_WITH_LAB, blocked_time(plan, CAL))
    assert [c.id for c in result.combinations] == ["90101+90102", "90101+90103"]
    fit = check_combination(
        list(enumerate_combinations(LECTURE_WITH_LAB))[2], blocked_time(plan, CAL)
    )
    assert not fit.ok and fit.conflicts[0].class_number == 90104
    assert fit.conflicts[0].source.label == "Fri 10:00–12:00"


def test_every_lab_conflicting_means_no_option() -> None:
    plan = plan_with(
        weekly=[
            weekly("MO", "12:00", "15:00"),
            weekly("WE", "14:00", "17:00"),
            weekly("FR", "10:00", "12:30"),
        ]
    )
    assert feasible_combinations(LECTURE_WITH_LAB, blocked_time(plan, CAL)).total == 0


def test_cap_keeps_full_total_and_order() -> None:
    result = feasible_combinations(LECTURE_WITH_LAB, EMPTY, limit=1)
    assert result.total == 3 and len(result.combinations) == 1
    # Mon lab (90102) sorts before Wed and Fri labs? First meeting is the TR lecture for all,
    # so order falls back to class numbers.
    assert result.combinations[0].id == "90101+90102"


def test_order_earliest_weekly_start_first_async_last() -> None:
    result = feasible_combinations(MULTI_GROUP, EMPTY)
    assert [c.id for c in result.combinations] == ["91302", "91301"] or [
        c.id for c in result.combinations
    ] == ["91301", "91302"]
    # Both start Tuesday; 13:00 (91301) is earlier than 16:00 (91302).
    assert result.combinations[0].id == "91301"


def test_excluded_course_has_no_options() -> None:
    plan = plan_with(constraints=[{"kind": "exclude_course", "course_id": BACK_TO_BACK_A.id}])
    assert feasible_combinations(BACK_TO_BACK_A, blocked_time(plan, CAL)).total == 0
