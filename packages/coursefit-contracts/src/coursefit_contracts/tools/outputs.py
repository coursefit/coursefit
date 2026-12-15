"""Output models for the MCP tools (component-methods.md, C1; BR-OUT-1 to BR-OUT-4)."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self, cast

from pydantic import AfterValidator, AwareDatetime, Field, HttpUrl, TypeAdapter, model_validator

from coursefit_contracts._base import ContractModel, ExplanationText, LineText, LongText, NoteText
from coursefit_contracts.busy import BusySet
from coursefit_contracts.course import SectionCombination
from coursefit_contracts.ids import ConstraintId, CourseId, PlanId, RequirementId
from coursefit_contracts.planning import (
    Assumption,
    AssumptionOverride,
    Constraint,
    Goal,
    PendingQuestion,
    Plan,
    Preferences,
    Selection,
)
from coursefit_contracts.values import CatalogNumber, CatalogYear, Credits, Subject, Term

MAX_RECOMMENDATIONS = 5


def _require_https(url: HttpUrl) -> HttpUrl:
    if url.scheme != "https":
        raise ValueError("source_url must use https")
    return url


class RequirementSummary(ContractModel):
    id: RequirementId
    program: LineText
    category: LineText
    catalog_year: CatalogYear
    source_url: Annotated[HttpUrl, AfterValidator(_require_https)]


class PlanSummary(ContractModel):
    plan_id: PlanId
    version: int = Field(ge=0)
    term: Term
    goal: Goal
    selected_credits: Credits
    remaining_credits: Credits
    weekly_block_count: int = Field(ge=0)
    dated_block_count: int = Field(ge=0)
    constraint_count: int = Field(ge=0)
    selection_count: int = Field(ge=0)


class BusyBlocksSummary(ContractModel):
    """What set_busy_blocks returns: counts and dates only, never the blocks themselves."""

    weekly_count: int = Field(ge=0)
    dated_count: int = Field(ge=0)
    active_from: date | None = None
    active_until: date | None = None


class PlanListItem(ContractModel):
    plan_id: PlanId
    term: Term
    requirement_id: RequirementId | None = None
    selection_count: int = Field(ge=0)
    last_activity: AwareDatetime


class PlanDetail(ContractModel):
    """Everything about a plan except the busy blocks, which appear only as counts."""

    summary: PlanSummary
    constraints: tuple[Constraint, ...] = ()
    preferences: Preferences = Preferences()
    assumption_overrides: tuple[AssumptionOverride, ...] = ()
    selections: tuple[Selection, ...] = ()
    pending_question: PendingQuestion | None = None


class BlockingConstraint(ContractModel):
    """Why no course fits (FR-6.3)."""

    source: Literal["busy_blocks", "constraint", "credits", "requirement", "selections"]
    constraint_id: ConstraintId | None = None
    description: NoteText
    affected_course_count: int = Field(ge=0)


Quote = Annotated[LineText, Field(max_length=300)]


class Recommendation(ContractModel):
    """One shortlist result (FR-6.1; BR-CR-4, BR-OUT-2)."""

    course_id: CourseId
    subject: Subject
    number: CatalogNumber
    title: LineText
    credits_min: Credits
    credits_max: Credits
    assumed_credits: Credits
    recommended_combination: SectionCombination
    other_feasible_count: int = Field(ge=0)
    matched_requirement: RequirementSummary | None = None
    explanation: ExplanationText
    evidence_quotes: tuple[Quote, ...] = Field(default=(), max_length=5)
    tradeoffs: tuple[Quote, ...] = Field(default=(), max_length=5)
    assumptions: tuple[Assumption, ...] = Field(default=(), max_length=10)
    prerequisite_text: LongText | None = None
    restriction_text: LongText | None = None
    prerequisites_checked: Literal[False] = False
    """Prerequisites and restrictions are shown, never enforced (FR-5.8)."""
    is_async: bool = False

    @model_validator(mode="after")
    def _check(self) -> Self:
        if not self.credits_min <= self.assumed_credits <= self.credits_max:
            raise ValueError("assumed_credits must lie within credits_min and credits_max")
        if self.recommended_combination.course_id != self.course_id:
            raise ValueError("recommended_combination belongs to a different course")
        return self


# ---------------------------------------------------------------- TurnResult (Q14)
Note = Annotated[NoteText, Field(max_length=500)]


class QuestionTurn(ContractModel):
    kind: Literal["question"] = "question"
    question: NoteText
    why_it_matters: NoteText
    questions_asked: int = Field(ge=0)
    # I-U0-1 (U5 FD Q3): how the student's message was read, shown with the follow-up.
    # Defaults to empty, so JSON written before this field still validates.
    interpretation_notes: tuple[Note, ...] = Field(default=(), max_length=10)


class ResultsTurn(ContractModel):
    kind: Literal["results"] = "results"
    recommendations: tuple[Recommendation, ...] = Field(max_length=MAX_RECOMMENDATIONS)
    interpretation_notes: tuple[Note, ...] = Field(default=(), max_length=10)
    can_refine: bool = True


class ConflictTurn(ContractModel):
    kind: Literal["conflict"] = "conflict"
    blocking_constraints: tuple[BlockingConstraint, ...] = Field(min_length=1, max_length=20)
    suggestions: tuple[Note, ...] = Field(default=(), max_length=10)


class AckTurn(ContractModel):
    kind: Literal["ack"] = "ack"
    interpretation_notes: tuple[Note, ...] = Field(default=(), max_length=10)


TurnResult = Annotated[
    QuestionTurn | ResultsTurn | ConflictTurn | AckTurn, Field(discriminator="kind")
]
"""What ``say`` and ``get_recommendations`` return, discriminated on ``kind``."""

# Pydantic accepts the annotated union at runtime. Narrow its static type for mypy.
TURN_RESULT_ADAPTER: TypeAdapter[TurnResult] = TypeAdapter(cast(type[TurnResult], TurnResult))
"""Validate or serialize a lone TurnResult."""


class SelectionResult(ContractModel):
    plan: PlanSummary
    turn: TurnResult


class EndPlanResult(ContractModel):
    deleted: Literal[True] = True


# ---------------------------------------------------------------- pure helpers
def plan_summary(plan: Plan, remaining_credits: Decimal) -> PlanSummary:
    """Build a PlanSummary with no I/O. U3 supplies ``remaining_credits``."""
    return PlanSummary(
        plan_id=plan.id,
        version=plan.version,
        term=plan.term,
        goal=plan.goal,
        selected_credits=plan.selected_credits,
        remaining_credits=remaining_credits,
        weekly_block_count=len(plan.busy.weekly),
        dated_block_count=len(plan.busy.dated),
        constraint_count=len(plan.constraints),
        selection_count=len(plan.selections),
    )


def busy_blocks_summary(busy: BusySet) -> BusyBlocksSummary:
    """Summarize busy time without exposing any block."""
    active = busy.active_range()
    return BusyBlocksSummary(
        weekly_count=len(busy.weekly),
        dated_count=len(busy.dated),
        active_from=active[0] if active else None,
        active_until=active[1] if active else None,
    )


def plan_detail(plan: Plan, remaining_credits: Decimal) -> PlanDetail:
    """Build a PlanDetail (busy blocks as counts only) with no I/O."""
    return PlanDetail(
        summary=plan_summary(plan, remaining_credits),
        constraints=plan.constraints,
        preferences=plan.preferences,
        assumption_overrides=plan.assumption_overrides,
        selections=plan.selections,
        pending_question=plan.interview.pending_question,
    )


__all__ = [
    "MAX_RECOMMENDATIONS",
    "RequirementSummary",
    "PlanSummary",
    "BusyBlocksSummary",
    "PlanListItem",
    "PlanDetail",
    "BlockingConstraint",
    "Quote",
    "Recommendation",
    "QuestionTurn",
    "Note",
    "ResultsTurn",
    "ConflictTurn",
    "AckTurn",
    "TurnResult",
    "TURN_RESULT_ADAPTER",
    "SelectionResult",
    "EndPlanResult",
    "plan_summary",
    "busy_blocks_summary",
    "plan_detail",
]
