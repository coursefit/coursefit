"""The roster refresh job (BR-C5-RF-1 to RF-7, BR-C5-RL-2; NFR-C5-J1 to J4, M1 to M4;
C5 NFR Design 1.2, 1.3, 4, and 5).

Flow: take the advisory lock, fetch every subject (1 request per second), map each class,
check the thresholds, then swap in one transaction. Nothing is written until every fetch
has finished, and a failed refresh leaves the previous snapshot live.
"""

import time
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import timedelta
from enum import StrEnum
from typing import Any, Protocol

from coursefit_contracts import Course, Term
from coursefit_cornell.roster.client import RosterRequestError
from coursefit_cornell.roster.mapping import (
    SP27_FIELD_MAP,
    FieldMap,
    MappingError,
    SkipReason,
    map_class,
)
from coursefit_cornell.roster.raw import parse_raw_class
from coursefit_cornell.roster.repository import RosterRepository, SnapshotInfo
from coursefit_platform.observability import emit_metric, get_logger

LOCK_NAME = "coursefit.roster_refresh"
MAX_FAILED_SUBJECT_SHARE = 0.10  # BR-C5-RF-4, FD Q7
MAX_SKIPPED_CLASS_SHARE = 0.05  # BR-C5-RF-4, FD Q3
CONSECUTIVE_FAILURES_TO_STOP = 5  # NFR Design 1.2, Q1
FETCH_CUTOFF = timedelta(minutes=7)  # NFR-C5-J2
SWAP_RESERVE = timedelta(seconds=75)  # swap statement limit (60 s) plus margin, NFR Design 1.3

_log = get_logger("coursefit.roster")


class RefreshOutcome(StrEnum):
    SWAPPED = "swapped"
    FAILED_KEPT_PREVIOUS = "failed_kept_previous"
    ALREADY_RUNNING = "already_running"


@dataclass(frozen=True)
class RefreshReport:
    """Counts and codes only: no course text, no student data (BR-C5-RF-7)."""

    outcome: RefreshOutcome
    term: str
    subjects_total: int = 0
    subjects_failed: tuple[str, ...] = ()
    classes_fetched: int = 0
    classes_skipped: int = 0
    skipped_by_reason: Mapping[SkipReason, int] = field(default_factory=dict)
    requests_made: int = 0
    snapshot: SnapshotInfo | None = None
    failure: str | None = None


class RefreshLock(Protocol):
    """One refresh at a time across every process (BR-C5-RL-2)."""

    async def try_acquire(self) -> bool: ...
    async def release(self) -> None: ...


class RosterSource(Protocol):
    """What the refresher needs from ``RosterClient`` (a fake in tests)."""

    requests_made: int

    async def subjects(self, roster: str) -> list[str]: ...
    async def search_classes(self, roster: str, subject: str) -> list[Mapping[str, Any]]: ...


class AdvisoryLock:
    """A Postgres session-level advisory lock on the job's one connection (NFR Design 4).

    It's held outside any transaction while fetching, and Postgres releases it if the
    connection closes, so there's never a stale lock.
    """

    def __init__(self, db: Any, name: str = LOCK_NAME) -> None:
        self._db = db
        self._name = name

    async def try_acquire(self) -> bool:
        row = await self._db.fetch_one(
            "SELECT pg_try_advisory_lock(hashtext(%s)) AS locked", [self._name]
        )
        return bool(row and row["locked"])

    async def release(self) -> None:
        await self._db.fetch_one("SELECT pg_advisory_unlock(hashtext(%s))", [self._name])


class NullLock:
    """For tests and the in-memory repository: always free."""

    async def try_acquire(self) -> bool:
        return True

    async def release(self) -> None:
        return None


