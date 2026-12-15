"""Step 4: errors and shared helpers (FD §4, §6; BR-TX, BR-BUSY-3, BR-NOTE, BR-WARN, BR-REQ-4)."""

from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path

import pytest

from coursefit_contracts import (
    AckTurn,
    BlockingConstraint,
    BusySet,
    ConflictTurn,
    DatedBlock,
    QuestionTurn,
    ResultsTurn,
    WeeklyBlock,
)
from coursefit_contracts.fixtures import (
    BUSY_PLAN,
    CLIENT_ID,
    EMPTY_PLAN,
    LECTURE_WITH_LAB,
    PLAN_WITH_SELECTION,
)
from coursefit_contracts.values import Weekday
from coursefit_cornell.catalog import FileRuleCatalog
from coursefit_cornell.roster import InMemoryRosterRepository
from coursefit_planning._shared import (
    MAX_NOTES,
    add_notes,
    check_stored_requirement,
    check_supported,
    count_outside_term,
    merge_notes,
    save_if_changed,
    selection_warnings,
    within_term,
)
from coursefit_planning.errors import (
    MAX_PUBLIC_MESSAGE,
    BusyBlocksOutsideTerm,
    GoalBelowSelections,
    PlanningInputError,
    RequirementNotSupported,
)
from coursefit_platform.testing import InMemoryPlanRepository

RULES = FileRuleCatalog.from_file(Path(__file__).resolve().parents[3] / "rules/2026-27.yaml")

# ---------------------------------------------------------------- errors


def test_messages_stay_within_three_hundred_characters() -> None:
    many = [f"program-{i:03d}.requirement-with-a-long-name" for i in range(40)]
    message = RequirementNotSupported(many).public_message
    assert len(message) <= MAX_PUBLIC_MESSAGE
    assert message.endswith("see list_requirements.")
    assert many[0] in message
    short = RequirementNotSupported(["business-minor.finance"]).public_message
    assert "business-minor.finance" in short and "update_goal" in short
    assert "No requirements" in RequirementNotSupported([]).public_message
    for error in (
        GoalBelowSelections.target(Decimal(6)),
        GoalBelowSelections.per_course("INFO 2950", Decimal(4), Decimal(3)),
        BusyBlocksOutsideTerm(2),
        BusyBlocksOutsideTerm(1),
    ):
        assert isinstance(error, PlanningInputError)
        assert 0 < len(error.public_message) <= MAX_PUBLIC_MESSAGE
    assert GoalBelowSelections.target(Decimal(6)).public_message == (
        "6 credits are already selected; remove a course first."
    )
    assert "1 busy block falls" in BusyBlocksOutsideTerm(1).public_message


def test_public_message_rejects_overlong_text() -> None:
    with pytest.raises(ValueError):
        PlanningInputError("x" * 301)


# ---------------------------------------------------------------- requirements


def test_check_supported_needs_a_listed_rule() -> None:
    check_supported(RULES, "business-minor.finance", "2026-27")
    with pytest.raises(RequirementNotSupported) as raised:
        check_supported(RULES, "is-ba.core.data-science", "2026-27")
    assert "business-minor.finance" in raised.value.supported_ids
    check_stored_requirement(RULES, EMPTY_PLAN)  # no requirement: nothing to check
    with pytest.raises(RequirementNotSupported):
        check_stored_requirement(RULES, BUSY_PLAN)  # its fixture requirement isn't verified


# ---------------------------------------------------------------- saving


async def test_save_if_changed_skips_identical_plans() -> None:
    plans = InMemoryPlanRepository()
    plan = await plans.create(CLIENT_ID, EMPTY_PLAN.goal)
    same = await save_if_changed(plans, plan, plan.model_copy())
    assert same.version == plan.version
    changed = plan.model_copy(
        update={"goal": plan.goal.model_copy(update={"target_credits": Decimal(12)})}
    )
    saved = await save_if_changed(plans, plan, changed)
    assert saved.version == plan.version + 1


# ---------------------------------------------------------------- term window (Q8)


@pytest.mark.parametrize(
    ("block", "inside"),
    [
        (WeeklyBlock(day=Weekday.MO, start=time(9), end=time(10)), True),
        (
            WeeklyBlock(
                day=Weekday.MO,
                start=time(9),
                end=time(10),
                from_date=date(2026, 1, 25),
                until_date=date(2026, 5, 22),
            ),
            False,
        ),
        (
            WeeklyBlock(day=Weekday.MO, start=time(9), end=time(10), until_date=date(2027, 1, 24)),
            False,
        ),
        (
            WeeklyBlock(day=Weekday.MO, start=time(9), end=time(10), until_date=date(2027, 1, 25)),
            True,
        ),
        (
            WeeklyBlock(day=Weekday.MO, start=time(9), end=time(10), from_date=date(2027, 5, 22)),
            True,
        ),
        (
            WeeklyBlock(day=Weekday.MO, start=time(9), end=time(10), from_date=date(2027, 5, 23)),
            False,
        ),
        (DatedBlock(start=datetime(2027, 1, 20, 9), end=datetime(2027, 1, 25, 0)), False),
        (DatedBlock(start=datetime(2027, 1, 24, 23), end=datetime(2027, 1, 25, 1)), True),
        (DatedBlock(start=datetime(2027, 5, 22, 23), end=datetime(2027, 5, 23, 1)), True),
        (DatedBlock(start=datetime(2027, 5, 23, 0), end=datetime(2027, 5, 23, 2)), False),
    ],
)
def test_within_term_edges(block: WeeklyBlock | DatedBlock, inside: bool) -> None:
    assert within_term(block) is inside


