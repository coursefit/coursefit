"""``coursefit-server local``: the same app on ``127.0.0.1`` with uvicorn (NFR Design P7, Q5).

Reads ``COURSEFIT_LOCAL_DATABASE_URL`` and ``OPENROUTER_API_KEY`` from the developer's
environment (never set on AWS). Serves only on the loopback address, with the SDK's
DNS-rebinding protection on. Hosts connect to ``http://127.0.0.1:<port>/mcp`` with
``Authorization: Bearer <CourseFit API key>`` (issued with ``coursefit-admin keys issue``).

``coursefit-server init-local`` prepares a local Postgres once: U1's roles and migrations,
loopback only, the app password taken from ``COURSEFIT_LOCAL_APP_PASSWORD``.
"""

import argparse
import asyncio
import os
import secrets
import sys
from collections.abc import Sequence
from dataclasses import replace

from coursefit_platform import Platform
from coursefit_platform.db.bootstrap import bootstrap
from coursefit_platform.db.database import Database
from coursefit_platform.db.migrate import run_migrations
from coursefit_platform.db.secrets import SecretStr, StaticCredentials
from coursefit_platform.observability.logs import configure_logging
from coursefit_platform.settings import SettingsError
from coursefit_server.runtime import LazyServices, ServerRuntime, build_services
from coursefit_server.settings import LocalSettings, parse_database_url
from coursefit_server.tools.registry import ToolServices

LOOPBACK = frozenset({"localhost", "127.0.0.1", "::1"})
LOCAL_ADMIN_URL = "COURSEFIT_LOCAL_ADMIN_URL"
LOCAL_APP_PASSWORD = "COURSEFIT_LOCAL_APP_PASSWORD"  # noqa: S105 - a variable name


def build_local(settings: LocalSettings) -> ServerRuntime:
    db = Database(
        StaticCredentials(settings.database),
        profile="request",
        sslmode="disable" if settings.database.host in LOOPBACK else "verify-full",
    )
    platform = Platform.for_database(db)

    async def factory() -> ToolServices:
        return build_services(platform, settings.api_key, settings.models)

    return ServerRuntime(platform, LazyServices(factory), host=settings.host)


async def init_local(admin_url: str, app_password: str) -> list[str]:
    """Create U1's roles and apply the migrations on a loopback Postgres (local mode only).

    Roles and schema come from U1's own ``bootstrap`` and ``run_migrations``. The app role's
    password is the developer's own; the migrator's is random and used once here.
    """
    master_creds = parse_database_url(admin_url)
    if master_creds.host not in LOOPBACK:
        raise SettingsError(f"{LOCAL_ADMIN_URL} must point at localhost")
    master = Database(StaticCredentials(master_creds), profile="bootstrap", sslmode="disable")
    migrator_password = SecretStr(secrets.token_urlsafe(24))
    try:
        await bootstrap(
            master,
            {"coursefit_app": SecretStr(app_password), "coursefit_migrator": migrator_password},
        )
    finally:
        await master.close()
    migrator = Database(
        StaticCredentials(
            replace(master_creds, username="coursefit_migrator", password=migrator_password)
        ),
        profile="migrator",
        sslmode="disable",
    )
    try:
        return await run_migrations(migrator)
    finally:
        await migrator.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="coursefit-server")
    commands = parser.add_subparsers(dest="command", required=True)
    local = commands.add_parser("local", help="serve on 127.0.0.1 for local hosts")
    local.add_argument("--port", type=int, default=8000)
    commands.add_parser("init-local", help="create the roles and tables in a local Postgres (once)")
    args = parser.parse_args(argv)

    configure_logging()
    if args.command == "init-local":
        try:
            admin_url = os.environ.get(LOCAL_ADMIN_URL, "").strip()
            app_password = os.environ.get(LOCAL_APP_PASSWORD, "")
            if not admin_url or not app_password:
                raise SettingsError(f"set {LOCAL_ADMIN_URL} and {LOCAL_APP_PASSWORD}")
            applied = asyncio.run(init_local(admin_url, app_password))
        except SettingsError as error:
            sys.stderr.write(f"coursefit-server: {error}\n")
            return 2
        sys.stderr.write(f"Local database ready ({len(applied)} migrations applied).\n")
        return 0
    try:
        settings = LocalSettings.from_env(port=args.port)
    except SettingsError as error:
        sys.stderr.write(f"coursefit-server: {error}\n")
        return 2
    runtime = build_local(settings)

    import uvicorn

    sys.stderr.write(f"CourseFit MCP server on http://127.0.0.1:{settings.port}/mcp\n")
    uvicorn.run(
        runtime.app,
        host=settings.host,
        port=settings.port,
        lifespan="on",
        log_level="warning",
        access_log=False,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
