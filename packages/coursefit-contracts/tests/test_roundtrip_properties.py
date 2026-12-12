"""Property-based tests (PBT-02 round-trips, PBT-03 invariants, PBT-04 idempotence).

Generators come from ``coursefit_contracts.testing.strategies`` (PBT-07). Profiles and
seed replay are configured in the root conftest.py (PBT-08).
"""

from datetime import datetime
from decimal import Decimal
from typing import Any

from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, TypeAdapter

from coursefit_contracts import (
    CONSTRAINT_ADAPTER,
    TURN_RESULT_ADAPTER,
    Credits,
    Days,
    clean_text_items,
    combination_id,
    parse_combination_id,
    to_new_york,
)
from coursefit_contracts.testing import strategies as cs


def assert_json_round_trip(model: BaseModel) -> None:
    """PBT-02: validate_json(dump_json(m)) == m, and the JSON is stable."""
    cls = type(model)
    dumped = model.model_dump_json()
    restored = cls.model_validate_json(dumped)
    assert restored == model
    assert restored.model_dump_json() == dumped


MODEL_STRATEGIES: dict[str, st.SearchStrategy[Any]] = {
    "course": cs.courses(),
    "section_combination": cs.section_combinations(),
    "weekly_block": cs.weekly_blocks(),
    "dated_block": cs.dated_blocks(),
    "busy_set": cs.busy_sets(),
    "goal": cs.goals(),
    "preferences": cs.preferences(),
    "assumption": cs.assumptions(),
    "selection": cs.selections(),
    "interview_state": cs.interview_states(),
    "plan": cs.plans(),
    "tool_error": cs.tool_errors(),
    "requirement_summary": cs.requirement_summaries(),
    "plan_summary": cs.plan_summaries(),
    "busy_blocks_summary": cs.busy_blocks_summaries(),
    "plan_list_item": cs.plan_list_items(),
    "plan_detail": cs.plan_details(),
    "recommendation": cs.recommendations(),
    "selection_result": cs.selection_results(),
    "tool_input": cs.tool_inputs(),
    "end_plan_result": cs.end_plan_results(),
}


@given(st.sampled_from(sorted(MODEL_STRATEGIES)).flatmap(lambda name: MODEL_STRATEGIES[name]))
def test_every_model_round_trips_through_json(model: BaseModel) -> None:
    assert_json_round_trip(model)


@given(cs.plans())
def test_plan_round_trips(plan: BaseModel) -> None:
    assert_json_round_trip(plan)


@given(cs.courses())
def test_course_round_trips(course: BaseModel) -> None:
    assert_json_round_trip(course)


@given(cs.tool_inputs())
def test_tool_inputs_round_trip(tool_input: BaseModel) -> None:
    assert_json_round_trip(tool_input)


@given(cs.turn_results())
def test_turn_result_union_round_trips(turn: Any) -> None:
    adapter = TURN_RESULT_ADAPTER
    assert adapter.validate_json(adapter.dump_json(turn)) == turn


@given(cs.constraints())
def test_constraint_union_round_trips(constraint: Any) -> None:
    adapter = CONSTRAINT_ADAPTER
    assert adapter.validate_json(adapter.dump_json(constraint)) == constraint


@given(st.lists(st.integers(1, 999_999), min_size=1, max_size=8))
def test_combination_id_round_trip(numbers: list[int]) -> None:
    assert parse_combination_id(combination_id(numbers)) == tuple(sorted(set(numbers)))


@given(st.lists(st.integers(1, 999_999), min_size=1, max_size=8), st.randoms())
def test_combination_id_ignores_order(numbers: list[int], rnd: Any) -> None:
    shuffled = list(numbers)
    rnd.shuffle(shuffled)
    assert combination_id(shuffled) == combination_id(numbers)


@given(cs.credits())
def test_credits_json_stays_a_number(value: Decimal) -> None:
    adapter: TypeAdapter[Decimal] = TypeAdapter(Credits)
    dumped = adapter.dump_json(value)
    assert not dumped.startswith(b'"')
    assert adapter.validate_json(dumped) == value
    assert (value * 4) % 1 == 0


@given(st.lists(st.sampled_from(["MO", "TU", "WE", "TH", "FR", "SA", "SU"]), max_size=7))
def test_days_are_canonical_whatever_the_order(days: list[str]) -> None:
    adapter: TypeAdapter[Any] = TypeAdapter(Days)
    once = adapter.validate_python(days)
    assert adapter.validate_python(list(reversed(days))) == once
    assert adapter.validate_python(list(once)) == once


@given(st.lists(cs.text(40), max_size=10))
def test_clean_text_items_is_idempotent(items: list[str]) -> None:
    once = clean_text_items(items)
    assert clean_text_items(once) == once
    assert len({i.casefold() for i in once}) == len(once)


@given(cs.aware_datetimes() | st.datetimes(min_value=datetime(2026, 1, 1)))
def test_to_new_york_is_idempotent_and_keeps_instants(value: datetime) -> None:
    converted = to_new_york(value)
    assert to_new_york(converted) == converted
    if value.tzinfo is not None:
        assert converted == value
