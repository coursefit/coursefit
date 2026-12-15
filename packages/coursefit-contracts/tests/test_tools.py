"""Example tests for tool inputs and outputs (BR-IN-1 to BR-IN-4, BR-OUT-1 to BR-OUT-4)."""

from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from coursefit_contracts import (
    TOOL_INPUTS,
    TURN_RESULT_ADAPTER,
    AckTurn,
    ConflictTurn,
    EndPlanResult,
    ErrorCode,
    ListPlansInput,
    QuestionTurn,
    Recommendation,
    ResultsTurn,
    SayInput,
    SelectCourseInput,
    SetBusyBlocksInput,
    StartPlanInput,
    ToolError,
    UpdateGoalInput,
    busy_blocks_summary,
    plan_detail,
    plan_summary,
)
from coursefit_contracts.fixtures import BUSY_PLAN, LECTURE_WITH_LAB, PLAN_WITH_SELECTION

PLAN_ID = str(uuid4())


def test_there_are_twelve_tools() -> None:
    assert len(TOOL_INPUTS) == 12


@pytest.mark.parametrize("model", list(TOOL_INPUTS.values()))
def test_every_tool_input_rejects_unknown_fields(model: Any) -> None:
    with pytest.raises(ValidationError):
        model.model_validate({"plan_id": PLAN_ID, "unexpected": 1})


def test_list_plans_takes_no_arguments() -> None:
    ListPlansInput.model_validate({})


def test_start_plan_only_sp27() -> None:
    StartPlanInput.model_validate({"term": "SP27", "target_credits": 15})
    with pytest.raises(ValidationError):
        StartPlanInput.model_validate({"term": "FA27", "target_credits": 15})


@pytest.mark.parametrize("message", ["", "   ", "x" * 2001, "hi\x00there"])
def test_say_rejects_bad_messages(message: str) -> None:
    with pytest.raises(ValidationError):
        SayInput.model_validate({"plan_id": PLAN_ID, "message": message})


def test_say_trims_and_keeps_newlines() -> None:
    say = SayInput.model_validate({"plan_id": PLAN_ID, "message": "  I like AI.\nAnd policy. "})
    assert say.message == "I like AI.\nAnd policy."


def test_say_accepts_2000_characters() -> None:
    SayInput.model_validate({"plan_id": PLAN_ID, "message": "x" * 2000})


def test_update_goal_left_out_vs_null() -> None:
    change = UpdateGoalInput.model_validate({"plan_id": PLAN_ID, "requirement_id": None})
    assert change.provided_fields() == {"requirement_id"}
    assert change.requirement_id is None
    change = UpdateGoalInput.model_validate({"plan_id": PLAN_ID, "target_credits": 12})
    assert change.provided_fields() == {"target_credits"}


