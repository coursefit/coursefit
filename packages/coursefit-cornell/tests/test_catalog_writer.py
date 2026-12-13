"""Unit tests: canonical, byte-stable rule-file output (BR-C4-SC-6; NFR Design §3)."""

from c4_support import file_data, rule_data, rule_file

from coursefit_cornell.catalog.loader import parse_rule_file
from coursefit_cornell.catalog.writer import HEADER, dump_rule_file

REVIEWED = rule_data(
    review={
        "conditions": [{"condition": {"kind": "unique_credit"}, "basis": "Overview tab: yes"}],
        "entry_conditions": [
            {"key": "AEM 2210", "condition": {"kind": "unique_credit"}, "basis": "x"},
            {"key": "HADM 2230", "condition": {"kind": "unique_credit"}, "basis": "x"},
        ],
    },
    conditions=[{"kind": "minimum_grade", "grade": "C"}],
    category="null",
)


def test_layout_is_canonical() -> None:
    text = dump_rule_file(rule_file(REVIEWED))
    assert text.startswith(HEADER)
    assert text.endswith("\n") and "\r" not in text
    assert "&" not in text and "*id" not in text  # no anchors for repeated values
    assert "  - id: business-minor.financial-accounting\n" in text
    assert "      - key: AEM 2210\n" in text
    assert "category: 'null'\n" in text  # YAML keywords are quoted
    assert "basis: 'Overview tab: yes'\n" in text
    assert "grade: C\n" in text


def test_empty_fields_are_omitted() -> None:
    text = dump_rule_file(rule_file(rule_data(status="unverified")))
    for omitted in (
        "review:",
        "verification:",
        "unmapped_notes:",
        "conditions:",
        "courses_required:",
    ):
        assert omitted not in text


def test_field_order_follows_the_model() -> None:
    text = dump_rule_file(rule_file(REVIEWED))
    text = text[text.index("rules:") :]
    order = [
        "program:",
        "category:",
        "source_heading:",
        "source_url:",
        "source_hash:",
        "status:",
        "verification:",
        "courses:",
        "conditions:",
        "review:",
    ]
    positions = [text.index("    " + name) for name in order]
    assert positions == sorted(positions)


def test_round_trip_and_byte_stability() -> None:
    parsed = rule_file(
        REVIEWED,
        rule_data(
            "is-ba.core",
            ("INFO 1200", "INFO 1300"),
            status="unverified",
            unmapped_notes=["É café – “quoted”"],
        ),
    )
    once = dump_rule_file(parsed)
    reparsed = parse_rule_file(once.encode())
    assert reparsed == parsed
    assert dump_rule_file(reparsed) == once
    assert "É café – “quoted”" in once  # Unicode written as is


def test_file_data_helper_round_trips() -> None:
    assert parse_rule_file(dump_rule_file(rule_file(*file_data()["rules"])).encode()).rules == ()


GOLDEN = """\
# CourseFit requirement rules for the 2026-27 catalog (C4).
# Written by the C4 scraper. Reviewers edit only `review`, `status`, `verification`,
# an unverified rule's `id`, and `source_heading` (BR-C4-SC-8). Review notes go in the PR.
schema_version: 1
catalog_year: 2026-27
programs:
  - id: business-minor
    name: Business (Minor)
    source_url: https://catalog.cornell.edu/programs/business-minor/
  - id: is-ba
    name: Information Science (BA)
    source_url: https://catalog.cornell.edu/programs/information-science-ba/
rules:
  - id: business-minor.financial-accounting
    program: business-minor
    category: Financial Accounting
    source_heading: Core Requirements | Financial Accounting
    source_url: https://catalog.cornell.edu/programs/business-minor/#curriculumtextcontainer
    source_hash: sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
    status: verified
    verification:
      verified_by: teammate
      verified_on: 2026-12-15
    courses_required: 1
    courses:
      - key: AEM 2210
      - key: HADM 2230
      - key: NCC 5500
        conditions:
          - kind: taken_at_cornell
    review:
      conditions:
        - condition:
            kind: unique_credit
          basis: Overview tab, unique credit paragraph
"""


def test_golden_file() -> None:
    """A small fixed file, byte for byte (NFR Design §3)."""
    fixed = rule_file(
        rule_data(
            category="Financial Accounting",
            source_heading="Core Requirements | Financial Accounting",
            courses_required=1,
            courses=[
                "AEM 2210",
                "HADM 2230",
                {"key": "NCC 5500", "conditions": [{"kind": "taken_at_cornell"}]},
            ],
            review={
                "conditions": [
                    {
                        "condition": {"kind": "unique_credit"},
                        "basis": "Overview tab, unique credit paragraph",
                    }
                ]
            },
        )
    )
    assert dump_rule_file(fixed) == GOLDEN
    assert parse_rule_file(GOLDEN.encode()) == fixed
