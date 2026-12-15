"""Helpers the four services share (business-logic-model.md §6).

Loading and saving (BR-TX-1, 2, 4), the requirement check (BR-GOAL-3, BR-REQ-1), the
term-window test (BR-BUSY-3), selection warnings (BR-WARN) and note merging (BR-NOTE).
Nothing here logs (BR-ERR-3, NFR-U5-S2).
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Literal, cast

from coursefit_contracts import (
    AckTurn,
    BusySet,
    ConflictTurn,
    Course,
    DatedBlock,
    Plan,
    QuestionTurn,
    ResultsTurn,
    SectionCombination,
    Selection,
    WeeklyBlock,
)
from coursefit_contracts.ids import ClientId, PlanId
from coursefit_contracts.values import NEW_YORK, SP27_WINDOW
from coursefit_cornell.catalog import RuleCatalog
from coursefit_cornell.roster import RosterRepository
from coursefit_planning.errors import RequirementNotSupported
from coursefit_platform import NotFound
from coursefit_platform.plans import PlanRepository
from coursefit_recommend import TurnBudget
from coursefit_schedule import SP27_CALENDAR, selection_conflicts

MAX_NOTES = 10
MAX_NOTE_LENGTH = 500
_LONG_NOTE = "One note was too long to show."

# ---------------------------------------------------------------- loading and saving


async def load(plans: PlanRepository, client_id: ClientId, plan_id: PlanId) -> Plan:
    """The caller's plan, or ``NotFound`` for a missing or foreign plan (BR-TX-2)."""
    plan = await plans.get(client_id, plan_id)
    if plan is None:
        raise NotFound
    return plan


async def save_if_changed(plans: PlanRepository, old: Plan, new: Plan) -> Plan:
    """Save ``new`` against ``old.version`` only if it differs (BR-TX-1, BR-TX-4).

    ``VersionConflict`` passes through; U5 never retries (BR-TX-5).
    """
    if old.model_dump() == new.model_dump():
        return old
    return await plans.save(new, old.version)


# ---------------------------------------------------------------- requirements


def check_supported(catalog: RuleCatalog, requirement_id: str, catalog_year: str) -> None:
    """Pass only for a listed requirement with a loaded rule (BR-GOAL-3)."""
    supported = [summary.id for summary in catalog.list_supported(catalog_year)]
    if requirement_id not in supported or catalog.get(requirement_id) is None:
        raise RequirementNotSupported(supported)


def check_stored_requirement(catalog: RuleCatalog, plan: Plan) -> None:
    """A saved plan's requirement must still be supported (BR-REQ-1, Q6)."""
    if plan.goal.requirement_id is not None:
        check_supported(catalog, plan.goal.requirement_id, plan.catalog_year)


# ---------------------------------------------------------------- term window (Q8)

_TERM_START = datetime.combine(SP27_WINDOW.first_day, time(0), NEW_YORK)
_TERM_END = datetime.combine(SP27_WINDOW.last_day + timedelta(days=1), time(0), NEW_YORK)


def within_term(block: WeeklyBlock | DatedBlock) -> bool:
    """False when the block lies entirely outside Jan 25 - May 22, 2027 (BR-BUSY-3).

    A block that only partly overlaps the term is within it. A weekly block with no dates
    spans the whole term.
    """
    if isinstance(block, DatedBlock):
        return block.end > _TERM_START and block.start < _TERM_END
    if block.until_date is not None and block.until_date < SP27_WINDOW.first_day:
        return False
    return not (block.from_date is not None and block.from_date > SP27_WINDOW.last_day)


def count_outside_term(busy: BusySet) -> int:
    weekly = sum(not within_term(block) for block in busy.weekly)
    return weekly + sum(not within_term(block) for block in busy.dated)


# ---------------------------------------------------------------- selection warnings (Q7)

WarningReason = Literal["clash", "roster_changed", "roster_removed"]


@dataclass(frozen=True)
class SelectionWarning:
    """A problem with a course the student already picked. The pick is never changed."""

    course_id: str
    reason: WarningReason
    detail: str

    @property
    def note(self) -> str:
        return self.detail


def course_label(course: Course) -> str:
    return f"{course.subject} {course.catalog_number}"


def _current_combination(course: Course, selection: Selection) -> SectionCombination | None:
    """Rebuild the picked combination from the current roster, or None if it can't be."""
    numbers = {section.class_number for section in selection.combination.sections}
    for group in course.groups:
        sections = [s for s in group.sections if s.class_number in numbers]
        if len(sections) == len(numbers):
            return SectionCombination.build(course.id, group.index, sections)
    return None


