"""The SP27 roster snapshot file (domain-entities.md, RosterSnapshotFile; CG Q1 and Q2).

``build_snapshot`` fetches the snapshot once with C5's own ``RosterClient`` and ``map_class``
(one request per second); no other HTTP client is written. ``load_snapshot`` reads the
committed file for every benchmark run, so runs are offline and see the same courses.
"""

import hashlib
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from coursefit_bench.errors import SnapshotError
from coursefit_contracts import Course
from coursefit_contracts.values import Term
from coursefit_cornell.roster import (
    SP27_FIELD_MAP,
    MappingError,
    RosterClient,
    map_class,
    parse_raw_class,
)

TERM: Term = "SP27"
DEFAULT_SUBJECTS: tuple[str, ...] = ("INFO", "CS", "STSCI", "COMM", "ORIE")
DEFAULT_SNAPSHOT = Path("benchmark/data/roster-SP27.json")
MAX_SNAPSHOT_BYTES = 50 * 1024 * 1024

_COURSES: TypeAdapter[list[Course]] = TypeAdapter(list[Course])


@dataclass(frozen=True)
class Snapshot:
    """A loaded snapshot: its courses and the SHA-256 of the file's bytes (NFR-U8-R3)."""

    path: Path
    courses: tuple[Course, ...]
    sha256: str


@dataclass(frozen=True)
class SnapshotBuild:
    """What ``build_snapshot`` wrote."""

    path: Path
    course_count: int
    classes_fetched: int
    skipped_by_reason: dict[str, int] = field(default_factory=dict)
    sha256: str = ""
    requests_made: int = 0


def load_snapshot(path: Path) -> Snapshot:
    """Read and validate a snapshot file as U0 ``Course`` records (NFR-U8-S3)."""
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise SnapshotError(f"snapshot {path.name}: file not found") from exc
    if size > MAX_SNAPSHOT_BYTES:
        raise SnapshotError(f"snapshot {path.name}: larger than {MAX_SNAPSHOT_BYTES} bytes")
    data = path.read_bytes()
    try:
        courses = _COURSES.validate_json(data)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise SnapshotError(
            f"snapshot {path.name}: invalid Course data at {where or 'top level'}"
        ) from None
    if not courses:
        raise SnapshotError(f"snapshot {path.name}: no courses")
    if len({c.id for c in courses}) != len(courses):
        raise SnapshotError(f"snapshot {path.name}: duplicate course IDs")
    return Snapshot(path=path, courses=tuple(courses), sha256=hashlib.sha256(data).hexdigest())


def dump_courses(courses: Sequence[Course]) -> bytes:
    """One course per line, sorted by ID, so the committed file diffs cleanly."""
    lines = [c.model_dump_json() for c in sorted(courses, key=lambda c: c.id)]
    return ("[\n" + ",\n".join(lines) + "\n]\n").encode()


async def build_snapshot(
    subjects: Sequence[str],
    *,
    out: Path,
    term: Term = TERM,
    client: RosterClient | None = None,
    force: bool = False,
) -> SnapshotBuild:
    """Fetch ``subjects`` with C5's client, map them with C5's mapping, and write ``out``.

    Classes C5 would skip are skipped here too. A course listed under two fetched subjects
    keeps its first mapping, as C5's refresher does (BR-C5-RF-6). An existing file is kept
    unless ``force`` is set (BR-REP-1's no-overwrite spirit).
    """
    if out.exists() and not force:
        raise SnapshotError(f"snapshot {out.name}: already exists (use --force to replace it)")
    owned = client is None
    roster = client or RosterClient()
    courses: dict[str, Course] = {}
    skipped: Counter[str] = Counter()
    fetched = 0
    try:
        for subject in dict.fromkeys(subjects):
            for obj in await roster.search_classes(term, subject):
                fetched += 1
                try:
                    course = map_class(parse_raw_class(obj), SP27_FIELD_MAP, term)
                except MappingError as exc:
                    skipped[str(exc.reason)] += 1
                    continue
                courses.setdefault(course.id, course)
    finally:
        if owned:
            await roster.aclose()
    if not courses:
        raise SnapshotError(f"snapshot {out.name}: the roster returned no usable courses")
    data = dump_courses(list(courses.values()))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return SnapshotBuild(
        path=out,
        course_count=len(courses),
        classes_fetched=fetched,
        skipped_by_reason=dict(skipped),
        sha256=hashlib.sha256(data).hexdigest(),
        requests_made=roster.requests_made,
    )
