"""``coursefit-bench``: ``snapshot`` builds the roster file once; ``run`` runs the benchmark.

Exit codes (BR-REP-3, NFR-U8-C3, NFR-U8-L2): 0 clean, 1 a violation or a budget skip,
2 a setup error before any model call, 130 interrupted (after writing the partial report).
The key is read from the environment only and is never printed (NFR-U8-S1).
"""

import argparse
import asyncio
import logging
import math
import os
import re
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import httpx

from coursefit_bench.checks import check_expected_courses
from coursefit_bench.errors import BenchSetupError
from coursefit_bench.output import Output
from coursefit_bench.records import RunRecord
from coursefit_bench.report import build_report, exit_code, write_report
from coursefit_bench.runner import GatewayFactory, openrouter_factory, run_benchmark
from coursefit_bench.scenarios import DEFAULT_SCENARIOS_DIR, load_scenarios
from coursefit_bench.snapshot import (
    DEFAULT_SNAPSHOT,
    DEFAULT_SUBJECTS,
    build_snapshot,
    load_snapshot,
)
from coursefit_cornell.catalog import FileRuleCatalog
from coursefit_cornell.catalog.errors import CatalogError
from coursefit_cornell.roster import RosterRequestError
from coursefit_platform.observability import configure_logging

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_SETUP = 2
EXIT_INTERRUPTED = 130

DEFAULT_MODELS = ("google/gemini-3.1-flash-lite", "anthropic/claude-sonnet-4.6")  # FD Q1 A
DEFAULT_RULES = Path("rules/2026-27.yaml")
DEFAULT_RESULTS = Path("benchmark/results")
KEY_VARIABLE = "OPENROUTER_API_KEY"
_MODEL_ID = re.compile(r"[A-Za-z0-9._:/-]{1,100}")  # U4's model pattern


def _csv(value: str) -> list[str]:
    items = [part.strip() for part in value.split(",") if part.strip()]
    if not items:
        raise argparse.ArgumentTypeError("expected a comma-separated list")
    return items


def _repeat(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        number = 0
    if not 1 <= number <= 5:
        raise argparse.ArgumentTypeError("must be a whole number from 1 to 5")
    return number


def _cap(value: str) -> float:
    try:
        number = float(value)
    except ValueError:
        number = 0.0
    if not (math.isfinite(number) and number > 0):
        raise argparse.ArgumentTypeError("must be a dollar amount greater than 0")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="coursefit-bench", description="Compare models on fixed CourseFit scenarios."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="run the benchmark and write a report")
    run.add_argument("--models", type=_csv, default=list(DEFAULT_MODELS))
    run.add_argument("--scenarios", type=_csv, default=None, help="IDs, e.g. S1,S7 (default all)")
    run.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    run.add_argument("--repeat", type=_repeat, default=1, help="1-5 (NFR-U8-R2)")
    run.add_argument("--max-cost", type=_cap, default=5.0, help="US dollars (NFR-U8-C1)")
    run.add_argument("--scenario-dir", type=Path, default=DEFAULT_SCENARIOS_DIR)
    run.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    run.add_argument("--results", type=Path, default=DEFAULT_RESULTS)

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


def _seconds(value: float | None) -> str:
    return "-" if value is None else f"{value:.1f} s"


def _progress(out: Output) -> Callable[[RunRecord, int, int], None]:
    """One line per run on stderr: IDs, outcome and numbers only, never message text."""

    def note(record: RunRecord, done: int, total: int) -> None:
        out.note(
            f"[{done}/{total}] {record.scenario_id} {record.model_id} #{record.repeat}: "
            f"{record.outcome}, shortlist {_seconds(record.shortlist_latency_s)}, "
            f"{len(record.violations)} violations"
        )

    return note


async def _run(args: argparse.Namespace, out: Output, factory: GatewayFactory | None) -> int:
    """Validate every input, then run. A setup error exits 2 before any model call."""
    if any(not _MODEL_ID.fullmatch(m) for m in args.models):
        raise BenchSetupError("--models: invalid model ID")
    models = list(dict.fromkeys(args.models))
    scenarios = load_scenarios(args.scenario_dir, args.scenarios)
    snapshot = load_snapshot(args.snapshot)
    for scenario in scenarios:
        check_expected_courses(scenario, snapshot.courses)  # BR-SCN-3
    try:
        catalog = FileRuleCatalog.from_file(args.rules)
    except (CatalogError, OSError):
        raise BenchSetupError(f"rule file {args.rules.name}: missing or invalid") from None
    key = os.environ.get(KEY_VARIABLE, "")
    if factory is None and not key.strip():
        raise BenchSetupError(f"missing required environment variable {KEY_VARIABLE}")
    total = len(models) * len(scenarios) * args.repeat
    out.note(
        f"{len(models)} models x {len(scenarios)} scenarios x {args.repeat} = {total} runs, "
        f"cap ${args.max_cost:.2f}"
    )
    async with httpx.AsyncClient() as client:  # TLS verification stays on (httpx default)
        bench = await run_benchmark(
            models,
            scenarios,
            courses=snapshot.courses,
            catalog=catalog,
            gateway_factory=factory or openrouter_factory(client, key),
            repeat=args.repeat,
            max_cost=args.max_cost,
            on_run=_progress(out),
        )
    report = build_report(
        bench,
        models=models,
        scenario_ids=[s.id for s in scenarios],
        snapshot=snapshot,
        scenario_files=[args.scenario_dir / f"{s.id}.yaml" for s in scenarios],
        rule_file=args.rules,
        repeat=args.repeat,
        max_cost=args.max_cost,
    )
    folder = write_report(report, args.results)
    out.result(f"report: {folder / 'report.md'}")
    for s in report.summary:
        cost = "-" if s.total_cost_usd is None else f"${s.total_cost_usd:.4f}"
        out.result(
            f"{s.model_id}: {s.completed}/{s.runs} completed, {s.violations} violations, "
            f"median shortlist {_seconds(s.median_shortlist_latency_s)}, cost {cost}"
        )
    out.result(f"zero violations: {'yes' if report.zero_violations else 'no'}")
    return exit_code(report)


def main(argv: Sequence[str] | None = None, *, factory: GatewayFactory | None = None) -> int:
    """``factory`` replaces the OpenRouter gateway in tests (NFR-U8-M1)."""
    out = Output(sys.stdout, sys.stderr)
    args = build_parser().parse_args(argv)
    configure_logging(logging.WARNING)  # U1's filtered JSON logs on stderr (NFR-U8-S4)
    try:
        if args.command == "snapshot":
            return asyncio.run(_snapshot(args, out))
        return asyncio.run(_run(args, out, factory))
    except BenchSetupError as exc:
        out.error(exc.message)
        return EXIT_SETUP
    except KeyboardInterrupt:
        # run_benchmark has already returned the partial results and _run wrote them.
        return EXIT_INTERRUPTED


if __name__ == "__main__":
    sys.exit(main())
