"""C5 mapping rules (field-mapping.md; BR-C5-MP-1 to MP-9)."""

from datetime import time
from decimal import Decimal
from typing import Any

import pytest
from c5_support import FIXTURE_CLASSES, mapped, raw

from coursefit_contracts import Weekday
from coursefit_cornell.roster import (
    MappingError,
    SkipReason,
    clean_text,
    format_pattern,
    format_time,
    map_class,
    parse_pattern,
    parse_raw_class,
    parse_time,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("12:00AM", time(0, 0)),
        ("12:30PM", time(12, 30)),
        ("02:55PM", time(14, 55)),
        ("11:59PM", time(23, 59)),
        ("09:05AM", time(9, 5)),
    ],
)
def test_parse_time(text: str, expected: time) -> None:
    assert parse_time(text) == expected
    assert format_time(expected) == text


@pytest.mark.parametrize("bad", ["2:55PM", "13:00PM", "00:10AM", "10:60AM", "10:00", "", "10:00pm"])
def test_parse_time_rejects(bad: str) -> None:
    with pytest.raises(MappingError) as err:
        parse_time(bad)
    assert err.value.reason is SkipReason.BAD_TIME


@pytest.mark.parametrize(
    ("pattern", "days"),
    [
        ("MWF", (Weekday.MO, Weekday.WE, Weekday.FR)),
        ("TR", (Weekday.TU, Weekday.TH)),
        ("Su", (Weekday.SU,)),
        ("S", (Weekday.SA,)),
        ("SSu", (Weekday.SA, Weekday.SU)),
        ("FSSu", (Weekday.FR, Weekday.SA, Weekday.SU)),
        ("MTWRFSSu", tuple(Weekday)),
    ],
)
def test_parse_pattern(pattern: str, days: tuple[Weekday, ...]) -> None:
    assert parse_pattern(pattern) == days
    assert format_pattern(days) == pattern


@pytest.mark.parametrize("bad", ["X", "MX", "u", "mw"])
def test_parse_pattern_rejects(bad: str) -> None:
    with pytest.raises(MappingError) as err:
        parse_pattern(bad)
    assert err.value.reason is SkipReason.BAD_PATTERN


def test_clean_text() -> None:
    assert clean_text("  a\x07b\n c ", 100) == "ab\n c"
    assert clean_text(None, 10) == ""
    long = clean_text("x" * 400, 300)
    assert len(long) == 300 and long.endswith("…")


@pytest.mark.parametrize("name", FIXTURE_CLASSES)
def test_every_real_fixture_maps(name: str) -> None:
    course = mapped(name)
    obj = raw(name)
    assert course.id == f"{obj['crseId']}-{obj['crseOfferNbr']}"
    assert course.key not in course.cross_listings
    assert len(course.groups) == len(obj["enrollGroups"])


def _mutated(name: str, path: list[Any], value: Any) -> dict[str, Any]:
    data = raw(name)
    target: Any = data
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] = value
    return data


@pytest.mark.parametrize(
    ("path", "value", "reason"),
    [
        (["catalogNbr"], "29", SkipReason.BAD_CATALOG_NUMBER),
        (
            ["enrollGroups", 0, "classSections", 0, "meetings", 0, "timeStart"],
            "25:00PM",
            SkipReason.BAD_TIME,
        ),
        (
            ["enrollGroups", 0, "classSections", 0, "meetings", 0, "pattern"],
            "MXQ",
            SkipReason.BAD_PATTERN,
        ),
        (["enrollGroups", 0, "classSections", 0, "startDt"], "2027-01-25", SkipReason.BAD_DATE),
        (["enrollGroups", 0, "unitsMinimum"], 0.3, SkipReason.BAD_CREDITS),
        (["enrollGroups", 0, "unitsMaximum"], 31.0, SkipReason.BAD_CREDITS),
        (["enrollGroups", 0, "componentsRequired"], ["LECTURE"], SkipReason.BAD_COMPONENT),
        (["crseOfferNbr"], 0, SkipReason.BAD_COURSE_ID),
        (["subject"], "info", SkipReason.INVALID_MODEL),
    ],
)
def test_bad_values_are_skipped_with_a_reason(
    path: list[Any], value: Any, reason: SkipReason
) -> None:
    with pytest.raises(MappingError) as err:
        map_class(parse_raw_class(_mutated("cs_2043_half_credit", path, value)))
    assert err.value.reason is reason


def test_missing_required_fields_are_bad_raw() -> None:
    data = raw("cs_2043_half_credit")
    del data["crseId"]
    with pytest.raises(MappingError) as err:
        parse_raw_class(data)
    assert err.value.reason is SkipReason.BAD_RAW


def test_unknown_fields_are_ignored() -> None:
    data = raw("cs_2043_half_credit") | {"brandNewRosterField": {"x": 1}}
    assert mapped("cs_2043_half_credit") == map_class(parse_raw_class(data))


def test_mapping_is_deterministic() -> None:
    assert mapped("biog_1500_lec_lab") == mapped("biog_1500_lec_lab")


def test_prerequisite_and_restriction_text() -> None:
    data = raw("cs_2043_half_credit") | {
        "catalogPrereq": "CS 1110.",
        "catalogCoreq": "CS 2110.",
        "catalogEnrollmentPriority": "Primarily for: majors.",
        "catalogForbiddenOverlaps": "CS 2044",
    }
    course = map_class(parse_raw_class(data))
    assert course.prerequisite_text == "Prerequisite: CS 1110. Corequisite: CS 2110."
    assert course.restriction_text == "Primarily for: majors. Forbidden overlaps: CS 2044"
    empty = raw("cs_2043_half_credit") | {
        k: None
        for k in (
            "catalogPrereq",
            "catalogCoreq",
            "catalogEnrollmentPriority",
            "catalogForbiddenOverlaps",
        )
    }
    bare = map_class(parse_raw_class(empty))
    assert bare.prerequisite_text is None and bare.restriction_text is None


def test_subject_codes_up_to_eight_letters() -> None:  # UNILWYL (7) is a real SP27 subject
    course = map_class(parse_raw_class(raw("cs_2043_half_credit") | {"subject": "UNILWYL"}))
    assert course.subject == "UNILWYL"


def test_credits_are_exact_decimals() -> None:
    assert mapped("cs_2043_half_credit").groups[0].credits_min == Decimal("1.5")
