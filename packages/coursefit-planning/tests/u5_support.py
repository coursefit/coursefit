"""Shared builders for U5 tests (NFR Design §6.1). Step 10 adds the Postgres helpers."""

from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from coursefit_contracts import ClientId, Course, Plan, StartPlanInput
from coursefit_contracts.fixtures import CLIENT_ID, LECTURE_WITH_LAB
from coursefit_cornell.catalog import FileRuleCatalog
from coursefit_cornell.roster import PostgresRosterRepository
from coursefit_planning.plan import PlanService
from coursefit_platform.access.service import PostgresAccess
from coursefit_platform.db.database import Database
from coursefit_platform.plans import PlanRepository
from coursefit_recommend.model_types import RankedItem, Ranking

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
