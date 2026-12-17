"""Run inside the built Lambda image with python - (no test dependencies)."""

import hashlib
import importlib
import json
import os
import secrets
import sys
from pathlib import Path
from unittest.mock import patch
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
        from coursefit_server.settings import ServerSettings

        handlers.extend(
            [
                "coursefit_server.lambda_handler.handler",
                "coursefit_server.jobs.roster_refresh_handler",
                "coursefit_server.jobs.plan_cleanup_handler",
                "coursefit_server.jobs.migrate_handler",
            ]
        )
        settings = {
            "COURSEFIT_OPENROUTER_SECRET_ARN": "model-secret",
            "COURSEFIT_PRIMARY_MODEL": "provider/primary",
            "COURSEFIT_RULES_PATH": "/var/task/rules/2026-27.yaml",
        }
        default = ServerSettings.from_env(settings)
        assert default.openrouter_secret_arn == settings["COURSEFIT_OPENROUTER_SECRET_ARN"]
        assert default.models.primary_model == "provider/primary"
        assert default.models.fallback_model is None
        assert default.models.rules_path.is_file()
        assert (
            ServerSettings.from_env(
                settings | {"COURSEFIT_FALLBACK_MODEL": "provider/fallback"}
            ).models.fallback_model
            == "provider/fallback"
        )
    for target in handlers:
        module, name = target.rsplit(".", 1)
        assert callable(getattr(importlib.import_module(module), name))


def check_migration() -> None:
    """Run the packaged entry points on a fresh, disposable PostgreSQL 17 container."""
    import coursefit_bootstrap

    from coursefit_platform import platform
    from coursefit_platform.db.database import Database
    from coursefit_platform.db.migrate import load_migrations
    from coursefit_server.jobs import migrate_handler

    host = "coursefit-image-db"
    role_credentials = {
        "master": {"username": "postgres", "password": os.environ["POSTGRES_PASSWORD"]},
        "app": {"username": "coursefit_app", "password": secrets.token_urlsafe()},
        "migrator": {"username": "coursefit_migrator", "password": secrets.token_urlsafe()},
    }
    requested = []

    class LocalSecrets:
        def get_secret_value(self, *, SecretId):
            requested.append(SecretId)
            payload = role_credentials[SecretId]
            if SecretId != "master":
                payload = dict(payload, host=host, port=5432, dbname="coursefit")
            return {"SecretString": json.dumps(payload)}

    def local_database(credentials, *, profile):
        return Database(credentials, profile=profile, sslmode="disable")

    migrator_env = {"COURSEFIT_MIGRATOR_SECRET_ARN": "migrator"}
    bootstrap_env = migrator_env | {
        "COURSEFIT_MASTER_SECRET_ARN": "master",
        "COURSEFIT_DB_SECRET_ARN": "app",
        "COURSEFIT_DB_HOST": host,
    }
    with (
        patch("boto3.client", return_value=LocalSecrets()),
        patch.object(coursefit_bootstrap, "Database", local_database),
        patch.object(platform, "Database", local_database),
    ):
        with patch.dict(os.environ, bootstrap_env, clear=True):
            assert coursefit_bootstrap.handler({}, None) == {"ok": True}
        assert requested == ["master", "app", "migrator"]
        requested.clear()
        with patch.dict(os.environ, migrator_env, clear=True):
            assert migrate_handler({}, None) == {"applied": [m.version for m in load_migrations()]}
            assert migrate_handler({}, None) == {"applied": []}
        assert requested == ["migrator"]


if __name__ == "__main__":
    if sys.argv[1] == "migration":
        check_migration()
    else:
        check_bundle()
