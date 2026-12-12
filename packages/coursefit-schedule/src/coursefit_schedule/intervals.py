"""Time intervals in America/New_York and the overlap rule (BR-CAL-1, BR-CAL-3, BR-OV-1, BR-OV-2)."""

from dataclasses import dataclass
from datetime import date, datetime, time

from coursefit_contracts import NEW_YORK


@dataclass(frozen=True, slots=True, order=True)
class Interval:
    """A half-open time interval ``[start, end)`` in America/New_York.

    Every interval uses the single ``NEW_YORK`` zone object, so Python compares the
    datetimes by New York wall-clock time (BR-CAL-3). That keeps a 10:00 meeting at
    10:00 on both sides of the March daylight-saving change, and never turns a block
    that spans the 02:00-03:00 gap into a zero-length interval.
    """

    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.start.tzinfo is not NEW_YORK or self.end.tzinfo is not NEW_YORK:
            raise ValueError("intervals must use the America/New_York zone")
        if self.start >= self.end:
            raise ValueError("interval start must be before end")


def overlaps(a: Interval, b: Interval) -> bool:
    """True if the intervals share any time. Ends are exclusive (BR-OV-1).

    Back-to-back intervals (one ends when the other starts) don't overlap; a one-minute
    overlap does. The check is symmetric (BR-OV-2).
    """
    return a.start < b.end and b.start < a.end


def local_interval(day: date, start: time, end: time) -> Interval:
    """The interval from ``start`` to ``end`` New York wall-clock time on ``day``."""
    return Interval(
        datetime.combine(day, start, tzinfo=NEW_YORK),
        datetime.combine(day, end, tzinfo=NEW_YORK),
    )


def sorted_overlap(a: list[Interval], b: list[Interval]) -> Interval | None:
    """First overlapping interval of ``a`` against ``b``, or None. Both lists must be sorted.

    A linear merge, so comparing two sections' occurrences costs O(len(a) + len(b)).
    """
    i = j = 0
    while i < len(a) and j < len(b):
        if overlaps(a[i], b[j]):
            return a[i]
        if a[i].end <= b[j].end:
            i += 1
        else:
            j += 1
    return None
