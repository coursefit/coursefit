"""U3 exceptions. U6 maps them to U0 ``ErrorCode`` values (domain-entities.md)."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from coursefit_schedule.combinations import Conflict


class ScheduleError(Exception):
    """Base class for U3 errors. ``reason`` is safe to show to the student."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class InfeasibleSelection(ScheduleError):
    """The combination doesn't fit (time conflict, TBA, internal overlap, or excluded).

    Maps to ``ErrorCode.INFEASIBLE_SELECTION``.
    """

    def __init__(self, reason: str, conflicts: "tuple[Conflict, ...]" = ()) -> None:
        super().__init__(reason)
        self.conflicts = conflicts


class InvalidSelection(ScheduleError):
    """The request is invalid: unknown combination, bad credits, or too many selections.

    Maps to ``ErrorCode.INVALID_INPUT``.
    """


class SelectionNotFound(ScheduleError):
    """The course isn't selected (US-5.4). Maps to ``ErrorCode.NOT_FOUND``."""

    def __init__(self, course_id: str) -> None:
        super().__init__(f"Course {course_id} is not selected in this plan.")
        self.course_id = course_id
