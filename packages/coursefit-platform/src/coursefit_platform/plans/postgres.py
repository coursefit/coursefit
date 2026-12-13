"""C3 Plan Store on Postgres (BR-PL-1 to BR-PL-11, BR-ACT-1 to BR-ACT-5).

Every query is scoped by ``client_id`` (BR-OWN-3). Each method is atomic on its own, and
``save`` with its version check is the commit point (BR-PL-7). ``delete_idle`` runs in the
caller's transaction, so the cleanup job can wrap it with its job timeouts (U1-NFR-T8).
"""

from datetime import timedelta
from typing import Any, Final, Protocol
from uuid import uuid4

from coursefit_contracts import ClientId, Goal, Plan, PlanId, PlanListItem
from coursefit_platform.db.database import Database
from coursefit_platform.errors import NotFound, PlanLimitReached, StoredPlanInvalid, VersionConflict
from coursefit_platform.observability.logs import get_logger
from coursefit_platform.observability.metrics import emit_metric
from coursefit_platform.plans.rows import PlanRow, from_row, to_row

MAX_PLANS_PER_CLIENT: Final = 20
MIN_IDLE_AGE: Final = timedelta(days=1)

_log = get_logger("coursefit.plans")


class PlanRepository(Protocol):
    """The C3 interface (component-methods.md, C3)."""

    async def create(self, client_id: ClientId, goal: Goal) -> Plan: ...

    async def get(self, client_id: ClientId, plan_id: PlanId) -> Plan | None: ...

    async def list(self, client_id: ClientId) -> list[PlanListItem]: ...

    async def save(self, plan: Plan, expected_version: int) -> Plan: ...

    async def delete(self, client_id: ClientId, plan_id: PlanId) -> bool: ...

    async def delete_idle(self, older_than: timedelta) -> int: ...


def check_save_args(plan: Plan, expected_version: int) -> None:
    """BR-PL-6: a mismatch is a programming error in the caller."""
    if plan.version != expected_version:
        raise ValueError("plan.version must equal expected_version")


def check_idle_age(older_than: timedelta) -> None:
    """BR-ACT-4: refuse ages under 1 day, so a bad argument can't wipe active plans."""
    if older_than < MIN_IDLE_AGE:
        raise ValueError("older_than must be at least 1 day")


def _row(data: dict[str, Any]) -> PlanRow:
    return PlanRow(**data)


class PostgresPlanRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def create(self, client_id: ClientId, goal: Goal) -> Plan:
        async with self._db.transaction():
            client = await self._db.fetch_one(
                "SELECT now() AS now FROM clients WHERE id = %s FOR UPDATE", [client_id]
            )
            if client is None:
                raise NotFound
            count = await self._db.fetch_one(
                "SELECT count(*) AS n FROM plans WHERE client_id = %s", [client_id]
            )
            if count is not None and int(count["n"]) >= MAX_PLANS_PER_CLIENT:
                raise PlanLimitReached
            now = client["now"]
            plan = Plan(
                id=uuid4(),
                client_id=client_id,
                version=1,
                goal=goal,
                created_at=now,
                last_activity=now,
            )
            row = to_row(plan)
            await self._db.execute(
                "INSERT INTO plans (id, client_id, version, term, requirement_id, selection_count, "
                "state, created_at, last_activity) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)",
                [
                    row.id,
                    row.client_id,
                    row.version,
                    row.term,
                    row.requirement_id,
                    row.selection_count,
                    row.state,
                    row.created_at,
                    row.last_activity,
                ],
            )
        return plan

    async def get(self, client_id: ClientId, plan_id: PlanId) -> Plan | None:
        data = await self._db.fetch_one(
            "SELECT id, client_id, version, term, requirement_id, selection_count, "
            "state::text AS state, created_at, last_activity "
            "FROM plans WHERE id = %s AND client_id = %s",
            [plan_id, client_id],
        )
        if data is None:
            return None
        try:
            return from_row(_row(data))
        except StoredPlanInvalid:
            _log.error("stored_plan_invalid", plan_id=plan_id)
            raise

    async def list(self, client_id: ClientId) -> list[PlanListItem]:
        rows = await self._db.fetch_all(
            "SELECT id, term, requirement_id, selection_count, last_activity FROM plans "
            "WHERE client_id = %s ORDER BY last_activity DESC",
            [client_id],
        )
        return [
            PlanListItem(
                plan_id=r["id"],
                term=r["term"],
                requirement_id=r["requirement_id"],
                selection_count=r["selection_count"],
                last_activity=r["last_activity"],
            )
            for r in rows
        ]

    async def save(self, plan: Plan, expected_version: int) -> Plan:
        check_save_args(plan, expected_version)
        row = to_row(plan)
        updated = await self._db.fetch_one(
            "UPDATE plans SET state = %s::jsonb, requirement_id = %s, selection_count = %s, "
            "version = version + 1, last_activity = now() "
            "WHERE id = %s AND client_id = %s AND version = %s "
            "RETURNING version, last_activity",
            [
                row.state,
                row.requirement_id,
                row.selection_count,
                row.id,
                row.client_id,
                expected_version,
            ],
        )
        if updated is None:
            exists = await self._db.fetch_one(
                "SELECT 1 AS found FROM plans WHERE id = %s AND client_id = %s",
                [plan.id, plan.client_id],
            )
            if exists is not None:
                _log.info("plan_version_conflict", plan_id=plan.id)
                emit_metric("plan_version_conflict", 1)
                raise VersionConflict
            raise NotFound
        return plan.model_copy(
            update={"version": updated["version"], "last_activity": updated["last_activity"]}
        )

    async def delete(self, client_id: ClientId, plan_id: PlanId) -> bool:
        deleted = await self._db.execute(
            "DELETE FROM plans WHERE id = %s AND client_id = %s", [plan_id, client_id]
        )
        return deleted > 0

    async def delete_idle(self, older_than: timedelta) -> int:
        check_idle_age(older_than)
        deleted = await self._db.execute(
            "DELETE FROM plans WHERE last_activity < now() - %s::interval", [older_than]
        )
        _log.info("plans_deleted_idle", deleted_count=deleted)
        emit_metric("plans_deleted_idle", deleted)
        return deleted
