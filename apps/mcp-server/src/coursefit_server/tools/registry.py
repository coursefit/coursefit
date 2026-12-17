"""The 12 MCP tools (C1; U6 NFR Design P1, logical-components.md ToolRegistry).

Each ``ToolSpec`` names its U0 input model, says whether it acts on a plan and whether it
calls a model, and holds the one U5 service call. Descriptions carry the host guidance on
busy time (NFR-U6-S6): send times only, never event titles or details.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Final

from coursefit_contracts import (
    ClientId,
    EndPlanInput,
    GetPlanInput,
    GetRecommendationsInput,
    ListPlansInput,
    ListRequirementsInput,
    ListSectionOptionsInput,
    RemoveCourseInput,
    SayInput,
    SelectCourseInput,
    SetBusyBlocksInput,
    StartPlanInput,
    UpdateGoalInput,
)
from coursefit_contracts._base import ContractModel
from coursefit_cornell.catalog import RuleCatalog
from coursefit_planning import PlanningServices


@dataclass(frozen=True)
class ToolServices:
    """What the tools call: U5's four services and C4's catalog (for ``list_requirements``)."""

    planning: PlanningServices
    catalog: RuleCatalog


ToolCall = Callable[[ToolServices, ClientId, Any, float], Awaitable[object]]
"""``(services, client_id, validated_input, deadline) -> U0 result``."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    input_model: type[ContractModel]
    description: str
    needs_plan: bool
    model_backed: bool
    call: ToolCall


_BUSY_GUIDANCE: Final = (
    " Send only times: never calendar event titles, locations, attendees or notes."
)


async def _list_requirements(
    s: ToolServices, _client: ClientId, request: ListRequirementsInput, _d: float
) -> object:
    return s.catalog.list_supported(request.catalog_year)


async def _start_plan(s: ToolServices, c: ClientId, request: StartPlanInput, _d: float) -> object:
    return await s.planning.plan.start_plan(c, request)


async def _update_goal(s: ToolServices, c: ClientId, request: UpdateGoalInput, _d: float) -> object:
    return await s.planning.plan.update_goal(c, request)


async def _set_busy_blocks(
    s: ToolServices, c: ClientId, request: SetBusyBlocksInput, _d: float
) -> object:
    return await s.planning.plan.set_busy_blocks(c, request)


async def _say(s: ToolServices, c: ClientId, request: SayInput, deadline: float) -> object:
    return await s.planning.conversation.say(c, request, deadline=deadline)


async def _get_recommendations(
    s: ToolServices, c: ClientId, request: GetRecommendationsInput, deadline: float
) -> object:
    return await s.planning.recommendation.get_recommendations(
        c, request.plan_id, deadline=deadline
    )


async def _list_section_options(
    s: ToolServices, c: ClientId, request: ListSectionOptionsInput, _d: float
) -> object:
    return await s.planning.recommendation.list_section_options(
        c, request.plan_id, request.course_id
    )


async def _select_course(
    s: ToolServices, c: ClientId, request: SelectCourseInput, deadline: float
) -> object:
    return await s.planning.selection.select_course(c, request, deadline=deadline)


async def _remove_course(
    s: ToolServices, c: ClientId, request: RemoveCourseInput, deadline: float
) -> object:
    return await s.planning.selection.remove_course(c, request, deadline=deadline)


async def _list_plans(s: ToolServices, c: ClientId, _request: ListPlansInput, _d: float) -> object:
    return await s.planning.plan.list_plans(c)


async def _get_plan(s: ToolServices, c: ClientId, request: GetPlanInput, _d: float) -> object:
    return await s.planning.plan.get_plan(c, request.plan_id)


async def _end_plan(s: ToolServices, c: ClientId, request: EndPlanInput, _d: float) -> object:
    return await s.planning.plan.end_plan(c, request.plan_id)


TOOLS: Final[tuple[ToolSpec, ...]] = (
    ToolSpec(
        "list_requirements",
        ListRequirementsInput,
        "List the Cornell requirement categories CourseFit supports (verified rules only), "
        "with program, catalog year and source URL. Use an id as requirement_id in start_plan.",
        needs_plan=False,
        model_backed=False,
        call=_list_requirements,
    ),
    ToolSpec(
        "start_plan",
        StartPlanInput,
        "Start a Spring 2027 (SP27) course plan with a credit target, an optional per-course "
        "credit limit and an optional requirement_id from list_requirements. Returns plan_id.",
        needs_plan=False,
        model_backed=False,
        call=_start_plan,
    ),
    ToolSpec(
        "update_goal",
        UpdateGoalInput,
        "Change a plan's credit target, per-course limit or requirement. Fields left out stay "
        "the same; send null to clear the limit or the requirement.",
        needs_plan=True,
        model_backed=False,
        call=_update_goal,
    ),
    ToolSpec(
        "set_busy_blocks",
        SetBusyBlocksInput,
        "Replace the plan's busy time: weekly blocks (days and times) and dated blocks "
        "(dates and times) from the student's calendar or what they tell you." + _BUSY_GUIDANCE,
        needs_plan=True,
        model_backed=False,
        call=_set_busy_blocks,
    ),
    ToolSpec(
        "say",
        SayInput,
        "Send the student's message about interests, goals or constraints. CourseFit replies "
        "with one follow-up question, a ranked shortlist, or a conflict that explains what "
        "blocks every option. Pass the student's words; do not include calendar details.",
        needs_plan=True,
        model_backed=True,
        call=_say,
    ),
    ToolSpec(
        "get_recommendations",
        GetRecommendationsInput,
        "Get the current ranked shortlist (up to 5 courses) for the plan, each with a "
        "recommended section combination, reasons and assumptions, or a conflict.",
        needs_plan=True,
        model_backed=True,
        call=_get_recommendations,
    ),
    ToolSpec(
        "list_section_options",
        ListSectionOptionsInput,
        "List the section combinations of one course that fit the plan's busy time.",
        needs_plan=True,
        model_backed=False,
        call=_list_section_options,
    ),
    ToolSpec(
        "select_course",
        SelectCourseInput,
        "Add a course to the plan with a combination_id from the shortlist or "
        "list_section_options. Credits are needed only for variable-credit courses. "
        "Returns the updated plan and a refreshed shortlist.",
        needs_plan=True,
        model_backed=True,
        call=_select_course,
    ),
    ToolSpec(
        "remove_course",
        RemoveCourseInput,
        "Remove a selected course from the plan, freeing its credits and time, and refresh "
        "the shortlist.",
        needs_plan=True,
        model_backed=True,
        call=_remove_course,
    ),
    ToolSpec(
        "list_plans",
        ListPlansInput,
        "List the student's saved plans, most recently used first.",
        needs_plan=False,
        model_backed=False,
        call=_list_plans,
    ),
    ToolSpec(
        "get_plan",
        GetPlanInput,
        "Get a saved plan: goal, busy-time counts, constraints, preferences, assumptions, "
        "selections and any pending question.",
        needs_plan=True,
        model_backed=False,
        call=_get_plan,
    ),
    ToolSpec(
        "end_plan",
        EndPlanInput,
        "Delete a plan permanently.",
        needs_plan=True,
        model_backed=False,
        call=_end_plan,
    ),
)

TOOLS_BY_NAME: Final[dict[str, ToolSpec]] = {spec.name: spec for spec in TOOLS}
