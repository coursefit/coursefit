"""C9 interpretation, validated plan updates, and follow-up decisions."""

from dataclasses import dataclass
from uuid import uuid4

from coursefit_contracts import Plan
from coursefit_contracts._base import NoteText
from coursefit_contracts.planning import (
    CONSTRAINT_ADAPTER,
    MAX_CONSTRAINTS,
    MAX_INTERVIEW_ANSWERS,
    AssumptionOverride,
    Constraint,
    InterviewAnswer,
    InterviewState,
    PendingQuestion,
    PreferenceItem,
    Preferences,
)
from coursefit_contracts.values import clean_text_items
from coursefit_recommend.budget import TurnBudget
from coursefit_recommend.model_types import (
    ConstraintProposal,
    ConstraintReference,
    FollowUp,
    FollowUpPrompt,
    Interpretation,
    InterpretPrompt,
    ModelGateway,
    PreferenceContext,
)

FOLLOW_UP_LIMIT = 4
_CLARIFY_REASON = "Your answer determines which schedule constraint CourseFit applies."


@dataclass(frozen=True)
class InterpretedTurn:
    proposal: Interpretation
    source_text: str
    constraint_operations: tuple[tuple[ConstraintProposal, Constraint | None], ...] = ()
    verified_overrides: tuple[AssumptionOverride, ...] = ()

    @property
    def wants_results(self) -> bool:
        return self.proposal.wants_results

    @property
    def clarification(self) -> str | None:
        return self.proposal.clarification

    @property
    def notes(self) -> tuple[NoteText, ...]:
        if self.clarification is None:
            return self.proposal.notes
        return (self.clarification, *self.proposal.notes)[:10]


@dataclass(frozen=True)
class Ask:
    question: str
    why_it_matters: str
    is_clarification: bool = False


@dataclass(frozen=True)
class Stop:
    pass


type NextStep = Ask | Stop


def preference_context(preferences: Preferences) -> PreferenceContext:
    return PreferenceContext(
        interests=preferences.interests,
        learning_objectives=preferences.learning_objectives,
        career_goals=preferences.career_goals,
        must_haves=tuple(item.text for item in preferences.must_haves),
        inferred=tuple(item.text for item in preferences.inferred),
    )


def _updated_items(
    existing: tuple[PreferenceItem, ...], added: tuple[str, ...], *, inferred: bool = False
) -> tuple[PreferenceItem, ...]:
    sources = {item.text.casefold(): item for item in existing}
    for text in clean_text_items(added):
        key = text.casefold()
        sources.pop(key, None)
        sources[key] = PreferenceItem(text=text, source="model" if inferred else "student")
    return tuple(sources.values())[-20:]


def _merge_preferences(preferences: Preferences, parsed: Interpretation) -> Preferences:
    return Preferences(
        interests=clean_text_items((*parsed.interests, *preferences.interests))[:20],
        learning_objectives=clean_text_items(
            (*parsed.learning_objectives, *preferences.learning_objectives)
        )[:20],
        career_goals=clean_text_items((*parsed.career_goals, *preferences.career_goals))[:20],
        time_of_day=parsed.time_of_day or preferences.time_of_day,
        avoid_days=preferences.avoid_days if parsed.avoid_days is None else parsed.avoid_days,
        must_haves=_updated_items(preferences.must_haves, parsed.must_haves),
        inferred=_updated_items(preferences.inferred, parsed.inferred, inferred=True),
    )


def _constraint_description(constraint: Constraint) -> str:
    match constraint.kind:
        case "blocked_time":
            return f"Unavailable {', '.join(constraint.days)} {constraint.start}–{constraint.end}"
        case "no_class_before":
            return f"No class before {constraint.time} on {', '.join(constraint.days) or 'any day'}"
        case "no_class_after":
            return f"No class after {constraint.time} on {', '.join(constraint.days) or 'any day'}"
        case "exclude_course":
            return f"Exclude course {constraint.course_id}"


def _build_constraint(
    proposal: ConstraintProposal, text: str, original: Constraint | None
) -> Constraint:
    constraint_id = uuid4() if original is None else original.id
    fields = proposal.model_dump()
    specific = {
        "blocked_time": ("days", "start", "end"),
        "no_class_before": ("days", "time"),
        "no_class_after": ("days", "time"),
        "exclude_course": ("course_id",),
    }
    if proposal.kind is None:
        raise ValueError("missing constraint kind")
    return CONSTRAINT_ADAPTER.validate_python(
        {
            "kind": proposal.kind,
            "id": constraint_id,
            "source_text": text[:500],
            "interpretation": proposal.interpretation or text[:500],
            **{name: fields[name] for name in specific[proposal.kind]},
        }
    )


