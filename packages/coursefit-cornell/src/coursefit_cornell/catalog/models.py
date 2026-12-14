"""C4 rule-file and result models (FD domain-entities §2, §3).

Frozen, ``extra="forbid"``, tuples for lists (as U0). Validation implements
BR-C4-LD-2 to LD-7 and LD-10, and the size limits C4-NFR-L2 to L4. Validators
raise ``PydanticCustomError`` with a fixed error code; the only ``ctx`` keys
are ``path`` (built from list indexes) and ``rule_id`` (an already-valid ID),
so the loader can report errors without quoting the file (NFR Design §5).
"""

import re
import unicodedata
from collections.abc import Iterable
from datetime import date
from typing import Annotated, Any, Final, Literal, Self
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError

from coursefit_contracts import (
    Assumption,
    AssumptionKey,
    CatalogYear,
    CourseKey,
    RequirementId,
)
from coursefit_cornell.catalog.conditions import ConditionKind, LetterGrade

# ---------------------------------------------------------------- limits (C4-NFR-L2 to L4)
MAX_RULES: Final = 200
MAX_PROGRAMS: Final = 10
MAX_COURSES_PER_RULE: Final = 300
MAX_CONDITIONS: Final = 20
"""Per condition list, and for scraped plus review category-wide conditions together."""
MAX_REVIEW_ENTRY_CONDITIONS: Final = 300
MAX_NOTES: Final = 50
MAX_COURSES_REQUIRED: Final = 20
SHORT_TEXT_MAX: Final = 120
HEADING_TEXT_MAX: Final = 200
NOTE_TEXT_MAX: Final = 500

ProgramId = Literal["is-ba", "business-minor"]
RuleStatus = Literal["verified", "unverified", "removed_from_source"]
CATALOG_HOST: Final = "catalog.cornell.edu"


def _fail(code: str, **ctx: str) -> PydanticCustomError:
    return PydanticCustomError(code, code, ctx or None)


