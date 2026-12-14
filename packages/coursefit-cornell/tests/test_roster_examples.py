"""The example cases from real SP27 classes (business-logic-model.md, section 4)."""

from datetime import date, time
from decimal import Decimal

from c5_support import mapped

from coursefit_contracts import CourseKey, Weekday
from coursefit_cornell.roster import InMemoryRosterRepository


def test_lecture_plus_required_lab() -> None:
    course = mapped("biog_1500_lec_lab")
    group = course.groups[0]
    assert group.required_components == ("LEC", "LAB")
    assert {s.component for s in group.sections} == {"LEC", "LAB"}
    assert sum(s.component == "LAB" for s in group.sections) >= 20


def test_variable_and_fractional_credits() -> None:
    variable = mapped("info_9900_variable").groups[0]
    assert (variable.credits_min, variable.credits_max) == (Decimal(1), Decimal(15))
    assert mapped("cs_2043_half_credit").groups[0].credits_min == Decimal("1.5")


def test_async_section_keeps_its_listed_meeting() -> None:
    course = mapped("cs_6816_async_7w2")
    async_sections = [s for g in course.groups for s in g.sections if s.is_async]
    assert async_sections and async_sections[0].meetings
    assert async_sections[0].meetings[0].start_time == time(9, 30)


def test_partial_term_and_session_code() -> None:
    course = mapped("cs_6816_async_7w2")
    assert any(g.session_code == "7W2" for g in course.groups)
    section = course.groups[0].sections[0]
    assert section.start_date == date(2027, 3, 17) and section.end_date == date(2027, 5, 22)


def test_weekend_patterns() -> None:
    days = {
        m.days
        for g in mapped("pe_1601_weekend_partial").groups
        for s in g.sections
        for m in s.meetings
    }
    assert (Weekday.WE,) in days and (Weekday.SU,) in days and (Weekday.SA, Weekday.SU) in days


def test_cross_listed_pair() -> None:
    info, cs = mapped("info_1260_crosslisted"), mapped("cs_1340_crosslisted")
    assert info.id != cs.id
    assert CourseKey(subject="CS", catalog_number="1340") in info.cross_listings
    assert CourseKey(subject="INFO", catalog_number="1260") in cs.cross_listings


async def test_cross_listing_resolution_and_linked_listings() -> None:
    info, cs = mapped("info_1260_crosslisted"), mapped("cs_1340_crosslisted")
    repo = InMemoryRosterRepository([info, cs])
    assert (
        await repo.resolve_cross_listing("SP27", CourseKey(subject="CS", catalog_number="1340"))
        == cs.id
    )
    assert [c.id for c in await repo.linked_listings("SP27", info.id)] == sorted([info.id, cs.id])


def test_tba_meeting() -> None:
    meetings = [m for g in mapped("info_7090_tba").groups for s in g.sections for m in s.meetings]
    tba = [m for m in meetings if m.time_tba]
    assert tba and tba[0].days == () and tba[0].start_time is None


def test_multiple_enroll_groups() -> None:
    assert len(mapped("stsci_6970_multi_group").groups) == 2
    groups = mapped("info_4940_groups_differ").groups
    credits = {(g.credits_min, g.credits_max) for g in groups}
    assert (Decimal(3), Decimal(3)) in credits and (Decimal(1), Decimal(4)) in credits
