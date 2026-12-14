"""Run mode from the environment (FD domain-entities §2; BR-U7-CF-1 to CF-6).

Only commands that need the database read it (BR-U7-CF-4). Exactly one mode may be set
(BR-U7-CF-2): AWS (the function variables) or local (the database variables). No
command-line option ever takes a host, user, password or function name, so none of them
reaches shell history (CF-1). The CLI never reads ``COURSEFIT_DB_SECRET_ARN`` (NFR A8).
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
ADMIN_FUNCTION: Final = "COURSEFIT_ADMIN_FUNCTION"
REFRESH_FUNCTION: Final = "COURSEFIT_REFRESH_FUNCTION"
AWS_VARIABLES: Final = (ADMIN_FUNCTION, REFRESH_FUNCTION)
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


@dataclass(frozen=True)
class AwsMode:
    """The function names (or ARNs) the CLI invokes; credentials come from the AWS chain."""

    admin_function: str | None
    refresh_function: str | None

    def admin(self) -> str:
        if not self.admin_function:
            raise AdminError("not_configured", f"set {ADMIN_FUNCTION}")
        return self.admin_function

    def refresh(self) -> str:
        if not self.refresh_function:
            raise AdminError("not_configured", f"set {REFRESH_FUNCTION}")
        return self.refresh_function


Need = Literal["admin", "refresh"]


def run_mode(env: Mapping[str, str], need: Need) -> LocalMode | AwsMode:
    """The one configured mode (BR-U7-CF-2), naming variables and never values.

    Either AWS variable selects AWS mode, so an operator who set only
    ``COURSEFIT_REFRESH_FUNCTION`` is told which variable ``keys`` needs, instead of being
    sent to local mode.
    """
    aws = [name for name in AWS_VARIABLES if _value(env, name)]
    local = [name for name in LOCAL_REQUIRED if _value(env, name)]
    if aws and local:
        raise AdminError(
            "mode_conflict",
            f"{', '.join(aws)} (AWS) and {', '.join(local)} (local) are both set; unset one mode",
        )
    if aws:
        mode = AwsMode(_value(env, ADMIN_FUNCTION) or None, _value(env, REFRESH_FUNCTION) or None)
        if need == "admin":
            mode.admin()  # raises not_configured if unset
        else:
            mode.refresh()
        return mode
    if not local:
        function = ADMIN_FUNCTION if need == "admin" else REFRESH_FUNCTION
        raise AdminError(
            "not_configured", f"set {function} (AWS) or {', '.join(LOCAL_REQUIRED)} (local)"
        )
    return local_mode(env)
