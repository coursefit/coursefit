"""``roster inspect-fields`` and ``roster snapshot`` (US-7.4; BR-U7-RS-1 to RS-7).

Both go through C5: ``RosterClient`` (at most 1 request per second, retries, size caps),
``parse_raw_class`` and ``map_class``. Output is counts, codes, subject codes and key
names only, never course text (BR-U7-OUT-2).
"""

import argparse
from collections import Counter
from datetime import timedelta
from typing import Final

from coursefit_admin.commands.keys import utc
from coursefit_admin.config import AwsMode, run_mode
from coursefit_admin.drift import KeyDrift, combine, key_drift
from coursefit_admin.errors import AdminError, Exit
from coursefit_admin.output import Output
from coursefit_admin.runner import Context
from coursefit_cornell.roster import (
    MappingError,
    RefreshOutcome,
    RefreshReport,
    RosterRefresher,
    RosterRequestError,
    map_class,
    parse_raw_class,
)

DEFAULT_SUBJECTS: Final = ("INFO", "CS", "STSCI")
MAX_SUBJECTS: Final = 10  # BR-U7-RS-2


def _counts(counter: Counter[str]) -> str:
    return ", ".join(f"{key} ({n})" for key, n in sorted(counter.items())) or "none"


# ------------------------------------------------------------------ inspect-fields
async def inspect_fields(args: argparse.Namespace, ctx: Context) -> int:
    subjects = list(dict.fromkeys(args.subjects or DEFAULT_SUBJECTS))
    if len(subjects) > MAX_SUBJECTS:
        raise AdminError("usage", f"--subject: at most {MAX_SUBJECTS} subjects")
    client = ctx.deps.roster_client()
    rows: list[str] = []
    drifts: list[KeyDrift] = []
    any_skipped = False
    try:
        for subject in subjects:
            try:
                objects = await client.search_classes(args.term, subject)
            except RosterRequestError as error:
                raise AdminError("roster_unavailable", f"{subject}: {error.reason}") from None
            skipped: Counter[str] = Counter()
            for obj in objects:
                drifts.append(key_drift(obj))
                try:
                    map_class(parse_raw_class(obj))
                except MappingError as error:
                    skipped[error.reason.value] += 1
            mapped = len(objects) - sum(skipped.values())
            detail = f" ({_counts(skipped)})" if skipped else ""
            rows.append(
                f"{subject:<8} {len(objects)} classes, {mapped} mapped, "
                f"{sum(skipped.values())} skipped{detail}"
            )
            any_skipped = any_skipped or bool(skipped)
    finally:
        await client.aclose()
    total = combine(drifts)
    ctx.out.result(f"term {args.term}, {len(subjects)} subjects, {client.requests_made} requests")
    for row in rows:
        ctx.out.result(row)
    ctx.out.result(f"missing keys: {_counts(total.missing)}")
    ctx.out.result(f"new keys (information): {_counts(total.new)}")
    drift_found = any_skipped or bool(total.missing)  # BR-U7-RS-3: new keys never fail
    ctx.out.result("drift found" if drift_found else "ok")
    return int(Exit.FAILED if drift_found else Exit.OK)


# ------------------------------------------------------------------ snapshot
DEFAULT_DEADLINE_MINUTES: Final = 10  # the job's Lambda timeout (BR-U7-RS-5)
OUTCOME_EXITS: Final = {
    RefreshOutcome.SWAPPED: Exit.OK,
    RefreshOutcome.FAILED_KEPT_PREVIOUS: Exit.FAILED,
    RefreshOutcome.ALREADY_RUNNING: Exit.ALREADY_RUNNING,
}


def print_refresh_report(out: Output, report: RefreshReport) -> None:
    """Counts and codes only (BR-C5-RF-7, BR-U7-OUT-2)."""
    out.result(f"outcome: {report.outcome.value}")
    out.result(f"term: {report.term}")
    if report.failure:
        out.result(f"failure: {report.failure}")
    out.result(f"subjects: {report.subjects_total} total, {len(report.subjects_failed)} failed")
    if report.subjects_failed:
        out.result(f"subjects failed: {' '.join(sorted(report.subjects_failed))}")
    out.result(f"classes: {report.classes_fetched} fetched, {report.classes_skipped} skipped")
    reasons = Counter({str(reason): n for reason, n in report.skipped_by_reason.items()})
    out.result(f"skipped by reason: {_counts(reasons)}")
    out.result(f"requests: {report.requests_made}")
    if report.snapshot is not None:
        info = report.snapshot
        out.result(
            f"snapshot: {info.snapshot_id} at {utc(info.created_at)}, {info.course_count} courses, "
            f"{info.subject_count} subjects, field map {info.field_map_version}"
        )


async def snapshot(args: argparse.Namespace, ctx: Context) -> int:
    """Local mode: the same refresh the U6 job runs (BR-U7-RS-4).

    AWS mode (NFR A6): one ``Event`` invoke of the refresh function. The job sets its own
    deadline, so ``--deadline-minutes`` is refused. The outcome is in the job's log.
    """
    mode = run_mode(ctx.env, "refresh")
    if isinstance(mode, AwsMode):
        if args.deadline_minutes is not None:
            raise AdminError(
                "usage", "--deadline-minutes: local mode only; the refresh job sets its deadline"
            )
        started = await ctx.deps.refresh_starter(mode.refresh()).start(args.term)
        ctx.out.result("started")
        ctx.out.result(f"request_id: {started.request_id}")
        ctx.out.result(f"log_group: {started.log_group}")
        ctx.out.note("the outcome and the refresh report are in the job's log")
        return int(Exit.OK)
    minutes = args.deadline_minutes or DEFAULT_DEADLINE_MINUTES
    client = ctx.deps.roster_client()
    try:
        async with ctx.deps.snapshot_store(mode) as store:
            refresher = RosterRefresher(client, store.repository, lock=store.lock)
            report = await refresher.refresh(args.term, deadline=timedelta(minutes=minutes))
    finally:
        await client.aclose()
    print_refresh_report(ctx.out, report)
    return int(OUTCOME_EXITS[report.outcome])