class RosterRefresher:
    """Fetch SP27 from Cornell and swap in a new snapshot."""

    def __init__(
        self,
        client: RosterSource,
        repository: RosterRepository,
        *,
        lock: RefreshLock | None = None,
        field_map: FieldMap = SP27_FIELD_MAP,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._repo = repository
        self._lock = lock or NullLock()
        self._field_map = field_map
        self._clock = clock

    async def refresh(self, term: Term = "SP27", *, deadline: timedelta) -> RefreshReport:
        """Run one refresh. ``deadline`` is the job's remaining time (U1-NFR-T7)."""
        started = self._clock()
        if not await self._lock.try_acquire():
            report = RefreshReport(RefreshOutcome.ALREADY_RUNNING, term)
            self._record(report, started)
            return report
        try:
            report = await self._run(term, deadline, started)
        finally:
            await self._lock.release()
        self._record(report, started)
        return report

    def _elapsed(self, started: float) -> timedelta:
        return timedelta(seconds=self._clock() - started)

    async def _run(self, term: Term, deadline: timedelta, started: float) -> RefreshReport:
        def failed(reason: str, **counts: Any) -> RefreshReport:
            return RefreshReport(
                RefreshOutcome.FAILED_KEPT_PREVIOUS,
                term,
                requests_made=self._client.requests_made,
                failure=reason,
                **counts,
            )

        try:
            subjects = await self._client.subjects(term)
        except RosterRequestError:
            return failed("subjects_unavailable")
        if not subjects:
            return failed("subjects_unavailable")

        courses: dict[str, Course] = {}
        skipped: Counter[SkipReason] = Counter()
        failed_subjects: list[str] = []
        fetched = 0
        in_a_row = 0
        cutoff = min(FETCH_CUTOFF, deadline - SWAP_RESERVE)
        for subject in subjects:
            if self._elapsed(started) >= cutoff:
                return failed("fetch_cutoff", subjects_total=len(subjects))
            try:
                raw_classes = await self._client.search_classes(term, subject)
            except RosterRequestError:
                failed_subjects.append(subject)
                in_a_row += 1
                if in_a_row >= CONSECUTIVE_FAILURES_TO_STOP:
                    return failed(
                        "cornell_unavailable",
                        subjects_total=len(subjects),
                        subjects_failed=tuple(failed_subjects),
                    )
                continue
            in_a_row = 0
            for obj in raw_classes:
                fetched += 1
                try:
                    course = map_class(parse_raw_class(obj), self._field_map, term)
                except MappingError as exc:
                    skipped[exc.reason] += 1
                    continue
                courses.setdefault(course.id, course)  # BR-C5-RF-6

        counts: dict[str, Any] = {
            "subjects_total": len(subjects),
            "subjects_failed": tuple(failed_subjects),
            "classes_fetched": fetched,
            "classes_skipped": sum(skipped.values()),
            "skipped_by_reason": dict(skipped),
        }
        if len(failed_subjects) > MAX_FAILED_SUBJECT_SHARE * len(subjects):
            return failed("too_many_failed_subjects", **counts)
        if fetched and sum(skipped.values()) > MAX_SKIPPED_CLASS_SHARE * fetched:
            return failed("too_many_skipped", **counts)
        if not courses:
            return failed("no_courses", **counts)
        remaining = deadline - self._elapsed(started)
        if remaining <= SWAP_RESERVE:
            return failed("deadline", **counts)
        try:
            snapshot = await self._repo.replace_snapshot(
                term,
                list(courses.values()),
                failed_subjects,
                skipped_classes=sum(skipped.values()),
                subject_count=len(subjects),
                deadline=remaining,
            )
        except Exception as exc:  # any swap failure keeps the previous snapshot (BR-C5-SW-3)
            _log.error("roster_swap_failed", exc=exc, term=term)
            return failed("swap_failed", **counts)
        return RefreshReport(
            RefreshOutcome.SWAPPED,
            term,
            requests_made=self._client.requests_made,
            snapshot=snapshot,
            **counts,
        )

    def _record(self, report: RefreshReport, started: float) -> None:
        """Counts-only metrics and one log event (NFR-C5-M1, M4)."""
        term = report.term
        duration_ms = self._elapsed(started).total_seconds() * 1000
        emit_metric("roster_refresh_outcome", 1, {"outcome": report.outcome.value, "term": term})
        emit_metric("roster_refresh_requests", report.requests_made, {"term": term})
        emit_metric("roster_refresh_failed_subjects", len(report.subjects_failed), {"term": term})
        emit_metric("roster_refresh_skipped_classes", report.classes_skipped, {"term": term})
        emit_metric("roster_refresh_duration_ms", duration_ms, {"term": term})
        extra: dict[str, object] = {"reason": report.failure} if report.failure else {}
        _log.info(
            "roster_refresh_finished",
            term=term,
            outcome=report.outcome.value,
            **extra,
            request_count=report.requests_made,
            subject_count=report.subjects_total,
            failed_count=len(report.subjects_failed),
            skipped_count=report.classes_skipped,
            course_count=report.snapshot.course_count if report.snapshot else 0,
            carried_count=len(report.snapshot.carried_forward_subjects) if report.snapshot else 0,
            latency_ms=round(duration_ms, 1),
        )
