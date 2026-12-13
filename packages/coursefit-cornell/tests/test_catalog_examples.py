"""The 21 example cases of FD business-logic-model §3, in table order (CG Step 13)."""

import re
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml
from c4_support import (
    BUSINESS_MINOR_HTML,
    BUSINESS_MINOR_URL,
    CHALLENGE_HTML,
    IS_BA_HTML,
    IS_BA_URL,
    RULES_FILE,
    captured_log_lines,
    course,
    file_data,
    key,
    rule,
    rule_data,
)

from coursefit_cornell.catalog import FileRuleCatalog, RuleFileError
from coursefit_cornell.catalog.errors import CatalogYearMismatchError, NotACatalogPageError
from coursefit_cornell.catalog.loader import load_rule_file
from coursefit_cornell.catalog.models import RequirementRule, Verification
from coursefit_cornell.catalog.scraper import scrape_into_file, scrape_program
from coursefit_cornell.catalog.writer import dump_rule_file

FA_ID = "business-minor.financial-accounting"
FINANCIAL_ACCOUNTING = rule(
    FA_ID,
    review={"conditions": [{"condition": {"kind": "unique_credit"}, "basis": "Overview tab"}]},
)
CATALOG = FileRuleCatalog.from_rules([FINANCIAL_ACCOUNTING])
_HADM_ROW = re.compile(
    r'<tr class="odd"><td class="codecol">(?:(?!</tr>).)*HADM%202230(?:(?!</tr>).)*</tr>', re.S
)


def _business_html(edit: str = "") -> str:
    html = BUSINESS_MINOR_HTML.read_text("utf-8")
    if edit == "add_course":
        row = _HADM_ROW.search(html)
        assert row is not None
        html = html.replace(row.group(0), row.group(0) + row.group(0).replace("2230", "2231"), 1)
    elif edit == "rename_finance":
        html = html.replace(
            'areaheader ">Finance</span>', 'areaheader ">Corporate Finance</span>', 1
        )
    return html


def _seeded_file(tmp_path: Path, **fa_changes: Any) -> Path:
    """rules.yaml scraped from the Business minor page, with Financial Accounting edited."""
    path = tmp_path / "rules.yaml"
    scrape_into_file(BUSINESS_MINOR_HTML, "business-minor", path)
    current = load_rule_file(path)
    rules = [r.model_copy(update=fa_changes) if r.id == FA_ID else r for r in current.rules]
    path.write_text(dump_rule_file(current.model_copy(update={"rules": tuple(rules)})), "utf-8")
    load_rule_file(path)  # still valid
    return path


def _rescrape(tmp_path: Path, path: Path, html: str) -> Any:
    page = tmp_path / "page.html"
    page.write_text(html, "utf-8")
    return scrape_into_file(page, "business-minor", path)


def _fa(path: Path) -> RequirementRule:
    return next(r for r in load_rule_file(path).rules if r.id == FA_ID)


VERIFIED = {
    "status": "verified",
    "verification": Verification(verified_by="teammate", verified_on=date(2026, 12, 15)),
}


# 1
def test_s4_unsupported_requirement() -> None:
    catalog = FileRuleCatalog.from_file(RULES_FILE)
    assert catalog.get("is-ba.approved-electives") is None
    assert catalog.get("is-ba.electives") is None
    assert "is-ba.approved-electives" not in {s.id for s in catalog.list_supported("2026-27")}


# 2
def test_s8_assumption_stated() -> None:
    result = CATALOG.match(FINANCIAL_ACCOUNTING, course("AEM 2210"), {})
    assert result.matched
    (assumption,) = result.assumptions
    assert (assumption.key, assumption.overridable) == ("unique_credit__aem_2210", True)


# 3
def test_s8_override() -> None:
    overrides = {"unique_credit__aem_2210": False}
    result = CATALOG.match(FINANCIAL_ACCOUNTING, course("AEM 2210"), overrides)
    assert (result.matched, result.excluded_by) == (False, "unique_credit__aem_2210")
    assert CATALOG.match(FINANCIAL_ACCOUNTING, course("HADM 2230"), overrides).matched


# 4
def test_override_true_is_no_override() -> None:
    aem = course("AEM 2210")
    assert CATALOG.match(
        FINANCIAL_ACCOUNTING, aem, {"unique_credit__aem_2210": True}
    ) == CATALOG.match(FINANCIAL_ACCOUNTING, aem, {})


# 5
def test_advisor_reminder() -> None:
    analytics = rule(
        "is-ba.behavioral-science-social-data-analytics",
        [{"key": "INFO 4940", "conditions": [{"kind": "advisor_approval"}]}, {"key": "INFO 3300"}],
    )
    special = CATALOG.match(analytics, course("INFO 4940"), {})
    assert special.matched
    assert [(a.key, a.overridable) for a in special.assumptions] == [
        ("advisor_approval__info_4940", False)
    ]
    assert CATALOG.match(analytics, course("INFO 3300"), {}).assumptions == ()


