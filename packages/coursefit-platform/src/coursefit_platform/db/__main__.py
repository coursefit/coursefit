"""Local and operator commands: ``python -m coursefit_platform.db migrate|bootstrap``.

- ``migrate`` connects as ``coursefit_migrator`` (``COURSEFIT_MIGRATOR_SECRET_ARN``) and
  applies pending migrations. In AWS, U6's ``migrate_handler`` does the same.
- ``bootstrap`` connects as the RDS master user (``COURSEFIT_MASTER_SECRET_ARN``) and creates
  the two roles, reading their passwords from ``COURSEFIT_MIGRATOR_SECRET_ARN`` and
  ``COURSEFIT_DB_SECRET_ARN``.

Results are logged as JSON lines (no prints; Ruff T20).
"""

import asyncio
import os
import sys

from coursefit_platform.db.bootstrap import bootstrap
from coursefit_platform.db.database import Database
from coursefit_platform.db.migrate import run_migrations
from coursefit_platform.db.secrets import SecretsProvider
from coursefit_platform.observability.logs import configure_logging, get_logger
from coursefit_platform.settings import PlatformSettings, SettingsError

_log = get_logger("coursefit.db.cli")


def _arn(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SettingsError(f"missing required environment variable {name}")
    return value


async def _migrate() -> None:
    settings = PlatformSettings.from_env(migrator=True)
    db = Database(SecretsProvider(settings.db_secret_arn, settings.aws_region), profile="migrator")
    try:
        await run_migrations(db)
    finally:
        await db.close()


async def _bootstrap() -> None:
    region = os.environ.get("AWS_REGION")
    master = Database(
        SecretsProvider(_arn("COURSEFIT_MASTER_SECRET_ARN"), region), profile="bootstrap"
    )
    passwords = {
        "coursefit_migrator": (
            await SecretsProvider(_arn("COURSEFIT_MIGRATOR_SECRET_ARN"), region).get()
        ).password,
        "coursefit_app": (
            await SecretsProvider(_arn("COURSEFIT_DB_SECRET_ARN"), region).get()
        ).password,
    }
    try:
        await bootstrap(master, passwords)
    finally:
        await master.close()


def main(argv: list[str]) -> int:
    configure_logging()
    commands = {"migrate": _migrate, "bootstrap": _bootstrap}
    if len(argv) != 1 or argv[0] not in commands:
        _log.error("usage_error")
        return 2
    try:
        asyncio.run(commands[argv[0]]())
    except Exception as exc:
        _log.error("command_failed", exc=exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
