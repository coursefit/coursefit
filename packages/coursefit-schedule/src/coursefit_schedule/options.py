"""Feasible options: time and credits together (BR-CR-4)."""

from decimal import Decimal

from coursefit_contracts import Course, Plan
from coursefit_schedule.blocked import BlockedTime, blocked_time
from coursefit_schedule.combinations import FeasibleSet, SectionAnalysis, feasible_combinations
from coursefit_schedule.credits import credit_fit, remaining_credits


def feasible_options(
    course: Course,
    plan: Plan,
    blocked: BlockedTime,
    *,
    limit: int | None = None,
    analysis: SectionAnalysis | None = None,
) -> FeasibleSet:
    """Feasible combinations whose group's credits fit the plan (BR-CR-3, BR-CR-4).

    U4 calls this per candidate (``limit=1`` for a shortlist, ``limit=50`` for
    ``list_section_options``); ``total`` is always the full count.
    """
    own = next((s for s in plan.selections if s.course_id == course.id), None)
    remaining = remaining_credits(plan)
    if own is not None:
        # Changing sections of a selected course (FD Q6): ignore its own selection's
        # meetings and credits (BR-EX-6, BR-CR-5).
        blocked = blocked_time(plan, blocked.calendar, ignore_course=course.id)
        remaining = max(Decimal(0), plan.goal.target_credits - plan.selected_credits + own.credits)
        analysis = None
    limit_per_course = plan.goal.per_course_credit_limit
    groups = [g for g in course.groups if credit_fit(g, remaining, limit_per_course).fits]
    if not groups:
        return FeasibleSet((), 0)
    return feasible_combinations(course, blocked, limit=limit, groups=groups, analysis=analysis)
