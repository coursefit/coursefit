"""Unit tests: offline extraction from the committed saved pages (BR-C4-SC-1 to SC-3)."""

import pytest
from c4_support import (
    BUSINESS_MINOR_HTML,
    BUSINESS_MINOR_URL,
    CHALLENGE_HTML,
    IS_BA_HTML,
    IS_BA_URL,
)

from coursefit_cornell.catalog.errors import CatalogYearMismatchError, NotACatalogPageError
from coursefit_cornell.catalog.scraper import CandidateRule, scrape_program
from coursefit_cornell.catalog.scraper.extract import _map_footnote, _quantity
from coursefit_cornell.catalog.scraper.normalize import (
    catalog_year,
    clean,
    course_codes,
    rule_id,
    slug,
    source_hash,
)

EDITION = "<span>2026-2027 Edition</span>"


def _page(body: str, edition: str = EDITION) -> str:
    return f'<html><body>{edition}<div id="curriculumtextcontainer">{body}</div></body></html>'


def _table(*rows: str) -> str:
    return '<table class="sc_courselist"><tbody>' + "".join(rows) + "</tbody></table>"


def _course(code: str, sup: str = "") -> str:
    sup_html = f"<sup>{sup}</sup>" if sup else ""
    return f'<tr><td class="codecol"><a href="/search/?P=x">{code}</a>{sup_html}</td><td>Title</td><td class="hourscol">3</td></tr>'


def _comment(text: str, sup: str = "") -> str:
    sup_html = f"<sup>{sup}</sup>" if sup else ""
    return f'<tr><td colspan="2"><span class="courselistcomment">{text}</span>{sup_html}</td><td class="hourscol"></td></tr>'


def _scrape(body: str) -> list[CandidateRule]:
    return scrape_program(_page(body), BUSINESS_MINOR_URL, "business-minor")


@pytest.fixture(scope="module")
def is_ba() -> dict[str, CandidateRule]:
    return {
        c.category: c for c in scrape_program(IS_BA_HTML.read_text("utf-8"), IS_BA_URL, "is-ba")
    }


@pytest.fixture(scope="module")
def business() -> dict[str, CandidateRule]:
    html = BUSINESS_MINOR_HTML.read_text("utf-8")
    return {c.category: c for c in scrape_program(html, BUSINESS_MINOR_URL, "business-minor")}


# ---------------------------------------------------------------- normalize
def test_normalize_helpers() -> None:
    assert clean(" a  b \n") == "a b"
    assert slug("UX (User Experience): Design in Context") == "ux-user-experience-design-in-context"
    assert rule_id("is-ba", "Programming Courses") == "is-ba.programming-courses"
    long_id = rule_id("is-ba", "Information Ethics, Law, and Policy: Frameworks and Institutions")
    assert len(long_id) <= 64 and not long_id.endswith("-")
    assert rule_id("is-ba", "!!!") == "is-ba.category"
    assert course_codes("or INFO 1260 / CS 1110") == [("INFO", "1260"), ("CS", "1110")]
    assert course_codes("INFO 3000-level or higher") == []


def test_catalog_year_normalization() -> None:
    assert catalog_year("2026-2027 Edition") == "2026-27"
    with pytest.raises(CatalogYearMismatchError, match="found missing"):
        catalog_year("no edition here")
    with pytest.raises(CatalogYearMismatchError, match="found 2026-28"):
        catalog_year("2026-2028 Edition")


def test_source_hash_ignores_whitespace_only() -> None:
    assert source_hash(["Heading", "AEM 2210  Title"]) == source_hash(
        [" Heading ", "", "AEM 2210 Title"]
    )
    assert source_hash(["Heading", "AEM 2210"]) != source_hash(["Heading", "AEM 2211"])


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Specific topics approved by advisor.", "advisor_approval"),
        ("Taken for a letter grade.", "letter_grade"),
        ("Must be taken at Cornell.", "taken_at_cornell"),
        ("Unique credit rule.", "unique_credit"),
        ('Completed with a minimum grade of "C" or better.', "minimum_grade"),
        ("Students must take the INFO version of INFO 3152.", None),
        ("Due to an overlap in content, not both.", None),
        ("Topics approved by advisor, except INFO 4910.", None),
    ],
)
def test_footnote_phrases_match_whole_sentences(text: str, kind: str | None) -> None:
    mapped = _map_footnote(text)
    assert (mapped.kind.value if mapped else None) == kind


