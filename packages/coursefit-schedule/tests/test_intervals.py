"""Intervals, overlap, and the calendar (BR-OV-1, BR-OV-2, BR-CAL-1 to BR-CAL-3)."""

from datetime import UTC, date, datetime, time, timedelta

import pytest

from coursefit_contracts import NEW_YORK
from coursefit_schedule import SP27_CALENDAR, DateRange, Interval, local_interval, overlaps
from coursefit_schedule.intervals import sorted_overlap

DAY = date(2027, 2, 3)


def iv(start: str, end: str, day: date = DAY) -> Interval:
    return local_interval(day, time.fromisoformat(start), time.fromisoformat(end))


def test_back_to_back_does_not_overlap() -> None:
    assert not overlaps(iv("14:00", "15:00"), iv("15:00", "16:00"))
    assert not overlaps(iv("15:00", "16:00"), iv("14:00", "15:00"))


def test_one_minute_overlap_conflicts() -> None:
    assert overlaps(iv("14:00", "15:00"), iv("14:59", "16:00"))


def test_containment_and_identity_overlap() -> None:
    assert overlaps(iv("09:00", "17:00"), iv("12:00", "13:00"))
    assert overlaps(iv("12:00", "13:00"), iv("12:00", "13:00"))


def test_different_days_do_not_overlap() -> None:
    assert not overlaps(iv("09:00", "10:00"), iv("09:00", "10:00", DAY + timedelta(days=1)))


def test_interval_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        iv("10:00", "09:00")
    with pytest.raises(ValueError):
        iv("10:00", "10:00")
    utc = datetime(2027, 2, 3, 15, tzinfo=UTC)
    with pytest.raises(ValueError):
        Interval(utc, utc + timedelta(hours=1))


def test_wall_clock_across_daylight_saving() -> None:
    before = iv("10:00", "11:00", date(2027, 3, 12))
    after = iv("10:00", "11:00", date(2027, 3, 15))
    assert before.start.utcoffset() == timedelta(hours=-5)
    assert after.start.utcoffset() == timedelta(hours=-4)
    assert after.start.time() == time(10, 0)
    gap = iv("01:30", "03:30", date(2027, 3, 14))  # spans the 02:00-03:00 gap
    assert gap.start < gap.end


def test_sorted_overlap_merge() -> None:
    a = [iv("09:00", "10:00"), iv("13:00", "14:00")]
    assert sorted_overlap(a, [iv("10:00", "11:00")]) is None
    assert sorted_overlap(a, [iv("10:00", "11:00"), iv("13:30", "13:45")]) == a[1]


def test_sp27_calendar_breaks() -> None:
    no_class = SP27_CALENDAR.no_class_dates
    assert date(2027, 2, 15) in no_class and date(2027, 2, 16) in no_class
    assert date(2027, 2, 17) not in no_class
    assert date(2027, 3, 29) in no_class and date(2027, 4, 2) in no_class
    assert date(2027, 4, 5) not in no_class
    assert len(no_class) == 4 + 9
    assert SP27_CALENDAR.window == DateRange(date(2027, 1, 25), date(2027, 5, 22))
    assert NEW_YORK.key == "America/New_York"


def test_date_range() -> None:
    with pytest.raises(ValueError):
        DateRange(date(2027, 2, 2), date(2027, 2, 1))
    assert list(DateRange(date(2027, 2, 1), date(2027, 2, 3)).days())[-1] == date(2027, 2, 3)
