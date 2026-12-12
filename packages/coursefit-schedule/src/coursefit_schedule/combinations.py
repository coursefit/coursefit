"""Section combinations: enumeration, fit checks, and feasible sets (BR-CB-1 to BR-CB-5,
BR-EX-4, BR-EX-5, BR-CN-3; FD Q3, Q8).
"""

import itertools
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import time

from coursefit_contracts import Course, Section, SectionCombination, SectionGroup
from coursefit_schedule.blocked import BlockedTime, Source
from coursefit_schedule.expansion import WEEKDAY_INDEX, expand_meetings
from coursefit_schedule.intervals import Interval, sorted_overlap


@dataclass(frozen=True, slots=True)
class Conflict:
    """The first clashing occurrence of a section with one source."""

    class_number: int
    when: Interval
    source: Source


@dataclass(frozen=True, slots=True)
class FitResult:
    """Whether a combination fits, and why not.

    ``excluded_by`` is set when an ``exclude_course`` constraint names the course
    (added during Code Generation; see business-rules.md, BR-CN-3).
    """

    ok: bool
    conflicts: tuple[Conflict, ...] = ()
    tba_sections: tuple[int, ...] = ()
    internal_overlap: bool = False
    excluded_by: Source | None = None


@dataclass(frozen=True, slots=True)
class FeasibleSet:
    """Feasible combinations in deterministic order, capped; ``total`` is the full count."""

    combinations: tuple[SectionCombination, ...]
    total: int


def is_tba(section: Section) -> bool:
    """A non-async section with a TBA meeting can't be scheduled (BR-EX-5, FD Q3)."""
    return not section.is_async and any(m.time_tba for m in section.meetings)


@dataclass
class SectionAnalysis:
    """Per-call cache of a section's occurrences and conflicts (NFR-U3-R2: local only)."""

    blocked: BlockedTime
    occurrences: dict[int, list[Interval]] = field(default_factory=dict)
    conflicts: dict[int, tuple[Conflict, ...]] = field(default_factory=dict)
    compatible: dict[tuple[int, int], bool] = field(default_factory=dict)

    def occ(self, section: Section) -> list[Interval]:
        number = section.class_number
        if number not in self.occurrences:
            self.occurrences[number] = expand_meetings(section, self.blocked.calendar)
        return self.occurrences[number]

    def section_conflicts(self, section: Section) -> tuple[Conflict, ...]:
        """First conflict per source for this section (busy, rules, selections).

        Window rules depend only on weekday and clock time, so they're checked once per
        occurrence pattern (weekday, start, end) rather than once per date.
        """
        number = section.class_number
        if number not in self.conflicts:
            found: dict[str, Conflict] = {}
            rules = self.blocked.window_rules
            checked: set[tuple[int, time, time]] = set()
            for occurrence in self.occ(section):
                for blocked in self.blocked.overlapping(occurrence):
                    key = f"{blocked.source.key}|{blocked.source.label}"
                    if key not in found:
                        found[key] = Conflict(number, occurrence, blocked.source)
                if rules:
                    start, end = occurrence.start.time(), occurrence.end.time()
                    pattern = (occurrence.start.weekday(), start, end)
                    if pattern in checked:
                        continue
                    checked.add(pattern)
                    for rule in rules:
                        key = f"{rule.source.key}|{rule.source.label}"
                        if key not in found and rule.violated_by(occurrence):
                            found[key] = Conflict(number, occurrence, rule.source)
            self.conflicts[number] = tuple(found.values())
        return self.conflicts[number]

    def pair_ok(self, a: Section, b: Section) -> bool:
        """True if two sections of a combination don't overlap each other (BR-CB-3)."""
        key = (min(a.class_number, b.class_number), max(a.class_number, b.class_number))
        if key not in self.compatible:
            self.compatible[key] = sorted_overlap(self.occ(a), self.occ(b)) is None
        return self.compatible[key]

    def internally_ok(self, sections: Sequence[Section]) -> bool:
        return all(self.pair_ok(a, b) for a, b in itertools.combinations(sections, 2))


def components_of(group: SectionGroup) -> list[list[Section]]:
    """Sections per required component, each list sorted by class number (BR-CB-1)."""
    return [
        sorted(
            (s for s in group.sections if s.component == component),
            key=lambda s: s.class_number,
        )
        for component in group.required_components
    ]


def enumerate_combinations(course: Course) -> Iterator[SectionCombination]:
    """Every combination: one section per required component of one group (BR-CB-1).

    Includes TBA and conflicting combinations; use ``feasible_combinations`` to filter.
    """
    for group in course.groups:
        for chosen in itertools.product(*components_of(group)):
            yield SectionCombination.build(course.id, group.index, list(chosen))


def check_combination(combo: SectionCombination, blocked: BlockedTime) -> FitResult:
    """Check one combination against blocked time (BR-SL-3, BR-CN-3, BR-CB-3, BR-EX-5)."""
    analysis = SectionAnalysis(blocked)
    excluded = blocked.excluded_courses.get(combo.course_id)
    conflicts = tuple(c for s in combo.sections for c in analysis.section_conflicts(s))
    tba = tuple(s.class_number for s in combo.sections if is_tba(s))
    internal = not analysis.internally_ok(combo.sections)
    ok = excluded is None and not conflicts and not tba and not internal
    return FitResult(ok, conflicts, tba, internal, excluded)


def _sort_key(combo: SectionCombination) -> tuple[tuple[int, time], tuple[int, ...]]:
    """Earliest weekly start first, async-only last, then class numbers (BR-CB-4)."""
    starts = [
        (WEEKDAY_INDEX[day], meeting.start_time)
        for section in combo.sections
        if not section.is_async
        for meeting in section.meetings
        if meeting.start_time is not None
        for day in meeting.days
    ]
    first = min(starts) if starts else (len(WEEKDAY_INDEX), time.max)
    return first, tuple(s.class_number for s in combo.sections)


def feasible_combinations(
    course: Course,
    blocked: BlockedTime,
    *,
    limit: int | None = None,
    groups: Iterable[SectionGroup] | None = None,
    analysis: SectionAnalysis | None = None,
) -> FeasibleSet:
    """Feasible combinations of ``course`` (optionally only in ``groups``) (BR-CB-2 to BR-CB-5).

    Sections that conflict on their own or are TBA are pruned first, which is safe
    because such a section conflicts in every combination that contains it.
    """
    if course.id in blocked.excluded_courses:
        return FeasibleSet((), 0)
    analysis = analysis or SectionAnalysis(blocked)
    found: list[SectionCombination] = []
    for group in course.groups if groups is None else groups:
        survivors = [
            [s for s in sections if not is_tba(s) and not analysis.section_conflicts(s)]
            for sections in components_of(group)
        ]
        if any(not sections for sections in survivors):
            continue
        for chosen in itertools.product(*survivors):
            if analysis.internally_ok(chosen):
                found.append(SectionCombination.build(course.id, group.index, list(chosen)))
    found.sort(key=_sort_key)
    capped = found if limit is None else found[:limit]
    return FeasibleSet(tuple(capped), len(found))
