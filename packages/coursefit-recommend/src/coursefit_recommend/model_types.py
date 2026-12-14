"""Bounded provider projections and response contracts."""

from dataclasses import dataclass
from datetime import time
from typing import Annotated, Literal, Protocol

from pydantic import Field, StringConstraints, model_validator

from coursefit_contracts._base import (
    ContractModel,
    DescriptionText,
    ExplanationText,
    LongText,
    NoteText,
    ShortText,
)
from coursefit_contracts.ids import CourseId
from coursefit_contracts.planning import AssumptionKey, AssumptionOverride
from coursefit_contracts.values import Days, LocalTime, TextItems
from coursefit_recommend.budget import TurnBudget

type TaskName = Literal["interpret", "follow_up", "expand_terms", "rank"]
type AttemptOutcome = Literal[
    "success",
    "timeout",
    "network",
    "throttled",
    "provider_error",
    "invalid_response",
    "configuration",
    "cancelled",
]
type TimePreference = Literal["morning", "afternoon", "evening", "none"]
type EvidenceQuote = Annotated[str, StringConstraints(min_length=1, max_length=300)]


class PreferenceContext(ContractModel):
    interests: TextItems = ()
    learning_objectives: TextItems = ()
    career_goals: TextItems = ()
    must_haves: TextItems = ()
    inferred: TextItems = ()


class ConstraintReference(ContractModel):
    reference: int = Field(ge=1, le=20)
    description: NoteText


class InterpretPrompt(ContractModel):
    message: LongText
    preferences: PreferenceContext
    pending_question: NoteText | None = None
    constraints: tuple[ConstraintReference, ...] = Field(default=(), max_length=20)
    assumption_keys: tuple[AssumptionKey, ...] = Field(default=(), max_length=50)


class FollowUpPrompt(ContractModel):
    preferences: PreferenceContext
    previous_questions: tuple[NoteText, ...] = Field(default=(), max_length=30)


class TermPrompt(ContractModel):
    preferences: PreferenceContext


class CandidateEvidence(ContractModel):
    course_id: CourseId
    description: DescriptionText


class RankingPrompt(ContractModel):
    preferences: PreferenceContext
    courses: tuple[CandidateEvidence, ...] = Field(min_length=1, max_length=20)


type PromptPayload = InterpretPrompt | FollowUpPrompt | TermPrompt | RankingPrompt


class ConstraintProposal(ContractModel):
    operation: Literal["add", "edit", "remove"]
    reference: int | None = Field(default=None, ge=1, le=20)
    kind: Literal["blocked_time", "no_class_before", "no_class_after", "exclude_course"] | None = (
        None
    )
    days: Days = ()
    start: LocalTime | None = None
    end: LocalTime | None = None
    time: LocalTime | None = None
    course_id: CourseId | None = None
    interpretation: NoteText | None = None

    @model_validator(mode="after")
    def check_operation(self) -> "ConstraintProposal":
        if self.operation == "add":
            if self.reference is not None:
                raise ValueError("add cannot reference an existing constraint")
        elif self.reference is None:
            raise ValueError("edit and remove require a reference")
        if self.operation == "remove":
            return self
        match self.kind:
            case "blocked_time":
                if (
                    not self.days
                    or self.start is None
                    or self.end is None
                    or self.start >= self.end
                ):
                    raise ValueError("a blocked window requires days and ordered times")
            case "no_class_before" | "no_class_after":
                if not isinstance(self.time, time):
                    raise ValueError("a time boundary requires a time")
            case "exclude_course":
                if self.course_id is None:
                    raise ValueError("a course exclusion requires a course ID")
            case _:
                raise ValueError("a constraint kind is required")
        return self


class Interpretation(ContractModel):
    interests: TextItems = ()
    learning_objectives: TextItems = ()
    career_goals: TextItems = ()
    must_haves: TextItems = ()
    inferred: TextItems = ()
    time_of_day: TimePreference | None = None
    avoid_days: Days | None = None
    constraint_ops: tuple[ConstraintProposal, ...] = Field(default=(), max_length=20)
    assumption_overrides: tuple[AssumptionOverride, ...] = Field(default=(), max_length=50)
    answered_question: bool = False
    wants_results: bool = False
    clarification: NoteText | None = None
    notes: tuple[NoteText, ...] = Field(default=(), max_length=10)


class FollowUp(ContractModel):
    question: NoteText | None = None
    why_it_matters: NoteText | None = None

    @model_validator(mode="after")
    def check_question(self) -> "FollowUp":
        if (self.question is None) != (self.why_it_matters is None):
            raise ValueError("a follow-up requires a reason")
        return self


class SearchTerms(ContractModel):
    terms: TextItems = ()


class RankedItem(ContractModel):
    # The model can supply unknown IDs. C10 discards them against the feasible set.
    course_id: ShortText
    explanation: ExplanationText
    evidence_quotes: tuple[EvidenceQuote, ...] = Field(default=(), max_length=5)


class Ranking(ContractModel):
    items: tuple[RankedItem, ...] = Field(max_length=20)


@dataclass(frozen=True)
class AttemptUsage:
    model_id: str
    outcome: AttemptOutcome
    latency_ms: float
    used_fallback: bool
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None


@dataclass(frozen=True)
class ModelResult[T: ContractModel]:
    value: T
    model_id: str
    latency_ms: float
    cost_usd: float | None = None
    used_fallback: bool = False
    attempts: tuple[AttemptUsage, ...] = ()


class ModelGateway(Protocol):
    async def complete_structured[T: ContractModel](
        self,
        task: TaskName,
        prompt: PromptPayload,
        schema: type[T],
        *,
        budget: TurnBudget,
        allow_fallback: bool = True,
    ) -> ModelResult[T]: ...
