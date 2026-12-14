"""Postgres roster repository (BR-C5-SW-1 to SW-3, BR-C5-RD-1 to RD-4; NFR-C5-P1 to P3;
C5 NFR Design 2.1 and 2.2).

Reads use a per-instance cache keyed by the active snapshot ID. Snapshot rows are never
modified after insert, so a cached snapshot can't go stale or mix with another. Writes
happen only in ``replace_snapshot``: one transaction ending with a one-row pointer update.
"""

import time
from collections.abc import Sequence
from datetime import timedelta

from pydantic import ValidationError

from coursefit_contracts import Course, CourseKey
from coursefit_cornell.roster.mapping import FIELD_MAP_VERSION
from coursefit_cornell.roster.repository import CourseIndex, SnapshotInfo, listing_keys
from coursefit_platform.db import Database, JobTimeouts
from coursefit_platform.observability import emit_metric, get_logger

SWAP_TIMEOUTS = JobTimeouts(
    statement=timedelta(seconds=60),
    lock=timedelta(seconds=5),
    idle_in_transaction=timedelta(seconds=10),
)
"""NFR-C5-J3: the swap transaction's limits (replace U1's 120 s placeholder)."""

DEFAULT_SWAP_DEADLINE = timedelta(seconds=90)
"""Used when a caller (tests, the U7 CLI) passes no deadline; above every swap limit."""

_COLUMNS = ("snapshot_id", "course_id", "subject", "catalog_number", "listing_keys", "data")

_log = get_logger("coursefit.roster")


