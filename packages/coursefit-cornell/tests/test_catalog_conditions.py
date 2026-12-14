"""Unit tests: condition kinds, assumption keys, and statement templates (BR-C4-AS-2/3/6)."""

import re

import pytest
from c4_support import key

from coursefit_cornell.catalog.conditions import (
    ASSUMPTION_ORDER,
    COURSES_REQUIRED,
    CROSS_LISTING,
    OVERRIDABLE_KINDS,
    STATEMENT_TEMPLATES,
    ConditionKind,
    assumption_key,
    course_slug,
    format_course_key,
    render_statement,
)

ASSUMPTION_KEY = re.compile(r"^[a-z][a-z0-9_]{0,63}$")  # U0 BR-PL-5


def test_condition_set_is_closed_and_ordered() -> None:
    assert [k.value for k in ConditionKind] == [
        "unique_credit",
        "letter_grade",
        "minimum_grade",
        "taken_at_cornell",
        "advisor_approval",
    ]
    assert ASSUMPTION_ORDER[-2:] == (CROSS_LISTING, COURSES_REQUIRED)
    assert OVERRIDABLE_KINDS == {ConditionKind.UNIQUE_CREDIT}


def test_course_key_forms() -> None:
    assert format_course_key(key("AEM 2210")) == "AEM 2210"
    assert course_slug(key("ENGRD 2700")) == "engrd_2700"
    assert course_slug(key("INFO 4940A")) == "info_4940a"


@pytest.mark.parametrize("kind", ASSUMPTION_ORDER)
def test_assumption_keys_match_u0_pattern(kind: str) -> None:
    value = assumption_key(kind, key("STSCI 3110"))
    assert value == f"{kind}__stsci_3110"
    assert ASSUMPTION_KEY.fullmatch(value)


def test_unknown_kind_has_no_key() -> None:
    with pytest.raises(ValueError, match="unknown assumption kind"):
        assumption_key("double_major", key("AEM 2210"))


@pytest.mark.parametrize("kind", sorted(STATEMENT_TEMPLATES))
def test_templates_render_without_placeholders(kind: str) -> None:
    text = render_statement(
        kind, course="XYZ 2210", entry="AEM 2210", category="Financial Accounting", grade="C", n=2
    )
    assert "{" not in text and "}" not in text
    assert "XYZ 2210" in text or "Financial Accounting" in text


def test_minimum_grade_statement_names_grade() -> None:
    text = render_statement(
        ConditionKind.MINIMUM_GRADE.value,
        course="AEM 2210",
        entry="AEM 2210",
        category="X",
        grade="B-",
    )
    assert "grade of B- or better" in text
