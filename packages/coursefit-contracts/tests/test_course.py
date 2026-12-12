"""Example tests for the course models (BR-CO-1 to BR-CO-11)."""

from datetime import date, time
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from coursefit_contracts import Course, Meeting, Section, SectionCombination, SectionGroup
from coursefit_contracts.fixtures import ASYNC_ONLY, LECTURE_WITH_LAB, TBA_SECTION

START, END = date(2027, 1, 25), date(2027, 5, 22)


def meeting(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "days": ["TU", "TH"],
        "start_time": "10:10",
        "end_time": "11:25",
        "start_date": START,
        "end_date": date(2027, 5, 11),
    }
    return base | overrides


def section(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "class_number": 10234,
        "component": "LEC",
        "section_code": "001",
        "start_date": START,
        "end_date": END,
        "meetings": [meeting()],
    }
    return base | overrides


def test_meeting_accepts_roster_shape() -> None:
    m = Meeting.model_validate(meeting())
    assert m.start_time == time(10, 10)


@pytest.mark.parametrize(
    "overrides",
    [
        {"start_time": "11:25", "end_time": "10:10"},  # start after end
        {"start_time": "10:10", "end_time": "10:10"},  # zero length
        {"days": []},  # no days
        {"end_time": None},  # half a time
        {"time_tba": True},  # TBA with times
        {"start_date": date(2027, 5, 12)},  # dates reversed
        {"start_time": "10:10-05:00"},  # time zone on a local time
        {"room": "Gates G01"},  # unknown field
    ],
)
def test_meeting_rejects(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Meeting.model_validate(meeting(**overrides))


def test_tba_meeting_has_no_times() -> None:
    tba = TBA_SECTION.groups[0].sections[0].meetings[0]
    assert tba.time_tba and tba.start_time is None and tba.days == ()


def test_section_needs_a_meeting_unless_async() -> None:
    with pytest.raises(ValidationError):
        Section.model_validate(section(meetings=[]))
    assert Section.model_validate(section(meetings=[], is_async=True)).is_async


def test_async_section_may_list_meetings() -> None:
    assert ASYNC_ONLY.groups[0].sections[0].meetings


def test_meeting_must_lie_within_section_dates() -> None:
    with pytest.raises(ValidationError):
        Section.model_validate(section(end_date=date(2027, 3, 1)))


def group(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "index": 0,
        "credits_min": 4,
        "credits_max": 4,
        "required_components": ["LEC", "LAB"],
        "sections": [section(), section(class_number=10235, component="LAB", section_code="401")],
    }
    return base | overrides


@pytest.mark.parametrize(
    "overrides",
    [
        {"credits_min": 5},  # min above max
        {"required_components": ["LEC", "LEC"]},  # duplicates
        {"required_components": ["LEC", "LAB", "DIS"]},  # DIS has no section
        {"required_components": ["LEC"]},  # LAB section not allowed
        {"required_components": []},
        {"credits_max": Decimal("4.1")},
    ],
)
def test_group_rejects(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        SectionGroup.model_validate(group(**overrides))


def course(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "364037-1",
        "subject": "INFO",
        "catalog_number": "2955",
        "title": "A course",
        "groups": [group()],
    }
    return base | overrides


@pytest.mark.parametrize(
    "overrides",
    [
        {"groups": []},
        {"groups": [group(index=1)]},  # index must match position
        {"groups": [group(), group(index=1)]},  # duplicate class numbers across groups
        {"cross_listings": [{"subject": "INFO", "catalog_number": "2955"}]},  # itself
        {"subject": "info"},
        {"catalog_number": "295"},
        {"title": "x" * 301},
        {"term": "FA26"},
    ],
)
def test_course_rejects(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Course.model_validate(course(**overrides))


def test_combination_build_sorts_and_derives_id() -> None:
    lec, lab = LECTURE_WITH_LAB.groups[0].sections[0], LECTURE_WITH_LAB.groups[0].sections[1]
    combo = SectionCombination.build(LECTURE_WITH_LAB.id, 0, [lab, lec])
    assert combo.id == "90101+90102"
    assert [s.class_number for s in combo.sections] == [90101, 90102]
    LECTURE_WITH_LAB.check_combination(combo)


def test_combination_rejects_mismatched_id() -> None:
    lec = LECTURE_WITH_LAB.groups[0].sections[0]
    with pytest.raises(ValidationError):
        SectionCombination(id="1+2", course_id=LECTURE_WITH_LAB.id, group_index=0, sections=(lec,))


def test_check_combination_needs_every_required_component() -> None:
    lec = LECTURE_WITH_LAB.groups[0].sections[0]
    lecture_only = SectionCombination.build(LECTURE_WITH_LAB.id, 0, [lec])
    with pytest.raises(ValueError, match="one section per required component"):
        LECTURE_WITH_LAB.check_combination(lecture_only)


def test_models_are_frozen() -> None:
    with pytest.raises(ValidationError):
        LECTURE_WITH_LAB.title = "changed"  # type: ignore[misc]
