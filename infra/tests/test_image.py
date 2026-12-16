"""Run inside the built Lambda image with python - (no test dependencies)."""

import hashlib
import importlib
import sys
from pathlib import Path
from zoneinfo import ZoneInfo


def check_bundle() -> None:
    from coursefit_cornell.catalog import FileRuleCatalog
    from coursefit_platform.db.migrate import load_migrations

    assert load_migrations()
    assert FileRuleCatalog.from_file(Path("rules/2026-27.yaml"))
    assert ZoneInfo("America/New_York")
    assert not Path(".env").exists()
    assert not Path(".git").exists()
    cert = Path("coursefit_platform/db/certs/rds-global-bundle.pem")
    assert hashlib.sha256(cert.read_bytes()).hexdigest() == (
        "90a6f1a7978a1b1b096dca6c57511ca48d3b8cf052f8e704baf358f34ea2f21b"
    )
    handlers = [
        "coursefit_bootstrap.handler",
        "coursefit_bootstrap.capacity",
        "coursefit_admin.lambda_handler.handler",
    ]
    if sys.argv[1] == "release":
        handlers.extend(
            [
                "coursefit_server.lambda_handler.handler",
                "coursefit_server.jobs.roster_refresh_handler",
                "coursefit_server.jobs.plan_cleanup_handler",
                "coursefit_server.jobs.migrate_handler",
            ]
        )
    for target in handlers:
        module, name = target.rsplit(".", 1)
        assert callable(getattr(importlib.import_module(module), name))


if __name__ == "__main__":
    check_bundle()
