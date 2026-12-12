"""Expanding weekly patterns and meetings into dated intervals (BR-EX-1 to BR-EX-5)."""

from collections.abc import Iterable, Iterator
from datetime import date, time, timedelta

from coursefit_contracts import Section, Weekday
from coursefit_schedule.calendar import DateRange, TermCalendar
from coursefit_schedule.intervals import Interval, local_interval

WEEKDAY_INDEX: dict[Weekday, int] = {day: i for i, day in enumerate(Weekday)}
_WEEK = timedelta(days=7)
"""Weekday to ``date.weekday()`` number (Monday is 0)."""


def matching_dates(
    days: Iterable[Weekday],
    first: date,
    last: date,
    window: DateRange,
    skip: frozenset[date] = frozenset(),
) -> Iterator[date]:
    """Dates between ``first`` and ``last`` (clipped to ``window``) that fall on ``days``."""
    start, end = max(first, window.first), min(last, window.last)
    if start > end:
        return
    found: list[date] = []
    for weekday in {WEEKDAY_INDEX[d] for d in days}:
        day = start + timedelta(days=(weekday - start.weekday()) % 7)
        while day <= end:
            if day not in skip:
                found.append(day)
            day += _WEEK
    yield from sorted(found)


def expand_weekly(
    days: Iterable[Weekday],
    start: time,
    end: time,
    calendar: TermCalendar,
    from_date: date | None = None,
    until_date: date | None = None,
) -> list[Interval]:
    """A weekly busy pattern over the term. Busy time ignores break dates (BR-EX-1, BR-EX-7)."""
    first = from_date or calendar.window.first
    last = until_date or calendar.window.last
    return [
        local_interval(day, start, end)
        for day in matching_dates(days, first, last, calendar.window)
    ]


def expand_meetings(section: Section, calendar: TermCalendar) -> list[Interval]:
    """Every dated occurrence of a section's meetings, sorted (BR-EX-3 to BR-EX-5).

    - Meetings use their own dates (not the section's) and skip no-class dates.
    - Asynchronous sections produce no intervals, even if they list meetings.
    - TBA meetings produce no intervals (a combination with one is not feasible; see
      ``combinations.is_tba``).
    """
    if section.is_async:
        return []
    occurrences: list[Interval] = []
    for meeting in section.meetings:
        if meeting.time_tba or meeting.start_time is None or meeting.end_time is None:
            continue
        for day in matching_dates(
            meeting.days,
            meeting.start_date,
            meeting.end_date,
            calendar.window,
            calendar.no_class_dates,
        ):
            occurrences.append(local_interval(day, meeting.start_time, meeting.end_time))
    occurrences.sort()
    return occurrences