class CatalogModel(BaseModel):
    """Base for C4 models: the same configuration as U0's ``ContractModel``."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        validate_default=True,
        allow_inf_nan=False,
    )


# ---------------------------------------------------------------- text (BR-C4-LD-5)
_WHITESPACE = re.compile(r"\s+")


def normalize_text(value: str) -> str:
    """NFC, collapse whitespace, trim. Shared with the scraper (BR-C4-SC-3)."""
    return _WHITESPACE.sub(" ", unicodedata.normalize("NFC", value)).strip()


def _text_check(max_length: int) -> AfterValidator:
    def check(value: str) -> str:
        cleaned = normalize_text(value)
        if not cleaned:
            raise _fail("text_empty")
        if len(cleaned) > max_length:
            raise _fail("text_too_long")
        if not cleaned.isprintable() or "<" in cleaned or ">" in cleaned:
            raise _fail("text_not_allowed")
        return cleaned

    return AfterValidator(check)


ShortRuleText = Annotated[str, Field(max_length=4 * SHORT_TEXT_MAX), _text_check(SHORT_TEXT_MAX)]
"""Headings, category and program names, review ``basis``: 1–120 printable characters."""
HeadingText = Annotated[str, Field(max_length=4 * HEADING_TEXT_MAX), _text_check(HEADING_TEXT_MAX)]
"""``source_heading``: the heading path, 1–200 printable characters (Code Generation Step 8)."""
NoteRuleText = Annotated[str, Field(max_length=4 * NOTE_TEXT_MAX), _text_check(NOTE_TEXT_MAX)]
"""Footnote texts: 1–500 printable characters (real footnotes reach 116)."""


# ---------------------------------------------------------------- URLs (BR-C4-LD-4)
def _check_catalog_url(value: str) -> str:
    if len(value) > 300 or not value.isprintable() or " " in value:
        raise _fail("url_not_allowed")
    parts = urlsplit(value)
    if (
        parts.scheme != "https"
        or parts.netloc != CATALOG_HOST
        or parts.query
        or not parts.path.startswith("/")
    ):
        raise _fail("url_not_catalog")
    return value


CatalogUrl = Annotated[str, AfterValidator(_check_catalog_url)]
"""An https URL on catalog.cornell.edu, no port, credentials, or query; a fragment is allowed."""


def page_url(url: str) -> str:
    """The URL without its fragment, used for the program-prefix check (BR-C4-LD-4)."""
    return url.split("#", 1)[0]


# ---------------------------------------------------------------- course keys
_COURSE_KEY_TEXT = re.compile(r"^([A-Z]{2,6}) ([0-9]{4}[A-Z]?)$")


def parse_course_key(value: Any) -> Any:
    """Accept ``"AEM 2210"`` (the file form) as well as a ``CourseKey`` or a mapping."""
    if isinstance(value, str):
        match = _COURSE_KEY_TEXT.fullmatch(value)
        if match is None:
            raise _fail("course_key_format")
        return {"subject": match.group(1), "catalog_number": match.group(2)}
    return value


CourseKeyField = Annotated[CourseKey, BeforeValidator(parse_course_key)]

SourceHash = Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
GitHubHandle = Annotated[str, Field(pattern=r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")]


def _unique(values: Iterable[object], code: str) -> None:
    seen: set[object] = set()
    for value in values:
        if value in seen:
            raise _fail(code)
        seen.add(value)


# ---------------------------------------------------------------- conditions (Q4 amended)
class RuleCondition(CatalogModel):
    """One condition from the fixed set (BR-C4-LD-3). Only ``minimum_grade`` takes a grade."""

    kind: ConditionKind
    grade: LetterGrade | None = None

    @model_validator(mode="after")
    def _check_grade(self) -> Self:
        if (self.kind is ConditionKind.MINIMUM_GRADE) != (self.grade is not None):
            raise _fail("grade_mismatch")
        return self


Conditions = Annotated[tuple[RuleCondition, ...], Field(max_length=MAX_CONDITIONS)]


class CourseEntry(CatalogModel):
    """One listed course, with footnote conditions on that course only."""

    key: CourseKeyField
    conditions: Conditions = ()

    @model_validator(mode="after")
    def _check(self) -> Self:
        _unique((c.kind for c in self.conditions), "duplicate_condition_kind")
        return self


class ReviewCondition(CatalogModel):
    """A category-wide condition a reviewer added, with where it was found (BR-C4-SC-8)."""

    condition: RuleCondition
    basis: ShortRuleText


class ReviewEntryCondition(CatalogModel):
    """A condition a reviewer added to one listed course."""

    key: CourseKeyField
    condition: RuleCondition
    basis: ShortRuleText


class Review(CatalogModel):
    """Reviewer-owned additions; the scraper never writes them (BR-C4-SC-8)."""

    conditions: Annotated[tuple[ReviewCondition, ...], Field(max_length=MAX_CONDITIONS)] = ()
    entry_conditions: Annotated[
        tuple[ReviewEntryCondition, ...], Field(max_length=MAX_REVIEW_ENTRY_CONDITIONS)
    ] = ()
    dismissed_notes: Annotated[tuple[NoteRuleText, ...], Field(max_length=MAX_NOTES)] = ()
    own_listing_only: Annotated[
        tuple[CourseKeyField, ...], Field(max_length=MAX_COURSES_PER_RULE)
    ] = ()

    @model_validator(mode="after")
    def _check(self) -> Self:
        _unique((c.condition.kind for c in self.conditions), "duplicate_condition_kind")
        _unique(
            ((c.key, c.condition.kind) for c in self.entry_conditions), "duplicate_condition_kind"
        )
        _unique(self.dismissed_notes, "duplicate_note")
        _unique(self.own_listing_only, "duplicate_course_key")
        return self

    @property
    def is_empty(self) -> bool:
        return not (
            self.conditions
            or self.entry_conditions
            or self.dismissed_notes
            or self.own_listing_only
        )


class Verification(CatalogModel):
    """Who verified a rule, and when (Q7). Valid only for the rule's ``source_hash``."""

    verified_by: GitHubHandle
    verified_on: date


# ---------------------------------------------------------------- rules
class Program(CatalogModel):
    """A supported program page (Q11)."""

    id: ProgramId
    name: ShortRuleText
    source_url: CatalogUrl


