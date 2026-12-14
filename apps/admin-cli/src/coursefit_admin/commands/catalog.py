"""``catalog scrape`` and ``catalog check`` (US-7.2, US-7.3; BR-U7-SC-1 to SC-4, CK-1 to CK-5).

Files only: no database, no AWS, and no network (Q2). The scraper reads a browser-saved
page; catalog.cornell.edu is never fetched (FR-7.1).
"""

import argparse
from pathlib import Path

from coursefit_admin.errors import AdminError, Exit
from coursefit_admin.output import Output
from coursefit_admin.runner import Context
from coursefit_cornell.catalog import (
    CatalogYearMismatchError,
    NotACatalogPageError,
    RuleFile,
    RuleFileError,
    ScrapeConflictError,
    check_rule_file,
    load_rule_file,
)
from coursefit_cornell.catalog.scraper.merge import MergeReport
from coursefit_cornell.catalog.scraper.run import scrape_into_file

URL_PREFIXES = ("http://", "https://")
RESET_ADVICE = (
    "its page section changed; re-verify it "
    "(`catalog check` fails if a program has fewer than 2 verified rules)"
)


def _require_file(path: Path) -> None:
    """``file_not_found`` / ``file_unreadable`` (exit 3), naming only the typed path."""
    if not path.exists():
        raise AdminError("file_not_found", str(path))
    if not path.is_file():
        raise AdminError("file_unreadable", str(path))


def _load(path: Path) -> RuleFile:
    """Load the rule file; an I/O problem exits 3, invalid content exits 1 (BR-U7-CK-1)."""
    _require_file(path)
    try:
        return load_rule_file(path)
    except RuleFileError as error:
        if error.error == "file_unreadable":
            raise AdminError("file_unreadable", str(path)) from None
        detail = str(error).removeprefix("rule file invalid: ")
        raise AdminError("rule_file_invalid", f"{path}: {detail}") from None


# ------------------------------------------------------------------ scrape
def _print_report(out: Output, report: MergeReport) -> None:
    for name, ids in (
        ("added", report.added),
        ("unchanged", report.unchanged),
        ("reset_to_unverified", report.reset_to_unverified),
        ("removed_from_source", report.removed_from_source),
    ):
        out.result(f"{name}: {len(ids)}")
        for rule_id in sorted(ids):
            out.result(f"  {rule_id}")
    orphaned = sorted(
        report.orphaned_review_conditions, key=lambda o: (o.rule_id, str(o.key), str(o.kind))
    )
    out.result(f"orphaned_review_conditions: {len(orphaned)}")
    for item in orphaned:
        out.result(f"  {item.rule_id} {item.key} {item.kind}")


async def scrape(args: argparse.Namespace, ctx: Context) -> int:
    html_arg: str = args.html
    if html_arg.strip().lower().startswith(URL_PREFIXES):  # BR-U7-SC-1: never fetch
        raise AdminError(
            "html_must_be_a_saved_file", "--html takes a browser-saved page, not a URL"
        )
    html = Path(html_arg)
    _require_file(html)
    rules: Path = args.rules
    was_verified: set[str] = set()
    if rules.exists():
        was_verified = {r.id for r in _load(rules).rules if r.status == "verified"}
    try:
        report = scrape_into_file(html, args.program, rules)
    except NotACatalogPageError as error:
        raise AdminError("not_a_catalog_page", error.reason) from None
    except CatalogYearMismatchError as error:
        raise AdminError(
            "catalog_year_mismatch", str(error).removeprefix("catalog year mismatch: ")
        ) from None
    except ScrapeConflictError as error:
        raise AdminError(
            "scrape_conflict", str(error).removeprefix("scrape conflict in ")
        ) from None
    except RuleFileError as error:  # the merged result failed validation; the file is unchanged
        raise AdminError("rule_file_invalid", f"{rules}: {error.error}") from None
    except OSError:
        raise AdminError("file_unreadable", f"{html} or {rules}") from None
    _print_report(ctx.out, report)
    for rule_id in sorted(set(report.reset_to_unverified) & was_verified):  # BR-U7-SC-2
        ctx.out.warn(f"verified rule {rule_id} reset to unverified; {RESET_ADVICE}")
    return int(Exit.OK)  # BR-U7-SC-3: `catalog check` is the gate


# ------------------------------------------------------------------ check
async def check(args: argparse.Namespace, ctx: Context) -> int:
    try:
        rule_file = _load(args.rules)
    except AdminError as error:
        if error.code == "rule_file_invalid":
            ctx.out.result("failed")
        raise
    result = check_rule_file(rule_file)
    for program in result.programs:
        status = program.problem or "ok"
        ctx.out.result(
            f"{program.program}: {program.verified} verified, "
            f"{program.unverified} unverified: {status}"
        )
    ctx.out.result("ok" if result.ok else "failed")
    return int(Exit.OK if result.ok else Exit.FAILED)
