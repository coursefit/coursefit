"""Configuration read once from the environment (logical-components.md, PlatformSettings)."""

import os
from collections.abc import Mapping
from dataclasses import dataclass


class SettingsError(Exception):
    """A required environment variable is missing. Names the variable, never a value."""


@dataclass(frozen=True)
class PlatformSettings:
    """Where to find the database secret.

    ``db_secret_arn`` is the app role's secret (MCP and job Lambdas). The migrate Lambda
    sets ``migrator_secret_arn`` instead and connects as ``coursefit_migrator``.
    """

    db_secret_arn: str
    aws_region: str | None = None
    migrator: bool = False

    @classmethod
    def from_env(
        cls, *, migrator: bool = False, env: Mapping[str, str] | None = None
    ) -> "PlatformSettings":
        source = os.environ if env is None else env
        name = "COURSEFIT_MIGRATOR_SECRET_ARN" if migrator else "COURSEFIT_DB_SECRET_ARN"
        arn = source.get(name, "").strip()
        if not arn:
            raise SettingsError(f"missing required environment variable {name}")
        region = source.get("AWS_REGION") or source.get("AWS_DEFAULT_REGION") or None
        return cls(db_secret_arn=arn, aws_region=region, migrator=migrator)
