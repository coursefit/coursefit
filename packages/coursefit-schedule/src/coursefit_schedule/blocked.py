"""Blocked time: everything a candidate course must avoid (BR-EX-1, BR-EX-2, BR-EX-6,
BR-EX-7, BR-CN-1 to BR-CN-3; FD Q9).
"""

import bisect
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Literal
from uuid import UUID

from coursefit_contracts import (
    BlockedTimeConstraint,
    BusySet,
    ExcludeCourseConstraint,
    NoClassAfterConstraint,
    NoClassBeforeConstraint,
    Plan,
    Weekday,
)
from coursefit_schedule.calendar import TermCalendar
from coursefit_schedule.expansion import WEEKDAY_INDEX, expand_meetings, expand_weekly
from coursefit_schedule.intervals import Interval, overlaps

_DAY_NAMES = {
    Weekday.MO: "Mon",
    Weekday.TU: "Tue",
    Weekday.WE: "Wed",
    Weekday.TH: "Thu",
    Weekday.FR: "Fri",
    Weekday.SA: "Sat",
    Weekday.SU: "Sun",
}


ClockTime = time
"""Alias so annotations inside ``TimeWindowRule`` (which has a ``time`` field) stay unambiguous."""


class SourceKind(StrEnum):
    """Where a blocked interval or rule came from."""

    WEEKLY_BLOCK = "weekly_block"
    DATED_BLOCKS = "dated_blocks"
    CONSTRAINT = "constraint"
    SELECTION = "selection"
    CREDITS = "credits"


@dataclass(frozen=True, slots=True)
class Source:
    """A source of blocked time. ``key`` groups sources for explanations (BR-IF-1)."""

    kind: SourceKind
    key: str
    label: str
    constraint_id: UUID | None = None


DATED_SOURCE = Source(SourceKind.DATED_BLOCKS, "dated", "one-off busy times")
CREDITS_SOURCE = Source(SourceKind.CREDITS, "credits", "credit limits")
SELECTIONS_KEY = "selections"


@dataclass(frozen=True, slots=True)
class BlockedInterval:
    interval: Interval
    source: Source


@dataclass(frozen=True, slots=True)
class TimeWindowRule:
    """``no_class_before`` / ``no_class_after``: empty ``days`` means every day (BR-CN-1, BR-CN-2)."""

    kind: Literal["no_class_before", "no_class_after"]
    time: time
    days: frozenset[Weekday]
    source: Source

    def violated_by(self, occurrence: Interval) -> bool:
        return self.violated_on(
            _WEEKDAYS[occurrence.start.weekday()], occurrence.start.time(), occurrence.end.time()
        )

    def violated_on(self, day: Weekday, start: ClockTime, end: ClockTime) -> bool:
        """The rule depends only on the weekday and clock times, not the date."""
        if self.days and day not in self.days:
            return False
        if self.kind == "no_class_before":
            return start < self.time
        return end > self.time


_WEEKDAYS = list(Weekday)


def days_label(days: frozenset[Weekday] | tuple[Weekday, ...]) -> str:
    """Student-facing days, e.g. ``"Tue/Thu"``."""
    return "/".join(_DAY_NAMES[d] for d in sorted(days, key=WEEKDAY_INDEX.__getitem__))


def _hhmm(value: time) -> str:
    return value.strftime("%H:%M")


def _range_label(start: time, end: time) -> str:
    return f"{_hhmm(start)}–{_hhmm(end)}"


@dataclass(frozen=True, slots=True)
class BlockedTime:
    """Everything a candidate must avoid, with a sorted index for fast lookups."""

    intervals: tuple[BlockedInterval, ...]
    window_rules: tuple[TimeWindowRule, ...]
    excluded_courses: Mapping[str, Source]
    calendar: TermCalendar
    _starts: tuple[datetime, ...] = field(init=False, repr=False, compare=False)
    _longest: timedelta = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        ordered = tuple(sorted(self.intervals, key=lambda b: (b.interval.start, b.interval.end)))
        object.__setattr__(self, "intervals", ordered)
        object.__setattr__(self, "_starts", tuple(b.interval.start for b in ordered))
        longest = max((b.interval.end - b.interval.start for b in ordered), default=timedelta(0))
        object.__setattr__(self, "_longest", longest)

    def overlapping(self, occurrence: Interval) -> Iterator[BlockedInterval]:
        """Blocked intervals that overlap ``occurrence`` (binary search on starts)."""
        lo = bisect.bisect_left(self._starts, occurrence.start - self._longest)
        hi = bisect.bisect_left(self._starts, occurrence.end)
        for blocked in self.intervals[lo:hi]:
            if overlaps(blocked.interval, occurrence):
                yield blocked

    def sources_for(self, occurrence: Interval) -> Iterator[Source]:
        """Every source that the occurrence violates: overlaps and window rules."""
        for blocked in self.overlapping(occurrence):
            yield blocked.source
        for rule in self.window_rules:
            if rule.violated_by(occurrence):
                yield rule.source

    def keys(self) -> list[str]:
        """Source keys in a stable order: weekly groups, dated, constraints, selections."""
        seen: dict[str, None] = {}
        for blocked in self.intervals:
            seen.setdefault(blocked.source.key, None)
        for rule in self.window_rules:
            seen.setdefault(rule.source.key, None)
        for source in self.excluded_courses.values():
            seen.setdefault(source.key, None)
        return sorted(seen, key=_key_order)

    def source(self, key: str) -> Source:
        """The (first) source with this key."""
        for blocked in self.intervals:
            if blocked.source.key == key:
                return blocked.source
        for rule in self.window_rules:
            if rule.source.key == key:
                return rule.source
        for source in self.excluded_courses.values():
            if source.key == key:
                return source
        raise KeyError(key)


