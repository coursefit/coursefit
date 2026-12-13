"""Fixed rule-condition kinds, assumption keys, and statement templates (C4).

The condition set is closed (FD Q4, amended): any other kind fails validation
(BR-C4-LD-3). Statements are fixed templates owned by C4, never page text
(BR-C4-AS-2, NFR-2.6). Keys follow BR-C4-AS-3 and always match U0's
``AssumptionKey`` pattern (BR-PL-5).
"""

import re
from enum import StrEnum
from typing import Final, Literal

from coursefit_contracts import CourseKey


class ConditionKind(StrEnum):
    """Rule conditions CourseFit can't check. Declaration order is the assumption order."""

    UNIQUE_CREDIT = "unique_credit"
    LETTER_GRADE = "letter_grade"
    MINIMUM_GRADE = "minimum_grade"
    TAKEN_AT_CORNELL = "taken_at_cornell"
    ADVISOR_APPROVAL = "advisor_approval"


OVERRIDABLE_KINDS: Final[frozenset[ConditionKind]] = frozenset({ConditionKind.UNIQUE_CREDIT})
"""Only unique_credit can make a course stop counting, so only it is overridable (Q4)."""

LETTER_GRADES: Final[tuple[str, ...]] = (
    "A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "D-",
)  # fmt: skip
LetterGrade = Literal["A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "D-"]

CROSS_LISTING: Final = "cross_listing"
COURSES_REQUIRED: Final = "courses_required"
"""Reminder kinds that come from matching, not from a rule condition (BR-C4-AS-5)."""

ASSUMPTION_ORDER: Final[tuple[str, ...]] = (
    *(kind.value for kind in ConditionKind),
    CROSS_LISTING,
    COURSES_REQUIRED,
)
"""BR-C4-AS-6: unique_credit first, other condition kinds in table order, then reminders."""

STATEMENT_TEMPLATES: Final[dict[str, str]] = {
    ConditionKind.UNIQUE_CREDIT.value: (
        "CourseFit assumes {course} won't also count toward your major or another minor. "
        "Tell me if it would double-count."
    ),
    ConditionKind.LETTER_GRADE.value: "{category} requires taking {course} for a letter grade.",
    ConditionKind.MINIMUM_GRADE.value: (
        "{category} requires a grade of {grade} or better in {course}."
    ),
    ConditionKind.TAKEN_AT_CORNELL.value: "{category} requires taking {course} at Cornell.",
    ConditionKind.ADVISOR_APPROVAL.value: (
        "Only advisor-approved topics of {course} count toward {category}. "
        "CourseFit can't check the topic."
    ),
    CROSS_LISTING: "{course} counts toward {category} through its cross-listing with {entry}.",
    COURSES_REQUIRED: (
        "{category} asks for {n} courses. CourseFit doesn't track which ones you've taken."
    ),
}
"""BR-C4-AS-2 and AS-5. ``{course}`` is the listing shown to the student, ``{entry}`` the rule entry."""

COURSES_REQUIRED_ONE: Final = (
    "{category} asks for one course from its list. CourseFit doesn't track whether you've taken it."
)
"""BR-C4-AS-5, singular form used when ``courses_required`` is 1."""

_NOT_SLUG = re.compile(r"[^a-z0-9]")


def format_course_key(key: CourseKey) -> str:
    """Display and file form of a course key: subject, one space, catalog number."""
    return f"{key.subject} {key.catalog_number}"


def course_slug(key: CourseKey) -> str:
    """``AEM 2210`` -> ``aem_2210`` (BR-C4-AS-3)."""
    return _NOT_SLUG.sub("_", f"{key.subject}_{key.catalog_number}".lower())


def assumption_key(kind: str, entry: CourseKey) -> str:
    """``{kind}__{subject}_{number}`` for the matched rule entry (BR-C4-AS-3)."""
    if kind not in STATEMENT_TEMPLATES:
        raise ValueError("unknown assumption kind")
    return f"{kind}__{course_slug(entry)}"


def render_statement(
    kind: str,
    *,
    course: str,
    entry: str,
    category: str,
    grade: str | None = None,
    n: int | None = None,
) -> str:
    """Fill one fixed template. Only C4-validated values are passed in."""
    template = STATEMENT_TEMPLATES[kind]
    if kind == COURSES_REQUIRED and n == 1:
        template = COURSES_REQUIRED_ONE
    return template.format(course=course, entry=entry, category=category, grade=grade, n=n)
