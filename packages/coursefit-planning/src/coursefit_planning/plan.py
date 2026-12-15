"""S1 PlanService: start, change and end plans; replace busy time (business-logic-model.md §2).

No model calls, so no deadline. Rules BR-GOAL-1 to 8, BR-BUSY-1 to 6, BR-TX-1 to 6.
"""

from coursefit_contracts import (
    BusyBlocksSummary,
    BusySet,
    EndPlanResult,
    Goal,
    Plan,
    PlanDetail,
    PlanListItem,
    PlanSummary,
    SetBusyBlocksInput,
    StartPlanInput,
    UpdateGoalInput,
    busy_blocks_summary,
    plan_detail,
    plan_summary,
)
from coursefit_contracts.ids import ClientId, PlanId
from coursefit_cornell.catalog import RuleCatalog
from coursefit_planning._shared import check_supported, count_outside_term, load, save_if_changed
from coursefit_planning.errors import BusyBlocksOutsideTerm, GoalBelowSelections
from coursefit_platform import NotFound
from coursefit_platform.plans import PlanRepository
from coursefit_schedule import remaining_credits

CATALOG_YEAR = "2026-27"


class PlanService:
    def __init__(self, plans: PlanRepository, catalog: RuleCatalog) -> None:
        self._plans = plans
        self._catalog = catalog

    async def start_plan(self, client_id: ClientId, request: StartPlanInput) -> PlanSummary:
        """A new plan with the goal only (BR-GOAL-3, 7, 8; US-1.1, US-1.3)."""
        if request.requirement_id is not None:
            check_supported(self._catalog, request.requirement_id, CATALOG_YEAR)
        goal = Goal(
            target_credits=request.target_credits,
            per_course_credit_limit=request.per_course_credit_limit,
            requirement_id=request.requirement_id,
        )
        plan = await self._plans.create(client_id, goal)  # PlanLimitReached passes through
        return plan_summary(plan, remaining_credits(plan))

    async def update_goal(self, client_id: ClientId, request: UpdateGoalInput) -> PlanSummary:
        """Change only the fields sent; null clears (BR-GOAL-3 to 6, Q9)."""
        plan = await load(self._plans, client_id, request.plan_id)
        changes = {name: getattr(request, name) for name in request.provided_fields()}
        goal = Goal.model_validate({**plan.goal.model_dump(), **changes})
        if goal.requirement_id is not None and goal.requirement_id != plan.goal.requirement_id:
            check_supported(self._catalog, goal.requirement_id, plan.catalog_year)
        _check_goal_covers_selections(plan, goal)
        new = Plan.model_validate({**plan.model_dump(), "goal": goal})
        saved = await save_if_changed(self._plans, plan, new)
        return plan_summary(saved, remaining_credits(saved))

    async def set_busy_blocks(
        self, client_id: ClientId, request: SetBusyBlocksInput
    ) -> BusyBlocksSummary:
        """Replace busy time in full, or change nothing (BR-BUSY-1 to 6, Q8)."""
        plan = await load(self._plans, client_id, request.plan_id)
        busy = BusySet(weekly=request.weekly, dated=request.dated)
        outside = count_outside_term(busy)
        if outside:
            raise BusyBlocksOutsideTerm(outside)
        new = Plan.model_validate({**plan.model_dump(), "busy": busy})
        await save_if_changed(self._plans, plan, new)
        return busy_blocks_summary(busy)

    async def list_plans(self, client_id: ClientId) -> tuple[PlanListItem, ...]:
        return tuple(await self._plans.list(client_id))

    async def get_plan(self, client_id: ClientId, plan_id: PlanId) -> PlanDetail:
        """Everything but the busy blocks themselves, which appear as counts (BR-TX-6)."""
        plan = await load(self._plans, client_id, plan_id)
        return plan_detail(plan, remaining_credits(plan))

    async def end_plan(self, client_id: ClientId, plan_id: PlanId) -> EndPlanResult:
        if not await self._plans.delete(client_id, plan_id):
            raise NotFound
        return EndPlanResult()


def _check_goal_covers_selections(plan: Plan, goal: Goal) -> None:
    """The goal can't drop below the student's picks (BR-GOAL-5, Q9). Equal is allowed."""
    if goal.target_credits < plan.selected_credits:
        raise GoalBelowSelections.target(plan.selected_credits)
    limit = goal.per_course_credit_limit
    if limit is None:
        return
    for selection in plan.selections:
        if selection.credits > limit:
            raise GoalBelowSelections.per_course(
                f"Course {selection.course_id}", selection.credits, limit
            )
