"""Shared builders for U5 tests (NFR Design §6.1). Step 10 adds the Postgres helpers."""

import asyncio
import os
from collections.abc import Iterable, Sequence
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from hypothesis import HealthCheck, settings

from coursefit_contracts import ClientId, Course, Plan, StartPlanInput
from coursefit_contracts._base import ContractModel
from coursefit_contracts.fixtures import CLIENT_ID, LECTURE_WITH_LAB
from coursefit_cornell.catalog import FileRuleCatalog
from coursefit_cornell.roster import PostgresRosterRepository
from coursefit_planning.plan import PlanService
from coursefit_platform.access.service import PostgresAccess
from coursefit_platform.db.database import Database
from coursefit_platform.plans import PlanRepository
from coursefit_recommend import FakeModelGateway, ModelUnavailable, TurnBudget
from coursefit_recommend.model_types import (
    ModelResult,
    PromptPayload,
    RankedItem,
    Ranking,
    TaskName,
)

ROOT = Path(__file__).resolve().parents[3]
RULES = FileRuleCatalog.from_file(ROOT / "rules/2026-27.yaml")
OTHER_CLIENT = UUID("00000000-0000-4000-8000-0000000000c2")
FINANCE = "business-minor.financial-accounting"


async def new_plan(
    plans: PlanRepository,
    *,
    target: int = 15,
    limit: Decimal | None = None,
    requirement: str | None = None,
) -> Plan:
    """A stored plan for CLIENT_ID, created through S1."""
    summary = await PlanService(plans, RULES).start_plan(
        CLIENT_ID,
        StartPlanInput(
            term="SP27",
            target_credits=Decimal(target),
            per_course_credit_limit=limit,
            requirement_id=requirement,
        ),
    )
    plan = await plans.get(CLIENT_ID, summary.plan_id)
    assert plan is not None
    return plan


def ranked(course_id: str, quote: str) -> Ranking:
    """A one-item ranking whose quote must appear in the course description."""
    return Ranking(
        items=(
            RankedItem(
                course_id=course_id, explanation="Matches your interests.", evidence_quotes=(quote,)
            ),
        )
    )


ACCOUNTING = LECTURE_WITH_LAB.model_copy(
    update={
        "id": "900101-1",
        "subject": "AEM",
        "catalog_number": "2210",
        "title": "Financial Accounting",
        "description": "Learn to read financial statements.",
    }
)
"""A course the financial-accounting rule accepts (as in U4's flow test)."""


# ---------------------------------------------------------------- Postgres helpers (Step 10)


async def pg_client(db: Database) -> ClientId:
    """A real client row (plans reference clients), issued through U1."""
    return (await PostgresAccess(db).issue_key("u5-test")).client_id


async def pg_roster(db: Database, courses: Sequence[Course]) -> PostgresRosterRepository:
    """A live SP27 snapshot holding ``courses``, read through C5's cache."""
    roster = PostgresRosterRepository(db)
    await roster.replace_snapshot("SP27", courses)
    return roster


async def pg_plan(
    plans: PlanRepository, client_id: ClientId, *, target: int = 15, requirement: str | None = None
) -> Plan:
    summary = await PlanService(plans, RULES).start_plan(
        client_id,
        StartPlanInput(term="SP27", target_credits=Decimal(target), requirement_id=requirement),
    )
    plan = await plans.get(client_id, summary.plan_id)
    assert plan is not None
    return plan


# ---------------------------------------------------------------- test gateways (Step 12)


class FakeClock:
    """A monotonic clock the test moves by hand."""

    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class RecordingGateway(FakeModelGateway):
    """Records each budget. With no time left it fails like the real gateway (NFR Design §6.3)."""

    def __init__(
        self, responses: Iterable[tuple[TaskName, ContractModel | Exception]] = ()
    ) -> None:
        super().__init__(responses)
        self.budgets: list[TurnBudget] = []

    async def complete_structured[T: ContractModel](
        self,
        task: TaskName,
        prompt: PromptPayload,
        schema: type[T],
        *,
        budget: TurnBudget,
        allow_fallback: bool = True,
    ) -> ModelResult[T]:
        self.budgets.append(budget)
        if budget.remaining(ranking=True) <= 0:
            raise ModelUnavailable()
        return await super().complete_structured(
            task, prompt, schema, budget=budget, allow_fallback=allow_fallback
        )


class GatedGateway(FakeModelGateway):
    """Waits at its first call until released, so two requests overlap (NFR Design §6.4)."""

    def __init__(
        self,
        responses: Iterable[tuple[TaskName, ContractModel | Exception]],
        arrived: asyncio.Semaphore,
        release: asyncio.Event,
    ) -> None:
        super().__init__(responses)
        self._arrived = arrived
        self._release = release
        self._waited = False

    async def complete_structured[T: ContractModel](
        self,
        task: TaskName,
        prompt: PromptPayload,
        schema: type[T],
        *,
        budget: TurnBudget,
        allow_fallback: bool = True,
    ) -> ModelResult[T]:
        if not self._waited:
            self._waited = True
            self._arrived.release()
            await self._release.wait()
        return await super().complete_structured(
            task, prompt, schema, budget=budget, allow_fallback=allow_fallback
        )


# ---------------------------------------------------------------- Hypothesis (Step 13)

_CI = os.environ.get("HYPOTHESIS_PROFILE", "dev") == "ci"

DB_SETTINGS = settings(
    max_examples=50 if _CI else 25,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
"""Postgres-backed properties, mirroring U1's ``u1_support.DB_SETTINGS`` (NFR Design §6.6)."""
