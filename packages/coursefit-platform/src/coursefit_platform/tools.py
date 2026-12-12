"""Tool names, used for rate-limit buckets and logging (BR-RL-1, BR-LOG-2)."""

from typing import Final, Literal, get_args

ToolName = Literal[
    "list_requirements",
    "start_plan",
    "update_goal",
    "set_busy_blocks",
    "say",
    "get_recommendations",
    "list_section_options",
    "select_course",
    "remove_course",
    "list_plans",
    "get_plan",
    "end_plan",
]
"""The 12 MCP tools. A test checks this matches U0's ``TOOL_INPUTS`` keys."""

TOOL_NAMES: Final[frozenset[str]] = frozenset(get_args(ToolName))

MODEL_BACKED_TOOLS: Final[frozenset[str]] = frozenset(
    {"say", "get_recommendations", "select_course", "remove_course"}
)
"""Tools that call a model and so also count against the model buckets (Q6, BR-RL-1)."""
