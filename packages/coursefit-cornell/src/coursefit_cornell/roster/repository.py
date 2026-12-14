"""Roster repository protocol, snapshot info, the shared index, and the in-memory repository
(C5 domain-entities.md; BR-C5-RD-1 to RD-5).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Protocol

from coursefit_contracts import Course, CourseKey
from coursefit_cornell.roster.mapping import FIELD_MAP_VERSION


def listing_key(key: CourseKey) -> str:
    """``CourseKey`` as stored in ``listing_keys``: ``"INFO 2950"``."""
    return f"{key.subject} {key.catalog_number}"


def listing_keys(course: Course) -> list[str]:
    """The course's own key plus its linked keys, own key first."""
    return [listing_key(course.key), *(listing_key(k) for k in course.cross_listings)]


@dataclass(frozen=True, slots=True)
class SnapshotInfo:
    """Describes the live snapshot of a term."""

    snapshot_id: int
    term: str
    created_at: datetime
    field_map_version: str
    course_count: int
    subject_count: int
    carried_forward_subjects: tuple[str, ...] = ()
    skipped_classes: int = 0

    def age_hours(self, now: datetime | None = None) -> float:
        current = now or datetime.now(UTC)
        return (current - self.created_at).total_seconds() / 3600


@dataclass
class CourseIndex:
    """In-memory lookups over one snapshot (used by both repositories)."""

    courses: tuple[Course, ...]
    by_id: dict[str, Course] = field(default_factory=dict)
    by_own_key: dict[str, list[Course]] = field(default_factory=dict)
    by_linked_key: dict[str, list[Course]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for course in sorted(self.courses, key=lambda c: c.id):
            self.by_id[course.id] = course
            self.by_own_key.setdefault(listing_key(course.key), []).append(course)
            for key in listing_keys(course)[1:]:
                self.by_linked_key.setdefault(key, []).append(course)

    def resolve(self, key: CourseKey) -> str | None:
        """Own listing first, then any listing that links to the key; lowest ID wins (BR-C5-RD-3)."""
        text = listing_key(key)
        for table in (self.by_own_key, self.by_linked_key):
            matches = table.get(text)
            if matches:
                return matches[0].id
        return None

    def linked(self, course_id: str) -> list[Course]:
        """The course plus every listing it links to or that links to it (BR-C5-RD-4)."""
        course = self.by_id.get(course_id)
        if course is None:
            return []
        group: dict[str, Course] = {course.id: course}
        for key in listing_keys(course)[1:]:
            for other in self.by_own_key.get(key, []):
                group[other.id] = other
        for other in self.by_linked_key.get(listing_key(course.key), []):
            group[other.id] = other
        return [group[i] for i in sorted(group)]


class RosterRepository(Protocol):
    """Reads serve the active snapshot only and never call Cornell (BR-C5-RL-4)."""

    async def all_courses(self, term: str) -> list[Course]: ...
    async def get_course(self, term: str, course_id: str) -> Course | None: ...
    async def resolve_cross_listing(self, term: str, key: CourseKey) -> str | None: ...
    async def linked_listings(self, term: str, course_id: str) -> list[Course]: ...
    async def snapshot_info(self, term: str) -> SnapshotInfo | None: ...
    async def replace_snapshot(
        self,
        term: str,
        courses: Sequence[Course],
        carry_forward_subjects: Sequence[str] = (),
        *,
        skipped_classes: int = 0,
        subject_count: int | None = None,
        deadline: timedelta = ...,
    ) -> SnapshotInfo: ...


class InMemoryRosterRepository:
    """The ``RosterRepository`` protocol over in-memory lists (stubs and tests; BR-C5-RD-5)."""

    def __init__(self, courses: Iterable[Course] = (), term: str = "SP27") -> None:
        self._snapshots: dict[str, tuple[SnapshotInfo, CourseIndex]] = {}
        self._next_id = 1
        initial = list(courses)
        if initial:
            self._store(term, initial, (), 0, None)

    def _store(
        self,
        term: str,
        courses: Sequence[Course],
        carried: Sequence[str],
        skipped: int,
        subject_count: int | None,
    ) -> SnapshotInfo:
        info = SnapshotInfo(
            snapshot_id=self._next_id,
            term=term,
            created_at=datetime.now(UTC),
            field_map_version=FIELD_MAP_VERSION,
            course_count=len(courses),
            subject_count=subject_count
            if subject_count is not None
            else len({c.subject for c in courses}),
            carried_forward_subjects=tuple(sorted(carried)),
            skipped_classes=skipped,
        )
        self._next_id += 1
        self._snapshots[term] = (info, CourseIndex(tuple(courses)))
        return info

    def _index(self, term: str) -> CourseIndex | None:
        entry = self._snapshots.get(term)
        return entry[1] if entry else None

    async def all_courses(self, term: str) -> list[Course]:
        index = self._index(term)
        return list(index.courses) if index else []

    async def get_course(self, term: str, course_id: str) -> Course | None:
        index = self._index(term)
        return index.by_id.get(course_id) if index else None

    async def resolve_cross_listing(self, term: str, key: CourseKey) -> str | None:
        index = self._index(term)
        return index.resolve(key) if index else None

    async def linked_listings(self, term: str, course_id: str) -> list[Course]:
        index = self._index(term)
        return index.linked(course_id) if index else []

    async def snapshot_info(self, term: str) -> SnapshotInfo | None:
        entry = self._snapshots.get(term)
        return entry[0] if entry else None

    async def replace_snapshot(
        self,
        term: str,
        courses: Sequence[Course],
        carry_forward_subjects: Sequence[str] = (),
        *,
        skipped_classes: int = 0,
        subject_count: int | None = None,
        deadline: timedelta = timedelta(seconds=90),
    ) -> SnapshotInfo:
        """New courses plus the previous snapshot's rows for ``carry_forward_subjects``."""
        previous = self._index(term)
        carried_subjects = set(carry_forward_subjects)
        fresh = {c.id: c for c in courses}
        merged = dict(fresh)
        if previous is not None:
            for course in previous.courses:
                if course.subject in carried_subjects and course.id not in fresh:
                    merged[course.id] = course
        ordered = [merged[i] for i in sorted(merged)]
        return self._store(term, ordered, carry_forward_subjects, skipped_classes, subject_count)
