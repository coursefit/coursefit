"""Test doubles for other units (Code Generation Q3; logical-components.md).

``InMemoryPlanRepository`` follows the same rules as ``PostgresPlanRepository``: ownership
scoping, version checks, the 20-plan cap, activity tracking, and the idle-age minimum. The
same ownership and versioning tests (P5, P6) run against both (U1-NFR-Q5).
``FakeAccess`` maps fixed tokens to clients and checks ownership through the repository.

No extra dependencies: other units import these without installing anything else.
"""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from coursefit_contracts import ClientId, Goal, Plan, PlanId, PlanListItem
from coursefit_platform.access.keys import ClientInfo, IssuedKey, clean_label, generate_key
from coursefit_platform.db.secrets import SecretStr
from coursefit_platform.errors import (
    NotFound,
    PlanLimitReached,
    RateLimited,
    Unauthenticated,
    VersionConflict,
)
from coursefit_platform.plans.postgres import MAX_PLANS_PER_CLIENT, check_idle_age, check_save_args
from coursefit_platform.tools import TOOL_NAMES

Clock = Callable[[], datetime]


def _utc_now() -> datetime:
    return datetime.now(UTC)


class InMemoryPlanRepository:
    """A ``PlanRepository`` kept in a dict. ``clock`` can be replaced to test idle deletion."""

    def __init__(self, clock: Clock = _utc_now) -> None:
        self._plans: dict[PlanId, Plan] = {}
        self._clock = clock

    def _now(self, at_least: datetime | None = None) -> datetime:
        now = self._clock()
        return max(now, at_least) if at_least is not None else now

    async def create(self, client_id: ClientId, goal: Goal) -> Plan:
        if sum(1 for p in self._plans.values() if p.client_id == client_id) >= MAX_PLANS_PER_CLIENT:
            raise PlanLimitReached
        now = self._now()
        plan = Plan(
            id=uuid4(), client_id=client_id, version=1, goal=goal, created_at=now, last_activity=now
        )
        self._plans[plan.id] = plan
        return plan

    async def get(self, client_id: ClientId, plan_id: PlanId) -> Plan | None:
        plan = self._plans.get(plan_id)
        return plan if plan is not None and plan.client_id == client_id else None

    async def list(self, client_id: ClientId) -> list[PlanListItem]:
        mine = sorted(
            (p for p in self._plans.values() if p.client_id == client_id),
            key=lambda p: p.last_activity,
            reverse=True,
        )
        return [
            PlanListItem(
                plan_id=p.id,
                term=p.term,
                requirement_id=p.goal.requirement_id,
                selection_count=len(p.selections),
                last_activity=p.last_activity,
            )
            for p in mine
        ]

    async def save(self, plan: Plan, expected_version: int) -> Plan:
        check_save_args(plan, expected_version)
        stored = self._plans.get(plan.id)
        if stored is None or stored.client_id != plan.client_id:
            raise NotFound
        if stored.version != expected_version:
            raise VersionConflict
        saved = plan.model_copy(
            update={
                "version": expected_version + 1,
                "created_at": stored.created_at,
                "last_activity": self._now(stored.last_activity),
            }
        )
        self._plans[plan.id] = saved
        return saved

    async def delete(self, client_id: ClientId, plan_id: PlanId) -> bool:
        plan = self._plans.get(plan_id)
        if plan is None or plan.client_id != client_id:
            return False
        del self._plans[plan_id]
        return True

    async def delete_idle(self, older_than: timedelta) -> int:
        check_idle_age(older_than)
        cutoff = self._clock() - older_than
        idle = [pid for pid, p in self._plans.items() if p.last_activity < cutoff]
        for pid in idle:
            del self._plans[pid]
        return len(idle)

    # ---------------------------------------------------------------- for FakeAccess
    def owner_of(self, plan_id: PlanId) -> ClientId | None:
        plan = self._plans.get(plan_id)
        return plan.client_id if plan is not None else None

    def touch(self, client_id: ClientId, plan_id: PlanId) -> bool:
        """Record activity without changing the version (BR-ACT-2)."""
        plan = self._plans.get(plan_id)
        if plan is None or plan.client_id != client_id:
            return False
        self._plans[plan_id] = plan.model_copy(
            update={"last_activity": self._now(plan.last_activity)}
        )
        return True


class FakeAccess:
    """An ``Access`` with fixed tokens and no database.

    ``max_calls`` (optional) refuses a client's calls after that many, as ``all_minute``.
    """

    def __init__(
        self,
        tokens: Mapping[str, ClientId] | None = None,
        *,
        plans: InMemoryPlanRepository | None = None,
        max_calls: int | None = None,
    ) -> None:
        self._tokens: dict[str, ClientId] = dict(tokens or {})
        self._revoked: set[ClientId] = set()
        self._clients: dict[ClientId, ClientInfo] = {}  # issued through issue_key
        self._plans = plans
        self._max_calls = max_calls
        self._calls: dict[ClientId, int] = {}

    async def authenticate(self, bearer_token: str | None, source_ip: str | None) -> ClientId:
        client_id = self._tokens.get(bearer_token or "")
        if client_id is None or client_id in self._revoked:
            raise Unauthenticated
        return client_id

    async def check_rate_limit(self, client_id: ClientId, tool: str) -> None:
        if tool not in TOOL_NAMES:
            raise ValueError("unknown tool")
        if self._max_calls is None:
            return
        self._calls[client_id] = self._calls.get(client_id, 0) + 1
        if self._calls[client_id] > self._max_calls:
            raise RateLimited("all_minute")

    async def require_plan_owner(self, client_id: ClientId, plan_id: PlanId) -> None:
        if self._plans is None or not self._plans.touch(client_id, plan_id):
            raise NotFound

    async def issue_key(self, label: str) -> IssuedKey:
        cleaned = clean_label(label)
        key = generate_key()
        client_id = uuid4()
        created_at = _utc_now()
        self._tokens[key] = client_id
        self._clients[client_id] = ClientInfo(client_id, cleaned, created_at, None)
        return IssuedKey(
            client_id=client_id, api_key=SecretStr(key), label=cleaned, created_at=created_at
        )

    async def revoke_key(self, client_id: ClientId) -> None:
        if client_id not in self._tokens.values():
            raise NotFound
        self._revoked.add(client_id)
        info = self._clients.get(client_id)
        if info is not None and info.revoked_at is None:
            self._clients[client_id] = ClientInfo(
                info.client_id, info.label, info.created_at, _utc_now()
            )

    async def list_clients(self) -> list[ClientInfo]:
        """Clients issued through ``issue_key``, oldest first (tokens given to the constructor
        have no label or creation time, so they aren't listed)."""
        return sorted(self._clients.values(), key=lambda c: (c.created_at, str(c.client_id)))


__all__ = ["FakeAccess", "InMemoryPlanRepository"]
