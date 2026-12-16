"""One-time migration image command. Never return or log credential data."""

import asyncio
import json
import os

import boto3

from coursefit_platform.db.bootstrap import ROLES, bootstrap
from coursefit_platform.db.database import Database
from coursefit_platform.db.secrets import DbCredentials, SecretsProvider, StaticCredentials


async def _initialize() -> None:
    env = os.environ
    # The RDS-managed master secret may omit the instance endpoint.
    payload = boto3.client("secretsmanager").get_secret_value(
        SecretId=env["COURSEFIT_MASTER_SECRET_ARN"]
    )["SecretString"]
    data = json.loads(payload)
    data.update(host=env["COURSEFIT_DB_HOST"], dbname="coursefit", port=5432)
    master = DbCredentials.from_secret_string(json.dumps(data))
    passwords = {}
    for name in ("COURSEFIT_DB_SECRET_ARN", "COURSEFIT_MIGRATOR_SECRET_ARN"):
        role = await SecretsProvider(env[name]).get()
        if role.host != master.host or role.username not in ROLES:
            raise ValueError("Unexpected bootstrap target")
        passwords[role.username] = role.password
    db = Database(StaticCredentials(master), profile="bootstrap")
    try:
        await bootstrap(db, passwords)
    finally:
        await db.close()


def handler(event: object, context: object) -> dict[str, bool]:
    try:
        asyncio.run(_initialize())
    except Exception:
        raise RuntimeError("Database bootstrap failed") from None
    return {"ok": True}


async def _capacity() -> dict[str, int]:
    """Conservative snapshot, including idle sessions and the probe itself."""
    db = Database(SecretsProvider(os.environ["COURSEFIT_MIGRATOR_SECRET_ARN"]), profile="migrator")
    try:
        await db.ensure_ready()
        row = await db.fetch_one("""
            SELECT current_setting('max_connections')::int AS maximum,
                   current_setting('superuser_reserved_connections')::int
                   + current_setting('reserved_connections')::int
                   + current_setting('rds.rds_reserved_connections')::int AS reserved,
                   count(*)::int AS observed
            FROM pg_stat_activity
        """)
        if not row:
            raise RuntimeError("Missing capacity data")
        return {key: int(row[key]) for key in ("maximum", "reserved", "observed")}
    finally:
        await db.close()


def capacity(event: object, context: object) -> dict[str, int]:
    try:
        return asyncio.run(_capacity())
    except Exception:
        raise RuntimeError("Database capacity unavailable") from None