# 6
def test_cross_listing() -> None:
    result = CATALOG.match(FINANCIAL_ACCOUNTING, course("XYZ 2210", "AEM 2210"), {})
    assert (result.matched, result.via_cross_listing, result.matched_key) == (
        True,
        True,
        key("AEM 2210"),
    )
    assert [a.key for a in result.assumptions] == [
        "unique_credit__aem_2210",
        "cross_listing__aem_2210",
    ]
    excluded = CATALOG.match(
        FINANCIAL_ACCOUNTING, course("XYZ 2210", "AEM 2210"), {"unique_credit__aem_2210": False}
    )
    assert excluded.excluded_by == "unique_credit__aem_2210"


# 7
def test_not_listed() -> None:
    programming = rule("is-ba.programming-courses", ("CS 1110", "CS 1112"))
    result = CATALOG.match(programming, course("CS 2110"), {})
    assert (result.matched, result.assumptions) == (False, ())


# 8
def test_own_listing_only() -> None:
    production = rule(
        "is-ba.digital-culture-and-production-digital-production",
        ("INFO 3152",),
        review={"own_listing_only": ["INFO 3152"]},
    )
    assert not CATALOG.match(production, course("CS 3152", "INFO 3152"), {}).matched
    assert CATALOG.match(production, course("INFO 3152", "CS 3152"), {}).matched


# 9
def test_choose_n() -> None:
    models = rule("is-ba.networks-crowds-and-markets-models", ("INFO 4220",), courses_required=2)
    result = CATALOG.match(models, course("INFO 4220"), {})
    assert [a.key for a in result.assumptions] == ["courses_required__info_4220"]
    assert "asks for 2 courses" in result.assumptions[0].statement


# 10
@pytest.mark.parametrize(
    ("change", "field", "rule_id"),
    [
        ({"conditions": [{"kind": "double_major"}]}, "rules.0.conditions.0.kind", FA_ID),
        ({"verification": None}, "rules.0", FA_ID),
        (
            {"source_url": "http://catalog.cornell.edu/programs/business-minor/"},
            "rules.0.source_url",
            FA_ID,
        ),
        ({"unmapped_notes": ["See advisor."]}, "rules.0", FA_ID),
    ],
)
def test_fail_closed(tmp_path: Path, change: dict[str, Any], field: str, rule_id: str) -> None:
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump(file_data(rule_data(**change))))
    with pytest.raises(RuleFileError) as info:
        FileRuleCatalog.from_file(path)
    assert (info.value.field, info.value.rule_id) == (field, rule_id)


def test_fail_closed_duplicate_id(tmp_path: Path) -> None:
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump(file_data(rule_data(), rule_data())))
    with pytest.raises(
        RuleFileError, match=f"rule {FA_ID}, field rules.1.id, error duplicate_rule_id"
    ):
        FileRuleCatalog.from_file(path)


# 11
def test_unverified_dropped(tmp_path: Path) -> None:
    rules = [rule_data(f"is-ba.verified-{n}", ("INFO 1200",)) for n in range(3)]
    rules += [
        rule_data(f"is-ba.unverified-{n}", ("INFO 1300",), status="unverified") for n in range(2)
    ]
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump(file_data(*rules)))
    with captured_log_lines() as lines:
        catalog = FileRuleCatalog.from_file(path)
    assert len(catalog.list_supported("2026-27")) == 3
    (loaded,) = [line for line in lines if line["event"] == "catalog_rules_loaded"]
    assert (loaded["verified_count"], loaded["unverified_count"]) == (3, 2)


# 12
def test_rescrape_unchanged(tmp_path: Path) -> None:
    path = tmp_path / "rules.yaml"
    scrape_into_file(BUSINESS_MINOR_HTML, "business-minor", path)
    first = path.read_bytes()
    report = scrape_into_file(BUSINESS_MINOR_HTML, "business-minor", path)
    assert path.read_bytes() == first
    assert len(report.unchanged) == 6 and not (report.added or report.reset_to_unverified)


# 13
def test_rescrape_changed(tmp_path: Path) -> None:
    path = _seeded_file(tmp_path, **VERIFIED)
    assert _fa(path).status == "verified"
    report = _rescrape(tmp_path, path, _business_html("add_course"))
    changed = _fa(path)
    assert (changed.status, changed.verification) == ("unverified", None)
    assert key("HADM 2231") in {e.key for e in changed.courses}
    assert report.reset_to_unverified == (FA_ID,)


# 14
def test_category_removed(tmp_path: Path) -> None:
    path = tmp_path / "rules.yaml"
    scrape_into_file(BUSINESS_MINOR_HTML, "business-minor", path)
    report = _rescrape(tmp_path, path, _business_html("rename_finance"))
    finance = next(r for r in load_rule_file(path).rules if r.id == "business-minor.finance")
    assert finance.status == "removed_from_source"
    assert report.removed_from_source == ("business-minor.finance",)
    assert FileRuleCatalog.from_file(path).get("business-minor.finance") is None


