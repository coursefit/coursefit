"""Shared database plumbing: the per-instance connection, job timeouts, migrations."""

from coursefit_platform.db.database import (
    RDS_CA_BUNDLE,
    RDS_CA_BUNDLE_SHA256,
    Database,
    Row,
)
from coursefit_platform.db.migrate import load_migrations, run_migrations
from coursefit_platform.db.secrets import (
    DbCredentials,
    SecretsProvider,
    SecretStr,
    StaticCredentials,
)
from coursefit_platform.db.timeouts import (
    PLAN_CLEANUP_TIMEOUTS,
    REQUEST_TIMEOUTS,
    JobTimeouts,
)

__all__ = [
    "PLAN_CLEANUP_TIMEOUTS",
    "RDS_CA_BUNDLE",
    "RDS_CA_BUNDLE_SHA256",
    "REQUEST_TIMEOUTS",
    "Database",
    "DbCredentials",
    "JobTimeouts",
    "Row",
    "SecretStr",
    "SecretsProvider",
    "StaticCredentials",
    "load_migrations",
    "run_migrations",
]
