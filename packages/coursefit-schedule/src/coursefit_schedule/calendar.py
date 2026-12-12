"""Term calendar: the SP27 window and the dates with no classes (BR-CAL-1, BR-CAL-2)."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta

from coursefit_contracts import SP27_WINDOW


@dataclass(frozen=True, slots=True)
class DateRange:
    """An inclusive range of dates."""

    first: date
    last: date

    def __post_init__(self) -> None:
        if self.first > self.last:
            raise ValueError("DateRange.first must not be after last")

    def __contains__(self, day: object) -> bool:
        return isinstance(day, date) and self.first <= day <= self.last

    def days(self) -> Iterator[date]:
        """Every date in the range, in order."""
        day = self.first
        while day <= self.last:
            yield day
            day += timedelta(days=1)


@dataclass(frozen=True, slots=True)
class TermCalendar:
    """The term window and the dates on which class meetings don't happen (FD Q2)."""

    window: DateRange
    no_class_dates: frozenset[date]


def _span(first: date, last: date) -> frozenset[date]:
    return frozenset(DateRange(first, last).days())


# Verified 2026-12-12 against the Cornell Registrar, "Academic Calendar 2026-2027":
# https://registrar.cornell.edu/calendars-exams/academic-calendar
#   "Feb 13 - Feb 16 ... February Break/No classes"
#   "Mar 27 - Apr 4 ... Spring Break/No classes"
# MLK Day (Jan 18) is before instruction begins (Jan 25); Memorial Day (May 31) is after
# the term ends (May 22), so neither affects meeting dates.
SP27_FEBRUARY_BREAK = _span(date(2027, 2, 13), date(2027, 2, 16))
SP27_SPRING_BREAK = _span(date(2027, 3, 27), date(2027, 4, 4))

SP27_CALENDAR = TermCalendar(
    window=DateRange(SP27_WINDOW.first_day, SP27_WINDOW.last_day),
    no_class_dates=SP27_FEBRUARY_BREAK | SP27_SPRING_BREAK,
)
"""Spring 2027: Jan 25 - May 22, with February break and spring break removed for classes."""
