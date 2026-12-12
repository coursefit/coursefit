"""Input models for the 12 MCP tools (component-methods.md, C1; BR-IN-1 to BR-IN-4).

Every model is frozen and rejects unknown fields. U6 validates each request into one of
these before any service runs.
"""

from typing import Annotated, Any, Self

from pydantic import (
    AfterValidator,
    Field,
    SerializerFunctionWrapHandler,
    StringConstraints,
    model_serializer,
    model_validator,
)

from coursefit_contracts._base import ContractModel, reject_control_chars
from coursefit_contracts.busy import MAX_DATED_BLOCKS, MAX_WEEKLY_BLOCKS, DatedBlock, WeeklyBlock
from coursefit_contracts.ids import CombinationId, CourseId, PlanId, RequirementId
from coursefit_contracts.planning import PerCourseLimit, TargetCredits
from coursefit_contracts.values import CatalogYear, Credits, Term

MAX_MESSAGE_LENGTH = 2000

Message = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_MESSAGE_LENGTH),
    AfterValidator(reject_control_chars),
]


class ListRequirementsInput(ContractModel):
    catalog_year: CatalogYear = "2026-27"


class StartPlanInput(ContractModel):
    term: Term
    target_credits: TargetCredits
    per_course_credit_limit: PerCourseLimit | None = None
    requirement_id: RequirementId | None = None


class UpdateGoalInput(ContractModel):
    """Change the goal. A field left out is unchanged; a field sent as null is cleared.

    U5 reads which fields were sent from :meth:`provided_fields` (BR-IN-3).
    """

    plan_id: PlanId
    target_credits: TargetCredits | None = None
    per_course_credit_limit: PerCourseLimit | None = None
    requirement_id: RequirementId | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if not self.provided_fields():
            raise ValueError("provide at least one goal field to change")
        if "target_credits" in self.model_fields_set and self.target_credits is None:
            raise ValueError("target_credits cannot be cleared")
        return self

    def provided_fields(self) -> frozenset[str]:
        """Goal fields the caller sent, including ones sent as null."""
        return frozenset(self.model_fields_set - {"plan_id"})

    @model_serializer(mode="wrap")
    def _omit_unsent(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # Keep "left out" distinct from "sent as null" when serialized, so the
        # meaning survives a JSON round trip (found by the PBT-02 property test).
        data: dict[str, Any] = handler(self)
        return {k: v for k, v in data.items() if k == "plan_id" or k in self.model_fields_set}


class SetBusyBlocksInput(ContractModel):
    """Replace the plan's busy time in full (FR-3.4)."""

    plan_id: PlanId
    weekly: tuple[WeeklyBlock, ...] = Field(default=(), max_length=MAX_WEEKLY_BLOCKS)
    dated: tuple[DatedBlock, ...] = Field(default=(), max_length=MAX_DATED_BLOCKS)


class SayInput(ContractModel):
    plan_id: PlanId
    message: Message


class GetRecommendationsInput(ContractModel):
    plan_id: PlanId


class ListSectionOptionsInput(ContractModel):
    plan_id: PlanId
    course_id: CourseId


class SelectCourseInput(ContractModel):
    """Select a combination. ``credits`` may be null for fixed-credit courses (BR-IN-4)."""

    plan_id: PlanId
    course_id: CourseId
    combination_id: CombinationId
    credits: Credits | None = None


class RemoveCourseInput(ContractModel):
    plan_id: PlanId
    course_id: CourseId


class ListPlansInput(ContractModel):
    pass


class GetPlanInput(ContractModel):
    plan_id: PlanId


class EndPlanInput(ContractModel):
    plan_id: PlanId


TOOL_INPUTS: dict[str, type[ContractModel]] = {
    "list_requirements": ListRequirementsInput,
    "start_plan": StartPlanInput,
    "update_goal": UpdateGoalInput,
    "set_busy_blocks": SetBusyBlocksInput,
    "say": SayInput,
    "get_recommendations": GetRecommendationsInput,
    "list_section_options": ListSectionOptionsInput,
    "select_course": SelectCourseInput,
    "remove_course": RemoveCourseInput,
    "list_plans": ListPlansInput,
    "get_plan": GetPlanInput,
    "end_plan": EndPlanInput,
}
"""Tool name to input model, for U6's registration and tests."""

__all__ = [
    "MAX_MESSAGE_LENGTH",
    "Message",
    "ListRequirementsInput",
    "StartPlanInput",
    "UpdateGoalInput",
    "SetBusyBlocksInput",
    "SayInput",
    "GetRecommendationsInput",
    "ListSectionOptionsInput",
    "SelectCourseInput",
    "RemoveCourseInput",
    "ListPlansInput",
    "GetPlanInput",
    "EndPlanInput",
    "TOOL_INPUTS",
]
