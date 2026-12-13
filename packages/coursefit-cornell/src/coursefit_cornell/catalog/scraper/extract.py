"""Extract candidate rules from one browser-saved catalog program page (BR-C4-SC-1 to SC-3).

Pure: no network, no clock. Reads only the Curriculum tab (``#curriculumtextcontainer``)
and the page's edition text. Only visible text and course codes are read: scripts,
styles, comments, links, and attributes (except the CSS classes used to find the
tables) are ignored, and nothing is executed (NFR Design §6).

Page structure (fixed from the committed fixtures, 2026-12-14):

- Course lists are ``table.sc_courselist``. Course rows have ``td.codecol`` (``or``
  rows have class ``orclass``); other rows are comments such as "Select one of the
  following:" or "INFO 3000-level or higher".
- A table's category is the heading above it (``h3``/``h4``), unless the table has
  ``tr.areaheader`` rows that are categories themselves (an hours value, or a
  "Select/Choose" row right after them), as on the Business minor page. Other
  ``areaheader`` rows (IS BA "C1. ...") are subsections of the heading's category.
- Footnotes are ``dl.sc_footnotes`` after the table, referenced by ``<sup>`` numbers.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Final, get_args

from bs4 import BeautifulSoup, Comment, Tag
from pydantic import ValidationError

from coursefit_contracts import CatalogYear
from coursefit_cornell.catalog.conditions import ConditionKind
from coursefit_cornell.catalog.errors import CatalogYearMismatchError, NotACatalogPageError
from coursefit_cornell.catalog.models import ProgramId, RuleCondition, page_url
from coursefit_cornell.catalog.scraper.candidate import CandidateRule
from coursefit_cornell.catalog.scraper.normalize import (
    catalog_year,
    clean,
    course_codes,
    source_hash,
)

CURRICULUM_ID: Final = "curriculumtextcontainer"
HEADING_SEPARATOR: Final = " | "
SUPPORTED_YEARS: Final[tuple[str, ...]] = get_args(CatalogYear)

# Footnotes map to a condition only when the WHOLE sentence matches; anything else
# stays an unmapped note for the reviewer (BR-C4-SC-2, LD-7).
FOOTNOTE_PHRASES: Final[tuple[tuple[re.Pattern[str], ConditionKind], ...]] = (
    (
        re.compile(
            r"^(?:specific )?topics? (?:must be )?approved by (?:the |an |your )?advisor\.?$", re.I
        ),
        ConditionKind.ADVISOR_APPROVAL,
    ),
    (re.compile(r"^(?:must be )?taken for a letter grade\.?$", re.I), ConditionKind.LETTER_GRADE),
    (re.compile(r"^(?:must be )?taken at cornell\.?$", re.I), ConditionKind.TAKEN_AT_CORNELL),
    (
        re.compile(r"^(?:subject to the )?unique[- ]credit (?:rule|requirement)\.?$", re.I),
        ConditionKind.UNIQUE_CREDIT,
    ),
)
_MINIMUM_GRADE = re.compile(
    r"^(?:must be )?completed with a (?:minimum )?grade of \"?([A-D][+-]?)\"? or (?:better|higher)\.?$",
    re.I,
)

_NUMBER_WORDS: Final = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}  # fmt: skip
_CHOOSE = re.compile(
    r"\b(?:choose|select)\s+(one|two|three|four|five|six|seven|eight|nine|ten|\d{1,2})\b", re.I
)
_REQUIRED = re.compile(r"\((\d{1,2}) required courses?\)", re.I)
_CHOOSE_SUFFIX = re.compile(r"[:\s]*\b(?:choose|select)\b.*$", re.I)
_ENUMERATOR = re.compile(r"^[A-Z][0-9]?[.:]\s+")


# ---------------------------------------------------------------- helpers
def _text(element: Tag, *, without_sup: bool = False) -> str:
    if without_sup:
        parts = [
            str(piece)
            for piece in element.find_all(string=True)
            if piece.find_parent("sup") is None
        ]
        return _tidy(" ".join(parts))
    return _tidy(element.get_text(" ", strip=True))


_SPACE_BEFORE_PUNCTUATION = re.compile(r"\s+([.,;:)])")


def _tidy(text: str) -> str:
    """Whitespace-normalized text without the space a link leaves before punctuation."""
    return _SPACE_BEFORE_PUNCTUATION.sub(r"\1", clean(text))


def _row_label(row: Tag) -> str:
    """Text of a row's cells other than the hours cell, without footnote numbers."""
    return _tidy(
        " ".join(
            _text(cell, without_sup=True)
            for cell in row.find_all("td")
            if "hourscol" not in _classes(cell)
        )
    )