def _apply_constraints(
    source: tuple[Constraint, ...],
    operations: tuple[tuple[ConstraintProposal, Constraint | None], ...],
) -> tuple[Constraint, ...]:
    current = {constraint.id: constraint for constraint in source}
    for proposal, constraint in operations:
        if proposal.operation == "remove":
            if proposal.reference is not None:
                current.pop(source[proposal.reference - 1].id, None)
        elif constraint is not None:
            current[constraint.id] = constraint
    return tuple(current.values())


class InterviewEngine:
    def __init__(self, gateway: ModelGateway) -> None:
        self._gateway = gateway

    async def interpret(
        self,
        plan: Plan,
        message: str,
        *,
        budget: TurnBudget,
        assumption_keys: tuple[str, ...] = (),
    ) -> InterpretedTurn:
        known = tuple(
            dict.fromkeys((*(o.key for o in plan.assumption_overrides), *assumption_keys))
        )[:50]
        pending = plan.interview.pending_question
        prompt = InterpretPrompt(
            message=message,
            preferences=preference_context(plan.preferences),
            pending_question=None if pending is None else pending.question,
            constraints=tuple(
                ConstraintReference(reference=index, description=_constraint_description(c))
                for index, c in enumerate(plan.constraints, 1)
            ),
            assumption_keys=known,
        )
        parsed = (
            await self._gateway.complete_structured(
                "interpret", prompt, Interpretation, budget=budget
            )
        ).value
        references = [op.reference for op in parsed.constraint_ops if op.reference is not None]
        invalid_refs = any(ref > len(plan.constraints) for ref in references)
        if invalid_refs or len(references) != len(set(references)):
            parsed = parsed.model_copy(
                update={"clarification": "Which constraint should I change?"}
            )
        operations: list[tuple[ConstraintProposal, Constraint | None]] = []
        if parsed.clarification is None:
            for proposal in parsed.constraint_ops:
                reference = proposal.reference
                original = None if reference is None else plan.constraints[reference - 1]
                replacement = None
                if proposal.operation != "remove":
                    replacement = _build_constraint(proposal, message, original)
                operations.append((proposal, replacement))
        if len(_apply_constraints(plan.constraints, tuple(operations))) > MAX_CONSTRAINTS:
            parsed = parsed.model_copy(
                update={
                    "clarification": "This plan is at its constraint limit. Which constraint would you like to replace?"
                }
            )
            operations.clear()
        overrides = tuple(
            override for override in parsed.assumption_overrides if override.key in known
        )
        return InterpretedTurn(parsed, message, tuple(operations), overrides)

    def apply(self, plan: Plan, interp: InterpretedTurn) -> Plan:
        proposal = interp.proposal
        interview = plan.interview
        pending = interview.pending_question
        if pending is not None and proposal.answered_question and interp.clarification is None:
            answer = InterviewAnswer(question=pending.question, answer=interp.source_text)
            interview = InterviewState(
                answers=(*interview.answers, answer)[-MAX_INTERVIEW_ANSWERS:],
                questions_asked=interview.questions_asked,
            )
        overrides = {override.key: override for override in plan.assumption_overrides}
        for override in interp.verified_overrides:
            if override.key in overrides or len(overrides) < 50:
                overrides[override.key] = override
        return Plan.model_validate(
            {
                **plan.model_dump(),
                "preferences": _merge_preferences(plan.preferences, proposal),
                "constraints": _apply_constraints(plan.constraints, interp.constraint_operations),
                "assumption_overrides": tuple(overrides.values()),
                "interview": interview,
            }
        )

    async def decide_next(
        self, plan: Plan, *, budget: TurnBudget, interpretation: InterpretedTurn | None = None
    ) -> NextStep:
        if interpretation is not None:
            if interpretation.wants_results:
                return Stop()
            if interpretation.clarification is not None:
                budget.release_ranking_reserve()
                return Ask(interpretation.clarification, _CLARIFY_REASON, is_clarification=True)
        if plan.interview.questions_asked >= FOLLOW_UP_LIMIT:
            return Stop()
        prompt = FollowUpPrompt(
            preferences=preference_context(plan.preferences),
            previous_questions=tuple(answer.question for answer in plan.interview.answers),
        )
        result = (
            await self._gateway.complete_structured("follow_up", prompt, FollowUp, budget=budget)
        ).value
        if result.question is None or result.why_it_matters is None:
            return Stop()
        normalized = " ".join(result.question.split()).casefold()
        seen = {" ".join(question.split()).casefold() for question in prompt.previous_questions}
        if normalized in seen:
            return Stop()
        budget.release_ranking_reserve()
        return Ask(result.question, result.why_it_matters)


def record_question(plan: Plan, question: Ask) -> Plan:
    interview = InterviewState(
        answers=plan.interview.answers,
        pending_question=PendingQuestion(
            question=question.question, why_it_matters=question.why_it_matters
        ),
        questions_asked=plan.interview.questions_asked + int(not question.is_clarification),
    )
    return Plan.model_validate({**plan.model_dump(), "interview": interview})
