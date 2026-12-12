"""Selecting and removing courses (BR-SL-1 to BR-SL-9, BR-CN-4; FR-6.4; FD Q4, Q6, Q9)."""

from dataclasses import dataclass
from decimal import Decimal

from coursefit_contracts import Course, Plan, SectionCombination, Selection, parse_combination_id
from coursefit_schedule.blocked import blocked_time
from coursefit_schedule.calendar import TermCalendar
from coursefit_schedule.combinations import Conflict, FitResult, check_combination
from coursefit_schedule.credits import allowed_credits, format_credits
from coursefit_schedule.errors import InfeasibleSelection, InvalidSelection, SelectionNotFound

MAX_SELECTIONS = 10


@dataclass(frozen=True, slots=True)
class SelectionConflict:
    """A selected course that clashes with the plan's current busy time or constraints (FD Q4)."""

    course_id: str
    fit: FitResult

    @property
    def conflicts(self) -> tuple[Conflict, ...]:
        return self.fit.conflicts


def _combination(course: Course, combination_id: str) -> SectionCombination:
    """Rebuild and validate the combination named by ``combination_id`` (BR-SL-1)."""
    try:
        numbers = set(parse_combination_id(combination_id))
    except ValueError as exc:
        raise InvalidSelection("That section combination ID is not valid.") from exc
    for group in course.groups:
        sections = [s for s in group.sections if s.class_number in numbers]
        if len(sections) == len(numbers):
            combo = SectionCombination.build(course.id, group.index, sections)
            try:
                course.check_combination(combo)
            except ValueError as exc:
                raise InvalidSelection(
                    "That combination doesn't include exactly one section of each required component."
                ) from exc
            return combo
    raise InvalidSelection("That section combination doesn't belong to this course.")


def _rebuild(plan: Plan, selections: tuple[Selection, ...]) -> Plan:
    """A new plan with these selections, validated again through U0 (BR-SL-8)."""
    data = plan.model_dump()
    data["selections"] = [s.model_dump() for s in selections]
    return Plan.model_validate(data)


def apply_selection(
    plan: Plan,
    course: Course,
    combination_id: str,
    credits: Decimal | None,
    calendar: TermCalendar,
) -> Plan:
    """Record a selection (FR-6.4). Idempotent for an identical request (US-5.2).

    Raises ``InvalidSelection`` (BR-SL-1, BR-SL-2, BR-SL-6) or ``InfeasibleSelection``
    (BR-SL-3). A different combination or credit value for an already-selected course
    replaces it in place (BR-SL-5, FD Q6). Only ``selections`` changes (BR-SL-8).
    """
    combo = _combination(course, combination_id)
    group = course.groups[combo.group_index]
    existing = next((s for s in plan.selections if s.course_id == course.id), None)

    allowed = allowed_credits(group)
    if credits is None:
        if group.credits_min != group.credits_max:
            raise InvalidSelection(
                f"Choose a credit value: {', '.join(format_credits(v) for v in allowed)}."
            )
        credits = group.credits_min
    if credits not in allowed:
        raise InvalidSelection(
            f"{format_credits(credits)} credits isn't allowed; choose "
            f"{', '.join(format_credits(v) for v in allowed)}."
        )
    limit = plan.goal.per_course_credit_limit
    if limit is not None and credits > limit:
        raise InvalidSelection(
            f"{format_credits(credits)} credits is above your per-course limit of {format_credits(limit)}."
        )
    others = plan.selected_credits - (existing.credits if existing else Decimal(0))
    available = plan.goal.target_credits - others
    if credits > available:
        raise InvalidSelection(
            f"{format_credits(credits)} credits is more than the {format_credits(max(available, Decimal(0)))} you have left."
        )

    if existing and existing.combination.id == combo.id and existing.credits == credits:
        return plan  # BR-SL-4: identical request, no change
    if existing is None and len(plan.selections) >= MAX_SELECTIONS:
        raise InvalidSelection(f"A plan can hold at most {MAX_SELECTIONS} courses.")

    fit = check_combination(combo, blocked_time(plan, calendar, ignore_course=course.id))
    if not fit.ok:
        raise InfeasibleSelection(_infeasible_reason(fit), fit.conflicts)

    selection = Selection(course_id=course.id, combination=combo, credits=credits)
    if existing is None:
        return _rebuild(plan, (*plan.selections, selection))
    return _rebuild(
        plan, tuple(selection if s.course_id == course.id else s for s in plan.selections)
    )


def _infeasible_reason(fit: FitResult) -> str:
    if fit.excluded_by is not None:
        return f"You excluded this course ({fit.excluded_by.label})."
    if fit.tba_sections:
        return "A section in this combination has no scheduled time yet (TBA)."
    if fit.internal_overlap:
        return "Two sections in this combination overlap each other."
    labels = sorted({c.source.label for c in fit.conflicts})
    return "This combination conflicts with " + "; ".join(labels) + "."


def remove_selection(plan: Plan, course_id: str) -> Plan:
    """Remove a selection, freeing its credits and meetings (US-5.4, BR-SL-7)."""
    if not any(s.course_id == course_id for s in plan.selections):
        raise SelectionNotFound(course_id)
    return _rebuild(plan, tuple(s for s in plan.selections if s.course_id != course_id))


def selection_conflicts(plan: Plan, calendar: TermCalendar) -> tuple[SelectionConflict, ...]:
    """Selected courses that clash with the current busy time or constraints (BR-CN-4).

    Reported only; selections are never removed or changed here (FD Q4).
    """
    found: list[SelectionConflict] = []
    for selection in plan.selections:
        blocked = blocked_time(plan, calendar, ignore_course=selection.course_id)
        fit = check_combination(selection.combination, blocked)
        if not fit.ok:
            found.append(SelectionConflict(selection.course_id, fit))
    return tuple(found)
