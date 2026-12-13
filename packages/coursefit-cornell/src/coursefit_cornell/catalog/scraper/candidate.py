"""``CandidateRule``: one scraped category before the merge (FD domain-entities §4)."""

from typing import Annotated

from pydantic import Field

from coursefit_contracts import CatalogYear
from coursefit_cornell.catalog.models import (
    MAX_COURSES_PER_RULE,
    MAX_COURSES_REQUIRED,
    MAX_NOTES,
    CatalogModel,
    CatalogUrl,
    Conditions,
    CourseEntry,
    HeadingText,
    NoteRuleText,
    ProgramId,
    ShortRuleText,
    SourceHash,
)


class CandidateRule(CatalogModel):
    """Scraped content only: no ``id``, ``status``, ``verification``, or ``review``."""

    program: ProgramId
    catalog_year: CatalogYear
    category: ShortRuleText
    source_heading: HeadingText
    source_url: CatalogUrl
    source_hash: SourceHash
    courses_required: Annotated[int, Field(ge=1, le=MAX_COURSES_REQUIRED)] | None = None
    courses: Annotated[tuple[CourseEntry, ...], Field(max_length=MAX_COURSES_PER_RULE)] = ()
    conditions: Conditions = ()
    unmapped_notes: Annotated[tuple[NoteRuleText, ...], Field(max_length=MAX_NOTES)] = ()