def _key_order(key: str) -> tuple[int, str]:
    prefix = key.split(":", 1)[0]
    rank = {"weekly": 0, "dated": 1, "constraint": 2, "selections": 3}.get(prefix, 4)
    return rank, key


def expand_busy(busy: BusySet, calendar: TermCalendar) -> list[BlockedInterval]:
    """Busy blocks as dated intervals with their sources (BR-EX-1, BR-EX-2).

    Weekly blocks with the same start, end, and date range on different days share one
    source, labeled e.g. ``"Tue/Thu 13:00-17:00"`` (BR-IF-1).
    """
    groups: dict[tuple[time, time, date | None, date | None], set[Weekday]] = {}
    for block in busy.weekly:
        key = (block.start, block.end, block.from_date, block.until_date)
        groups.setdefault(key, set()).add(block.day)
    result: list[BlockedInterval] = []
    for (start, end, from_date, until_date), days in groups.items():
        label = f"{days_label(frozenset(days))} {_range_label(start, end)}"
        if from_date or until_date:
            label += f" ({from_date or 'term start'} to {until_date or 'term end'})"
        source = Source(
            SourceKind.WEEKLY_BLOCK,
            f"weekly:{start}-{end}:{from_date}:{until_date}",
            label,
        )
        for occurrence in expand_weekly(days, start, end, calendar, from_date, until_date):
            result.append(BlockedInterval(occurrence, source))
    for dated in busy.dated:
        result.append(BlockedInterval(Interval(dated.start, dated.end), DATED_SOURCE))
    return result


def blocked_time(
    plan: Plan, calendar: TermCalendar, *, ignore_course: str | None = None
) -> BlockedTime:
    """Build the blocked-time index for a plan (FD Q9: no course lookup).

    Includes busy blocks, constraints, and the snapshot meetings of every selection except
    ``ignore_course`` (used when reselecting a course, BR-EX-6).
    """
    intervals = expand_busy(plan.busy, calendar)
    rules: list[TimeWindowRule] = []
    excluded: dict[str, Source] = {}
    for constraint in plan.constraints:
        source = Source(
            SourceKind.CONSTRAINT,
            f"constraint:{constraint.id}",
            constraint.interpretation,
            constraint.id,
        )
        if isinstance(constraint, BlockedTimeConstraint):
            for occurrence in expand_weekly(
                constraint.days, constraint.start, constraint.end, calendar
            ):
                intervals.append(BlockedInterval(occurrence, source))
        elif isinstance(constraint, NoClassBeforeConstraint | NoClassAfterConstraint):
            rules.append(
                TimeWindowRule(constraint.kind, constraint.time, frozenset(constraint.days), source)
            )
        elif isinstance(constraint, ExcludeCourseConstraint):
            excluded[constraint.course_id] = source
    for selection in plan.selections:
        if selection.course_id == ignore_course:
            continue
        source = Source(
            SourceKind.SELECTION,
            SELECTIONS_KEY,
            f"your selected course {selection.course_id}",
        )
        for section in selection.combination.sections:
            for occurrence in expand_meetings(section, calendar):
                intervals.append(BlockedInterval(occurrence, source))
    return BlockedTime(tuple(intervals), tuple(rules), excluded, calendar)


def without(blocked: BlockedTime, key: str) -> BlockedTime:
    """The same blocked time with every source under ``key`` removed (for explanations)."""
    return BlockedTime(
        tuple(b for b in blocked.intervals if b.source.key != key),
        tuple(r for r in blocked.window_rules if r.source.key != key),
        {c: s for c, s in blocked.excluded_courses.items() if s.key != key},
        blocked.calendar,
    )