@pytest.mark.parametrize("data", [{}, {"target_credits": None}])
def test_update_goal_rejects(data: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        UpdateGoalInput.model_validate({"plan_id": PLAN_ID} | data)


def test_set_busy_blocks_rejects_event_titles() -> None:
    with pytest.raises(ValidationError):
        SetBusyBlocksInput.model_validate(
            {
                "plan_id": PLAN_ID,
                "weekly": [{"day": "MO", "start": "09:00", "end": "10:00", "title": "Therapy"}],
            }
        )


def test_select_course_credits_optional() -> None:
    select = SelectCourseInput.model_validate(
        {"plan_id": PLAN_ID, "course_id": "900001-1", "combination_id": "90101+90103"}
    )
    assert select.credits is None


def test_plan_ids_must_be_uuids() -> None:
    with pytest.raises(ValidationError):
        SayInput.model_validate({"plan_id": "plan-1", "message": "hi"})


def recommendation(**overrides: Any) -> dict[str, Any]:
    combo = PLAN_WITH_SELECTION.selections[0].combination
    base: dict[str, Any] = {
        "course_id": LECTURE_WITH_LAB.id,
        "subject": "INFO",
        "number": "2955",
        "title": LECTURE_WITH_LAB.title,
        "credits_min": 4,
        "credits_max": 4,
        "assumed_credits": 4,
        "recommended_combination": combo.model_dump(),
        "other_feasible_count": 1,
        "explanation": "Matches your interest in data.",
    }
    return base | overrides


@pytest.mark.parametrize(
    "overrides",
    [
        {"assumed_credits": 5},
        {"course_id": "900002-1"},
        {"evidence_quotes": ["q"] * 6},
        {"explanation": "x" * 1001},
        {"prerequisites_checked": True},
    ],
)
def test_recommendation_rejects(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Recommendation.model_validate(recommendation(**overrides))


def test_results_turn_holds_at_most_five() -> None:
    rec = recommendation()
    with pytest.raises(ValidationError):
        ResultsTurn.model_validate({"recommendations": [rec] * 6})
    ResultsTurn.model_validate({"recommendations": [rec] * 5})


def test_turn_result_dispatches_on_kind() -> None:
    adapter = TURN_RESULT_ADAPTER
    assert isinstance(adapter.validate_python({"kind": "ack"}), AckTurn)
    with pytest.raises(ValidationError):
        adapter.validate_python({"kind": "conflict", "blocking_constraints": []})
    conflict = adapter.validate_python(
        {
            "kind": "conflict",
            "blocking_constraints": [
                {
                    "source": "busy_blocks",
                    "description": "Every lab overlaps",
                    "affected_course_count": 3,
                }
            ],
        }
    )
    assert isinstance(conflict, ConflictTurn)


def test_question_turn_notes_default_empty_and_cap_at_ten() -> None:
    # I-U0-1: a question turn written before the field existed still validates.
    old = {
        "kind": "question",
        "question": "Mornings?",
        "why_it_matters": "Labs",
        "questions_asked": 1,
    }
    turn = TURN_RESULT_ADAPTER.validate_python(old)
    assert isinstance(turn, QuestionTurn)
    assert turn.interpretation_notes == ()
    noted = QuestionTurn.model_validate(old | {"interpretation_notes": ["Read as: no Fridays"]})
    assert noted.interpretation_notes == ("Read as: no Fridays",)
    with pytest.raises(ValidationError):
        QuestionTurn.model_validate(old | {"interpretation_notes": ["n"] * 11})
    with pytest.raises(ValidationError):
        QuestionTurn.model_validate(old | {"interpretation_notes": ["x" * 501]})


def test_tool_error_codes() -> None:
    assert {c.value for c in ErrorCode} == {
        "unauthenticated",
        "rate_limited",
        "not_found",
        "invalid_input",
        "infeasible_selection",
        "model_unavailable",
        "internal",
    }
    with pytest.raises(ValidationError):
        ToolError.model_validate({"code": "forbidden", "message": "no"})
    with pytest.raises(ValidationError):
        ToolError.model_validate({"code": "internal", "message": "x" * 301})


def test_requirement_source_url_must_be_https() -> None:
    from coursefit_contracts import RequirementSummary

    data = {"id": "is-ba.core", "program": "IS BA", "category": "Core", "catalog_year": "2026-27"}
    RequirementSummary.model_validate(data | {"source_url": "https://courses.cornell.edu/x"})
    with pytest.raises(ValidationError):
        RequirementSummary.model_validate(data | {"source_url": "http://courses.cornell.edu/x"})


def test_end_plan_result() -> None:
    assert EndPlanResult().model_dump_json() == '{"deleted":true}'


def test_summaries_expose_counts_not_blocks() -> None:
    summary = plan_summary(PLAN_WITH_SELECTION, remaining_credits=Decimal(11))
    assert (summary.weekly_block_count, summary.dated_block_count) == (4, 2)
    assert summary.selected_credits == 4
    busy = busy_blocks_summary(BUSY_PLAN.busy)
    assert busy.weekly_count == 4 and busy.active_from is not None
    detail = plan_detail(BUSY_PLAN, remaining_credits=Decimal(15))
    assert "busy" not in detail.model_dump()
    assert "09:05" not in detail.model_dump_json()


def test_update_goal_serialization_keeps_left_out_fields_out() -> None:
    change = UpdateGoalInput.model_validate({"plan_id": PLAN_ID, "requirement_id": None})
    dumped = change.model_dump()
    assert "target_credits" not in dumped and dumped["requirement_id"] is None
    assert UpdateGoalInput.model_validate_json(change.model_dump_json()) == change
