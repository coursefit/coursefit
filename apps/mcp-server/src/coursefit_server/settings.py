"""Server configuration (U6 NFR Design P7; logical-components.md, ServerSettings).

- **Lambda:** non-secret settings come from environment variables; the OpenRouter key is read
  from Secrets Manager by ARN (Q2: a plain string or ``{"api_key": "..."}``). The database
  secret is U1's (``PlatformSettings.from_env``).
- **Local mode:** a database URL and the OpenRouter key come from the developer's own
  environment (NFR-2.3 as amended). They are never set on AWS.

Every failure names the variable, never its value.
"""

import asyncio
import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final
from urllib.parse import unquote, urlsplit

from coursefit_platform.db.secrets import DbCredentials, SecretStr
from coursefit_platform.settings import SettingsError

OPENROUTER_SECRET_ARN: Final = "COURSEFIT_OPENROUTER_SECRET_ARN"  # noqa: S105 - a variable name
PRIMARY_MODEL: Final = "COURSEFIT_PRIMARY_MODEL"
FALLBACK_MODEL: Final = "COURSEFIT_FALLBACK_MODEL"
RULES_PATH: Final = "COURSEFIT_RULES_PATH"
LOCAL_DATABASE_URL: Final = "COURSEFIT_LOCAL_DATABASE_URL"
LOCAL_API_KEY: Final = "OPENROUTER_API_KEY"

DEFAULT_RULES_PATH: Final = Path("rules/2026-27.yaml")
LOCAL_DEFAULT_MODEL: Final = "google/gemini-3.1-flash-lite"
"""The demo model U8's benchmark selected. Lambda always sets ``COURSEFIT_PRIMARY_MODEL``."""


def _value(env: Mapping[str, str], name: str) -> str:
    return env.get(name, "").strip()


def _required(env: Mapping[str, str], name: str) -> str:
    value = _value(env, name)
    if not value:
        raise SettingsError(f"missing required environment variable {name}")
    return value


def parse_openrouter_secret(text: str, *, source: str = OPENROUTER_SECRET_ARN) -> SecretStr:
    """A plain key, or JSON ``{"api_key": "..."}`` (U6 CG Q2). Errors name ``source`` only."""
    raw = text.strip()
    if raw.startswith("{"):
        try:
            data: Any = json.loads(raw)
        except ValueError:
            raise SettingsError(f"{source} is not a key or valid JSON") from None
        key = data.get("api_key") if isinstance(data, dict) else None
        raw = key.strip() if isinstance(key, str) else ""
    if not raw or not raw.isascii() or any(c.isspace() for c in raw):
        raise SettingsError(f"{source} does not hold a usable OpenRouter key")
    return SecretStr(raw)


@dataclass(frozen=True)
class ModelSettings:
    primary_model: str
    fallback_model: str | None  # Q3: none unless set
    rules_path: Path


@dataclass(frozen=True)
class ServerSettings:
    """The MCP Lambda's settings (logical-components.md §3)."""

    openrouter_secret_arn: str
    models: ModelSettings
    aws_region: str | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "ServerSettings":
        source = os.environ if env is None else env
        return cls(
            openrouter_secret_arn=_required(source, OPENROUTER_SECRET_ARN),
            models=ModelSettings(
                primary_model=_required(source, PRIMARY_MODEL),
                fallback_model=_value(source, FALLBACK_MODEL) or None,
                rules_path=Path(_value(source, RULES_PATH) or DEFAULT_RULES_PATH),
            ),
            aws_region=source.get("AWS_REGION") or source.get("AWS_DEFAULT_REGION") or None,
        )

    async def read_openrouter_key(self) -> SecretStr:
        """Read the key once per instance, off the event loop."""
        return await asyncio.to_thread(self._read_key)

    def _read_key(self) -> SecretStr:
        import boto3

        client = boto3.client("secretsmanager", region_name=self.aws_region)
        try:
            response = client.get_secret_value(SecretId=self.openrouter_secret_arn)
        except Exception:
            raise SettingsError(f"could not read {OPENROUTER_SECRET_ARN}") from None
        return parse_openrouter_secret(str(response.get("SecretString", "")))


def parse_database_url(url: str) -> DbCredentials:
    """``postgresql://user:password@host:port/dbname`` to U1 credentials."""
    parts = urlsplit(url)
    if parts.scheme not in ("postgres", "postgresql") or not parts.hostname or not parts.username:
        raise SettingsError(f"{LOCAL_DATABASE_URL} must be postgresql://user:password@host/db")
    try:
        port = parts.port or 5432
    except ValueError:
        raise SettingsError(f"{LOCAL_DATABASE_URL} has an invalid port") from None
    return DbCredentials(
        host=parts.hostname,
        port=port,
        dbname=parts.path.lstrip("/") or "coursefit",
        username=unquote(parts.username),
        password=SecretStr(unquote(parts.password or "")),
    )


@dataclass(frozen=True)
class LocalSettings:
    """``coursefit-server local`` (NFR Design P7, Q5)."""

    database: DbCredentials = field(repr=False)
    api_key: SecretStr = field(repr=False)
    models: ModelSettings
    host: str = "127.0.0.1"
    port: int = 8000

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None, *, port: int = 8000) -> "LocalSettings":
        source = os.environ if env is None else env
        return cls(
            database=parse_database_url(_required(source, LOCAL_DATABASE_URL)),
            api_key=parse_openrouter_secret(_required(source, LOCAL_API_KEY), source=LOCAL_API_KEY),
            models=ModelSettings(
                primary_model=_value(source, PRIMARY_MODEL) or LOCAL_DEFAULT_MODEL,
                fallback_model=_value(source, FALLBACK_MODEL) or None,
                rules_path=Path(_value(source, RULES_PATH) or DEFAULT_RULES_PATH),
            ),
            port=port,
        )