def _roster_changed(course: Course, selection: Selection) -> bool:
    current = _current_combination(course, selection)
    return current is None or current.model_dump() != selection.combination.model_dump()


async def selection_warnings(plan: Plan, roster: RosterRepository) -> tuple[SelectionWarning, ...]:
    """One warning per affected pick: removed, then changed, then clashing (BR-WARN-1 to 3)."""
    if not plan.selections:
        return ()
    clashing = {conflict.course_id for conflict in selection_conflicts(plan, SP27_CALENDAR)}
    found: list[SelectionWarning] = []
    for selection in plan.selections:
        course = await roster.get_course(plan.term, selection.course_id)
        if course is None:
            found.append(
                SelectionWarning(
                    selection.course_id,
                    "roster_removed",
                    f"Course {selection.course_id} (your pick) is no longer in the Cornell "
                    "roster. It's kept; remove it with remove_course if you no longer want it.",
                )
            )
        elif _roster_changed(course, selection):
            found.append(
                SelectionWarning(
                    selection.course_id,
                    "roster_changed",
                    f"{course_label(course)}'s sections changed in the Cornell roster since you "
                    "picked it. Check list_section_options and select again.",
                )
            )
        elif selection.course_id in clashing:
            found.append(
                SelectionWarning(
                    selection.course_id,
                    "clash",
                    f"{course_label(course)} (your pick) now conflicts with your busy times or "
                    "constraints. It's kept; use list_section_options to choose another "
                    "section or remove it.",
                )
            )
    return tuple(found)


# ---------------------------------------------------------------- notes (BR-NOTE)


def _fit(note: str) -> str:
    return note if len(note) <= MAX_NOTE_LENGTH else _LONG_NOTE


def merge_notes(notes: Iterable[str], warnings: Sequence[str] = ()) -> tuple[str, ...]:
    """Merge in order, drop case-insensitive duplicates, and keep U0's bounds (BR-NOTE-1, 2).

    Warnings come last. If they push the list past 10, the tenth note says how many more
    selected courses need attention.
    """
    merged: list[str] = []
    seen: set[str] = set()
    for note in (*notes, *warnings):
        text = _fit(note.strip())
        key = text.casefold()
        if text and key not in seen:
            seen.add(key)
            merged.append(text)
    if len(merged) <= MAX_NOTES:
        return tuple(merged)
    warning_keys = {_fit(w.strip()).casefold() for w in warnings}
    head = merged[: MAX_NOTES - 1]
    hidden = sum(1 for note in merged[MAX_NOTES - 1 :] if note.casefold() in warning_keys)
    if hidden == 0:
        return tuple(merged[:MAX_NOTES])
    noun = "course needs" if hidden == 1 else "courses need"
    return (*head, f"{hidden} more selected {noun} attention.")


def add_notes[T: QuestionTurn | ResultsTurn | ConflictTurn | AckTurn](
    turn: T, notes: Iterable[str] = (), warnings: Sequence[SelectionWarning] = ()
) -> T:
    """Put the turn's own notes first, then ``notes``, then warnings (BR-NOTE-1, BR-WARN-4)."""
    texts = [w.note for w in warnings]
    if isinstance(turn, ConflictTurn):
        field, own = "suggestions", [*turn.suggestions, *notes]
    elif isinstance(turn, QuestionTurn):
        # The question itself is never repeated as a note (a clarification is both).
        question = turn.question.strip().casefold()
        field = "interpretation_notes"
        own = [n for n in (*turn.interpretation_notes, *notes) if n.strip().casefold() != question]
    else:
        field, own = "interpretation_notes", [*turn.interpretation_notes, *notes]
    # A validated copy: model_copy would skip U0's checks.
    return cast(T, type(turn).model_validate({**turn.model_dump(), field: merge_notes(own, texts)}))


# ---------------------------------------------------------------- the turn budget (NFR-U5-P2)

SAVE_RESERVE = 3.0
"""Seconds kept after model work for the save and the reply (NFR Design Q6: a constant)."""

Clock = Callable[[], float]


def new_budget(deadline: float, clock: Clock) -> TurnBudget:
    """The one budget for a request: U4 must finish 3 s before the caller's deadline."""
    return TurnBudget(deadline=deadline - SAVE_RESERVE, clock=clock)
