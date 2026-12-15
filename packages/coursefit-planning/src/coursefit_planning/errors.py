"""Errors U5 raises (domain-entities.md §4; BR-ERR-1, BR-ERR-2, BR-REQ-4).

Every message comes from a fixed template filled with requirement IDs, course labels,
credit values and counts only. None ever contains the student's message or busy-block
times. U6 maps the whole family to ``invalid_input`` with
``register_error(PlanningInputError, ErrorCode.INVALID_INPUT, lambda e: e.public_message)``.
"""

from collections.abc import Sequence
from decimal import Decimal

from coursefit_schedule import format_credits

MAX_PUBLIC_MESSAGE = 300
"""U0 ``LineText``: what ``ToolError.message`` can hold."""


class PlanningInputError(Exception):
    """A request U5 refuses. ``public_message`` is safe to show the student."""

    def __init__(self, public_message: str) -> None:
        if not 0 < len(public_message) <= MAX_PUBLIC_MESSAGE:
            raise ValueError("public_message must be 1 to 300 characters")
        super().__init__(public_message)
        self.public_message = public_message


class RequirementNotSupported(PlanningInputError):
    """The requested or stored requirement isn't a verified rule (BR-GOAL-3, BR-REQ-1)."""

    def __init__(self, supported_ids: Sequence[str]) -> None:
        self.supported_ids = tuple(supported_ids)
        super().__init__(_requirement_message(self.supported_ids))


class GoalBelowSelections(PlanningInputError):
    """``update_goal`` would leave the goal below the existing picks (BR-GOAL-5, Q9)."""

    @classmethod
    def target(cls, selected: Decimal) -> "GoalBelowSelections":
        return cls(
            f"{format_credits(selected)} credits are already selected; remove a course first."
        )

    @classmethod
    def per_course(cls, label: str, credits: Decimal, limit: Decimal) -> "GoalBelowSelections":
        return cls(
            f"{label} is selected at {format_credits(credits)} credits, above the new per-course "
            f"limit of {format_credits(limit)}; remove it first."
        )


class BusyBlocksOutsideTerm(PlanningInputError):
    """Some busy blocks lie entirely outside Spring 2027 (BR-BUSY-3, Q8)."""

    def __init__(self, count: int) -> None:
        self.count = count
        noun = "busy block falls" if count == 1 else "busy blocks fall"
        super().__init__(
            f"{count} {noun} entirely outside Spring 2027 (Jan 25 - May 22, 2027). "
            "Check the year; nothing was changed."
        )


_PREFIX = "CourseFit can't check that requirement. "
_SUFFIX = " Choose one or clear it with update_goal."
_MORE = ", and more; see list_requirements."


def _requirement_message(ids: tuple[str, ...]) -> str:
    """List the supported IDs, as many as fit in 300 characters (BR-REQ-4)."""
    if not ids:
        return _PREFIX + "No requirements are supported right now; clear it with update_goal."
    full = f"{_PREFIX}Supported: {', '.join(ids)}.{_SUFFIX}"
    if len(full) <= MAX_PUBLIC_MESSAGE:
        return full
    shown: list[str] = []
    for requirement_id in ids:
        candidate = f"{_PREFIX}Supported: {', '.join([*shown, requirement_id])}{_MORE}"
        if len(candidate) > MAX_PUBLIC_MESSAGE:
            break
        shown.append(requirement_id)
    if not shown:
        return _PREFIX + "See list_requirements for the supported ones."
    return f"{_PREFIX}Supported: {', '.join(shown)}{_MORE}"
