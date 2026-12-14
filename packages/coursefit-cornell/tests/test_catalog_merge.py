"""Unit tests: merging candidates into the rule file and scrape_into_file (BR-C4-SC-4 to SC-8)."""

from pathlib import Path
from typing import Any

import pytest
from c4_support import (
    BUSINESS_MINOR_HTML,
    BUSINESS_MINOR_URL,
    HASH_A,
    HASH_B,
    IS_BA_HTML,
    key,
    rule_data,
    rule_file,
)

from coursefit_cornell.catalog.errors import (
    CatalogYearMismatchError,
    NotACatalogPageError,
    ScrapeConflictError,
)
from coursefit_cornell.catalog.loader import load_rule_file
from coursefit_cornell.catalog.models import RuleFile
from coursefit_cornell.catalog.scraper import (
    CandidateRule,
    merge_candidates,
    read_saved_page,
    scrape_into_file,
)
from coursefit_cornell.catalog.scraper.run import MAX_HTML_BYTES

HEADING = "Core Requirements | Financial Accounting"


def candidate(
    heading: str = HEADING,
    courses: tuple[str, ...] = ("AEM 2210", "HADM 2230", "NCC 5500"),
    source_hash: str = HASH_A,
    **extra: Any,
) -> CandidateRule:
    data: dict[str, Any] = {
        "program": "business-minor",
        "catalog_year": "2026-27",
        "category": heading.split(" | ")[-1],
        "source_heading": heading,
        "source_url": BUSINESS_MINOR_URL + "#curriculumtextcontainer",
        "source_hash": source_hash,
        "courses": [{"key": c} for c in courses],
    }
    data.update(extra)
    return CandidateRule.model_validate(data)


REVIEW = {
    "conditions": [{"condition": {"kind": "unique_credit"}, "basis": "Overview tab"}],
    "entry_conditions": [
        {"key": "NCC 5500", "condition": {"kind": "letter_grade"}, "basis": "x"},
        {"key": "AEM 2210", "condition": {"kind": "letter_grade"}, "basis": "y"},
    ],
    "own_listing_only": ["NCC 5500", "AEM 2210"],
    "dismissed_notes": ["Old note."],
}


def existing(**extra: Any) -> RuleFile:
    return rule_file(rule_data(source_heading=HEADING, review=REVIEW, **extra))


def test_new_rules_are_unverified_with_generated_ids() -> None:
    merged, report = merge_candidates(rule_file(), "business-minor", [candidate()])
    (added,) = merged.rules
    assert (added.id, added.status, added.verification) == (
        "business-minor.financial-accounting",
        "unverified",
        None,
    )
    assert report.added == ("business-minor.financial-accounting",)


def test_unchanged_hash_keeps_everything() -> None:
    before = existing()
    merged, report = merge_candidates(before, "business-minor", [candidate()])
    assert merged == before
    assert report.unchanged == ("business-minor.financial-accounting",)


def test_unchanged_hash_applies_new_dismissals() -> None:
    before = rule_file(
        rule_data(
            source_heading=HEADING,
            status="unverified",
            unmapped_notes=["Old note.", "Keep."],
            review={"dismissed_notes": ["Old note."]},
        )
    )
    merged, _ = merge_candidates(
        before, "business-minor", [candidate(unmapped_notes=["Old note.", "Keep."])]
    )
    assert merged.rules[0].unmapped_notes == ("Keep.",)


def test_changed_hash_resets_and_keeps_review() -> None:
    merged, report = merge_candidates(
        existing(),
        "business-minor",
        [
            candidate(
                source_hash=HASH_B,
                courses=("AEM 2210", "HADM 2230", "NCC 5500", "AEM 9999"),
                unmapped_notes=["Old note.", "New note."],
            )
        ],
    )
    (rule,) = merged.rules
    assert (rule.id, rule.status, rule.verification, rule.source_hash) == (
        "business-minor.financial-accounting",
        "unverified",
        None,
        HASH_B,
    )
    assert len(rule.courses) == 4
    assert rule.review.model_dump() == existing().rules[0].review.model_dump()
    assert rule.unmapped_notes == ("New note.",)
    assert report.reset_to_unverified == (rule.id,)
    assert report.orphaned_review_conditions == ()


def test_orphaned_review_items_are_dropped_and_reported() -> None:
    merged, report = merge_candidates(
        existing(),
        "business-minor",
        [candidate(source_hash=HASH_B, courses=("AEM 2210", "HADM 2230"))],
    )
    review = merged.rules[0].review
    assert [c.key for c in review.entry_conditions] == [key("AEM 2210")]
    assert review.own_listing_only == (key("AEM 2210"),)
    assert review.conditions == existing().rules[0].review.conditions
    assert [(o.key, str(o.kind)) for o in report.orphaned_review_conditions] == [
        (key("NCC 5500"), "letter_grade"),
        (key("NCC 5500"), "own_listing_only"),
    ]


