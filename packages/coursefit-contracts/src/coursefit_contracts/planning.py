"""Planning state: goal, constraints, preferences, assumptions, selections, and the Plan.

Rules BR-CR-2, BR-CR-5, BR-PL-1 to BR-PL-6, BR-TX-1 (Functional Design Q7, Q8, Q11).
"""

from decimal import Decimal
from typing import Annotated, Literal, Self, cast

from pydantic import (
    AfterValidator,
    AwareDatetime,
    Field,
    StringConstraints,
    TypeAdapter,
    model_validator,
)

from coursefit_contracts._base import ContractModel, LongText, NoteText, ShortText
from coursefit_contracts.busy import BusySet
from coursefit_contracts.course import SectionCombination
from coursefit_contracts.ids import ClientId, ConstraintId, CourseId, PlanId, RequirementId
from coursefit_contracts.values import (
    CatalogYear,
    Credits,
    Days,
    LocalTime,
    Term,
    TextItems,
    clean_text,
)

MAX_CONSTRAINTS = 20
MAX_SELECTIONS = 10
MAX_INTERVIEW_ANSWERS = 30

TargetCredits = Annotated[Credits, Field(ge=1, le=30)]
PerCourseLimit = Annotated[Credits, Field(ge=Decimal("0.25"), le=12)]
AssumptionKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,63}$")]


class Goal(ContractModel):
    """The student's academic goal for the term (FR-2.4, FR-2.5; BR-CR-2)."""

    target_credits: TargetCredits
    per_course_credit_limit: PerCourseLimit | None = None
    requirement_id: RequirementId | None = None


# ---------------------------------------------------------------- constraints (Q7)
class _ConstraintBase(ContractModel):
    id: ConstraintId
    source_text: NoteText
    """The student's own words."""
    interpretation: NoteText
    """How CourseFit read them, shown back to the student (FR-3.5)."""


class BlockedTimeConstraint(_ConstraintBase):
    """A binding weekly window, treated like a busy block (e.g. "I work Fridays after noon")."""

    kind: Literal["blocked_time"] = "blocked_time"
    days: Days
    start: LocalTime
    end: LocalTime

    @model_validator(mode="after")
    def _check(self) -> Self:
        if not self.days:
            raise ValueError("blocked_time needs at least one day")
        if self.start >= self.end:
            raise ValueError("start must be before end")
        return self


class NoClassBeforeConstraint(_ConstraintBase):
    """No meeting may start before ``time`` on ``days`` (empty days means every day)."""

    kind: Literal["no_class_before"] = "no_class_before"
    time: LocalTime
    days: Days = ()


class NoClassAfterConstraint(_ConstraintBase):
    """No meeting may end after ``time`` on ``days`` (empty days means every day)."""

    kind: Literal["no_class_after"] = "no_class_after"
    time: LocalTime
    days: Days = ()


class ExcludeCourseConstraint(_ConstraintBase):
    """Never recommend this course."""

    kind: Literal["exclude_course"] = "exclude_course"
    course_id: CourseId


Constraint = Annotated[
    BlockedTimeConstraint
    | NoClassBeforeConstraint
    | NoClassAfterConstraint
    | ExcludeCourseConstraint,
    Field(discriminator="kind"),
]
"""A binding constraint, discriminated on ``kind`` (FR-3.5, FR-3.6)."""

# Pydantic accepts the annotated union at runtime. Narrow its static type for mypy.
CONSTRAINT_ADAPTER: TypeAdapter[Constraint] = TypeAdapter(cast(type[Constraint], Constraint))
"""Validate or serialize a lone Constraint, e.g. ``CONSTRAINT_ADAPTER.validate_python(d)``."""


# ---------------------------------------------------------------- preferences (Q8)
CleanShortText = Annotated[ShortText, AfterValidator(clean_text)]


class PreferenceItem(ContractModel):
    """A must-have or an inferred preference, with where it came from (FR-4.4)."""

    text: CleanShortText
    source: Literal["student", "model"]


