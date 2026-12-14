"""``coursefit-admin``: the argument tree and entry point (FD domain-entities §1).

Usage errors never use argparse's default exit path: ``SafeArgumentParser`` raises
``AdminError("usage")``, so they get the same one-line format and exit 2 as every other
error, and the value the operator typed is not echoed (BR-U7-OUT-2).
"""

import argparse
import os
import re
import sys
import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NoReturn, TextIO

from coursefit_admin.commands import catalog, keys, roster
from coursefit_admin.deps import Deps
from coursefit_admin.errors import AdminError, Exit
from coursefit_admin.output import Output
from coursefit_admin.runner import Context, run

DEFAULT_RULES = Path("rules/2026-27.yaml")
DEFAULT_SUBJECTS = ("INFO", "CS", "STSCI")
DEADLINE_MINUTES = range(2, 16)  # BR-U7-RS-5: 2 to 15
MAX_SUBJECTS = 10  # BR-U7-RS-2

_SUBJECT = re.compile(r"^[A-Z]{2,8}$")
# argparse echoes the typed value in these messages; keep the message, drop the value.
_ECHOED_VALUE = re.compile(r"((?:invalid [^:]*value|invalid choice): )'[^']*'")
_UNRECOGNIZED = re.compile(r"(unrecognized arguments:).*")


def _scrub(message: str) -> str:
    message = _ECHOED_VALUE.sub(r"\1'...'", message)
    return _UNRECOGNIZED.sub(r"\1 ...", message)


class SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise AdminError("usage", _scrub(message))


def _subject(value: str) -> str:
    if not _SUBJECT.fullmatch(value):
        raise argparse.ArgumentTypeError("must be 2 to 8 uppercase letters")
    return value


def _deadline(value: str) -> int:
    try:
        minutes = int(value)
    except ValueError:
        minutes = 0
    if minutes not in DEADLINE_MINUTES:
        raise argparse.ArgumentTypeError("must be a whole number from 2 to 15")
    return minutes


def build_parser() -> SafeArgumentParser:
    parser = SafeArgumentParser(prog="coursefit-admin", description="CourseFit operator commands.")
    parser.add_argument(
        "--verbose", action="store_true", help="also show INFO logs and metrics on stderr"
    )
    groups = parser.add_subparsers(dest="group", required=True, metavar="{keys,catalog,roster}")

    # keys: AWS mode reads COURSEFIT_ADMIN_FUNCTION; local mode reads COURSEFIT_DB_*.
    db_help = "reads COURSEFIT_DB_HOST/_PORT/_NAME/_USER/_PASSWORD (local) or COURSEFIT_ADMIN_FUNCTION (AWS)"
    k = groups.add_parser("keys", help="issue, revoke and list API keys").add_subparsers(
        dest="command", required=True
    )
    issue = k.add_parser("issue", help=f"create a client and print its key once; {db_help}")
    issue.add_argument("--label", required=True, help="1 to 64 characters, no control characters")
    issue.set_defaults(run=keys.issue)
    revoke = k.add_parser("revoke", help=f"revoke a client's key; {db_help}")
    revoke.add_argument("--client", required=True, type=uuid.UUID, help="the client ID (a UUID)")
    revoke.set_defaults(run=keys.revoke)
    listing = k.add_parser("list", help=f"list clients (never keys or hashes); {db_help}")
    listing.set_defaults(run=keys.list_clients)

    # catalog: files only, no database, no network (Q2).
    c = groups.add_parser("catalog", help="scrape and check the catalog rule file").add_subparsers(
        dest="command", required=True
    )
    scrape = c.add_parser("scrape", help="merge a browser-saved catalog page into the rule file")
    scrape.add_argument("--program", required=True, choices=["is-ba", "business-minor"])
    scrape.add_argument("--html", required=True, help="the saved page (a local file, never a URL)")
    scrape.add_argument("--rules", type=Path, default=DEFAULT_RULES, help="default: %(default)s")
    scrape.set_defaults(run=catalog.scrape)
    check = c.add_parser(
        "check", help="validate the rule file and the 2-3 verified rules per program"
    )
    check.add_argument(
        "rules", nargs="?", type=Path, default=DEFAULT_RULES, help="default: %(default)s"
    )
    check.set_defaults(run=catalog.check)

    # roster
    r = groups.add_parser("roster", help="inspect and refresh SP27 roster data").add_subparsers(
        dest="command", required=True
    )
    inspect = r.add_parser(
        "inspect-fields", help="check the live roster fields against the recorded mapping"
    )
    inspect.add_argument("--term", required=True, choices=["SP27"])
    inspect.add_argument(
        "--subject",
        action="append",
        type=_subject,
        dest="subjects",
        help=f"repeatable, at most {MAX_SUBJECTS}; default: {' '.join(DEFAULT_SUBJECTS)}",
    )
    inspect.set_defaults(run=roster.inspect_fields)
    snapshot = r.add_parser(
        "snapshot",
        help="refresh the roster snapshot; reads COURSEFIT_DB_* (local) or COURSEFIT_REFRESH_FUNCTION (AWS)",
    )
    snapshot.add_argument("--term", required=True, choices=["SP27"])
    snapshot.add_argument(
        "--deadline-minutes",
        type=_deadline,
        default=None,
        help="local mode only; 2 to 15, default 10",
    )
    snapshot.set_defaults(run=roster.snapshot)
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    deps: Deps | None = None,
) -> int:
    out = Output(stdout or sys.stdout, stderr or sys.stderr)
    try:
        args = build_parser().parse_args(argv)
    except AdminError as error:
        out.error(error)
        return int(Exit.USAGE)
    except SystemExit as stop:  # --help and --version
        return int(stop.code or 0) if isinstance(stop.code, int) else int(Exit.OK)
    ctx = Context(out=out, env=os.environ if env is None else env, deps=deps or Deps())
    return run(args.run, args, ctx, verbose=args.verbose)
