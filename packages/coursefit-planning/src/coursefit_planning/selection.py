"""S4 SelectionService: select or remove a course, then refresh (business-logic-model.md §5).

The changed plan is saved before the refresh (BR-SEL-4, Q4), so a model outage never
loses the student's choice. Picks are never changed by a warning (BR-WARN, Q7).
"""

import time

from coursefit_contracts import (
    AckTurn,
    Plan,
    RemoveCourseInput,
    SelectCourseInput,
    SelectionResult,
    TurnResult,
    plan_summary,
)
from coursefit_contracts.ids import ClientId
from coursefit_cornell.catalog import RuleCatalog
from coursefit_cornell.roster import RosterRepository
from coursefit_planning._shared import (
    Clock,
    add_notes,
    check_stored_requirement,
    load,
    new_budget,
    save_if_changed,
    selection_warnings,
)
from coursefit_planning.errors import RequirementNotSupported
from coursefit_planning.recommendation import RecommendationService, results_notes
from coursefit_platform import NotFound
from coursefit_platform.plans import PlanRepository
from coursefit_recommend import ModelUnavailable
from coursefit_schedule import (
    SP27_CALENDAR,
    apply_selection,
    format_credits,
    remaining_credits,
    remove_selection,
)

NOT_REFRESHED_NOTE = (
    "Your selection was saved, but the shortlist couldn't be refreshed right now. "
    "Ask for recommendations again in a moment."
)


def target_met_note(plan: Plan) -> str:
    target = format_credits(plan.goal.target_credits)
    return (
        f"Your plan meets its {target}-credit target. "
        "Raise the target or remove a course to see more options."
    )


class SelectionService:
    def __init__(
        self,
        plans: PlanRepository,
        roster: RosterRepository,
        catalog: RuleCatalog,
        recommendations: RecommendationService,
        *,
        clock: Clock = time.monotonic,
    ) -> None:
        self._plans = plans
        self._roster = roster
        self._catalog = catalog
        self._recommendations = recommendations
        self._clock = clock

    async def select_course(
        self, client_id: ClientId, request: SelectCourseInput, *, deadline: float
    ) -> SelectionResult:
        """U3 decides; U5 saves, then refreshes (BR-SEL-1 to 6; US-5.1 to 5.3)."""
        plan = await load(self._plans, client_id, request.plan_id)
        check_stored_requirement(self._catalog, plan)
        course = await self._roster.get_course(plan.term, request.course_id)
        if course is None:
            raise NotFound
        new = apply_selection(plan, course, request.combination_id, request.credits, SP27_CALENDAR)
        saved = await save_if_changed(self._plans, plan, new)  # an identical repeat saves nothing
        return await self._result(saved, deadline)

    async def remove_course(
        self, client_id: ClientId, request: RemoveCourseInput, *, deadline: float
    ) -> SelectionResult:
        """Free the course's credits and time (BR-SEL-7; US-5.4). Never blocked by BR-REQ-1."""
        plan = await load(self._plans, client_id, request.plan_id)
        new = remove_selection(plan, request.course_id)  # SelectionNotFound passes through
        saved = await self._plans.save(new, plan.version)
        return await self._result(saved, deadline)

    async def _result(self, saved: Plan, deadline: float) -> SelectionResult:
        turn = await self._refresh(saved, deadline)
        return SelectionResult(plan=plan_summary(saved, remaining_credits(saved)), turn=turn)

    async def _refresh(self, saved: Plan, deadline: float) -> TurnResult:
        """BR-SEL-5: target met, a refreshed shortlist, or an ack that keeps the save."""
        warnings = await selection_warnings(saved, self._roster)
        if remaining_credits(saved) == 0:
            return add_notes(AckTurn(), [target_met_note(saved)], warnings)  # Q5: no model call
        try:
            turn = await self._recommendations.shortlist(
                saved, budget=new_budget(deadline, self._clock)
            )
        except (ModelUnavailable, RequirementNotSupported):
            return add_notes(AckTurn(), [NOT_REFRESHED_NOTE], warnings)  # Q4, BR-REQ-3
        return add_notes(turn, results_notes(saved, turn), warnings)
