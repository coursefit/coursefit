"""Selections (BR-SL-1 to BR-SL-9, BR-CN-4; US-5.2, US-5.3, US-5.4)."""

from decimal import Decimal

import pytest

from coursefit_contracts import Plan, SectionCombination
from coursefit_contracts.fixtures import (
    BACK_TO_BACK_A,
    BACK_TO_BACK_B,
    EMPTY_PLAN,
    LECTURE_WITH_LAB,
    PLAN_WITH_SELECTION,
    TBA_SECTION,
    VARIABLE_CREDIT,
)
from coursefit_schedule import (
    SP27_CALENDAR,
    InfeasibleSelection,
    InvalidSelection,
    SelectionNotFound,
    apply_selection,
    remaining_credits,
    remove_selection,
    selection_conflicts,
)
from coursefit_schedule.testing.builders import plan_with, weekly

CAL = SP27_CALENDAR
D = Decimal


def test_select_and_idempotent_retry() -> None:
    once = apply_selection(EMPTY_PLAN, LECTURE_WITH_LAB, "90101+90102", None, CAL)
    twice = apply_selection(once, LECTURE_WITH_LAB, "90101+90102", None, CAL)
    assert twice == once and remaining_credits(twice) == D(11)
    assert once.version == EMPTY_PLAN.version and once.last_activity == EMPTY_PLAN.last_activity


def test_reselect_replaces_in_place() -> None:
    plan = apply_selection(EMPTY_PLAN, VARIABLE_CREDIT, "90201", D(2), CAL)
    # Mon lab 90102 (12:20-14:15) would overlap VARIABLE_CREDIT (MW 13:25-14:15), so use Wed.
    plan = apply_selection(plan, LECTURE_WITH_LAB, "90101+90103", None, CAL)
    changed = apply_selection(plan, LECTURE_WITH_LAB, "90101+90104", None, CAL)
    assert [s.course_id for s in changed.selections] == [VARIABLE_CREDIT.id, LECTURE_WITH_LAB.id]
    assert changed.selections[1].combination.id == "90101+90104"
    with pytest.raises(InfeasibleSelection, match="900002-1"):
        apply_selection(changed, LECTURE_WITH_LAB, "90101+90102", None, CAL)
    recredited = apply_selection(changed, VARIABLE_CREDIT, "90201", D(4), CAL)
    assert remaining_credits(recredited) == D(15) - D(4) - D(4)


def test_variable_credit_rules() -> None:
    plan = plan_with(target=3)
    with pytest.raises(InvalidSelection):
        apply_selection(plan, VARIABLE_CREDIT, "90201", None, CAL)  # must choose
    with pytest.raises(InvalidSelection):
        apply_selection(plan, VARIABLE_CREDIT, "90201", D("2.5"), CAL)  # not allowed
    with pytest.raises(InvalidSelection):
        apply_selection(plan, VARIABLE_CREDIT, "90201", D(4), CAL)  # above remaining
    with pytest.raises(InvalidSelection):
        apply_selection(plan_with(limit=1), VARIABLE_CREDIT, "90201", D(2), CAL)  # above limit
    ok = apply_selection(plan, VARIABLE_CREDIT, "90201", D(2), CAL)
    assert remaining_credits(ok) == D(1)  # US-5.3: drops by 2


@pytest.mark.parametrize("combination_id", ["90102", "90101+90201", "1+2", "not-an-id"])
def test_invalid_combinations(combination_id: str) -> None:
    with pytest.raises(InvalidSelection):
        apply_selection(EMPTY_PLAN, LECTURE_WITH_LAB, combination_id, None, CAL)


def test_infeasible_selection() -> None:
    plan = plan_with(weekly=[weekly("FR", "10:00", "12:00")])
    with pytest.raises(InfeasibleSelection) as err:
        apply_selection(plan, LECTURE_WITH_LAB, "90101+90104", None, CAL)
    assert "Fri 10:00" in err.value.reason and err.value.conflicts
    with pytest.raises(InfeasibleSelection, match="TBA"):
        apply_selection(EMPTY_PLAN, TBA_SECTION, "90901", D(1), CAL)


def test_eleventh_selection_rejected() -> None:
    # Ten selections built directly (U0 doesn't check time conflicts; U3 checks the limit first).
    selections = []
    for n in range(10):
        combo = SectionCombination.build(
            f"91{n:02d}00-1",
            0,
            [BACK_TO_BACK_A.groups[0].sections[0].model_copy(update={"class_number": 80000 + n})],
        )
        selections.append(
            {
                "course_id": combo.course_id,
                "combination": combo.model_dump(mode="json"),
                "credits": 1,
            }
        )
    data = plan_with(target=30).model_dump(mode="json") | {"selections": selections}
    full = Plan.model_validate(data)
    with pytest.raises(InvalidSelection, match="at most 10"):
        apply_selection(full, VARIABLE_CREDIT, "90201", D(1), CAL)


def test_remove_and_not_found() -> None:
    removed = remove_selection(PLAN_WITH_SELECTION, LECTURE_WITH_LAB.id)
    assert removed.selections == () and remaining_credits(removed) == D(15)
    with pytest.raises(SelectionNotFound):
        remove_selection(removed, LECTURE_WITH_LAB.id)


def test_second_selection_changes_what_fits() -> None:
    plan = apply_selection(EMPTY_PLAN, BACK_TO_BACK_A, "91001", None, CAL)
    plan = apply_selection(plan, BACK_TO_BACK_B, "91101", None, CAL)  # back-to-back is fine
    assert len(plan.selections) == 2


def test_constraint_after_selection_is_reported_not_removed() -> None:
    plan = apply_selection(EMPTY_PLAN, BACK_TO_BACK_A, "91001", None, CAL)
    constrained = plan_with(plan, constraints=[{"kind": "no_class_before", "time": "11:00"}])
    conflicts = selection_conflicts(constrained, CAL)
    assert [c.course_id for c in conflicts] == [BACK_TO_BACK_A.id]
    assert len(constrained.selections) == 1
    assert selection_conflicts(plan, CAL) == ()