def test_missing_category_is_removed_from_source() -> None:
    other = candidate("Core Requirements | Finance", ("AEM 2241",))
    merged, report = merge_candidates(existing(), "business-minor", [other])
    gone = next(r for r in merged.rules if r.id == "business-minor.financial-accounting")
    assert (gone.status, gone.verification) == ("removed_from_source", None)
    assert gone.courses and gone.review.conditions  # content kept
    assert report.removed_from_source == (gone.id,)
    again, report2 = merge_candidates(merged, "business-minor", [other])
    assert again == merged and report2.removed_from_source == ()


def test_reappearing_category_comes_back_unverified() -> None:
    removed = rule_file(rule_data(source_heading=HEADING, status="removed_from_source"))
    merged, report = merge_candidates(removed, "business-minor", [candidate()])
    assert merged.rules[0].status == "unverified"
    assert report.reset_to_unverified == ("business-minor.financial-accounting",)


def test_reworded_heading_is_new_plus_removed_and_ids_are_never_reused() -> None:
    reworded = candidate("Core Requirements | Financial Accounting (new)")
    merged, report = merge_candidates(existing(), "business-minor", [reworded])
    assert report.added == ("business-minor.financial-accounting-new",)
    assert report.removed_from_source == ("business-minor.financial-accounting",)
    clash = candidate("Core | Financial Accounting")
    with pytest.raises(
        ScrapeConflictError, match="duplicate_rule_id, rule business-minor.financial-accounting"
    ):
        merge_candidates(existing(), "business-minor", [clash])


def test_other_programs_are_untouched() -> None:
    before = rule_file(rule_data("is-ba.core", ("INFO 1200",)))
    merged, report = merge_candidates(before, "business-minor", [candidate()])
    assert merged.rules[1] == before.rules[0]
    assert report.removed_from_source == ()


def test_conflicts_and_year_checks() -> None:
    with pytest.raises(ScrapeConflictError, match="duplicate_source_heading"):
        merge_candidates(rule_file(), "business-minor", [candidate(), candidate()])
    with pytest.raises(ScrapeConflictError, match="wrong_program"):
        merge_candidates(rule_file(), "is-ba", [candidate()])
    stale = candidate().model_construct(**{**candidate().__dict__, "catalog_year": "2027-28"})
    with pytest.raises(CatalogYearMismatchError):
        merge_candidates(rule_file(), "business-minor", [stale])


def test_rules_come_out_sorted_by_id() -> None:
    merged, _ = merge_candidates(
        rule_file(), "business-minor", [candidate("X | Zeta"), candidate("X | Alpha")]
    )
    assert [r.id for r in merged.rules] == ["business-minor.alpha", "business-minor.zeta"]


# ---------------------------------------------------------------- run.py
def test_scrape_into_file_creates_and_is_stable(tmp_path: Path) -> None:
    path = tmp_path / "rules.yaml"
    report = scrape_into_file(BUSINESS_MINOR_HTML, "business-minor", path)
    assert len(report.added) == 6
    first = path.read_bytes()
    parsed = load_rule_file(path)
    assert [p.id for p in parsed.programs] == ["business-minor"]
    assert all(r.status == "unverified" for r in parsed.rules)
    again = scrape_into_file(BUSINESS_MINOR_HTML, "business-minor", path)
    assert path.read_bytes() == first and len(again.unchanged) == 6
    scrape_into_file(IS_BA_HTML, "is-ba", path)
    assert [p.id for p in load_rule_file(path).programs] == ["business-minor", "is-ba"]


def test_failed_scrape_leaves_file_alone(tmp_path: Path) -> None:
    path = tmp_path / "rules.yaml"
    scrape_into_file(BUSINESS_MINOR_HTML, "business-minor", path)
    before = path.read_bytes()
    bad = tmp_path / "bad.html"
    bad.write_text("<html>challenge</html>")
    with pytest.raises(NotACatalogPageError):
        scrape_into_file(bad, "business-minor", path)
    assert path.read_bytes() == before
    assert not (tmp_path / "rules.yaml.tmp").exists()


def test_read_saved_page_limits(tmp_path: Path) -> None:
    big = tmp_path / "big.html"
    big.write_bytes(b" " * (MAX_HTML_BYTES + 1))
    with pytest.raises(NotACatalogPageError, match="too_large"):
        read_saved_page(big)
    latin = tmp_path / "latin.html"
    latin.write_bytes("caf\xe9".encode("latin-1"))
    with pytest.raises(NotACatalogPageError, match="invalid_utf8"):
        read_saved_page(latin)
