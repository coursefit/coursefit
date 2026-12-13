"""Unit tests: rule-file model validation (BR-C4-LD-2 to LD-7, LD-10; C4-NFR-L2 to L4)."""

from typing import Any

import pytest
from c4_support import file_data, key, rule, rule_data, rule_file
from pydantic import ValidationError

from coursefit_cornell.catalog.models import (
    HEADING_TEXT_MAX,
    NO_MATCH,
    SHORT_TEXT_MAX,
    RequirementRule,
    RuleFile,
    RuleMatch,
)


def _rule_error(data: dict[str, Any]) -> str:
    with pytest.raises(ValidationError) as info:
        RequirementRule.model_validate(data)
    return str(info.value.errors()[0]["type"])


def _file_error(data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    with pytest.raises(ValidationError) as info:
        RuleFile.model_validate(data)
    error = info.value.errors()[0]
    return str(error["type"]), dict(error.get("ctx") or {})


def test_valid_rule_and_course_key_text() -> None:
    parsed = rule()
    assert parsed.courses[0].key == key("AEM 2210")
    assert parsed.review.is_empty


@pytest.mark.parametrize(
    ("change", "code"),
    [
        (
            {
                "status": "unverified",
                "verification": {"verified_by": "a", "verified_on": "2026-12-15"},
            },
            "verification_mismatch",
        ),
        ({"verification": None}, "verification_mismatch"),
        ({"unmapped_notes": ["See advisor."]}, "not_verifiable"),
        ({"courses": []}, "not_verifiable"),
        ({"courses": [{"key": "AEM 2210"}, {"key": "AEM 2210"}]}, "duplicate_course_key"),
        (
            {"conditions": [{"kind": "letter_grade"}, {"kind": "letter_grade"}]},
            "duplicate_condition_kind",
        ),
        ({"conditions": [{"kind": "minimum_grade"}]}, "grade_mismatch"),
        ({"conditions": [{"kind": "letter_grade", "grade": "C"}]}, "grade_mismatch"),
        ({"review": {"own_listing_only": ["CS 3152"]}}, "review_key_not_listed"),
        (
            {
                "review": {
                    "entry_conditions": [
                        {"key": "CS 1110", "condition": {"kind": "letter_grade"}, "basis": "x"}
                    ]
                }
            },
            "review_key_not_listed",
        ),
        (
            {
                "conditions": [{"kind": "minimum_grade", "grade": "C"}],
                "review": {
                    "conditions": [
                        {"condition": {"kind": "minimum_grade", "grade": "B"}, "basis": "x"}
                    ]
                },
            },
            "minimum_grade_conflict",
        ),
        (
            {
                "courses": [
                    {"key": "AEM 2210", "conditions": [{"kind": "minimum_grade", "grade": "C"}]}
                ],
                "conditions": [{"kind": "minimum_grade", "grade": "C-"}],
            },
            "minimum_grade_conflict",
        ),
        ({"courses": [{"key": "aem 2210"}]}, "course_key_format"),
        ({"courses": [{"key": "AEM  2210"}]}, "course_key_format"),
        ({"source_url": "http://catalog.cornell.edu/programs/business-minor/"}, "url_not_catalog"),
        ({"source_url": "https://evil.example/programs/business-minor/"}, "url_not_catalog"),
        (
            {"source_url": "https://catalog.cornell.edu/programs/business-minor/?q=1"},
            "url_not_catalog",
        ),
        ({"source_url": "https://catalog.cornell.edu/a b"}, "url_not_allowed"),
        ({"category": "   "}, "text_empty"),
        ({"category": "x" * (SHORT_TEXT_MAX + 1)}, "text_too_long"),
        ({"source_heading": "x" * (HEADING_TEXT_MAX + 1)}, "text_too_long"),
        ({"category": "<script>"}, "text_not_allowed"),
        ({"category": "a\x00b"}, "text_not_allowed"),
        ({"conditions": [{"kind": "double_major"}]}, "enum"),
        ({"status": "approved", "verification": None}, "literal_error"),
        ({"source_hash": "md5:abc"}, "string_pattern_mismatch"),
        ({"surprise": 1}, "extra_forbidden"),
    ],
)
def test_rule_validation_codes(change: dict[str, Any], code: str) -> None:
    assert _rule_error(rule_data(**change)) == code


def test_unverified_rule_may_be_a_range_with_notes() -> None:
    parsed = rule(status="unverified", courses=(), unmapped_notes=["INFO 3000-level or higher"])
    assert parsed.courses == ()


def test_text_is_normalized() -> None:
    assert rule(category="  Financial \n Accounting ").category == "Financial Accounting"


def test_review_cannot_repeat_items() -> None:
    review = {"dismissed_notes": ["a", "a"]}
    assert _rule_error(rule_data(review=review)) == "duplicate_note"


@pytest.mark.parametrize(
    ("rules", "code", "path"),
    [
        ([rule_data(), rule_data()], "duplicate_rule_id", "rules.1.id"),
        (
            [
                rule_data(),
                rule_data(
                    "business-minor.finance",
                    source_heading="Section | business-minor.financial-accounting",
                ),
            ],
            "duplicate_source_heading",
            "rules.1.source_heading",
        ),
        (
            [rule_data(source_url="https://catalog.cornell.edu/programs/information-science-ba/")],
            "url_outside_program",
            "rules.0.source_url",
        ),
    ],
)
def test_file_validation_codes(rules: list[dict[str, Any]], code: str, path: str) -> None:
    error, ctx = _file_error(file_data(*rules))
    assert (error, ctx["path"]) == (code, path)
    assert set(ctx) <= {"path", "rule_id"}


def test_unknown_program_and_duplicate_program() -> None:
    data = file_data(rule_data())
    data["programs"] = [p for p in data["programs"] if p["id"] == "is-ba"]
    assert _file_error(data)[0] == "unknown_program"
    data = file_data()
    data["programs"] = data["programs"] * 2
    assert _file_error(data)[0] == "duplicate_program"


def test_wrong_catalog_year_and_schema_version() -> None:
    assert _file_error({**file_data(), "catalog_year": "2027-28"})[0] == "literal_error"
    assert _file_error({**file_data(), "schema_version": 2})[0] == "literal_error"


def test_valid_file() -> None:
    parsed = rule_file(rule_data(), rule_data("is-ba.core", ("INFO 1200",), status="unverified"))
    assert [r.id for r in parsed.rules] == ["business-minor.financial-accounting", "is-ba.core"]


def test_rule_match_consistency() -> None:
    assert not NO_MATCH.matched
    with pytest.raises(ValidationError):
        RuleMatch(matched=True)
    with pytest.raises(ValidationError):
        RuleMatch(matched=True, matched_key=key("AEM 2210"), excluded_by="unique_credit__aem_2210")


def test_effective_condition_accessors() -> None:
    parsed = rule(
        conditions=[{"kind": "letter_grade"}],
        courses=[{"key": "AEM 2210", "conditions": [{"kind": "taken_at_cornell"}]}],
        review={
            "conditions": [{"condition": {"kind": "unique_credit"}, "basis": "Overview tab"}],
            "entry_conditions": [
                {"key": "AEM 2210", "condition": {"kind": "advisor_approval"}, "basis": "x"}
            ],
        },
    )
    assert [c.kind.value for c in parsed.category_conditions()] == ["letter_grade", "unique_credit"]
    assert [c.kind.value for c in parsed.entry_conditions(key("AEM 2210"))] == [
        "taken_at_cornell",
        "advisor_approval",
    ]
    assert parsed.entry_conditions(key("HADM 2230")) == ()
