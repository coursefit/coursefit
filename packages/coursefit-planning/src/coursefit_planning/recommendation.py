"""S3 RecommendationService (business-logic-model.md §4; BR-REC-1 to 3, BR-REQ-1 and 3).

Read only: nothing here ever saves (BR-TX-6).
"""

import time

from coursefit_contracts import ConflictTurn, Plan, ResultsTurn
from coursefit_contracts.ids import ClientId, CourseId, PlanId
from coursefit_cornell.catalog import RuleCatalog
from coursefit_cornell.roster import RosterRepository
from coursefit_planning._shared import (
    Clock,
    add_notes,
    check_stored_requirement,
    load,
    new_budget,
    selection_warnings,
)
from coursefit_planning.errors import RequirementNotSupported
from coursefit_platform import NotFound
from coursefit_platform.plans import PlanRepository
from coursefit_recommend import Recommender, TurnBudget, UnsupportedRequirement
from coursefit_schedule import FeasibleSet

ANSWER_FIRST_NOTE = "Answering a few questions about your interests could improve these results."
"""BR-REC-2: results shown before any interview answer (US-3.3)."""


def results_notes(plan: Plan, turn: ResultsTurn | ConflictTurn) -> tuple[str, ...]:
    """The BR-REC-2 note, when it applies."""
    if isinstance(turn, ResultsTurn) and not plan.interview.answers:
        return (ANSWER_FIRST_NOTE,)
    return ()


class RecommendationService:
    def __init__(
        self,
        plans: PlanRepository,
        roster: RosterRepository,
        catalog: RuleCatalog,
        recommender: Recommender,
        *,
        clock: Clock = time.monotonic,
    ) -> None:
        self._plans = plans
        self._roster = roster
        self._catalog = catalog
        self._recommender = recommender
        self._clock = clock

    async def get_recommendations(
        self, client_id: ClientId, plan_id: PlanId, *, deadline: float
    ) -> ResultsTurn | ConflictTurn:
        """A shortlist for the stored plan, any time (US-3.3). Never saves."""
        plan = await load(self._plans, client_id, plan_id)
        check_stored_requirement(self._catalog, plan)
        turn = await self.shortlist(plan, budget=new_budget(deadline, self._clock))
        warnings = await selection_warnings(plan, self._roster)
        return add_notes(turn, results_notes(plan, turn), warnings)

    async def list_section_options(
        self, client_id: ClientId, plan_id: PlanId, course_id: CourseId
    ) -> FeasibleSet:
        """U4's feasible combinations, passed through unchanged (BR-REC-3, D5)."""
        plan = await load(self._plans, client_id, plan_id)
        check_stored_requirement(self._catalog, plan)
        if await self._roster.get_course(plan.term, course_id) is None:
            raise NotFound
        return await self._recommender.section_options(plan, course_id)

    async def assumption_keys(self, plan: Plan) -> tuple[str, ...]:
        """U4's overridable assumption keys for ``plan``, no model call (BR-ASM-1, I-U4-1)."""
        try:
            return await self._recommender.assumption_keys(plan)
        except UnsupportedRequirement:
            raise self._not_supported(plan) from None

    def _not_supported(self, plan: Plan) -> RequirementNotSupported:
        return RequirementNotSupported(
            [s.id for s in self._catalog.list_supported(plan.catalog_year)]
        )

    async def shortlist(self, plan: Plan, *, budget: TurnBudget) -> ResultsTurn | ConflictTurn:
        """U4's recommendation for a plan the caller already loaded. No load, no save."""
        try:
            return await self._recommender.recommend(plan, budget=budget)
        except UnsupportedRequirement:
            # A catalog reload raced the check (BR-REQ-3).
            raise self._not_supported(plan) from None
