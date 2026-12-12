"""Hypothesis strategies for U3 property tests (PBT-07). U5 can reuse them.

They build on ``coursefit_contracts.testing.strategies`` and add intervals, calendars,
and plans whose selections are valid for given courses.
"""

from datetime import date, datetime, time, timedelta

from hypothesis import strategies as st

from coursefit_contracts import NEW_YORK, SP27_WINDOW, Course, Plan
from coursefit_contracts.testing import strategies as cs
from coursefit_schedule.calendar import DateRange, TermCalendar
from coursefit_schedule.intervals import Interval

TERM = DateRange(SP27_WINDOW.first_day, SP27_WINDOW.last_day)

courses = cs.courses
"""Small generated courses (at most 3 groups x 3 components x 3 sections), so brute-force
enumeration stays fast for the oracle test (NFR-U3-T2)."""


@st.composite
def intervals(draw: st.DrawFn, day: date | None = None) -> Interval:
    """A New York wall-clock interval inside one term day, minute precision."""
    when = day or draw(st.dates(TERM.first, TERM.last))
    start = draw(st.integers(0, 23 * 60 + 58))
    end = draw(st.integers(start + 1, 23 * 60 + 59))
    return Interval(
        datetime.combine(when, time(start // 60, start % 60), tzinfo=NEW_YORK),
        datetime.combine(when, time(end // 60, end % 60), tzinfo=NEW_YORK),
    )


@st.composite
def calendars(draw: st.DrawFn) -> TermCalendar:
    """The SP27 window with a random set of no-class dates."""
    dates = draw(st.sets(st.dates(TERM.first, TERM.last), max_size=15))
    return TermCalendar(TERM, frozenset(dates))


@st.composite
def plans_without_selections(draw: st.DrawFn) -> Plan:
    """Generated plans (busy time, constraints, credits) with no selections.

    Built from the parts rather than from ``cs.plans()``: generating and discarding
    selections would build whole courses and trip Hypothesis's ``too_slow`` check.
    """
    created = datetime(2026, 12, 1, tzinfo=NEW_YORK)
    return Plan(
        id=draw(st.uuids(version=4)),
        client_id=draw(st.uuids(version=4)),
        goal=draw(cs.goals()),
        busy=draw(cs.busy_sets()),
        constraints=tuple(draw(st.lists(cs.constraints(), max_size=4, unique_by=lambda c: c.id))),
        created_at=created,
        last_activity=created,
    )


@st.composite
def course_lists(draw: st.DrawFn, max_size: int = 4) -> list[Course]:
    """Courses with distinct IDs and class numbers across the whole list."""
    result: list[Course] = []
    seen_numbers: set[int] = set()
    for course in draw(st.lists(courses(), max_size=max_size, unique_by=lambda c: c.id)):
        numbers = {s.class_number for g in course.groups for s in g.sections}
        if numbers & seen_numbers:
            continue
        seen_numbers |= numbers
        result.append(course)
    return result


def shifted(interval: Interval, minutes: int) -> Interval:
    """The same interval moved by ``minutes`` (wall clock)."""
    delta = timedelta(minutes=minutes)
    return Interval(interval.start + delta, interval.end + delta)
