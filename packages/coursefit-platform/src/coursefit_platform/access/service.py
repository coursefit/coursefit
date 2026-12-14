"""C2 Access and Identity on Postgres (BR-AUTH, BR-AF, BR-RL, BR-OWN, BR-KEY).

Called as methods of ``platform.access``. ``Platform.begin_invocation()`` must have run in
the current invocation, so the connection is ready.
"""

from typing import Protocol
from uuid import uuid4

from coursefit_contracts import ClientId, PlanId
from coursefit_platform.access import rate_limit, throttle
from coursefit_platform.access.keys import (
    ClientInfo,
    IssuedKey,
    clean_label,
    generate_key,
    hash_key,
    is_well_formed,
)
from coursefit_platform.db.database import Database
from coursefit_platform.db.secrets import SecretStr
from coursefit_platform.errors import NotFound, RateLimited, Unauthenticated
from coursefit_platform.observability.logs import get_logger
from coursefit_platform.observability.metrics import emit_metric

_log = get_logger("coursefit.access")


class Access(Protocol):
    """The C2 interface (component-methods.md, C2). ``FakeAccess`` implements it for tests."""

    async def authenticate(self, bearer_token: str | None, source_ip: str | None) -> ClientId: ...

    async def check_rate_limit(self, client_id: ClientId, tool: str) -> None: ...

    async def require_plan_owner(self, client_id: ClientId, plan_id: PlanId) -> None: ...

    async def issue_key(self, label: str) -> IssuedKey: ...

    async def revoke_key(self, client_id: ClientId) -> None: ...

    async def list_clients(self) -> list[ClientInfo]: ...


class PostgresAccess:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def authenticate(self, bearer_token: str | None, source_ip: str | None) -> ClientId:
        """Return the active client for ``bearer_token``, or raise (BR-AUTH-1 to BR-AF-5)."""
        ip_key = throttle.address_key(source_ip)
        if ip_key is not None and await throttle.is_blocked(self._db, ip_key):
            _log.warning("auth_ip_blocked")
            emit_metric("auth_ip_blocked", 1)
            raise RateLimited("auth_failures")
        if bearer_token is not None and is_well_formed(bearer_token):
            row = await self._db.fetch_one(
                "SELECT id FROM clients WHERE key_hash = %s AND revoked_at IS NULL",
                [hash_key(bearer_token)],
            )
            if row is not None:
                client_id: ClientId = row["id"]
                return client_id
        if ip_key is not None:
            await throttle.record_failure(self._db, ip_key)
        _log.info("auth_failure")
        emit_metric("auth_failure", 1)
        raise Unauthenticated

    async def check_rate_limit(self, client_id: ClientId, tool: str) -> None:
        """Count the call against the client's buckets, or raise ``RateLimited`` (BR-RL)."""
        try:
            await rate_limit.check_and_count(self._db, client_id, tool)
        except RateLimited as refused:
            _log.info("rate_limited", client_id=client_id, bucket=refused.bucket)
            emit_metric("rate_limited", 1, {"bucket": refused.bucket})
            raise

    async def require_plan_owner(self, client_id: ClientId, plan_id: PlanId) -> None:
        """Record activity on the caller's plan, or raise ``NotFound`` (BR-OWN-1 to BR-OWN-4)."""
        touched = await self._db.execute(
            "UPDATE plans SET last_activity = now() WHERE id = %s AND client_id = %s",
            [plan_id, client_id],
        )
        if touched:
            return
        owner = await self._db.fetch_one("SELECT client_id FROM plans WHERE id = %s", [plan_id])
        if owner is not None:
            _log.warning("authz_denied", client_id=client_id, plan_id=plan_id)
            emit_metric("authz_denied", 1)
        raise NotFound

    async def issue_key(self, label: str) -> IssuedKey:
        """Create a client and return its key once; only the hash is stored (BR-KEY-1 to BR-KEY-5)."""
        cleaned = clean_label(label)
        key = generate_key()
        client_id = uuid4()
        row = await self._db.fetch_one(
            "INSERT INTO clients (id, key_hash, label) VALUES (%s, %s, %s) RETURNING created_at",
            [client_id, hash_key(key), cleaned],
        )
        if row is None:  # pragma: no cover - INSERT ... RETURNING always returns a row
            raise RuntimeError("client insert returned nothing")
        _log.info("key_issued", client_id=client_id)
        return IssuedKey(
            client_id=client_id, api_key=SecretStr(key), label=cleaned, created_at=row["created_at"]
        )

    async def revoke_key(self, client_id: ClientId) -> None:
        """Revoke at once; revoking twice is fine; an unknown client raises ``NotFound`` (BR-KEY-6)."""
        updated = await self._db.execute(
            "UPDATE clients SET revoked_at = COALESCE(revoked_at, now()) WHERE id = %s",
            [client_id],
        )
        if not updated:
            raise NotFound
        _log.info("key_revoked", client_id=client_id)

    async def list_clients(self) -> list[ClientInfo]:
        """Every client, oldest first, revoked ones included; never the hash (U7 FD Q5)."""
        rows = await self._db.fetch_all(
            "SELECT id, label, created_at, revoked_at FROM clients ORDER BY created_at, id"
        )
        return [
            ClientInfo(
                client_id=row["id"],
                label=row["label"],
                created_at=row["created_at"],
                revoked_at=row["revoked_at"],
            )
            for row in rows
        ]
