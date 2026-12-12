"""Blocked time: constraints, selections, and the index (BR-EX-6, BR-EX-7, BR-CN-1 to BR-CN-3)."""

from coursefit_contracts import Course, SectionCombination
from coursefit_contracts.fixtures import (
    BACK_TO_BACK_A,
    BUSY_PLAN,
    LECTURE_WITH_LAB,
    PLAN_WITH_SELECTION,
)
from coursefit_schedule import SP27_CALENDAR, SourceKind, blocked_time, check_combination
from coursefit_schedule.blocked import without
from coursefit_schedule.combinations import enumerate_combinations
from coursefit_schedule.testing.builders import plan_with

CAL = SP27_CALENDAR


def combo_of(course: Course, index: int = 0) -> SectionCombination:
    return list(enumerate_combinations(course))[index]


def test_selection_meetings_block_time_unless_ignored() -> None:
    blocked = blocked_time(PLAN_WITH_SELECTION, CAL)
    assert any(b.source.kind is SourceKind.SELECTION for b in blocked.intervals)
    ignored = blocked_time(PLAN_WITH_SELECTION, CAL, ignore_course=LECTURE_WITH_LAB.id)
    assert not any(b.source.kind is SourceKind.SELECTION for b in ignored.intervals)


def test_no_class_before_and_after() -> None:
    combo = combo_of(BACK_TO_BACK_A)  # MWF 10:10-11:00
    before = plan_with(constraints=[{"kind": "no_class_before", "time": "10:30"}])
    assert not check_combination(combo, blocked_time(before, CAL)).ok
    after = plan_with(constraints=[{"kind": "no_class_after", "time": "10:59", "days": ["TU"]}])
    assert check_combination(combo, blocked_time(after, CAL)).ok  # Tuesday only
    after_mwf = plan_with(constraints=[{"kind": "no_class_after", "time": "10:59"}])
    assert not check_combination(combo, blocked_time(after_mwf, CAL)).ok
    boundary = plan_with(constraints=[{"kind": "no_class_before", "time": "10:10"}])
    assert check_combination(combo, blocked_time(boundary, CAL)).ok


def test_exclude_course() -> None:
    plan = plan_with(constraints=[{"kind": "exclude_course", "course_id": BACK_TO_BACK_A.id}])
    fit = check_combination(combo_of(BACK_TO_BACK_A), blocked_time(plan, CAL))
    assert not fit.ok and fit.excluded_by is not None


def test_blocked_time_constraint_blocks_weekly() -> None:
    plan = plan_with(
        constraints=[{"kind": "blocked_time", "days": ["MO"], "start": "10:00", "end": "10:30"}]
    )
    fit = check_combination(combo_of(BACK_TO_BACK_A), blocked_time(plan, CAL))
    assert not fit.ok
    assert {c.source.kind for c in fit.conflicts} == {SourceKind.CONSTRAINT}


def test_keys_order_and_without() -> None:
    blocked = blocked_time(BUSY_PLAN, CAL)
    keys = blocked.keys()
    assert keys[0].startswith("weekly:") and "dated" in keys
    assert keys.index("dated") < next(i for i, k in enumerate(keys) if k.startswith("constraint:"))
    reduced = without(blocked, "dated")
    assert "dated" not in reduced.keys()
    assert len(reduced.intervals) == len(blocked.intervals) - len(BUSY_PLAN.busy.dated)
