"""Unit tests: FileRuleCatalog and matching (BR-C4-VF, MT, AS; C4-NFR-O1)."""

import json
from pathlib import Path

import pytest
import yaml
from c4_support import captured_log_lines, course, file_data, key, rule, rule_data

from coursefit_cornell.catalog import FileRuleCatalog, RuleFileError

FA = rule(
    review={"conditions": [{"condition": {"kind": "unique_credit"}, "basis": "Overview tab"}]}
)


def test_only_verified_rules_are_offered() -> None:
    catalog = FileRuleCatalog.from_rules(
        [FA, rule("is-ba.core", ("INFO 1200",), status="unverified")]
    )
    assert catalog.get("business-minor.financial-accounting") is FA
    assert catalog.get("is-ba.core") is None
    assert catalog.get("nope") is None
    summaries = catalog.list_supported("2026-27")
    assert [s.id for s in summaries] == ["business-minor.financial-accounting"]
    assert summaries[0].program == "Business (Minor)"
    assert summaries[0].catalog_year == "2026-27"
    assert catalog.list_supported("2027-28") == []


def test_summaries_sorted_by_program_then_category() -> None:
    catalog = FileRuleCatalog.from_rules(
        [
            rule("is-ba.statistics-courses", ("STSCI 2200",)),
            rule("business-minor.finance", ("AEM 2241",)),
            rule("is-ba.programming-courses", ("CS 1110",)),
        ]
    )
    assert [s.id for s in catalog.list_supported("2026-27")] == [
        "business-minor.finance",
        "is-ba.programming-courses",
        "is-ba.statistics-courses",
    ]


def test_eligible_course_ids_are_the_listed_keys() -> None:
    catalog = FileRuleCatalog.from_rules([FA])
    assert catalog.eligible_course_ids(FA) == {key("AEM 2210"), key("HADM 2230"), key("NCC 5500")}


def test_own_listing_and_cross_listing() -> None:
    catalog = FileRuleCatalog.from_rules([FA])
    own = catalog.match(FA, course("AEM 2210"), {})
    assert (own.matched, own.via_cross_listing, own.matched_key) == (True, False, key("AEM 2210"))
    via = catalog.match(FA, course("XYZ 2210", "AEM 2210"), {})
    assert (via.matched, via.via_cross_listing, via.matched_key) == (True, True, key("AEM 2210"))
    assert [a.key for a in via.assumptions] == [
        "unique_credit__aem_2210",
        "cross_listing__aem_2210",
    ]
    assert "XYZ 2210 counts toward" in via.assumptions[1].statement
    assert catalog.match(FA, course("CS 2110"), {}).assumptions == ()


def test_several_cross_listings_pick_the_first_key_in_order() -> None:
    catalog = FileRuleCatalog.from_rules([FA])
    result = catalog.match(FA, course("XYZ 2210", "NCC 5500", "HADM 2230"), {})
    assert result.matched_key == key("HADM 2230")


def test_own_listing_only_blocks_cross_listings_only() -> None:
    info = rule(
        "is-ba.digital-culture-and-production-digital-production",
        ("INFO 3152", "INFO 2300"),
        review={"own_listing_only": ["INFO 3152"]},
    )
    catalog = FileRuleCatalog.from_rules([info])
    assert not catalog.match(info, course("CS 3152", "INFO 3152"), {}).matched
    assert catalog.match(info, course("INFO 3152", "CS 3152"), {}).matched
    assert catalog.match(info, course("CS 9999", "INFO 3152", "INFO 2300"), {}).matched_key == key(
        "INFO 2300"
    )


def test_overrides_only_affect_unique_credit() -> None:
    catalog = FileRuleCatalog.from_rules([FA])
    aem = course("AEM 2210")
    excluded = catalog.match(FA, aem, {"unique_credit__aem_2210": False})
    assert (excluded.matched, excluded.excluded_by) == (False, "unique_credit__aem_2210")
    assert [a.overridable for a in excluded.assumptions] == [True]
    assert catalog.match(FA, aem, {"unique_credit__aem_2210": True}) == catalog.match(FA, aem, {})
    assert catalog.match(FA, aem, {"letter_grade__aem_2210": False}).matched
    assert catalog.match(FA, course("HADM 2230"), {"unique_credit__aem_2210": False}).matched


def test_assumption_order_and_reminders() -> None:
    target = rule(
        "is-ba.statistics-courses",
        courses_required=2,
        conditions=[{"kind": "taken_at_cornell"}, {"kind": "minimum_grade", "grade": "C-"}],
        courses=[
            {
                "key": "STSCI 2200",
                "conditions": [{"kind": "advisor_approval"}, {"kind": "letter_grade"}],
            }
        ],
        review={"conditions": [{"condition": {"kind": "unique_credit"}, "basis": "x"}]},
    )
    result = FileRuleCatalog.from_rules([target]).match(target, course("STSCI 2200"), {})
    assert [a.key.split("__")[0] for a in result.assumptions] == [
        "unique_credit",
        "letter_grade",
        "minimum_grade",
        "taken_at_cornell",
        "advisor_approval",
        "courses_required",
    ]
    assert [a.overridable for a in result.assumptions] == [True] + [False] * 5
    assert "grade of C- or better" in result.assumptions[2].statement
    assert all(a.requirement_id == target.id for a in result.assumptions)


def test_rule_not_in_catalog_is_compiled_on_the_fly() -> None:
    catalog = FileRuleCatalog.from_rules([])
    assert catalog.match(FA, course("NCC 5500"), {}).matched
    assert catalog.eligible_course_ids(FA) == {key("AEM 2210"), key("HADM 2230"), key("NCC 5500")}


def test_from_file_logs_counts_and_hash(tmp_path: Path) -> None:
    path = tmp_path / "rules.yaml"
    path.write_text(
        yaml.safe_dump(
            file_data(
                rule_data(),
                rule_data("is-ba.core", ("INFO 1200",), status="unverified"),
                rule_data("is-ba.math-courses", ("MATH 1110",), status="removed_from_source"),
            )
        )
    )
    with captured_log_lines() as lines:
        catalog = FileRuleCatalog.from_file(path)
    assert [s.id for s in catalog.list_supported("2026-27")] == [
        "business-minor.financial-accounting"
    ]
    (line,) = [entry for entry in lines if entry["event"] == "catalog_rules_loaded"]
    assert (line["verified_count"], line["unverified_count"], line["removed_count"]) == (1, 1, 1)
    assert str(line["rules_sha256"]).startswith("sha256:")
    assert "dropped_fields" not in line


def test_from_file_fails_closed_and_logs(tmp_path: Path) -> None:
    path = tmp_path / "rules.yaml"
    path.write_text("a: &x 1\n")
    with captured_log_lines() as lines, pytest.raises(RuleFileError):
        FileRuleCatalog.from_file(path)
    assert [entry["event"] for entry in lines] == ["catalog_rule_file_invalid"]
    assert "&x" not in json.dumps(lines)
