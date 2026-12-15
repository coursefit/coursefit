"""``coursefit-bench``: ``snapshot`` builds the roster file once; ``run`` runs the benchmark.

Exit codes (BR-REP-3): 0 clean, 1 a violation or a budget skip, 2 a setup error before
any model call, 130 interrupted.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

from coursefit_cornell.roster import RosterRequestError

from coursefit_bench.errors import BenchSetupError
from coursefit_bench.output import Output
from coursefit_bench.snapshot import DEFAULT_SNAPSHOT, DEFAULT_SUBJECTS, build_snapshot

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_SETUP = 2
EXIT_INTERRUPTED = 130


def _csv(value: str) -> list[str]:
    items = [part.strip() for part in value.split(",") if part.strip()]
    if not items:
        raise argparse.ArgumentTypeError("expected a comma-separated list")
    return items


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="coursefit-bench", description="Compare models on fixed CourseFit scenarios."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    snap = commands.add_parser("snapshot", help="fetch the SP27 roster snapshot file once")
    snap.add_argument("--subjects", type=_csv, default=list(DEFAULT_SUBJECTS))
    snap.add_argument("--out", type=Path, default=DEFAULT_SNAPSHOT)
    snap.add_argument("--force", action="store_true", help="replace an existing file")
    return parser


async def _snapshot(args: argparse.Namespace, out: Output) -> int:
    out.note(f"fetching {len(args.subjects)} subjects at one request per second")
    try:
        built = await build_snapshot(args.subjects, out=args.out, force=args.force)
    except RosterRequestError as exc:
        out.error(f"roster request failed: {exc.reason}")
        return EXIT_SETUP
    skipped = sum(built.skipped_by_reason.values())
    out.result(
        f"wrote {built.path}: {built.course_count} courses from {built.classes_fetched} classes "
        f"({skipped} skipped), {built.requests_made} requests, sha256 {built.sha256}"
    )
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    out = Output(sys.stdout, sys.stderr)
    args = build_parser().parse_args(argv)
    try:
        if args.command == "snapshot":
            return asyncio.run(_snapshot(args, out))
    except BenchSetupError as exc:
        out.error(exc.message)
        return EXIT_SETUP
    except KeyboardInterrupt:
        return EXIT_INTERRUPTED
    return EXIT_SETUP


if __name__ == "__main__":
    sys.exit(main())
