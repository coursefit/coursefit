"""Step 5: S1 PlanService (US-1.1, US-1.3, US-2.1, US-2.3, US-6.2, US-6.4; BR-GOAL, BR-BUSY)."""

from datetime import date, datetime, time
from decimal import Decimal

import pytest
from u5_support import FINANCE, OTHER_CLIENT, RULES, new_plan

from coursefit_contracts import (
    DatedBlock,
    Plan,
    SetBusyBlocksInput,
    StartPlanInput,
    UpdateGoalInput,
    WeeklyBlock,
)
from coursefit_contracts.fixtures import CLIENT_ID, PLAN_WITH_SELECTION
from coursefit_contracts.values import Weekday
from coursefit_planning.errors import (
    BusyBlocksOutsideTerm,
    GoalBelowSelections,
    RequirementNotSupported,
)
from coursefit_planning.plan import PlanService
from coursefit_platform import NotFound
from coursefit_platform.testing import InMemoryPlanRepository


def _service() -> tuple[PlanService, InMemoryPlanRepository]:
    plans = InMemoryPlanRepository()
    return PlanService(plans, RULES), plans


async def _with_selection(plans: InMemoryPlanRepository, target: int = 15) -> Plan:
    """A stored plan holding PLAN_WITH_SELECTION's 4-credit pick."""
    plan = await new_plan(plans, target=target)
    picked = Plan.model_validate(
        {**plan.model_dump(), "selections": PLAN_WITH_SELECTION.model_dump()["selections"]}
    )
    return await plans.save(picked, plan.version)


async def test_start_plan_with_and_without_a_requirement() -> None:
    service, plans = _service()
    summary = await service.start_plan(
        CLIENT_ID, StartPlanInput(term="SP27", target_credits=Decimal(12), requirement_id=FINANCE)
    )
    assert summary.remaining_credits == Decimal(12)
    assert summary.goal.requirement_id == FINANCE
    assert summary.selection_count == summary.weekly_block_count == 0
    plain = await service.start_plan(
        CLIENT_ID, StartPlanInput(term="SP27", target_credits=Decimal(6))
    )
    assert plain.goal.requirement_id is None


async def test_start_plan_rejects_an_unsupported_requirement_and_creates_nothing() -> None:
    service, plans = _service()
    with pytest.raises(RequirementNotSupported) as raised:
        await service.start_plan(
            CLIENT_ID,
            StartPlanInput(term="SP27", target_credits=Decimal(12), requirement_id="cs.major.core"),
        )
    assert FINANCE in raised.value.supported_ids
    assert await plans.list(CLIENT_ID) == []


async def test_update_goal_changes_only_sent_fields_and_null_clears() -> None:
    service, plans = _service()
    plan = await new_plan(plans, requirement=FINANCE, limit=Decimal(4))
    summary = await service.update_goal(
        CLIENT_ID, UpdateGoalInput(plan_id=plan.id, target_credits=Decimal(9))
    )
    assert summary.goal.target_credits == Decimal(9)
    assert summary.goal.requirement_id == FINANCE
    assert summary.version == plan.version + 1
    cleared = await service.update_goal(
        CLIENT_ID,
        UpdateGoalInput(plan_id=plan.id, requirement_id=None, per_course_credit_limit=None),
    )
    assert cleared.goal.requirement_id is None and cleared.goal.per_course_credit_limit is None


async def test_update_goal_with_no_change_keeps_the_version() -> None:
    service, plans = _service()
    plan = await new_plan(plans, target=15)
    summary = await service.update_goal(
        CLIENT_ID, UpdateGoalInput(plan_id=plan.id, target_credits=Decimal(15))
    )
    assert summary.version == plan.version


async def test_update_goal_rejects_an_unsupported_requirement() -> None:
    service, plans = _service()
    plan = await new_plan(plans)
    with pytest.raises(RequirementNotSupported):
        await service.update_goal(
            CLIENT_ID, UpdateGoalInput(plan_id=plan.id, requirement_id="cs.major.core")
        )
    assert (await plans.get(CLIENT_ID, plan.id)) == plan


async def test_goal_cannot_drop_below_the_picks() -> None:
    service, plans = _service()
    plan = await _with_selection(plans)
    with pytest.raises(GoalBelowSelections) as raised:
        await service.update_goal(
            CLIENT_ID, UpdateGoalInput(plan_id=plan.id, target_credits=Decimal(3))
        )
    assert raised.value.public_message == "4 credits are already selected; remove a course first."
    with pytest.raises(GoalBelowSelections) as limit:
        await service.update_goal(
            CLIENT_ID, UpdateGoalInput(plan_id=plan.id, per_course_credit_limit=Decimal(3))
        )
    assert "above the new per-course limit of 3" in limit.value.public_message
    assert (await plans.get(CLIENT_ID, plan.id)) == plan
    equal = await service.update_goal(
        CLIENT_ID, UpdateGoalInput(plan_id=plan.id, target_credits=Decimal(4))
    )
    assert equal.remaining_credits == 0


