"""One-time role setup with the RDS master user (database-handoff.md, open item B).

Creates (or updates the password of) ``coursefit_migrator`` and ``coursefit_app``, then runs
``bootstrap.sql``. Safe to run again. Works for either handoff option: a one-time mode of
the migrate Lambda, or a script an operator runs by hand.

The one place U1 puts a value into SQL text: ``CREATE ROLE ... PASSWORD`` can't take a
bound parameter, so the password is quoted with ``psycopg.sql.Literal``. The values are
the roles' own secrets, never user input (U1-NFR-S6 is about input).
"""

from importlib.resources import files

from psycopg import sql

from coursefit_platform.db.database import Database
from coursefit_platform.db.secrets import SecretStr
from coursefit_platform.observability.logs import get_logger

ROLES = ("coursefit_migrator", "coursefit_app")
_log = get_logger("coursefit.bootstrap")


async def bootstrap(master: Database, passwords: dict[str, SecretStr]) -> None:
    """Create or update both roles, then apply ``bootstrap.sql``. ``master`` is a superuser session."""
    if set(passwords) != set(ROLES):
        raise ValueError("bootstrap needs a password for each role")
    await master.ensure_ready()
    async with master.transaction():
        for role in ROLES:
            exists = await master.fetch_one(
                "SELECT 1 AS found FROM pg_roles WHERE rolname = %s", [role]
            )
            verb = (
                "ALTER ROLE {} WITH LOGIN PASSWORD {}"
                if exists
                else "CREATE ROLE {} WITH LOGIN PASSWORD {}"
            )
            statement = sql.SQL(verb).format(
                sql.Identifier(role), sql.Literal(passwords[role].get_secret_value())
            )
            await master.execute_script(statement)
        script = (
            files("coursefit_platform.db").joinpath("bootstrap.sql").read_text(encoding="utf-8")
        )
        await master.execute_script(script)
    _log.info("bootstrap_done")
