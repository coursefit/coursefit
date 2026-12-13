"""Unit tests: canonical, byte-stable rule-file output (BR-C4-SC-6; NFR Design §3)."""

from c4_support import RULES_FILE, file_data, rule_data, rule_file

from coursefit_cornell.catalog.loader import load_rule_file, parse_rule_file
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


def test_repository_rule_file_is_canonical() -> None:
    """rules/2026-27.yaml is exactly what the writer produces (no hand formatting drift)."""
    parsed = load_rule_file(RULES_FILE)
    assert dump_rule_file(parsed).encode() == RULES_FILE.read_bytes()


def test_file_data_helper_round_trips() -> None:
    assert parse_rule_file(dump_rule_file(rule_file(*file_data()["rules"])).encode()).rules == ()
