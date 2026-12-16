"""The three job handlers (see the package docstring)."""

from collections.abc import Awaitable, Callable, Mapping
from datetime import timedelta
from typing import Any, Final, TypeVar

from coursefit_cornell.roster import (
    AdvisoryLock,
    PostgresRosterRepository,
    RefreshOutcome,
    RefreshReport,
    RosterClient,
    RosterRefresher,
)
from coursefit_cornell.roster.refresher import RosterSource
from coursefit_platform import Platform
from coursefit_platform.db.database import Database
from coursefit_platform.db.migrate import run_migrations
from coursefit_platform.observability.logs import configure_logging, get_logger
from coursefit_platform.settings import PlatformSettings
from coursefit_server.runtime import run_on_instance_loop

T = TypeVar("T")

IDLE_PLAN_AGE: Final = timedelta(days=30)
"""Plans idle this long are deleted (US-6.4, U1 BR-PL)."""

ROSTER_TIMEOUT: Final = timedelta(seconds=600)
"""The roster function's timeout (C5, PR #20); used when Lambda gives no remaining time."""

DEADLINE_MARGIN: Final = timedelta(seconds=10)
"""Time kept back from Lambda's remaining time so the job returns before it is cut off."""

TERMS: Final = frozenset({"SP27"})

_log = get_logger("coursefit.jobs")
_platforms: dict[bool, Platform] = {}


def _platform(*, migrator: bool) -> Platform:
    """One platform per role per instance (one reusable connection)."""
    if migrator not in _platforms:
        configure_logging()
        _platforms[migrator] = Platform.create(PlatformSettings.from_env(migrator=migrator))
    return _platforms[migrator]


def remaining_deadline(context: object) -> timedelta:
    getter = getattr(context, "get_remaining_time_in_millis", None)
    remaining = timedelta(milliseconds=getter()) if callable(getter) else ROSTER_TIMEOUT
    return max(remaining - DEADLINE_MARGIN, timedelta(seconds=1))


def _run_job(name: str, work: Callable[[], Awaitable[T]]) -> T:
    try:
        return run_on_instance_loop(work())
    except Exception as exc:
        _log.error("job_failed", exc=exc)
        raise RuntimeError("job failed") from None


def report_counts(report: RefreshReport) -> dict[str, int]:
    """Numeric counts only (BR-C5-RF-7); the outcome is also emitted as a metric by C5."""
    return {
        "swapped": int(report.outcome is RefreshOutcome.SWAPPED),
        "already_running": int(report.outcome is RefreshOutcome.ALREADY_RUNNING),
        "subjects_total": report.subjects_total,
        "subjects_failed": len(report.subjects_failed),
        "classes_fetched": report.classes_fetched,
        "classes_skipped": report.classes_skipped,
        "requests": report.requests_made,
        "course_count": report.snapshot.course_count if report.snapshot else 0,
    }


async def refresh_roster(
    db: Database,
    term: str,
    deadline: timedelta,
    *,
    source: RosterSource | None = None,
) -> dict[str, int]:
    """C5 with the advisory lock on this job's connection (PR #20 review, C5 NFR Design).

    ``source`` is for tests; by default a new ``RosterClient`` (1 request/s), closed after.
    """
    await db.ensure_ready()
    created = RosterClient() if source is None else None
    try:
        refresher = RosterRefresher(
            created or source,  # type: ignore[arg-type]
            PostgresRosterRepository(db),
            lock=AdvisoryLock(db),
        )
        report = await refresher.refresh(term, deadline=deadline)  # type: ignore[arg-type]
    finally:
        if created is not None:
            await created.aclose()
    return report_counts(report)


def _term(event: object) -> str:
    term = event.get("term", "SP27") if isinstance(event, Mapping) else "SP27"
    if term not in TERMS:
        raise ValueError("unsupported term")
    return str(term)


def roster_refresh_handler(event: object, context: object) -> dict[str, int]:
    def work() -> Awaitable[dict[str, int]]:
        term = _term(event)
        platform = _platform(migrator=False)
        return refresh_roster(platform.db, term, remaining_deadline(context))

    return _run_job("roster_refresh", work)


async def cleanup_plans(platform: Platform) -> dict[str, int]:
    await platform.begin_invocation()
    deleted = await platform.plans.delete_idle(IDLE_PLAN_AGE)
    return {"deleted": deleted}


def plan_cleanup_handler(event: object, context: object) -> dict[str, int]:
    return _run_job("plan_cleanup", lambda: cleanup_plans(_platform(migrator=False)))


async def migrate(platform: Platform) -> dict[str, Any]:
    await platform.begin_invocation()
    applied = await run_migrations(platform.db)
    return {"applied": list(applied)}


def migrate_handler(event: object, context: object) -> dict[str, Any]:
    return _run_job("migrate", lambda: migrate(_platform(migrator=True)))
