"""Example tests for IDs and value types (BR-ID, BR-CR-1, BR-CO-9, BR-TX-1)."""

from decimal import Decimal

import pytest
from pydantic import TypeAdapter, ValidationError

from coursefit_contracts import (
    CombinationId,
    CourseId,
    Credits,
    Days,
    TextItems,
    Weekday,
    clean_text_items,
    combination_id,
    parse_combination_id,
)

credits = TypeAdapter(Credits)


@pytest.mark.parametrize("value", ["364037-1", "1-1", "9999999999-999"])
def test_course_id_accepts_roster_form(value: str) -> None:
    assert TypeAdapter(CourseId).validate_python(value) == value


@pytest.mark.parametrize("value", ["INFO-2950", "364037", "364037-", "-1", "364037-1 "])
def test_course_id_rejects_other_forms(value: str) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(CourseId).validate_python(value)


def test_combination_id_is_sorted_and_unique() -> None:
    assert combination_id([10235, 10234, 10235]) == "10234+10235"
    assert parse_combination_id("10234+10235") == (10234, 10235)


@pytest.mark.parametrize("value", ["10235+10234", "10234+10234", "0", "", "10234+"])
def test_combination_id_rejects_non_canonical(value: str) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(CombinationId).validate_python(value)


def test_combination_id_needs_a_class_number() -> None:
    with pytest.raises(ValueError):
        combination_id([])


@pytest.mark.parametrize("value", ["0", "0.25", "1.5", "4", "30"])
def test_credits_accept_quarter_steps(value: str) -> None:
    assert credits.validate_python(Decimal(value)) == Decimal(value)


@pytest.mark.parametrize("value", ["0.1", "4.37", "-1", "30.25", "NaN", "Infinity"])
def test_credits_reject_other_values(value: str) -> None:
    with pytest.raises(ValidationError):
        credits.validate_python(Decimal(value))


def test_credits_serialize_as_json_numbers() -> None:
    assert credits.dump_json(Decimal("4")) == b"4"
    assert credits.dump_json(Decimal("1.5")) == b"1.5"
    assert credits.validate_json(b"0.25") == Decimal("0.25")


def test_days_are_sorted_and_deduplicated() -> None:
    days = TypeAdapter(Days).validate_python(["FR", "MO", "FR", "WE"])
    assert days == (Weekday.MO, Weekday.WE, Weekday.FR)


def test_text_items_are_cleaned_and_deduplicated() -> None:
    items = TypeAdapter(TextItems).validate_python(["  Data   viz ", "data VIZ", "UX research"])
    assert items == ("Data viz", "UX research")


@pytest.mark.parametrize("bad", [["   "], ["x" * 201], ["bell\x07"], ["a"] * 21])
def test_text_items_reject_bad_input(bad: list[str]) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(TextItems).validate_python(bad)


def test_clean_text_items_rejects_empty() -> None:
    with pytest.raises(ValueError):
        clean_text_items(["ok", " \n "])