def test_count_outside_term() -> None:
    assert count_outside_term(BUSY_PLAN.busy) == 0
    outside = WeeklyBlock(day=Weekday.TU, start=time(9), end=time(10), until_date=date(2026, 12, 1))
    assert count_outside_term(BusySet(weekly=(*BUSY_PLAN.busy.weekly, outside))) == 1


# ---------------------------------------------------------------- warnings (Q7)


async def test_no_warning_for_an_unchanged_fitting_pick() -> None:
    roster = InMemoryRosterRepository([LECTURE_WITH_LAB])
    assert await selection_warnings(PLAN_WITH_SELECTION, roster) == ()


async def test_warning_for_a_removed_course() -> None:
    (warning,) = await selection_warnings(PLAN_WITH_SELECTION, InMemoryRosterRepository([]))
    assert warning.reason == "roster_removed"
    assert LECTURE_WITH_LAB.id in warning.note


async def test_warning_for_changed_sections() -> None:
    group = LECTURE_WITH_LAB.groups[0]
    moved = group.sections[2].model_copy(update={"instruction_mode": "Online"})
    changed = LECTURE_WITH_LAB.model_copy(
        update={
            "groups": (
                group.model_copy(
                    update={"sections": (*group.sections[:2], moved, group.sections[3])}
                ),
            )
        }
    )
    (warning,) = await selection_warnings(PLAN_WITH_SELECTION, InMemoryRosterRepository([changed]))
    assert warning.reason == "roster_changed"
    assert warning.note.startswith("INFO 2955's sections changed")


async def test_warning_for_a_clash_with_new_busy_time_keeps_the_pick() -> None:
    lab = WeeklyBlock(day=Weekday.WE, start=time(15), end=time(16))  # LAB 402 meets WE 14:30-16:25
    plan = PLAN_WITH_SELECTION.model_copy(
        update={"busy": BusySet(weekly=(*PLAN_WITH_SELECTION.busy.weekly, lab))}
    )
    (warning,) = await selection_warnings(plan, InMemoryRosterRepository([LECTURE_WITH_LAB]))
    assert warning.reason == "clash"
    assert "INFO 2955 (your pick) now conflicts" in warning.note
    assert "15:00" not in warning.note  # never repeats busy-block times
    assert plan.selections == PLAN_WITH_SELECTION.selections


# ---------------------------------------------------------------- notes (BR-NOTE)


def test_merge_notes_orders_dedupes_and_bounds() -> None:
    assert merge_notes(["A", "a", "B"], ["W1"]) == ("A", "B", "W1")
    notes = [f"note {i}" for i in range(8)]
    warnings = [f"warning {i}" for i in range(4)]
    merged = merge_notes(notes, warnings)
    assert len(merged) == MAX_NOTES
    assert merged[:8] == tuple(notes)
    assert merged[-1] == "3 more selected courses need attention."
    assert merge_notes(notes, warnings[:3])[-1] == "2 more selected courses need attention."
    assert merge_notes(["x" * 501]) == ("One note was too long to show.",)
    assert merge_notes([f"n{i}" for i in range(12)]) == tuple(f"n{i}" for i in range(10))


def test_add_notes_targets_the_right_field() -> None:
    blocking = BlockingConstraint(
        source="busy_blocks", description="All overlap", affected_course_count=2
    )
    conflict = add_notes(
        ConflictTurn(blocking_constraints=(blocking,), suggestions=("own",)), ["mine"]
    )
    assert isinstance(conflict, ConflictTurn) and conflict.suggestions == ("own", "mine")
    results = add_notes(ResultsTurn(recommendations=(), interpretation_notes=("u4",)), ["interp"])
    assert isinstance(results, ResultsTurn) and results.interpretation_notes == ("u4", "interp")
    ack = add_notes(AckTurn(), ["saved"])
    assert isinstance(ack, AckTurn) and ack.interpretation_notes == ("saved",)
    question = add_notes(
        QuestionTurn(question="Which Friday?", why_it_matters="Labs", questions_asked=1),
        ["which friday?", "Read as no mornings"],
    )
    assert isinstance(question, QuestionTurn)
    assert question.interpretation_notes == ("Read as no mornings",)