def _classes(element: Tag) -> list[str]:
    value = element.get("class")
    return list(value) if isinstance(value, list) else []


def _quantity(text: str) -> int | None:
    """ "Choose Two Courses" -> 2; two different quantities (Option 1 / Option 2) -> None."""
    found: set[int] = set()
    for match in _CHOOSE.finditer(text):
        word = match.group(1).lower()
        found.add(int(word) if word.isdigit() else _NUMBER_WORDS[word])
    found |= {int(match.group(1)) for match in _REQUIRED.finditer(text)}
    if len(found) != 1:
        return None
    (value,) = found
    return value if 1 <= value <= 20 else None


def _map_footnote(text: str) -> RuleCondition | None:
    for pattern, kind in FOOTNOTE_PHRASES:
        if pattern.fullmatch(text):
            return RuleCondition(kind=kind)
    grade = _MINIMUM_GRADE.fullmatch(text)
    if grade is not None:
        return RuleCondition(kind=ConditionKind.MINIMUM_GRADE, grade=grade.group(1).upper())  # type: ignore[arg-type]
    return None


def _label(raw: str) -> str:
    """Display label: no "Choose N" suffix, no "(N required courses)", no trailing colon."""
    label = _REQUIRED.sub("", raw)
    label = _CHOOSE_SUFFIX.sub("", label)
    return clean(label).rstrip(":").strip()


# ---------------------------------------------------------------- blocks
@dataclass
class _Block:
    path: list[str]
    label: str
    parent: str | None
    quantity: int | None
    rows: list[Tag] = field(default_factory=list)


def _footnotes_after(table: Tag) -> dict[str, str]:
    """The ``dl.sc_footnotes`` that follows ``table`` before the next table or heading."""
    for element in table.next_elements:
        if not isinstance(element, Tag) or element is table or table in element.parents:
            continue
        if element.name in ("h2", "h3", "h4") or (
            element.name == "table" and "sc_courselist" in _classes(element)
        ):
            return {}
        if element.name == "dl" and "sc_footnotes" in _classes(element):
            notes: dict[str, str] = {}
            for term in element.find_all("dt"):
                definition = term.find_next_sibling("dd")
                if isinstance(definition, Tag):
                    notes[_text(term)] = _text(definition)
            return notes
    return {}


def _is_comment_row(row: Tag) -> bool:
    return row.select_one("td.codecol") is None and "areaheader" not in _classes(row)


def _is_category_header(rows: list[Tag], index: int) -> bool:
    row = rows[index]
    if "areaheader" not in _classes(row):
        return False
    hours = row.select_one("td.hourscol")
    if hours is not None and _text(hours):
        return True
    following = rows[index + 1] if index + 1 < len(rows) else None
    return (
        following is not None
        and _is_comment_row(following)
        and bool(_CHOOSE.search(_text(following)))
    )


def _blocks(container: Tag) -> Iterator[tuple[_Block, dict[str, str]]]:
    h3: str | None = None
    h4: str | None = None
    pending: int | None = None
    for element in container.find_all(["h2", "h3", "h4", "p", "table"]):
        if element.find_parent("table") is not None or element.find_parent("dl") is not None:
            continue
        if element.name == "h2":
            h3, h4, pending = None, None, None
        elif element.name == "h3":
            h3, h4, pending = _text(element, without_sup=True), None, None
        elif element.name == "h4":
            h4 = _text(element, without_sup=True)
            pending = _quantity(h4)
        elif element.name == "p":
            text = _text(element)
            if len(text) <= 40 and _CHOOSE.match(text):
                pending = _quantity(text)
        elif "sc_courselist" in _classes(element):
            yield from _table_blocks(element, h3, h4, pending)
            pending = None


def _table_blocks(
    table: Tag, h3: str | None, h4: str | None, pending: int | None
) -> Iterator[tuple[_Block, dict[str, str]]]:
    footnotes = _footnotes_after(table)
    rows = [row for row in table.find_all("tr") if "hidden" not in _classes(row)]
    headers = [i for i in range(len(rows)) if _is_category_header(rows, i)]
    context = [part for part in (h3, h4) if part]
    if headers:
        for position, start in enumerate(headers):
            end = headers[position + 1] if position + 1 < len(headers) else len(rows)
            area = _row_label(rows[start])
            block = _Block(
                path=[*context, area],
                label=_label(area),
                parent=h4 or h3,
                quantity=None,
                rows=rows[start:end],
            )
            yield block, footnotes
        return
    heading = h4 or h3
    if heading is None:
        return
    yield (
        _Block(
            path=context,
            label=_label(heading),
            parent=h3 if h4 else None,
            quantity=pending,
            rows=rows,
        ),
        footnotes,
    )


