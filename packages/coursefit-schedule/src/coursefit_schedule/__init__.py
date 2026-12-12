"""CourseFit U3 Schedule: the pure scheduling engine (C6).

Expands busy time and class meetings into dated New York intervals, checks overlap with
exclusive ends, finds feasible section combinations, does credit arithmetic, applies and
removes selections, and explains why nothing fits. No I/O, no clock, no global state.
"""

from coursefit_schedule.blocked import (
    BlockedInterval,
    BlockedTime,
    Source,
    SourceKind,
    TimeWindowRule,
    blocked_time,
    expand_busy,
)
from coursefit_schedule.calendar import SP27_CALENDAR, DateRange, TermCalendar
from coursefit_schedule.combinations import (
    Conflict,
    FeasibleSet,
    FitResult,
    check_combination,
    enumerate_combinations,
    feasible_combinations,
    is_tba,
)
from coursefit_schedule.credits import (
    CreditFit,
    allowed_credits,
    credit_fit,
    format_credits,
    remaining_credits,
)
from coursefit_schedule.errors import (
    InfeasibleSelection,
    InvalidSelection,
    ScheduleError,
    SelectionNotFound,
)
from coursefit_schedule.expansion import expand_meetings
from coursefit_schedule.explain import explain_infeasibility
from coursefit_schedule.intervals import Interval, local_interval, overlaps
from coursefit_schedule.options import feasible_options
from coursefit_schedule.selection import (
    SelectionConflict,
    apply_selection,
    remove_selection,
    selection_conflicts,
)

__all__ = [
    "SP27_CALENDAR",
    "BlockedInterval",
    "BlockedTime",
    "Conflict",
    "CreditFit",
    "DateRange",
    "FeasibleSet",
    "FitResult",
    "InfeasibleSelection",
    "Interval",
    "InvalidSelection",
    "ScheduleError",
    "SelectionConflict",
    "SelectionNotFound",
    "Source",
    "SourceKind",
    "TermCalendar",
    "TimeWindowRule",
    "allowed_credits",
    "apply_selection",
    "blocked_time",
    "check_combination",
    "credit_fit",
    "enumerate_combinations",
    "expand_busy",
    "expand_meetings",
    "explain_infeasibility",
    "feasible_combinations",
    "feasible_options",
    "format_credits",
    "is_tba",
    "local_interval",
    "overlaps",
    "remaining_credits",
    "remove_selection",
    "selection_conflicts",
]
