"""Explaining why nothing fits (BR-IF-1 to BR-IF-6; FR-6.3, US-4.6; FD Q7).

For each source, count the candidates that would have a feasible option if only that
source were relaxed. Each candidate is analyzed once: every section gets the set of
source keys it conflicts with, so a relaxation of key ``k`` keeps the sections whose
keys are a subset of ``{k}``. Nothing is ever relaxed automatically.
"""

import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from coursefit_contracts import BlockingConstraint, Course, Plan
from coursefit_schedule.blocked import (
    CREDITS_SOURCE,
    SELECTIONS_KEY,
    BlockedTime,
    Source,
    SourceKind,
    blocked_time,
)
from coursefit_schedule.calendar import TermCalendar
from coursefit_schedule.combinations import SectionAnalysis, components_of, is_tba
from coursefit_schedule.credits import credit_fit

MAX_REPORTED = 5

_BlockingSource = Literal["busy_blocks", "constraint", "credits", "requirement", "selections"]

_KIND_TO_SOURCE: dict[SourceKind, _BlockingSource] = {
    SourceKind.WEEKLY_BLOCK: "busy_blocks",
    SourceKind.DATED_BLOCKS: "busy_blocks",
    SourceKind.CONSTRAINT: "constraint",
    SourceKind.SELECTION: "selections",
    SourceKind.CREDITS: "credits",
}


@dataclass(frozen=True, slots=True)
class _Candidate:
    course: Course
    excluded_key: str | None
    # per group: (credit-fits normally, credit-fits with no selections, components)
    groups: tuple[tuple[bool, bool, tuple[tuple[tuple[int, frozenset[str]], ...], ...]], ...]
    analysis: SectionAnalysis
    conflict_keys: frozenset[str]


def _analyze(
    course: Course, blocked: BlockedTime, remaining: Decimal, target: Decimal, plan: Plan
) -> _Candidate:
    analysis = SectionAnalysis(blocked)
    limit = plan.goal.per_course_credit_limit
    groups = []
    all_keys: set[str] = set()
    for group in course.groups:
        components = []
        for sections in components_of(group):
            entries = []
            for section in sections:
                if is_tba(section):
                    continue  # never feasible, whatever is relaxed
                keys = frozenset(c.source.key for c in analysis.section_conflicts(section))
                all_keys |= keys
                entries.append((section.class_number, keys))
            components.append(tuple(entries))
        groups.append(
            (
                credit_fit(group, remaining, limit).fits,
                credit_fit(group, target, limit).fits,
                tuple(components),
            )
        )
    excluded = blocked.excluded_courses.get(course.id)
    if excluded is not None:
        all_keys.add(excluded.key)
    return _Candidate(
        course,
        excluded.key if excluded else None,
        tuple(groups),
        analysis,
        frozenset(all_keys),
    )


def _opens(candidate: _Candidate, relaxed: str | None) -> bool:
    """True if the candidate has a feasible option with only ``relaxed`` ignored."""
    if candidate.excluded_key is not None and candidate.excluded_key != relaxed:
        return False
    allowed = frozenset() if relaxed is None else frozenset({relaxed})
    sections_by_number = {s.class_number: s for g in candidate.course.groups for s in g.sections}
    for fits, fits_without_selections, components in candidate.groups:
        credit_ok = (
            True
            if relaxed == CREDITS_SOURCE.key
            else fits_without_selections
            if relaxed == SELECTIONS_KEY
            else fits
        )
        if not credit_ok:
            continue
        survivors = [
            [sections_by_number[n] for n, keys in entries if keys <= allowed]
            for entries in components
        ]
        if any(not s for s in survivors):
            continue
        for chosen in itertools.product(*survivors):
            if candidate.analysis.internally_ok(chosen):
                return True
    return False


def _describe(source: Source, count: int, opened: bool) -> str:
    noun = "course" if count == 1 else "courses"
    if source.kind is SourceKind.CREDITS:
        what = "your remaining credits or per-course limit"
    elif source.kind is SourceKind.SELECTION:
        what = "the courses you already selected"
    elif source.kind is SourceKind.CONSTRAINT:
        what = f'your constraint "{source.label}"'
    elif source.kind is SourceKind.DATED_BLOCKS:
        what = "your one-off busy times"
    else:
        what = f"your {source.label} busy time"
    if opened:
        return f"{count} matching {noun} would fit if you relaxed {what}."
    verb = "conflicts" if count == 1 else "conflict"
    return (
        f"{count} matching {noun} {verb} with {what}, and no single change is enough to open one."
    )


def explain_infeasibility(
    candidates: Sequence[Course], plan: Plan, calendar: TermCalendar
) -> tuple[BlockingConstraint, ...]:
    """Name the sources that block every candidate, ranked by what relaxing them would open.

    Always returns at least one ``BlockingConstraint`` (BR-IF-5).
    """
    if not candidates:
        return (
            BlockingConstraint(
                source="requirement",
                description="No SP27 course matches the requirement and search.",
                affected_course_count=0,
            ),
        )
    blocked = blocked_time(plan, calendar)
    target = plan.goal.target_credits
    remaining = max(Decimal(0), target - plan.selected_credits)
    analyzed = [_analyze(c, blocked, remaining, target, plan) for c in candidates]

    keys = blocked.keys()
    sources = [blocked.source(k) for k in keys] + [CREDITS_SOURCE]
    if SELECTIONS_KEY not in keys and plan.selections:
        sources.append(
            Source(SourceKind.SELECTION, SELECTIONS_KEY, "the courses you already selected")
        )

    # Only courses that are blocked now can be "opened" by a relaxation (BR-IF-2).
    blocked_now = [c for c in analyzed if not _opens(c, None)]
    if not blocked_now:
        return (
            BlockingConstraint(
                source="requirement",
                description="Some matching courses already fit; nothing is blocking them.",
                affected_course_count=0,
            ),
        )
    opened = []
    for order, source in enumerate(sources):
        count = sum(1 for c in blocked_now if _opens(c, source.key))
        if count:
            opened.append((count, order, source))
    if opened:
        ranked = sorted(opened, key=lambda t: (-t[0], t[1]))[:MAX_REPORTED]
        return tuple(_to_blocking(source, count, True) for count, _, source in ranked)

    blocking = []
    for order, source in enumerate(sources):
        count = sum(1 for c in blocked_now if source.key in c.conflict_keys)
        if count:
            blocking.append((count, order, source))
    if blocking:
        ranked = sorted(blocking, key=lambda t: (-t[0], t[1]))[:MAX_REPORTED]
        return tuple(_to_blocking(source, count, False) for count, _, source in ranked)

    if any(all(not g[0] for g in c.groups) for c in blocked_now):
        return (_to_blocking(CREDITS_SOURCE, len(blocked_now), False),)
    return (
        BlockingConstraint(
            source="requirement",
            description="The matching courses have no scheduled meeting times yet (TBA).",
            affected_course_count=len(blocked_now),
        ),
    )


def _to_blocking(source: Source, count: int, opened: bool) -> BlockingConstraint:
    return BlockingConstraint(
        source=_KIND_TO_SOURCE[source.kind],
        constraint_id=source.constraint_id,
        description=_describe(source, count, opened),
        affected_course_count=count,
    )