async def test_requirement_change_keeps_picks() -> None:
    service, plans = _service()
    plan = await _with_selection(plans)
    await service.update_goal(CLIENT_ID, UpdateGoalInput(plan_id=plan.id, requirement_id=FINANCE))
    stored = await plans.get(CLIENT_ID, plan.id)
    assert stored is not None and stored.selections == plan.selections


BLOCK = WeeklyBlock(day=Weekday.MO, start=time(9), end=time(10))


async def test_busy_blocks_replace_in_full_and_report_counts_only() -> None:
    service, plans = _service()
    plan = await new_plan(plans)
    first = await service.set_busy_blocks(
        CLIENT_ID,
        SetBusyBlocksInput(
            plan_id=plan.id, weekly=(BLOCK, BLOCK.model_copy(update={"day": Weekday.WE}))
        ),
    )
    assert first.weekly_count == 2 and first.active_from == date(2027, 1, 25)
    second = await service.set_busy_blocks(
        CLIENT_ID, SetBusyBlocksInput(plan_id=plan.id, weekly=(BLOCK,))
    )
    assert second.weekly_count == 1
    stored = await plans.get(CLIENT_ID, plan.id)
    assert stored is not None and stored.busy.weekly == (BLOCK,)
    empty = await service.set_busy_blocks(CLIENT_ID, SetBusyBlocksInput(plan_id=plan.id))
    assert empty.weekly_count == empty.dated_count == 0 and empty.active_from is None


async def test_wrong_year_busy_blocks_are_rejected_and_nothing_changes() -> None:
    service, plans = _service()
    plan = await new_plan(plans)
    await service.set_busy_blocks(CLIENT_ID, SetBusyBlocksInput(plan_id=plan.id, weekly=(BLOCK,)))
    before = await plans.get(CLIENT_ID, plan.id)
    last_year = WeeklyBlock(
        day=Weekday.TU,
        start=time(9),
        end=time(10),
        from_date=date(2026, 1, 25),
        until_date=date(2026, 5, 22),
    )
    with pytest.raises(BusyBlocksOutsideTerm) as raised:
        await service.set_busy_blocks(
            CLIENT_ID, SetBusyBlocksInput(plan_id=plan.id, weekly=(BLOCK, last_year, last_year))
        )
    assert raised.value.count == 2
    assert await plans.get(CLIENT_ID, plan.id) == before


async def test_partly_overlapping_blocks_are_accepted() -> None:
    service, plans = _service()
    plan = await new_plan(plans)
    straddles = WeeklyBlock(
        day=Weekday.TU,
        start=time(9),
        end=time(10),
        from_date=date(2026, 12, 1),
        until_date=date(2027, 2, 1),
    )
    summary = await service.set_busy_blocks(
        CLIENT_ID, SetBusyBlocksInput(plan_id=plan.id, weekly=(straddles,))
    )
    assert summary.weekly_count == 1


async def test_list_get_and_end() -> None:
    service, plans = _service()
    plan = await new_plan(plans, requirement=FINANCE)
    (item,) = await service.list_plans(CLIENT_ID)
    assert item.plan_id == plan.id and item.requirement_id == FINANCE
    detail = await service.get_plan(CLIENT_ID, plan.id)
    assert detail.summary.plan_id == plan.id and detail.summary.version == plan.version
    assert (await service.end_plan(CLIENT_ID, plan.id)).deleted is True
    assert await service.list_plans(CLIENT_ID) == ()
    with pytest.raises(NotFound):
        await service.end_plan(CLIENT_ID, plan.id)


async def test_another_clients_plan_is_not_found_everywhere() -> None:
    service, plans = _service()
    plan = await new_plan(plans)
    calls = [
        service.update_goal(
            OTHER_CLIENT, UpdateGoalInput(plan_id=plan.id, target_credits=Decimal(9))
        ),
        service.set_busy_blocks(OTHER_CLIENT, SetBusyBlocksInput(plan_id=plan.id)),
        service.get_plan(OTHER_CLIENT, plan.id),
        service.end_plan(OTHER_CLIENT, plan.id),
    ]
    for call in calls:
        with pytest.raises(NotFound):
            await call
    assert await service.list_plans(OTHER_CLIENT) == ()
    assert await plans.get(CLIENT_ID, plan.id) == plan


async def test_dated_block_inside_the_term() -> None:
    service, plans = _service()
    plan = await new_plan(plans)
    block = DatedBlock(start=datetime(2027, 3, 5, 13), end=datetime(2027, 3, 5, 17))
    summary = await service.set_busy_blocks(
        CLIENT_ID, SetBusyBlocksInput(plan_id=plan.id, dated=(block,))
    )
    assert summary.dated_count == 1 and summary.active_until == date(2027, 3, 5)
