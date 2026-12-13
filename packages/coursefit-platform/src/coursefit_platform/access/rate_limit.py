"""Per-client rate limits in Postgres (BR-RL-1 to BR-RL-6; FD Q5, Q6; NFR Design section 4).

All the buckets a call applies to are checked and incremented in one transaction. Each
bucket's row for the current window is **created first if absent** (count 0), then locked
and read, so the limit holds under concurrency, including for the first request of a new
window. Buckets are always handled in the fixed order below. A refused call rolls back and
increments nothing.

The pure functions (``window_start``, ``simulate``) state the same rules without a
database, for property P2.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

from coursefit_platform.db.database import Database
from coursefit_platform.errors import RateLimited
from coursefit_platform.tools import MODEL_BACKED_TOOLS, TOOL_NAMES


@dataclass(frozen=True)
class Bucket:
    name: str
    limit: int
    window: str  # "minute" or "day", aligned to UTC (BR-RL-2)


BUCKETS: Final[tuple[Bucket, ...]] = (
    Bucket("all_minute", 60, "minute"),
    Bucket("model_minute", 10, "minute"),
    Bucket("model_day", 300, "day"),
)
"""In the fixed lock order (BR-RL-4)."""


def buckets_for(tool: str) -> list[Bucket]:
    """``all_minute`` for every tool; the model buckets too for model-backed tools (BR-RL-1)."""
    if tool not in TOOL_NAMES:
        raise ValueError("unknown tool")
    if tool in MODEL_BACKED_TOOLS:
        return list(BUCKETS)
    return [BUCKETS[0]]


def window_start(at: datetime, bucket: Bucket) -> datetime:
    """The start of ``bucket``'s fixed window containing ``at``, in UTC (BR-RL-2)."""
    utc = at.astimezone(UTC)
    if bucket.window == "day":
        return utc.replace(hour=0, minute=0, second=0, microsecond=0)
    return utc.replace(second=0, microsecond=0)


def first_full(counts: Mapping[str, int], buckets: Iterable[Bucket]) -> Bucket | None:
    """The first bucket (in order) already at its limit, or ``None`` if the call may pass."""
    for bucket in buckets:
        if counts.get(bucket.name, 0) >= bucket.limit:
            return bucket
    return None


def simulate(calls: Sequence[tuple[datetime, str]]) -> list[bool]:
    """Apply the rules to calls made one after another. Returns accepted or refused per call."""
    counts: dict[tuple[str, datetime], int] = {}
    decisions: list[bool] = []
    for at, tool in calls:
        buckets = buckets_for(tool)
        current = {b.name: counts.get((b.name, window_start(at, b)), 0) for b in buckets}
        if first_full(current, buckets) is not None:
            decisions.append(False)
            continue
        for b in buckets:
            key = (b.name, window_start(at, b))
            counts[key] = counts.get(key, 0) + 1
        decisions.append(True)
    return decisions


# Every SQL statement computes window starts from the database clock, in UTC (BR-RL-2).
_DELETE_ENDED = (
    "DELETE FROM rate_limit_counters WHERE client_id = %s AND ("
    "(bucket = 'model_day' AND window_start < date_trunc('day', now(), 'UTC')) OR "
    "(bucket <> 'model_day' AND window_start < date_trunc('minute', now(), 'UTC')))"
)

_INSERT_IF_ABSENT = (
    "INSERT INTO rate_limit_counters (client_id, bucket, window_start, count) "
    "SELECT %s, b.bucket, "
    "CASE WHEN b.bucket = 'model_day' THEN date_trunc('day', now(), 'UTC') "
    "ELSE date_trunc('minute', now(), 'UTC') END, 0 "
    "FROM unnest(%s::text[]) WITH ORDINALITY AS b(bucket, ord) ORDER BY b.ord "
    "ON CONFLICT (client_id, bucket, window_start) DO NOTHING"
)

_LOCK_AND_READ = (
    "SELECT c.bucket, c.count FROM rate_limit_counters c "
    "WHERE c.client_id = %s AND c.bucket = ANY(%s::text[]) AND c.window_start = "
    "CASE WHEN c.bucket = 'model_day' THEN date_trunc('day', now(), 'UTC') "
    "ELSE date_trunc('minute', now(), 'UTC') END "
    "ORDER BY array_position(%s::text[], c.bucket) FOR UPDATE"
)

_INCREMENT = (
    "UPDATE rate_limit_counters c SET count = c.count + 1 "
    "WHERE c.client_id = %s AND c.bucket = ANY(%s::text[]) AND c.window_start = "
    "CASE WHEN c.bucket = 'model_day' THEN date_trunc('day', now(), 'UTC') "
    "ELSE date_trunc('minute', now(), 'UTC') END"
)


async def check_and_count(db: Database, client_id: UUID, tool: str) -> None:
    """Count one call against every bucket that applies, or raise ``RateLimited``."""
    buckets = buckets_for(tool)
    names = [b.name for b in buckets]
    async with db.transaction():
        await db.execute(_DELETE_ENDED, [client_id])
        await db.execute(_INSERT_IF_ABSENT, [client_id, names])
        rows = await db.fetch_all(_LOCK_AND_READ, [client_id, names, names])
        counts = {str(r["bucket"]): int(r["count"]) for r in rows}
        full = first_full(counts, buckets)
        if full is not None:
            raise RateLimited(full.name)  # rolls back: nothing is incremented
        await db.execute(_INCREMENT, [client_id, names])


__all__ = [
    "BUCKETS",
    "Bucket",
    "buckets_for",
    "check_and_count",
    "first_full",
    "simulate",
    "window_start",
]
