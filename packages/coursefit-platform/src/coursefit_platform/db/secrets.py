"""Reading database credentials from Secrets Manager (NFR Design Q6, Q7; U1-NFR-S5).

The secret is read once per instance and kept in memory. It is read again only when a
connect fails authentication (a rotated password). The password is held in a masked type,
so it can't appear in ``repr``, logs, or exception text.
"""

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol


class SecretStr:
    """A string that never shows itself in ``repr`` or ``str``."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def get_secret_value(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return "SecretStr('**********')"

    __str__ = __repr__

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SecretStr) and other._value == self._value

    def __hash__(self) -> int:
        return hash(self._value)


@dataclass(frozen=True)
class DbCredentials:
    """The standard RDS secret format: host, port, dbname, username, password."""

    host: str
    port: int
    dbname: str
    username: str
    password: SecretStr = field(repr=False)

    @classmethod
    def from_secret_string(cls, secret: str) -> "DbCredentials":
        data: dict[str, Any] = json.loads(secret)
        try:
            return cls(
                host=str(data["host"]),
                port=int(data.get("port", 5432)),
                dbname=str(data.get("dbname", "coursefit")),
                username=str(data["username"]),
                password=SecretStr(str(data["password"])),
            )
        except (KeyError, TypeError, ValueError):
            raise ValueError("database secret is missing a required key") from None


class CredentialSource(Protocol):
    async def get(self, *, force_refresh: bool = False) -> DbCredentials: ...


class SecretsProvider:
    """Reads one Secrets Manager secret with boto3, caching it for the instance's lifetime."""

    def __init__(self, secret_arn: str, region: str | None = None) -> None:
        self._secret_arn = secret_arn
        self._region = region
        self._client: Any = None
        self._cached: DbCredentials | None = None

    async def get(self, *, force_refresh: bool = False) -> DbCredentials:
        if self._cached is None or force_refresh:
            self._cached = DbCredentials.from_secret_string(await asyncio.to_thread(self._read))
        return self._cached

    def _read(self) -> str:
        if self._client is None:
            import boto3  # imported lazily so tests and tools that never connect don't need it

            self._client = boto3.client("secretsmanager", region_name=self._region)
        response = self._client.get_secret_value(SecretId=self._secret_arn)
        secret = response.get("SecretString")
        if not isinstance(secret, str):
            raise ValueError("database secret has no SecretString")
        return secret


class StaticCredentials:
    """Fixed credentials, for tests and local runs. ``rotate`` simulates a password change."""

    def __init__(self, credentials: DbCredentials) -> None:
        self._current = credentials
        self.reads = 0
        self.on_refresh: Callable[[], DbCredentials] | None = None

    async def get(self, *, force_refresh: bool = False) -> DbCredentials:
        self.reads += 1
        if force_refresh and self.on_refresh is not None:
            self._current = self.on_refresh()
        return self._current
