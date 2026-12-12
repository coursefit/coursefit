"""Expanding busy time and meetings (BR-EX-1 to BR-EX-7)."""

from datetime import date, time

from coursefit_contracts import BusySet, Weekday, WeeklyBlock
from coursefit_contracts.fixtures import (
    ASYNC_ONLY,
    BACK_TO_BACK_A,
    LECTURE_WITH_LAB,
    PARTIAL_TERM,
    TBA_SECTION,
)
from coursefit_schedule import SP27_CALENDAR, expand_busy, expand_meetings

CAL = SP27_CALENDAR


def test_meetings_skip_breaks_and_use_meeting_dates() -> None:
    lecture = LECTURE_WITH_LAB.groups[0].sections[0]  # TR 10:10, Jan 25 - May 11
    days = [o.start.date() for o in expand_meetings(lecture, CAL)]
    assert days[0] == date(2027, 1, 26)  # first Tuesday
    assert days[-1] == date(2027, 5, 11)
    assert date(2027, 2, 16) not in days  # Tuesday of February break
    assert not any(date(2027, 3, 27) <= d <= date(2027, 4, 4) for d in days)
    assert all(o.start.time() == time(10, 10) for o in expand_meetings(lecture, CAL))
    # 16 Tuesdays (Jan 26 - May 11) + 15 Thursdays (Jan 28 - May 6), minus Feb 16, Mar 30, Apr 1
    assert len(days) == 31 - 3


def test_mwf_count() -> None:
    section = BACK_TO_BACK_A.groups[0].sections[0]
    assert all(o.start.weekday() in (0, 2, 4) for o in expand_meetings(section, CAL))


def test_partial_term_section_stops_early() -> None:
    occurrences = expand_meetings(PARTIAL_TERM.groups[0].sections[0], CAL)
    assert max(o.start.date() for o in occurrences) <= date(2027, 3, 12)


def test_async_and_tba_produce_no_intervals() -> None:
    assert expand_meetings(ASYNC_ONLY.groups[0].sections[0], CAL) == []
    assert expand_meetings(TBA_SECTION.groups[0].sections[0], CAL) == []


def test_weekly_busy_ignores_breaks_and_groups_days() -> None:
    busy = BusySet(
        weekly=(
            WeeklyBlock(day=Weekday.TU, start=time(13), end=time(17)),
            WeeklyBlock(day=Weekday.TH, start=time(13), end=time(17)),
        )
    )
    blocked = expand_busy(busy, CAL)
    days = {b.interval.start.date() for b in blocked}
    assert date(2027, 2, 16) in days  # break Tuesday is still busy
    assert {b.source.label for b in blocked} == {"Tue/Thu 13:00–17:00"}
    assert len({b.source.key for b in blocked}) == 1


def test_weekly_busy_respects_from_and_until() -> None:
    busy = BusySet(
        weekly=(
            WeeklyBlock(
                day=Weekday.MO,
                start=time(9),
                end=time(10),
                from_date=date(2027, 3, 1),
                until_date=date(2027, 3, 15),
            ),
        )
    )
    assert [b.interval.start.date() for b in expand_busy(busy, CAL)] == [
        date(2027, 3, 1),
        date(2027, 3, 8),
        date(2027, 3, 15),
    ]