@pytest.mark.parametrize(
    ("text", "n"),
    [
        ("Choose Two Courses", 2),
        ("Select one of the following:", 1),
        ("Core (5 required courses):", 5),
        ("Choose 3 Courses", 3),
        ("Choose One Course for Option 1, Choose 3 Courses for Option 2", None),
        ("Programming Courses", None),
    ],
)
def test_quantity(text: str, n: int | None) -> None:
    assert _quantity(text) == n


# ---------------------------------------------------------------- saved pages
def test_is_ba_categories(is_ba: dict[str, CandidateRule]) -> None:
    assert len(is_ba) == 29
    programming = is_ba["Programming Courses"]
    assert [str(e.key.subject + " " + e.key.catalog_number) for e in programming.courses] == [
        "CS 1110",
        "CS 1112",
    ]
    assert programming.source_heading == "Programming and Math Requirements | Programming Courses"
    assert programming.source_url == IS_BA_URL + "#curriculumtextcontainer"
    assert programming.catalog_year == "2026-27"
    statistics = is_ba["Statistics Courses"]
    assert [e.key.catalog_number for e in statistics.courses] == ["2700", "2200", "3110"]
    assert is_ba["Core"].courses_required == 5


def test_is_ba_advisor_approval_on_special_topics(is_ba: dict[str, CandidateRule]) -> None:
    concentrations = [c for c in is_ba.values() if ":" in c.category]
    with_4940 = [
        c
        for c in concentrations
        if any(e.key.subject == "INFO" and e.key.catalog_number == "4940" for e in c.courses)
    ]
    assert len(with_4940) >= 10
    for candidate in with_4940:
        entry = next(
            e
            for e in candidate.courses
            if e.key.catalog_number == "4940" and e.key.subject == "INFO"
        )
        assert [c.kind.value for c in entry.conditions] == ["advisor_approval"]
    analytics = is_ba["Behavioral Science: Social Data Analytics"]
    assert analytics.courses_required == 1
    assert [e.key for e in analytics.courses if e.conditions] == [
        e.key for e in analytics.courses if e.key.catalog_number == "4940"
    ]


def test_is_ba_subsections_merge_into_their_category(is_ba: dict[str, CandidateRule]) -> None:
    context = is_ba["Behavioral Science: Behavior in Context"]
    assert len(context.courses) == 8
    assert not any(c.category.startswith("C1") for c in is_ba.values())


def test_is_ba_electives_and_unmapped_notes(is_ba: dict[str, CandidateRule]) -> None:
    electives = is_ba["Approved Electives"]
    assert electives.courses_required is None
    assert "INFO 3000-level or higher" in electives.unmapped_notes
    assert "Except for INFO 4910, INFO 4997, and INFO 4998." in electives.unmapped_notes
    production = is_ba["Digital Culture and Production: Digital Production"]
    assert production.unmapped_notes == (
        "Students must take the INFO version of INFO 3152. CS 3152 does not count towards the major.",
    )
    assert (
        is_ba["Digital Culture and Production: Digital Culture and History"].courses_required
        is None
    )


def test_business_minor_area_headers(business: dict[str, CandidateRule]) -> None:
    assert list(business) == [
        "Statistics",
        "Microeconomics",
        "Introduction to Management",
        "Introduction to Marketing",
        "Financial Accounting",
        "Finance",
    ]
    accounting = business["Financial Accounting"]
    assert [f"{e.key.subject} {e.key.catalog_number}" for e in accounting.courses] == [
        "AEM 2210",
        "HADM 2230",
        "NCC 5500",
    ]
    assert accounting.courses_required == 1
    assert accounting.source_heading == "Core Requirements | Financial Accounting"
    assert all(not c.unmapped_notes for c in business.values())


def test_scrape_is_deterministic() -> None:
    html = IS_BA_HTML.read_text("utf-8")
    assert scrape_program(html, IS_BA_URL, "is-ba") == scrape_program(html, IS_BA_URL, "is-ba")


