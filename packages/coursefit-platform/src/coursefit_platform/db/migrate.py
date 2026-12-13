"""Applying the numbered SQL migrations (U1-NFR-M1 to M4; logical-components.md).

``run_migrations`` applies every ``migrations/NNNN_*.sql`` not yet recorded in
``schema_migrations``, in order, each in its own transaction with its own statement limit
(U1-NFR-T6). A session-level advisory lock stops two runs from racing. Running it again
with nothing pending changes nothing. It runs as ``coursefit_migrator`` and never at app
cold start: U6's ``migrate_handler`` calls it as a deploy step.
"""

import re
from dataclasses import dataclass
from importlib.resources import files
from typing import Final

from coursefit_platform.db.database import Database
from coursefit_platform.db.timeouts import MIGRATION_STATEMENT_TIMEOUT
from coursefit_platform.observability.logs import get_logger

_FILE = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")
_LOCK_KEY: Final = 0x436F75727365  # arbitrary constant: "Course" in hex
_log = get_logger("coursefit.migrate")


@dataclass(frozen=True)
class Migration:
    version: str
    name: str
    sql: str


def load_migrations() -> list[Migration]:
    """Every packaged migration, sorted by version. Versions must be unique."""
    folder = files("coursefit_platform.db").joinpath("migrations")
    found: list[Migration] = []
    for entry in folder.iterdir():
        match = _FILE.match(entry.name)
        if match:
            found.append(Migration(match.group(1), entry.name, entry.read_text(encoding="utf-8")))
    found.sort(key=lambda m: m.version)
    versions = [m.version for m in found]
    if len(set(versions)) != len(versions):
        raise RuntimeError("duplicate migration version")
    return found


async def run_migrations(db: Database) -> list[str]:
    """Apply pending migrations; return the versions applied (empty if none)."""
    await db.ensure_ready()
    await db.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " version text PRIMARY KEY,"
        " name text NOT NULL,"
        " applied_at timestamptz NOT NULL DEFAULT now())"
    )
    await db.execute("SELECT pg_advisory_lock(%s)", [_LOCK_KEY])
    applied: list[str] = []
    try:
        done = {
            row["version"] for row in await db.fetch_all("SELECT version FROM schema_migrations")
        }
        for migration in load_migrations():
            if migration.version in done:
                continue
            async with db.transaction():
                await db.execute(
                    "SELECT set_config('statement_timeout', %s, true)",
                    [MIGRATION_STATEMENT_TIMEOUT],
                )
                await db.execute_script(migration.sql)
                await db.execute(
                    "INSERT INTO schema_migrations (version, name) VALUES (%s, %s)",
                    [migration.version, migration.name],
                )
            applied.append(migration.version)
    finally:
        await db.execute("SELECT pg_advisory_unlock(%s)", [_LOCK_KEY])
    _log.info("migrations_applied", applied_count=len(applied))
    return applied
