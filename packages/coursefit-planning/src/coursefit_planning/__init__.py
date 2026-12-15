"""CourseFit U5 planning services (S1-S4).

U6's tools and U8's benchmark call these. Each method takes the caller's ``client_id`` and
returns U0 types. Model-backed methods take an absolute monotonic ``deadline``; U5 keeps
``SAVE_RESERVE`` seconds of it for the save and the reply.
"""

from coursefit_planning._shared import SAVE_RESERVE, SelectionWarning
from coursefit_planning.conversation import ConversationService
from coursefit_planning.errors import (
    BusyBlocksOutsideTerm,
    GoalBelowSelections,
    PlanningInputError,
    RequirementNotSupported,
)
from coursefit_planning.plan import PlanService
from coursefit_planning.recommendation import RecommendationService
from coursefit_planning.selection import SelectionService
from coursefit_planning.wiring import PlanningServices

__all__ = [
    "SAVE_RESERVE",
    "BusyBlocksOutsideTerm",
    "ConversationService",
    "GoalBelowSelections",
    "PlanService",
    "PlanningInputError",
    "PlanningServices",
    "RecommendationService",
    "RequirementNotSupported",
    "SelectionService",
    "SelectionWarning",
]
