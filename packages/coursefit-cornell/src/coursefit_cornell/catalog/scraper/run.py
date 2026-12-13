"""Scrape one saved program page into the rule file (the body of U7's ``catalog scrape``).

Reads a browser-saved HTML file (the catalog site blocks automated requests, so this
never fetches), merges it, and writes the file canonically (BR-C4-SC-6, SC-7).
"""

from pathlib import Path
from typing import Final

from coursefit_cornell.catalog.errors import NotACatalogPageError
from coursefit_cornell.catalog.loader import load_rule_file
from coursefit_cornell.catalog.models import Program, ProgramId, RuleFile
from coursefit_cornell.catalog.scraper.extract import SUPPORTED_YEARS, scrape_program
from coursefit_cornell.catalog.scraper.merge import MergeReport, merge_candidates
from coursefit_cornell.catalog.writer import dump_rule_file

MAX_HTML_BYTES: Final = 5 * 1024 * 1024

PROGRAMS: Final[dict[str, Program]] = {
    "is-ba": Program(
        id="is-ba",
        name="Information Science (BA)",
        source_url="https://catalog.cornell.edu/programs/information-science-ba/",
    ),
    "business-minor": Program(
        id="business-minor",
        name="Business (Minor)",
        source_url="https://catalog.cornell.edu/programs/business-minor/",
    ),
}


def read_saved_page(path: Path) -> str:
    """The saved page as text: at most 5 MiB, strict UTF-8 (NFR Design §6)."""
    with path.open("rb") as handle:
        data = handle.read(MAX_HTML_BYTES + 1)
    if len(data) > MAX_HTML_BYTES:
        raise NotACatalogPageError("too_large")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise NotACatalogPageError("invalid_utf8") from exc


def scrape_into_file(html_path: Path, program: ProgramId, rules_path: Path) -> MergeReport:
    """Scrape ``html_path`` for ``program`` and merge it into ``rules_path``.

    A missing rule file is created (empty, for the supported catalog year). The
    program's entry is added if the file doesn't list it yet. The file is written
    only after the whole merge succeeds.
    """
    page = PROGRAMS[program]
    candidates = scrape_program(read_saved_page(html_path), page.source_url, program)
    if rules_path.exists():
        existing = load_rule_file(rules_path)
    else:
        existing = RuleFile.model_validate({"catalog_year": SUPPORTED_YEARS[0]})
    if all(listed.id != program for listed in existing.programs):
        programs = sorted((*existing.programs, page), key=lambda listed: listed.id)
        existing = existing.model_copy(update={"programs": tuple(programs)})
    merged, report = merge_candidates(existing, program, candidates)
    text = dump_rule_file(merged)
    temporary = rules_path.with_name(rules_path.name + ".tmp")
    temporary.write_bytes(text.encode("utf-8"))
    temporary.replace(rules_path)
    return report
