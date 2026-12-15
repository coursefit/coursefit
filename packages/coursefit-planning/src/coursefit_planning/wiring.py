"""PlanningServices: S1-S4 built around one model gateway (logical-components.md).

U6 builds this once per Lambda instance; U8 once per benchmark run.
"""

import time
from dataclasses import dataclass

from coursefit_cornell.catalog import RuleCatalog
from coursefit_cornell.roster import RosterRepository
from coursefit_planning._shared import Clock
from coursefit_planning.conversation import ConversationService
from coursefit_planning.plan import PlanService
from coursefit_planning.recommendation import RecommendationService
from coursefit_planning.selection import SelectionService
from coursefit_platform.plans import PlanRepository
from coursefit_recommend import InterviewEngine, ModelGateway, Recommender


@dataclass(frozen=True)
class PlanningServices:
    plan: PlanService
    conversation: ConversationService
    recommendation: RecommendationService
    selection: SelectionService

    @classmethod
    def build(
        cls,
        plans: PlanRepository,
        roster: RosterRepository,
        catalog: RuleCatalog,
        gateway: ModelGateway,
        *,
        clock: Clock = time.monotonic,
    ) -> "PlanningServices":
        """Wire S1-S4. ``clock`` is for tests (NFR Design Q4); production keeps monotonic."""
        recommendation = RecommendationService(
            plans, roster, catalog, Recommender(roster, catalog, gateway), clock=clock
        )
        return cls(
            plan=PlanService(plans, catalog),
            conversation=ConversationService(
                plans, roster, catalog, InterviewEngine(gateway), recommendation, clock=clock
            ),
            recommendation=recommendation,
            selection=SelectionService(plans, roster, catalog, recommendation, clock=clock),
        )