# ---------------------------------------------------------------- candidates
def _category(block: _Block) -> str:
    match = _ENUMERATOR.match(block.label)
    if match is not None:
        rest = block.label[match.end() :]
        return f"{_label(block.parent)}: {rest}" if block.parent else rest
    return block.label


def _candidate(
    block: _Block,
    footnotes: dict[str, str],
    *,
    category: str,
    program: ProgramId,
    year: str,
    url: str,
) -> CandidateRule:
    courses: dict[tuple[str, str], list[RuleCondition]] = {}
    category_conditions: list[RuleCondition] = []
    notes: list[str] = []
    quantity = block.quantity
    hash_lines = [HEADING_SEPARATOR.join(block.path)]
    used_notes: set[str] = set()

    def add_note(text: str) -> None:
        if text and text not in notes:
            notes.append(text)

    for row in block.rows:
        hash_lines.append(_text(row))
        refs = [_text(sup) for sup in row.find_all("sup")]
        conditions: list[RuleCondition] = []
        for ref in refs:
            note = footnotes.get(ref)
            if note is None:
                continue
            used_notes.add(ref)
            mapped = _map_footnote(note)
            if mapped is None:
                add_note(note)
            else:
                conditions.append(mapped)
        code_cell = row.select_one("td.codecol")
        codes = course_codes(_text(code_cell)) if code_cell is not None else []
        if codes:
            for code in codes:
                entry = courses.setdefault(code, [])
                for condition in conditions:
                    if all(existing.kind is not condition.kind for existing in entry):
                        entry.append(condition)
            continue
        if "areaheader" in _classes(row):
            continue  # a category header or a subsection label
        comment = _row_label(row)
        if _CHOOSE.match(comment) and len(comment) <= 60:
            quantity = quantity or _quantity(comment)
        else:
            add_note(comment)
        for condition in conditions:
            if all(existing.kind is not condition.kind for existing in category_conditions):
                category_conditions.append(condition)
    hash_lines.extend(f"{ref} {footnotes[ref]}" for ref in sorted(used_notes))

    try:
        return CandidateRule.model_validate(
            {
                "program": program,
                "catalog_year": year,
                "category": category,
                "source_heading": HEADING_SEPARATOR.join(block.path),
                "source_url": url,
                "source_hash": source_hash(hash_lines),
                "courses_required": quantity,
                "courses": [
                    {
                        "key": {"subject": subject, "catalog_number": number},
                        "conditions": [c.model_dump() for c in conds],
                    }
                    for (subject, number), conds in courses.items()
                ],
                "conditions": [c.model_dump() for c in category_conditions],
                "unmapped_notes": notes,
            }
        )
    except ValidationError as exc:
        raise NotACatalogPageError("block_not_valid") from exc


def scrape_program(html: str, source_url: str, program: ProgramId) -> list[CandidateRule]:
    """Candidate rules for every category on the page's Curriculum tab, in page order.

    Raises ``NotACatalogPageError`` (no Curriculum tab, no course lists, unparsable)
    or ``CatalogYearMismatchError`` (no "YYYY-YYYY Edition" text).
    """
    try:
        soup = BeautifulSoup(html, "html.parser")
        container = soup.find(id=CURRICULUM_ID)
        if not isinstance(container, Tag):
            raise NotACatalogPageError("no_curriculum_tab")
        edition = soup.find(string=re.compile(r"\b[0-9]{4}-[0-9]{4}\s+Edition\b"))
        year = catalog_year(str(edition) if edition is not None else "")
        if year not in SUPPORTED_YEARS:
            raise CatalogYearMismatchError(expected=SUPPORTED_YEARS[0], found=year)
        for unwanted in container.find_all(["script", "style", "noscript", "template"]):
            unwanted.decompose()
        for comment in container.find_all(string=lambda s: isinstance(s, Comment)):
            comment.extract()
        if container.find("table", class_="sc_courselist") is None:
            raise NotACatalogPageError("no_course_lists")
        blocks = list(_blocks(container))
    except RecursionError as exc:
        raise NotACatalogPageError("parse_failed") from exc

    url = page_url(source_url) + "#" + CURRICULUM_ID
    labels = [_category(block) for block, _ in blocks]
    candidates = []
    for (block, footnotes), label in zip(blocks, labels, strict=True):
        category = label
        if labels.count(label) > 1 and block.parent and not label.startswith(_label(block.parent)):
            category = f"{_label(block.parent)}: {label}"
        candidates.append(
            _candidate(block, footnotes, category=category, program=program, year=year, url=url)
        )
    if not candidates:
        raise NotACatalogPageError("no_course_lists")
    return candidates