class PostgresRosterRepository:
    """The ``RosterRepository`` protocol on U1's ``Database``. Build one per Lambda instance."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._cache: dict[str, tuple[int, SnapshotInfo, CourseIndex]] = {}

    # ---------------------------------------------------------------- reads
    async def _active_id(self, term: str) -> int | None:
        row = await self._db.fetch_one(
            "SELECT snapshot_id FROM roster_active WHERE term = %s", [term]
        )
        return None if row is None else int(row["snapshot_id"])

    async def _current(self, term: str) -> tuple[SnapshotInfo, CourseIndex] | None:
        """The active snapshot, from the cache unless the pointer moved (NFR Design 2.1)."""
        snapshot_id = await self._active_id(term)
        if snapshot_id is None:
            self._cache.pop(term, None)
            return None
        cached = self._cache.get(term)
        if cached is not None and cached[0] == snapshot_id:
            return cached[1], cached[2]
        return await self._load(term, snapshot_id)

    async def _load(self, term: str, snapshot_id: int) -> tuple[SnapshotInfo, CourseIndex] | None:
        started = time.perf_counter()
        meta = await self._db.fetch_one(
            "SELECT id, term, created_at, field_map_version, course_count, subject_count, "
            "carried_forward_subjects, skipped_classes FROM roster_snapshot WHERE id = %s",
            [snapshot_id],
        )
        if meta is None:
            return None
        rows = await self._db.fetch_all(
            "SELECT data FROM roster_course WHERE snapshot_id = %s ORDER BY course_id",
            [snapshot_id],
        )
        courses: list[Course] = []
        invalid = 0
        for row in rows:
            try:
                courses.append(Course.model_validate(row["data"]))  # BR-C5-RD-2
            except ValidationError:
                invalid += 1
        info = SnapshotInfo(
            snapshot_id=int(meta["id"]),
            term=str(meta["term"]),
            created_at=meta["created_at"],
            field_map_version=str(meta["field_map_version"]),
            course_count=int(meta["course_count"]),
            subject_count=int(meta["subject_count"]),
            carried_forward_subjects=tuple(meta["carried_forward_subjects"] or ()),
            skipped_classes=int(meta["skipped_classes"]),
        )
        index = CourseIndex(tuple(courses))
        self._cache[term] = (snapshot_id, info, index)
        elapsed_ms = (time.perf_counter() - started) * 1000
        emit_metric("roster_cache_load_ms", elapsed_ms, {"term": term})
        emit_metric("roster_snapshot_age_hours", info.age_hours(), {"term": term})
        _log.info(
            "roster_cache_loaded",
            term=term,
            snapshot_id=snapshot_id,
            course_count=len(courses),
            latency_ms=round(elapsed_ms, 1),
        )
        if invalid:
            _log.warning("roster_rows_invalid", term=term, skipped_count=invalid)
        return info, index

    async def all_courses(self, term: str) -> list[Course]:
        current = await self._current(term)
        return list(current[1].courses) if current else []

    async def get_course(self, term: str, course_id: str) -> Course | None:
        current = await self._current(term)
        return current[1].by_id.get(course_id) if current else None

    async def resolve_cross_listing(self, term: str, key: CourseKey) -> str | None:
        current = await self._current(term)
        return current[1].resolve(key) if current else None

    async def linked_listings(self, term: str, course_id: str) -> list[Course]:
        current = await self._current(term)
        return current[1].linked(course_id) if current else []

    async def snapshot_info(self, term: str) -> SnapshotInfo | None:
        current = await self._current(term)
        return current[0] if current else None

    # ---------------------------------------------------------------- the swap
    async def replace_snapshot(
        self,
        term: str,
        courses: Sequence[Course],
        carry_forward_subjects: Sequence[str] = (),
        *,
        skipped_classes: int = 0,
        subject_count: int | None = None,
        deadline: timedelta = DEFAULT_SWAP_DEADLINE,
    ) -> SnapshotInfo:
        """Write a new snapshot and make it live in one transaction (BR-C5-SW-1).

        Order: snapshot row, COPY new courses, copy forward failed subjects, set counts,
        move the pointer, delete snapshots older than the previous one. Any error rolls
        everything back, so the previous snapshot stays live (BR-C5-SW-3).
        """
        carried = sorted(set(carry_forward_subjects))
        async with self._db.transaction(SWAP_TIMEOUTS, deadline):
            previous = await self._active_id(term)
            created = await self._db.fetch_one(
                "INSERT INTO roster_snapshot (term, field_map_version, course_count, "
                "subject_count, carried_forward_subjects, skipped_classes) "
                "VALUES (%s, %s, 0, 0, %s, %s) RETURNING id, created_at",
                [term, FIELD_MAP_VERSION, carried, skipped_classes],
            )
            if created is None:
                raise RuntimeError("roster_snapshot insert returned no row")
            new_id = int(created["id"])
            await self._db.copy_rows(
                "roster_course",
                _COLUMNS,
                (
                    (
                        new_id,
                        course.id,
                        course.subject,
                        course.catalog_number,
                        listing_keys(course),
                        course.model_dump_json(),
                    )
                    for course in _unique(courses)
                ),
            )
            if previous is not None and carried:
                await self._db.execute(
                    "INSERT INTO roster_course (snapshot_id, course_id, subject, catalog_number, "
                    "listing_keys, data) SELECT %s, course_id, subject, catalog_number, "
                    "listing_keys, data FROM roster_course "
                    "WHERE snapshot_id = %s AND subject = ANY(%s) "
                    "ON CONFLICT (snapshot_id, course_id) DO NOTHING",
                    [new_id, previous, carried],
                )
            counts = await self._db.fetch_one(
                "SELECT count(*) AS courses, count(DISTINCT subject) AS subjects "
                "FROM roster_course WHERE snapshot_id = %s",
                [new_id],
            )
            if counts is None:
                raise RuntimeError("roster_course count returned no row")
            course_count = int(counts["courses"])
            subjects = subject_count if subject_count is not None else int(counts["subjects"])
            await self._db.execute(
                "UPDATE roster_snapshot SET course_count = %s, subject_count = %s WHERE id = %s",
                [course_count, subjects, new_id],
            )
            await self._db.execute(
                "INSERT INTO roster_active (term, snapshot_id) VALUES (%s, %s) "
                "ON CONFLICT (term) DO UPDATE SET snapshot_id = EXCLUDED.snapshot_id, "
                "swapped_at = now()",
                [term, new_id],
            )
            keep = [new_id] if previous is None else [new_id, previous]
            await self._db.execute(
                "DELETE FROM roster_snapshot WHERE term = %s AND id <> ALL(%s)", [term, keep]
            )
        self._cache.pop(term, None)  # the next read loads the new snapshot
        info = SnapshotInfo(
            snapshot_id=new_id,
            term=term,
            created_at=created["created_at"],
            field_map_version=FIELD_MAP_VERSION,
            course_count=course_count,
            subject_count=subjects,
            carried_forward_subjects=tuple(carried),
            skipped_classes=skipped_classes,
        )
        emit_metric("roster_snapshot_age_hours", 0.0, {"term": term})
        return info


def _unique(courses: Sequence[Course]) -> list[Course]:
    """First occurrence of each course ID wins (BR-C5-RF-6)."""
    seen: dict[str, Course] = {}
    for course in courses:
        seen.setdefault(course.id, course)
    return list(seen.values())
