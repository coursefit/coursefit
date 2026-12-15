"""I-U4-1: Recommender.assumption_keys, requested by U5 (Code Generation Q1)."""

from decimal import Decimal
from pathlib import Path

import pytest

from coursefit_contracts import Goal, Plan, ResultsTurn
from coursefit_contracts.fixtures import ASYNC_ONLY, EMPTY_PLAN, LECTURE_WITH_LAB
from coursefit_cornell.catalog import FileRuleCatalog
from coursefit_cornell.roster import InMemoryRosterRepository
from coursefit_recommend import (
    FakeModelGateway,
    Recommender,
    TurnBudget,
    UnsupportedRequirement,
)
from coursefit_recommend.model_types import RankedItem, Ranking

RULES = Path(__file__).resolve().parents[3] / "rules/2026-27.yaml"
ACCOUNTING = LECTURE_WITH_LAB.model_copy(
    update={
        "subject": "AEM",
        "catalog_number": "2210",
        "title": "Financial Accounting",
        "description": "Learn to read financial statements.",
    }
)


def _plan(requirement_id: str | None) -> Plan:
    return EMPTY_PLAN.model_copy(
        update={"goal": Goal(target_credits=Decimal("6"), requirement_id=requirement_id)}
    )


def _recommender(gateway: FakeModelGateway) -> Recommender:
    roster = InMemoryRosterRepository([ACCOUNTING, ASYNC_ONLY])
    return Recommender(roster, FileRuleCatalog.from_file(RULES), gateway)


async def test_keys_match_the_overridable_assumptions_recommend_attaches() -> None:
    plan = _plan("business-minor.financial-accounting")
    gateway = FakeModelGateway(
        [
            (
                "rank",
                Ranking(
                    items=(
                        RankedItem(
                            course_id=ACCOUNTING.id,
                            explanation="Practice reading financial statements.",
                            evidence_quotes=("read financial statements",),
                        ),
                    )
                ),
            ),
        ]
    )
    rec = _recommender(gateway)
    keys = await rec.assumption_keys(plan)
    assert gateway.calls == []  # no model call
    result = await rec.recommend(plan, budget=TurnBudget())
    assert isinstance(result, ResultsTurn)
    shown = tuple(
        dict.fromkeys(a.key for r in result.recommendations for a in r.assumptions if a.overridable)
    )
    assert keys == shown
    assert keys  # the accounting rule carries an overridable unique_credit assumption


async def test_no_requirement_has_no_keys_and_reads_nothing() -> None:
    gateway = FakeModelGateway()
    assert await _recommender(gateway).assumption_keys(_plan(None)) == ()
    assert gateway.calls == []


async def test_unsupported_requirement_raises() -> None:
    with pytest.raises(UnsupportedRequirement):
        await _recommender(FakeModelGateway()).assumption_keys(_plan("no-such.requirement"))


async def test_keys_are_distinct_and_capped_at_fifty() -> None:
    clones = [ACCOUNTING.model_copy(update={"id": f"{3000 + i}-1"}) for i in range(60)]
    rec = Recommender(
        InMemoryRosterRepository(clones), FileRuleCatalog.from_file(RULES), FakeModelGateway()
    )
    keys = await rec.assumption_keys(_plan("business-minor.financial-accounting"))
    assert len(keys) == len(set(keys)) <= 50
