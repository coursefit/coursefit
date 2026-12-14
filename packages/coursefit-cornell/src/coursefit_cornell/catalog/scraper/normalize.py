"""Text normalization, source hashes, slugs, and the catalog year (BR-C4-SC-2, SC-3, ID-1)."""

import hashlib
import re
from collections.abc import Iterable
from typing import Final

from coursefit_cornell.catalog.errors import CatalogYearMismatchError
from coursefit_cornell.catalog.models import normalize_text

MAX_ID_LENGTH: Final = 64
_NOT_SLUG = re.compile(r"[^a-z0-9]+")
_EDITION = re.compile(r"\b([0-9]{4})-([0-9]{4})\s+Edition\b")
_COURSE_CODE = re.compile(r"\b([A-Z]{2,8})\s([0-9]{4}[A-Z]?)(?![\w-])")
"""A code; ``INFO 3000-level`` is a range, not INFO 3000."""


def clean(value: str) -> str:
    """Normalize page text: NBSP and other spaces to one space, NFC (BR-C4-SC-3)."""
    return normalize_text(value.replace(" ", " "))


def source_hash(lines: Iterable[str]) -> str:
    """SHA-256 of a block's normalized visible text, one non-empty line per row (BR-C4-SC-3)."""
    text = "\n".join(line for line in (clean(item) for item in lines) if line)
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def slug(value: str) -> str:
    """Lowercase; each run of characters outside ``[a-z0-9]`` becomes one hyphen (BR-C4-ID-1)."""
    return _NOT_SLUG.sub("-", value.lower()).strip("-")


def rule_id(program: str, category: str) -> str:
    """``{program}.{slug}``, cut at a hyphen so the whole ID fits in 64 characters."""
    base = f"{program}."
    tail = slug(category) or "category"
    room = MAX_ID_LENGTH - len(base)
    if len(tail) > room:
        cut = tail[:room]
        tail = cut.rsplit("-", 1)[0] if "-" in cut else cut
    return base + tail


def course_codes(text: str) -> list[tuple[str, str]]:
    """Every ``SUBJ 1234`` code in a cell's text, in order (``or INFO 1260`` gives INFO 1260)."""
    return _COURSE_CODE.findall(clean(text))


def catalog_year(page_text: str) -> str:
    """``"2026-2027 Edition"`` -> ``"2026-27"``. Missing or non-consecutive years raise."""
    match = _EDITION.search(clean(page_text))
    if match is None:
        raise CatalogYearMismatchError(expected="2026-27", found=None)
    first, second = int(match.group(1)), int(match.group(2))
    found = f"{first}-{second % 100:02d}"
    if second != first + 1:
        raise CatalogYearMismatchError(expected="2026-27", found=found)
    return found
