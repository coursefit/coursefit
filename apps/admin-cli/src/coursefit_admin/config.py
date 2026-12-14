"""Run mode from the environment (FD domain-entities §2; BR-U7-CF-1 to CF-6).

Only commands that need the database read it. Local mode is implemented here (Code
Generation Step 4); AWS mode is added in Step 13. No command-line option ever takes a
host, user, password or function name, so none of them reaches shell history.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final, Literal

from coursefit_admin.errors import AdminError
from coursefit_platform.db.secrets import DbCredentials, SecretStr

HOST: Final = "COURSEFIT_DB_HOST"
PORT: Final = "COURSEFIT_DB_PORT"
NAME: Final = "COURSEFIT_DB_NAME"
USER: Final = "COURSEFIT_DB_USER"
PASSWORD: Final = "COURSEFIT_DB_PASSWORD"  # noqa: S105 - a variable name, not a password
LOCAL_REQUIRED: Final = (HOST, USER, PASSWORD)
LOOPBACK: Final = frozenset({"localhost", "127.0.0.1", "::1"})


@dataclass(frozen=True)
class LocalMode:
    host: str
    port: int
    dbname: str
    user: str
    password: SecretStr = field(repr=False)

    @property
    def sslmode(self) -> Literal["verify-full", "disable"]:
        """Unencrypted only on this machine (BR-U7-CF-3)."""
        return "disable" if self.host in LOOPBACK else "verify-full"

    def credentials(self) -> DbCredentials:
        return DbCredentials(
            host=self.host,
            port=self.port,
            dbname=self.dbname,
            username=self.user,
            password=self.password,
        )


def _value(env: Mapping[str, str], name: str) -> str:
    return env.get(name, "").strip()


def local_mode(env: Mapping[str, str]) -> LocalMode:
    """Local mode, or ``not_configured`` naming the missing variables (never values)."""
    missing = [name for name in LOCAL_REQUIRED if not _value(env, name)]
    if missing:
        raise AdminError("not_configured", "set " + ", ".join(missing))
    port_text = _value(env, PORT) or "5432"
    if not port_text.isdigit() or not 1 <= int(port_text) <= 65535:
        raise AdminError("not_configured", f"{PORT} must be a port number")
    return LocalMode(
        host=_value(env, HOST),
        port=int(port_text),
        dbname=_value(env, NAME) or "coursefit",
        user=_value(env, USER),
        password=SecretStr(env[PASSWORD]),
    )
