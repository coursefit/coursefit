"""Example tests for planning state (BR-CR-2, BR-PL-1 to BR-PL-6, Q7, Q8)."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from coursefit_contracts import (
    CONSTRAINT_ADAPTER,
    BlockedTimeConstraint,
    ExcludeCourseConstraint,
    Goal,
    Plan,
    Preferences,
)
from coursefit_contracts.fixtures import EMPTY_PLAN, PLAN_WITH_SELECTION


@pytest.mark.parametrize(
    "data",
    [
        {"target_credits": 0},
        {"target_credits": 31},
        {"target_credits": "15.1"},
        {"target_credits": 15, "per_course_credit_limit": 0},
        {"target_credits": 15, "per_course_credit_limit": 13},
        {"target_credits": 15, "requirement_id": "Has Spaces"},
    ],
)
def test_goal_rejects(data: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Goal.model_validate(data)


def test_goal_accepts_quarter_credit_limit() -> None:
    goal = Goal(target_credits=Decimal(12), per_course_credit_limit=Decimal("0.25"))
    assert goal.per_course_credit_limit == Decimal("0.25")


def constraint(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "kind": "blocked_time",
        "id": str(uuid4()),
        "source_text": "I work Fridays after noon",
        "interpretation": "Busy Fridays 12:00-23:59",
        "days": ["FR"],
        "start": "12:00",
        "end": "23:59",
    }
    return base | overrides


def test_constraint_union_dispatches_on_kind() -> None:
    adapter = CONSTRAINT_ADAPTER
    assert isinstance(adapter.validate_python(constraint()), BlockedTimeConstraint)
    exclude = constraint(kind="exclude_course", course_id="364037-1")
    for key in ("days", "start", "end"):
        exclude.pop(key)
    assert isinstance(adapter.validate_python(exclude), ExcludeCourseConstraint)


@pytest.mark.parametrize(
    "overrides",
    [
        {"kind": "max_days"},
        {"days": []},
        {"start": "23:59", "end": "12:00"},
        {"source_text": ""},
        {"interpretation": "x" * 501},
        {"course_id": "364037-1"},  # field from another kind
    ],
)
def test_constraint_rejects(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        CONSTRAINT_ADAPTER.validate_python(constraint(**overrides))


def test_preferences_keep_must_haves_apart_and_deduplicate() -> None:
    prefs = Preferences.model_validate(
        {
            "interests": ["AI", " ai ", "policy"],
            "must_haves": [
                {"text": "project course", "source": "student"},
                {"text": "Project  Course", "source": "student"},
            ],
            "inferred": [{"text": "project course", "source": "model"}],
        }
    )
    assert prefs.interests == ("AI", "policy")
    assert len(prefs.must_haves) == 1
    assert len(prefs.inferred) == 1


def test_preferences_reject_unknown_time_of_day() -> None:
    with pytest.raises(ValidationError):
        Preferences.model_validate({"time_of_day": "night"})


def plan_data(**overrides: Any) -> dict[str, Any]:
    return EMPTY_PLAN.model_dump() | overrides


def test_plan_rejects_duplicate_selection() -> None:
    selection = PLAN_WITH_SELECTION.selections[0].model_dump()
    with pytest.raises(ValidationError, match="selected only once"):
        Plan.model_validate(plan_data(selections=[selection, selection]))


def test_plan_rejects_duplicate_constraint_ids() -> None:
    c = constraint()
    with pytest.raises(ValidationError):
        Plan.model_validate(plan_data(constraints=[c, c]))


@pytest.mark.parametrize(
    "overrides",
    [
        {"constraints": [constraint(id=str(uuid4())) for _ in range(21)]},
        {"last_activity": datetime(2026, 1, 1, tzinfo=UTC)},  # before created_at
        {"created_at": datetime(2026, 12, 12, 15, 0)},  # naive
        {"version": -1},
        {"catalog_year": "2027-28"},
        {"raw_calendar": "BEGIN:VCALENDAR"},
    ],
)
def test_plan_rejects(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Plan.model_validate(plan_data(**overrides))


def test_selection_must_match_its_combination() -> None:
    selection = PLAN_WITH_SELECTION.selections[0].model_dump()
    selection["course_id"] = "999999-1"
    with pytest.raises(ValidationError):
        Plan.model_validate(plan_data(selections=[selection]))


def test_selected_credits() -> None:
    assert EMPTY_PLAN.selected_credits == 0
    assert PLAN_WITH_SELECTION.selected_credits == Decimal(4)