# 15
@pytest.mark.parametrize(
    "html", [CHALLENGE_HTML.read_text("utf-8"), "", "<html><body></body></html>"]
)
def test_challenge_page(html: str) -> None:
    with pytest.raises(NotACatalogPageError):
        scrape_program(html, BUSINESS_MINOR_URL, "business-minor")


# 16
def test_range_category() -> None:
    candidates = scrape_program(IS_BA_HTML.read_text("utf-8"), IS_BA_URL, "is-ba")
    electives = next(c for c in candidates if c.category == "Approved Electives")
    assert "INFO 3000-level or higher" in electives.unmapped_notes
    assert next(
        r for r in load_rule_file(RULES_FILE).rules if r.id == "is-ba.approved-electives"
    ).unmapped_notes
    with pytest.raises(ValueError, match="not_verifiable"):
        rule("is-ba.approved-electives", unmapped_notes=list(electives.unmapped_notes))


# 17
def test_review_condition_survives_a_rescrape(tmp_path: Path) -> None:
    review = FINANCIAL_ACCOUNTING.review
    path = _seeded_file(tmp_path, review=review, **VERIFIED)
    _rescrape(tmp_path, path, _business_html("add_course"))
    after = _fa(path)
    assert after.status == "unverified"
    assert key("HADM 2231") in {e.key for e in after.courses}
    assert after.review == review
    result = FileRuleCatalog.from_rules([]).match(after, course("AEM 2210"), {})
    assert [a.key for a in result.assumptions] == [
        "unique_credit__aem_2210",
        "courses_required__aem_2210",
    ]
    assert result.assumptions[1].statement == (
        "Financial Accounting asks for one course from its list. "
        "CourseFit doesn't track whether you've taken it."
    )


# 18
def test_orphaned_review_entry_condition(tmp_path: Path) -> None:
    review = FINANCIAL_ACCOUNTING.review.model_validate(
        {
            "conditions": [{"condition": {"kind": "unique_credit"}, "basis": "Overview tab"}],
            "entry_conditions": [
                {"key": "HADM 2230", "condition": {"kind": "letter_grade"}, "basis": "x"},
                {"key": "AEM 2210", "condition": {"kind": "letter_grade"}, "basis": "y"},
            ],
        }
    )
    path = _seeded_file(tmp_path, review=review)
    html = re.sub(r"HADM(%20|\s|\xa0)2230", r"HADM\g<1>2299", _business_html())
    report = _rescrape(tmp_path, path, html)
    after = _fa(path)
    assert [c.key for c in after.review.entry_conditions] == [key("AEM 2210")]
    assert after.review.conditions == review.conditions
    assert [(o.rule_id, o.key, str(o.kind)) for o in report.orphaned_review_conditions] == [
        (FA_ID, key("HADM 2230"), "letter_grade")
    ]


# 19
def test_dismissed_note(tmp_path: Path) -> None:
    candidates = scrape_program(IS_BA_HTML.read_text("utf-8"), IS_BA_URL, "is-ba")
    production = next(c for c in candidates if c.category.endswith("Digital Production"))
    (note,) = production.unmapped_notes
    path = tmp_path / "rules.yaml"
    scrape_into_file(IS_BA_HTML, "is-ba", path)
    current = load_rule_file(path)
    rules = [
        r.model_copy(
            update={
                "review": r.review.model_copy(update={"dismissed_notes": (note,)}),
                "source_hash": "sha256:" + "0" * 64,
            }
        )
        if r.source_heading == production.source_heading
        else r
        for r in current.rules
    ]
    path.write_text(dump_rule_file(current.model_copy(update={"rules": tuple(rules)})), "utf-8")
    scrape_into_file(IS_BA_HTML, "is-ba", path)
    after = next(
        r for r in load_rule_file(path).rules if r.source_heading == production.source_heading
    )
    assert after.unmapped_notes == ()
    assert after.review.dismissed_notes == (note,)


# 20
def test_curriculum_tab_only() -> None:
    html = IS_BA_HTML.read_text("utf-8")
    with_overview = scrape_program(html, IS_BA_URL, "is-ba")
    start = html.index('<div id="textcontainer"')
    end = html.index('<div id="curriculumtextcontainer"')
    assert html[start:end].count("sc_courselist") >= 3  # the Overview has its own tables
    without_overview = scrape_program(html[:start] + html[end:], IS_BA_URL, "is-ba")
    assert with_overview == without_overview
    assert all(c.source_url.endswith("#curriculumtextcontainer") for c in with_overview)


# 21
def test_catalog_year() -> None:
    html = BUSINESS_MINOR_HTML.read_text("utf-8")
    assert {c.catalog_year for c in scrape_program(html, BUSINESS_MINOR_URL, "business-minor")} == {
        "2026-27"
    }
    with pytest.raises(CatalogYearMismatchError):
        scrape_program(
            html.replace("2026-2027 Edition", "2027-2028 Edition"),
            BUSINESS_MINOR_URL,
            "business-minor",
        )
