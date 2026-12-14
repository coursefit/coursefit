"""``roster inspect-fields`` and ``roster snapshot`` (US-7.4; BR-U7-RS-1 to RS-7).

Both go through C5: ``RosterClient`` (at most 1 request per second, retries, size caps),
``parse_raw_class`` and ``map_class``. Output is counts, codes, subject codes and key
names only, never course text (BR-U7-OUT-2).
"""

import argparse
from collections import Counter
from typing import Final

from coursefit_admin.drift import KeyDrift, combine, key_drift
from coursefit_admin.errors import AdminError, Exit
from coursefit_admin.runner import Context
from coursefit_cornell.roster import MappingError, RosterRequestError, map_class, parse_raw_class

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


# ------------------------------------------------------------------ snapshot (Step 9)
async def snapshot(args: argparse.Namespace, ctx: Context) -> int:
    raise NotImplementedError