# ---------------------------------------------------------------- refusals
@pytest.mark.parametrize(
    ("html", "reason"),
    [
        ("", "no_curriculum_tab"),
        (CHALLENGE_HTML.read_text("utf-8"), "no_curriculum_tab"),
        (_page("<h3>Nothing</h3>"), "no_course_lists"),
        (
            '<div id="textcontainer">' + _table(_course("AEM 2210")) + "</div>" + EDITION,
            "no_curriculum_tab",
        ),
    ],
)
def test_not_a_catalog_page(html: str, reason: str) -> None:
    with pytest.raises(NotACatalogPageError) as info:
        scrape_program(html, BUSINESS_MINOR_URL, "business-minor")
    assert info.value.reason == reason


def test_wrong_or_missing_edition() -> None:
    body = "<h4>Finance</h4>" + _table(_course("AEM 2241"))
    with pytest.raises(CatalogYearMismatchError, match="found 2027-28"):
        scrape_program(
            _page(body, "<span>2027-2028 Edition</span>"), BUSINESS_MINOR_URL, "business-minor"
        )
    with pytest.raises(CatalogYearMismatchError, match="found missing"):
        scrape_program(_page(body, ""), BUSINESS_MINOR_URL, "business-minor")


def test_deep_nesting_is_refused_not_crashed() -> None:
    html = "<div>" * 100_000 + '<div id="curriculumtextcontainer"></div>'
    with pytest.raises((NotACatalogPageError, CatalogYearMismatchError)):
        scrape_program(html, BUSINESS_MINOR_URL, "business-minor")


# ---------------------------------------------------------------- synthetic blocks
def test_scripts_comments_and_attributes_are_ignored() -> None:
    plain = _scrape("<h4>Finance</h4>" + _table(_course("AEM 2241")))
    noisy = _scrape(
        '<h4 data-x="1">Finance<script>alert("x")</script><!-- AEM 9999 --></h4>'
        "<style>td{}</style>"
        + _table(_course("AEM 2241")).replace("<tr>", '<tr class="odd" title="z">')
    )
    assert plain == noisy


def test_footnotes_attach_to_courses_or_category() -> None:
    body = (
        "<h4>Choose one:</h4><h4>Topics</h4>"
        + _table(_course("INFO 4940", "1"), _course("INFO 4100"), _comment("Any INFO course", "2"))
        + '<dl class="sc_footnotes"><dt>1</dt><dd>Specific topics approved by advisor.</dd>'
        "<dt>2</dt><dd>Taken for a letter grade.</dd><dt>3</dt><dd>Never referenced.</dd></dl>"
    )
    (candidate,) = _scrape(body)
    assert [c.kind.value for c in candidate.courses[0].conditions] == ["advisor_approval"]
    assert candidate.courses[1].conditions == ()
    assert [c.kind.value for c in candidate.conditions] == ["letter_grade"]
    assert candidate.unmapped_notes == ("Any INFO course",)


def test_hash_changes_with_courses_and_footnotes_only() -> None:
    base = (
        "<h4>Finance</h4>"
        + _table(_course("AEM 2241", "1"))
        + '<dl class="sc_footnotes"><dt>1</dt><dd>Note A.</dd></dl>'
    )
    (one,) = _scrape(base)
    (same,) = _scrape(base.replace("<h4>", "<h4  class='x'>"))
    (course_changed,) = _scrape(base.replace("AEM 2241", "AEM 2242"))
    (note_changed,) = _scrape(base.replace("Note A.", "Note B."))
    assert one.source_hash == same.source_hash
    assert one.source_hash != course_changed.source_hash
    assert one.source_hash != note_changed.source_hash


def test_enumerated_headings_get_their_section() -> None:
    body = "<h3>Data Science</h3><h4>A. Data Analysis: Choose One Course</h4>" + _table(
        _course("INFO 3300")
    )
    (candidate,) = _scrape(body)
    assert candidate.category == "Data Science: Data Analysis"
    assert candidate.source_heading == "Data Science | A. Data Analysis: Choose One Course"
    assert candidate.courses_required == 1
