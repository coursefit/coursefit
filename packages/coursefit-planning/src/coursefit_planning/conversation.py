"""S2 ConversationService: the ``say`` pipeline (business-logic-model.md §3).

Rules BR-TURN-1 to 6, BR-ASM-1 and 2, BR-REQ-1, BR-NOTE. One budget per call (NFR-U5-P2).
The plan is saved only after the turn is built (BR-TURN-6); any error before that saves
nothing (BR-TX-3).
"""

import time

from coursefit_contracts import Plan, QuestionTurn, SayInput, TurnResult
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
from coursefit_planning.recommendation import RecommendationService, results_notes
from coursefit_platform.plans import PlanRepository
from coursefit_recommend import (
    Ask,
    InterpretedTurn,
    InterviewEngine,
    Stop,
    TurnBudget,
    record_question,
)


def is_edit_only(interp: InterpretedTurn) -> bool:
    """Only edits a constraint or an assumption, and adds nothing else (BR-TURN-2, Q2)."""
    if not (interp.constraint_operations or interp.verified_overrides):
        return False
    p = interp.proposal
    adds = (
        p.interests
        or p.learning_objectives
        or p.career_goals
        or p.must_haves
        or p.inferred
        or p.time_of_day is not None
        or p.avoid_days is not None
        or p.answered_question
    )
    return not adds


class ConversationService:
    def __init__(
        self,
        plans: PlanRepository,
        roster: RosterRepository,
        catalog: RuleCatalog,
        interview: InterviewEngine,
        recommendations: RecommendationService,
        *,
        clock: Clock = time.monotonic,
    ) -> None:
        self._plans = plans
        self._roster = roster
        self._catalog = catalog
        self._interview = interview
        self._recommendations = recommendations
        self._clock = clock

    async def say(self, client_id: ClientId, request: SayInput, *, deadline: float) -> TurnResult:
        plan = await load(self._plans, client_id, request.plan_id)
        check_stored_requirement(self._catalog, plan)  # before any model call (BR-REQ-1)
        budget = new_budget(deadline, self._clock)  # shared by every U4 call (BR-TURN-5)
        keys = await self._recommendations.assumption_keys(plan)  # no model call (BR-ASM-1)
        interp = await self._interview.interpret(
            plan, request.message, budget=budget, assumption_keys=keys
        )
        updated = self._interview.apply(plan, interp)
        step = await self._decide(updated, interp, budget)
        turn: TurnResult
        if isinstance(step, Ask):
            updated = record_question(updated, step)
            warnings = await selection_warnings(updated, self._roster)
            question = QuestionTurn(
                question=step.question,
                why_it_matters=step.why_it_matters,
                questions_asked=updated.interview.questions_asked,
            )
            turn = add_notes(question, interp.notes, warnings)  # Q3, I-U0-1
        else:
            shortlist = await self._recommendations.shortlist(updated, budget=budget)
            warnings = await selection_warnings(updated, self._roster)
            notes = (*interp.notes, *results_notes(updated, shortlist))
            turn = add_notes(shortlist, notes, warnings)
        await save_if_changed(self._plans, plan, updated)  # only now (BR-TURN-6)
        return turn

    async def _decide(self, plan: Plan, interp: InterpretedTurn, budget: TurnBudget) -> Ask | Stop:
        """The outcome order of BR-TURN-1."""
        if interp.wants_results:
            return Stop()
        if interp.clarification is None and is_edit_only(interp):
            return Stop()  # an edit refreshes the shortlist (Q2)
        # A clarification comes back from decide_next as Ask(is_clarification=True), with no
        # model call; otherwise U4 decides whether to ask a follow-up.
        return await self._interview.decide_next(plan, budget=budget, interpretation=interp)
