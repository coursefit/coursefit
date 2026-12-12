"""Explaining infeasibility (BR-IF-1 to BR-IF-6; US-4.6)."""

from coursefit_contracts.fixtures import EMPTY_PLAN, LECTURE_WITH_LAB, MULTI_GROUP, TBA_SECTION
from coursefit_schedule import SP27_CALENDAR, explain_infeasibility
from coursefit_schedule.testing.builders import plan_with, weekly

CAL = SP27_CALENDAR


def test_names_the_single_blocking_block() -> None:
    plan = plan_with(weekly=[weekly("TU", "12:00", "18:00"), weekly("TH", "12:00", "18:00")])
    result = explain_infeasibility([MULTI_GROUP], plan, CAL)  # both sections meet Tue afternoon
    assert result[0].source == "busy_blocks"
    assert result[0].affected_course_count == 1
    assert "Tue/Thu 12:00–18:00" in result[0].description


def test_credits_source() -> None:
    plan = plan_with(target=2)
    result = explain_infeasibility([LECTURE_WITH_LAB], plan, CAL)
    assert result[0].source == "credits"


def test_constraint_source_carries_id() -> None:
    plan = plan_with(constraints=[{"kind": "no_class_before", "time": "11:00"}])
    result = explain_infeasibility([LECTURE_WITH_LAB], plan, CAL)
    assert result[0].source == "constraint" and result[0].constraint_id == plan.constraints[0].id


def test_never_empty() -> None:
    assert explain_infeasibility([], EMPTY_PLAN, CAL)[0].source == "requirement"
    tba = explain_infeasibility([TBA_SECTION], EMPTY_PLAN, CAL)
    assert len(tba) == 1 and "TBA" in tba[0].description
