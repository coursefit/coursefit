"""``coursefit-server local``: the same app on ``127.0.0.1`` with uvicorn (NFR Design P7, Q5).

Reads ``COURSEFIT_LOCAL_DATABASE_URL`` and ``OPENROUTER_API_KEY`` from the developer's
environment (never set on AWS). Serves only on the loopback address, with the SDK's
DNS-rebinding protection on. Hosts connect to ``http://127.0.0.1:<port>/mcp`` with
``Authorization: Bearer <CourseFit API key>`` (issued with ``coursefit-admin keys issue``).
"""

import argparse
import sys
from collections.abc import Sequence

from coursefit_platform import Platform
from coursefit_platform.db.database import Database
from coursefit_platform.db.secrets import StaticCredentials
from coursefit_platform.observability.logs import configure_logging
from coursefit_platform.settings import SettingsError
from coursefit_server.runtime import LazyServices, ServerRuntime, build_services
from coursefit_server.settings import LocalSettings
from coursefit_server.tools.registry import ToolServices

LOOPBACK = frozenset({"localhost", "127.0.0.1", "::1"})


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


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="coursefit-server")
    commands = parser.add_subparsers(dest="command", required=True)
    local = commands.add_parser("local", help="serve on 127.0.0.1 for local hosts")
    local.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    configure_logging()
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
