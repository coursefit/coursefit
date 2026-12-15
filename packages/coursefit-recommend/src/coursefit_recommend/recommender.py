"""C10: retrieve, verify feasibility, rank, then assemble recommendations."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import time

from coursefit_contracts import (
    MAX_RECOMMENDATIONS,
    Assumption,
    BlockingConstraint,
    ConflictTurn,
    Course,
    Plan,
    Preferences,
    Recommendation,
    ResultsTurn,
    SectionCombination,
)
from coursefit_cornell.catalog import RuleCatalog
from coursefit_cornell.roster import RosterRepository
from coursefit_recommend.budget import TurnBudget
from coursefit_recommend.catalog import EligibleCourse, eligible_courses
from coursefit_recommend.errors import ModelUnavailable
from coursefit_recommend.interview import preference_context
from coursefit_recommend.model_types import (
    CandidateEvidence,
    ModelGateway,
    RankedItem,
    Ranking,
    RankingPrompt,
    SearchTerms,
    TermPrompt,
)
from coursefit_recommend.retrieval import Bm25Retriever
from coursefit_schedule import (
    SP27_CALENDAR,
    BlockedTime,
    FeasibleSet,
    blocked_time,
    credit_fit,
    explain_infeasibility,
    feasible_options,
    format_credits,
    remaining_credits,
)

RANKING_POOL_LIMIT = 20
SECTION_OPTIONS_LIMIT = 50
ASSUMPTION_KEYS_LIMIT = 50


@dataclass(frozen=True)
class _FeasibleCandidate:
    eligible: EligibleCourse
    options: FeasibleSet


def _normalize_quote(text: str) -> str:
    return " ".join(text.split())


def validate_ranked(
    items: Iterable[RankedItem], feasible: Iterable[CandidateEvidence]
) -> tuple[RankedItem, ...]:
    descriptions = {
        candidate.course_id: _normalize_quote(candidate.description) for candidate in feasible
    }
    valid: dict[str, RankedItem] = {}
    for item in items:
        quote_texts = tuple(_normalize_quote(quote) for quote in item.evidence_quotes)
        description = descriptions.get(item.course_id)
        if description is None or not quote_texts:
            continue
        if all(quote and quote in description for quote in quote_texts):
            valid.setdefault(item.course_id, item)
    return tuple(valid.values())


def _time_mismatches(combination: SectionCombination, preferences: Preferences) -> tuple[int, int]:
    mornings_end = time(12)
    afternoons_end = time(17)
    avoid = set(preferences.avoid_days)
    day_mismatches = time_mismatches = 0
    for section in combination.sections:
        if section.is_async:
            continue
        for meeting in section.meetings:
            day_mismatches += len(avoid.intersection(meeting.days))
            start = meeting.start_time
            if start is None or preferences.time_of_day == "none":
                continue
            period = (
                "morning"
                if start < mornings_end
                else "afternoon"
                if start < afternoons_end
                else "evening"
            )
            time_mismatches += int(period != preferences.time_of_day)
    return day_mismatches, time_mismatches


def choose_combination(
    combinations: Iterable[SectionCombination], preferences: Preferences
) -> SectionCombination:
    return min(
        combinations,
        key=lambda combo: (
            *_time_mismatches(combo, preferences),
            combo.group_index,
            tuple(section.class_number for section in combo.sections),
        ),
    )


def _tradeoffs(combination: SectionCombination, preferences: Preferences) -> tuple[str, ...]:
    days, times = _time_mismatches(combination, preferences)
    result: list[str] = []
    if days:
        result.append("This combination meets on a day you prefer to avoid.")
    if times:
        result.append(
            f"Some meetings start outside your preferred time of day ({preferences.time_of_day})."
        )
    return tuple(result)


def _collect_feasible(
    candidates: Iterable[EligibleCourse], plan: Plan, blocked: BlockedTime
) -> dict[str, _FeasibleCandidate]:
    verified: dict[str, _FeasibleCandidate] = {}
    for candidate in candidates:
        options = feasible_options(candidate.course, plan, blocked, limit=1)
        if options.total:
            verified[candidate.course.id] = _FeasibleCandidate(candidate, options)
            if len(verified) >= RANKING_POOL_LIMIT:
                break
    return verified


def _build_result(
    candidate: _FeasibleCandidate, item: RankedItem, plan: Plan, blocked: BlockedTime
) -> Recommendation:
    eligible = candidate.eligible
    course = eligible.course
    options = candidate.options
    preferences = plan.preferences
    if preferences.avoid_days or preferences.time_of_day != "none":
        options = feasible_options(course, plan, blocked)
    chosen = choose_combination(options.combinations, preferences)
    group = next(group for group in course.groups if group.index == chosen.group_index)
    fit = credit_fit(group, remaining_credits(plan), plan.goal.per_course_credit_limit)
    credits = fit.assumed_credits
    if credits is None:
        raise RuntimeError("verified section combination has no fitting credit value")
    assumptions = eligible.assumptions
    if group.credits_min != group.credits_max:
        assumptions = (
            *assumptions[:9],
            Assumption(
                key="variable_credits",
                statement=f"CourseFit assumed {format_credits(credits)} credits, the largest value that fits.",
                course_id=course.id,
                overridable=False,
            ),
        )
    return Recommendation(
        course_id=course.id,
        subject=course.subject,
        number=course.catalog_number,
        title=course.title,
        credits_min=group.credits_min,
        credits_max=group.credits_max,
        assumed_credits=credits,
        recommended_combination=chosen,
        other_feasible_count=options.total - 1,
        matched_requirement=eligible.requirement,
        explanation=item.explanation,
        evidence_quotes=tuple(_normalize_quote(quote) for quote in item.evidence_quotes),
        tradeoffs=_tradeoffs(chosen, preferences),
        assumptions=assumptions,
        prerequisite_text=course.prerequisite_text,
        restriction_text=course.restriction_text,
        is_async=all(section.is_async for section in chosen.sections),
    )


class Recommender:
    def __init__(
        self, roster: RosterRepository, catalog: RuleCatalog, gateway: ModelGateway
    ) -> None:
        self._roster = roster
        self._catalog = catalog
        self._gateway = gateway

    async def _ordered_candidates(
        self,
        plan: Plan,
        snapshot: list[Course],
        eligible: dict[str, EligibleCourse],
        budget: TurnBudget,
    ) -> list[EligibleCourse]:
        context = preference_context(plan.preferences)
        originals = (
            *context.interests,
            *context.learning_objectives,
            *context.career_goals,
            *context.must_haves,
            *context.inferred,
        )
        if not originals:
            return [eligible[course_id] for course_id in sorted(eligible)]
        expanded = (
            await self._gateway.complete_structured(
                "expand_terms",
                TermPrompt(preferences=context),
                SearchTerms,
                budget=budget,
            )
        ).value
        index = Bm25Retriever.build(snapshot)
        # Score once, then walk the ordered pool until enough courses survive feasibility.
        matches = index.search(
            (*expanded.terms, *originals), limit=len(eligible), restrict_to=set(eligible)
        )
        return [eligible[item.course_id] for item in matches]

    async def recommend(
        self, plan: Plan, *, budget: TurnBudget, limit: int = MAX_RECOMMENDATIONS
    ) -> ResultsTurn | ConflictTurn:
        if not 1 <= limit <= MAX_RECOMMENDATIONS:
            raise ValueError("recommendation limit must be between 1 and 5")
        snapshot = await self._roster.all_courses(plan.term)
        eligible = eligible_courses(snapshot, plan, self._catalog)
        selected = {selection.course_id for selection in plan.selections}
        available = {
            course_id: entry for course_id, entry in eligible.items() if course_id not in selected
        }
        if not available:
            budget.release_ranking_reserve()
            if eligible:
                return ConflictTurn(
                    blocking_constraints=(
                        BlockingConstraint(
                            source="selections",
                            description="All eligible courses are already selected.",
                            affected_course_count=len(eligible),
                        ),
                    )
                )
            return ConflictTurn(blocking_constraints=explain_infeasibility([], plan, SP27_CALENDAR))
        candidates = await self._ordered_candidates(plan, snapshot, available, budget)
        if not candidates:
            budget.release_ranking_reserve()
            return ResultsTurn(
                recommendations=(),
                interpretation_notes=(
                    "No eligible courses matched those interests. Try broadening your topics.",
                ),
            )
        blocked = blocked_time(plan, SP27_CALENDAR)
        verified = _collect_feasible(candidates, plan, blocked)
        if not verified:
            budget.release_ranking_reserve()
            return ConflictTurn(
                blocking_constraints=explain_infeasibility(
                    [candidate.course for candidate in candidates],
                    plan,
                    SP27_CALENDAR,
                )
            )
        evidence = tuple(
            CandidateEvidence(
                course_id=candidate.eligible.course.id,
                description=candidate.eligible.course.description,
            )
            for candidate in verified.values()
        )
        budget.release_ranking_reserve()
        ranking = (
            await self._gateway.complete_structured(
                "rank",
                RankingPrompt(preferences=preference_context(plan.preferences), courses=evidence),
                Ranking,
                budget=budget,
            )
        ).value
        ranked = validate_ranked(ranking.items, evidence)
        if not ranked:
            raise ModelUnavailable()
        results = tuple(
            _build_result(verified[item.course_id], item, plan, blocked) for item in ranked[:limit]
        )
        notes: tuple[str, ...] = ()
        if len(results) < limit:
            reason = (
                "CourseFit could verify fewer explanations against the course descriptions."
                if len(ranked) < len(verified)
                else "Fewer relevant courses satisfied the plan's constraints and credit limits."
            )
            notes = (reason,)
        return ResultsTurn(recommendations=results, interpretation_notes=notes)

    async def assumption_keys(self, plan: Plan) -> tuple[str, ...]:
        """The overridable assumption keys the plan's eligible courses carry, with no model call.

        I-U4-1 (U5 Code Generation Q1): U5 passes these to ``InterviewEngine.interpret`` so a
        student can override an assumption they were shown. Keys are distinct, in first-seen
        order over the roster, and at most 50 (the ``InterpretPrompt`` limit). A plan with no
        requirement has none. An unsupported requirement raises ``UnsupportedRequirement``.
        """
        if plan.goal.requirement_id is None:
            return ()
        snapshot = await self._roster.all_courses(plan.term)
        keys: dict[str, None] = {}
        for entry in eligible_courses(snapshot, plan, self._catalog).values():
            for assumption in entry.assumptions:
                if assumption.overridable:
                    keys.setdefault(assumption.key, None)
        return tuple(keys)[:ASSUMPTION_KEYS_LIMIT]

    async def section_options(self, plan: Plan, course_id: str) -> FeasibleSet:
        course = await self._roster.get_course(plan.term, course_id)
        if course is None or not eligible_courses([course], plan, self._catalog):
            return FeasibleSet((), 0)
        return feasible_options(
            course, plan, blocked_time(plan, SP27_CALENDAR), limit=SECTION_OPTIONS_LIMIT
        )