def _dedupe_items(items: tuple[PreferenceItem, ...]) -> tuple[PreferenceItem, ...]:
    seen: set[str] = set()
    result: list[PreferenceItem] = []
    for item in items:
        key = item.text.casefold()
        if key not in seen:
            seen.add(key)
            result.append(item)
    return tuple(result)


PreferenceItems = Annotated[
    tuple[PreferenceItem, ...], Field(max_length=20), AfterValidator(_dedupe_items)
]


class Preferences(ContractModel):
    """Soft preferences used by ranking. Must-haves stay separate from inferences."""

    interests: TextItems = ()
    learning_objectives: TextItems = ()
    career_goals: TextItems = ()
    time_of_day: Literal["morning", "afternoon", "evening", "none"] = "none"
    avoid_days: Days = ()
    """A soft preference, not a binding constraint."""
    must_haves: PreferenceItems = ()
    inferred: PreferenceItems = ()


# ---------------------------------------------------------------- assumptions (FR-5.7)
class Assumption(ContractModel):
    """A rule condition CourseFit could not check, stated on a result."""

    key: AssumptionKey
    statement: NoteText
    course_id: CourseId | None = None
    requirement_id: RequirementId | None = None
    overridable: bool = True


class AssumptionOverride(ContractModel):
    """The student's answer to an assumption, stored on the plan (BR-PL-5)."""

    key: AssumptionKey
    holds: bool


# ---------------------------------------------------------------- selections and interview
class Selection(ContractModel):
    """A chosen section combination, stored as a snapshot (FR-6.4)."""

    course_id: CourseId
    combination: SectionCombination
    credits: Credits

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.combination.course_id != self.course_id:
            raise ValueError("combination belongs to a different course")
        return self


class InterviewAnswer(ContractModel):
    question: NoteText
    answer: LongText


class PendingQuestion(ContractModel):
    question: NoteText
    why_it_matters: NoteText


class InterviewState(ContractModel):
    """Interview progress. U4 enforces the soft ceiling of about 4 (FR-4.2)."""

    answers: tuple[InterviewAnswer, ...] = Field(default=(), max_length=MAX_INTERVIEW_ANSWERS)
    pending_question: PendingQuestion | None = None
    questions_asked: int = Field(default=0, ge=0, le=1000)


# ---------------------------------------------------------------- the Plan aggregate
class Plan(ContractModel):
    """A persisted planning session (FR-1.2). U1 stores it; updates return a new Plan."""

    id: PlanId
    client_id: ClientId
    version: int = Field(default=0, ge=0)
    term: Term = "SP27"
    catalog_year: CatalogYear = "2026-27"
    goal: Goal
    busy: BusySet = BusySet()
    constraints: tuple[Constraint, ...] = Field(default=(), max_length=MAX_CONSTRAINTS)
    preferences: Preferences = Preferences()
    assumption_overrides: tuple[AssumptionOverride, ...] = Field(default=(), max_length=50)
    interview: InterviewState = InterviewState()
    selections: tuple[Selection, ...] = Field(default=(), max_length=MAX_SELECTIONS)
    created_at: AwareDatetime
    last_activity: AwareDatetime

    @model_validator(mode="after")
    def _check(self) -> Self:
        course_ids = [s.course_id for s in self.selections]
        if len(set(course_ids)) != len(course_ids):
            raise ValueError("a course can be selected only once per plan")
        constraint_ids = [c.id for c in self.constraints]
        if len(set(constraint_ids)) != len(constraint_ids):
            raise ValueError("constraint IDs must be unique")
        keys = [o.key for o in self.assumption_overrides]
        if len(set(keys)) != len(keys):
            raise ValueError("assumption override keys must be unique")
        if self.created_at > self.last_activity:
            raise ValueError("created_at must not be after last_activity")
        return self

    @property
    def selected_credits(self) -> Decimal:
        """Sum of the credits of every selection."""
        return sum((s.credits for s in self.selections), start=Decimal(0))