class RequirementRule(CatalogModel):
    """One requirement category (FD domain-entities §2)."""

    id: RequirementId
    program: ProgramId
    category: ShortRuleText
    source_heading: HeadingText
    source_url: CatalogUrl
    source_hash: SourceHash
    status: RuleStatus
    verification: Verification | None = None
    courses_required: Annotated[int, Field(ge=1, le=MAX_COURSES_REQUIRED)] | None = None
    courses: Annotated[tuple[CourseEntry, ...], Field(max_length=MAX_COURSES_PER_RULE)] = ()
    conditions: Conditions = ()
    unmapped_notes: Annotated[tuple[NoteRuleText, ...], Field(max_length=MAX_NOTES)] = ()
    review: Review = Review()

    @model_validator(mode="after")
    def _check(self) -> Self:
        rid = self.id
        _unique((entry.key for entry in self.courses), "duplicate_course_key")
        _unique((c.kind for c in self.conditions), "duplicate_condition_kind")
        # BR-C4-LD-6
        if (self.status == "verified") != (self.verification is not None):
            raise _fail("verification_mismatch", rule_id=rid)
        # BR-C4-LD-7
        if self.status == "verified" and (self.unmapped_notes or not self.courses):
            raise _fail("not_verifiable", rule_id=rid)
        # BR-C4-LD-10
        listed = {entry.key for entry in self.courses}
        if any(c.key not in listed for c in self.review.entry_conditions):
            raise _fail("review_key_not_listed", rule_id=rid)
        if any(key not in listed for key in self.review.own_listing_only):
            raise _fail("review_key_not_listed", rule_id=rid)
        if len(self.category_conditions()) > MAX_CONDITIONS:
            raise _fail("too_many_conditions", rule_id=rid)
        self._check_minimum_grades()
        return self

    def category_conditions(self) -> tuple[RuleCondition, ...]:
        """Scraped plus review category-wide conditions, in file order (may repeat a kind)."""
        return self.conditions + tuple(c.condition for c in self.review.conditions)

    def entry_conditions(self, key: CourseKey) -> tuple[RuleCondition, ...]:
        """Scraped plus review conditions on one listed course (may repeat a kind)."""
        scraped: tuple[RuleCondition, ...] = ()
        for entry in self.courses:
            if entry.key == key:
                scraped = entry.conditions
                break
        added = tuple(c.condition for c in self.review.entry_conditions if c.key == key)
        return scraped + added

    def _check_minimum_grades(self) -> None:
        """Two different minimum grades for the same course is an error (BR-C4-LD-10)."""
        category = {
            c.grade for c in self.category_conditions() if c.kind is ConditionKind.MINIMUM_GRADE
        }
        if len(category) > 1:
            raise _fail("minimum_grade_conflict", rule_id=self.id)
        reviewed: dict[CourseKey, set[str | None]] = {}
        for item in self.review.entry_conditions:
            if item.condition.kind is ConditionKind.MINIMUM_GRADE:
                reviewed.setdefault(item.key, set()).add(item.condition.grade)
        for entry in self.courses:  # linear: C4-NFR-P2 (Code Generation Step 15)
            grades = category | reviewed.get(entry.key, set())
            grades |= {c.grade for c in entry.conditions if c.kind is ConditionKind.MINIMUM_GRADE}
            if len(grades) > 1:
                raise _fail("minimum_grade_conflict", rule_id=self.id)


class RuleFile(CatalogModel):
    """The whole ``rules/2026-27.yaml`` (FD domain-entities §2)."""

    schema_version: Literal[1] = 1
    catalog_year: CatalogYear
    programs: Annotated[tuple[Program, ...], Field(max_length=MAX_PROGRAMS)] = ()
    rules: Annotated[tuple[RequirementRule, ...], Field(max_length=MAX_RULES)] = ()

    @model_validator(mode="after")
    def _check(self) -> Self:
        programs: dict[str, Program] = {}
        for i, program in enumerate(self.programs):
            if program.id in programs:
                raise _fail("duplicate_program", path=f"programs.{i}.id")
            programs[program.id] = program
        ids: set[str] = set()
        headings: set[tuple[str, str]] = set()
        for i, rule in enumerate(self.rules):
            if rule.id in ids:
                raise _fail("duplicate_rule_id", path=f"rules.{i}.id", rule_id=rule.id)
            ids.add(rule.id)
            heading = (rule.program, rule.source_heading)
            if heading in headings:
                raise _fail(
                    "duplicate_source_heading", path=f"rules.{i}.source_heading", rule_id=rule.id
                )
            headings.add(heading)
            owner = programs.get(rule.program)
            if owner is None:
                raise _fail("unknown_program", path=f"rules.{i}.program", rule_id=rule.id)
            if not page_url(rule.source_url).startswith(page_url(owner.source_url)):
                raise _fail("url_outside_program", path=f"rules.{i}.source_url", rule_id=rule.id)
        return self


# ---------------------------------------------------------------- results (FD §3)
class RuleMatch(CatalogModel):
    """Whether a course counts toward a category, and what CourseFit assumed."""

    matched: bool
    matched_key: CourseKey | None = None
    via_cross_listing: bool = False
    excluded_by: AssumptionKey | None = None
    assumptions: tuple[Assumption, ...] = ()

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.matched_key is None and (
            self.matched or self.via_cross_listing or self.excluded_by or self.assumptions
        ):
            raise ValueError("a match without a rule entry can't carry details")
        if self.matched and self.excluded_by is not None:
            raise ValueError("an excluded course can't be matched")
        return self


NO_MATCH: Final = RuleMatch(matched=False)
