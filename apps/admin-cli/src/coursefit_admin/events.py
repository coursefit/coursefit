"""The admin Lambda's event and response (NFR A1, S3, S4; FD domain-entities §2).

Both sides of the invoke use these models: the CLI builds an ``AdminEvent`` and parses the
``AdminResponse``; the handler parses the event and builds the response. Every model forbids
unknown fields, so a mismatched CLI and Lambda fail closed instead of guessing.

The issued key is a pydantic ``SecretStr``: it is masked in ``repr``, ``str`` and a plain
``model_dump()``, and shown only when the response is serialized to JSON for the invoke
(NFR S1: the key exists in the Lambda's memory, the response, and the CLI's stdout).
"""

import re
from typing import Annotated, Final, Literal, Self, cast
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    TypeAdapter,
    field_serializer,
    field_validator,
    model_validator,
)

from coursefit_platform.access.keys import KEY_PATTERN, ClientInfo, IssuedKey, clean_label
from coursefit_platform.db.secrets import SecretStr as PlatformSecretStr

ISSUE: Final = "keys.issue"
REVOKE: Final = "keys.revoke"
LIST: Final = "keys.list"

# Error codes and messages from the handler: the FD §7 alphabet only, short, one line.
_CODE = re.compile(r"^[a-z][a-z_]{0,39}$")
_MESSAGE_FORBIDDEN = re.compile(r"[\x00-\x1f\x7f]")
MAX_MESSAGE_LENGTH: Final = 200


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ------------------------------------------------------------------ events (CLI -> Lambda)
class IssueEvent(_Model):
    command: Literal["keys.issue"]
    label: str

    @field_validator("label")
    @classmethod
    def _label(cls, value: str) -> str:
        """BR-U7-KEY-3, checked again in the handler (NFR S3)."""
        return clean_label(value)


class RevokeEvent(_Model):
    command: Literal["keys.revoke"]
    client_id: UUID


class ListEvent(_Model):
    command: Literal["keys.list"]


Event = IssueEvent | RevokeEvent | ListEvent
AdminEvent = Annotated[Event, Field(discriminator="command")]
# The cast only tells mypy what the discriminated union parses to.
ADMIN_EVENT: Final[TypeAdapter[Event]] = TypeAdapter(cast("type[Event]", AdminEvent))


# ------------------------------------------------------------------ results (Lambda -> CLI)
class IssuedResult(_Model):
    client_id: UUID
    label: str
    created_at: AwareDatetime
    api_key: SecretStr

    @field_validator("api_key")
    @classmethod
    def _well_formed(cls, value: SecretStr) -> SecretStr:
        if not KEY_PATTERN.fullmatch(value.get_secret_value()):
            raise ValueError("api_key is not a CourseFit key")
        return value

    @field_serializer("api_key", when_used="json")
    def _reveal(self, value: SecretStr) -> str:
        """Shown only in the invoke payload, which goes straight to the CLI."""
        return value.get_secret_value()

    @classmethod
    def from_issued(cls, issued: IssuedKey) -> Self:
        return cls(
            client_id=issued.client_id,
            label=issued.label,
            created_at=issued.created_at,
            api_key=SecretStr(issued.api_key.get_secret_value()),
        )

    def to_issued(self) -> IssuedKey:
        return IssuedKey(
            client_id=self.client_id,
            api_key=PlatformSecretStr(self.api_key.get_secret_value()),
            label=self.label,
            created_at=self.created_at,
        )


class RevokedResult(_Model):
    client_id: UUID


class ClientRow(_Model):
    """``ClientInfo`` on the wire: never the key or its hash (BR-U7-KEY-5)."""

    client_id: UUID
    label: str
    created_at: AwareDatetime
    revoked_at: AwareDatetime | None

    @classmethod
    def from_info(cls, info: ClientInfo) -> Self:
        return cls(
            client_id=info.client_id,
            label=info.label,
            created_at=info.created_at,
            revoked_at=info.revoked_at,
        )

    def to_info(self) -> ClientInfo:
        return ClientInfo(self.client_id, self.label, self.created_at, self.revoked_at)


class AdminFailure(_Model):
    code: str
    message: str = ""

    @field_validator("code")
    @classmethod
    def _code(cls, value: str) -> str:
        if not _CODE.fullmatch(value):
            raise ValueError("not an admin error code")
        return value

    @field_validator("message")
    @classmethod
    def _message(cls, value: str) -> str:
        if len(value) > MAX_MESSAGE_LENGTH or _MESSAGE_FORBIDDEN.search(value):
            raise ValueError("not a safe admin error message")
        return value


AdminResult = IssuedResult | RevokedResult | list[ClientRow]


class AdminResponse(_Model):
    """``{"ok": true, "result": ...}`` or ``{"ok": false, "error": {"code", "message"}}``."""

    ok: bool
    result: AdminResult | None = None
    error: AdminFailure | None = None

    @model_validator(mode="after")
    def _one_of(self) -> Self:
        if self.ok and (self.error is not None or self.result is None):
            raise ValueError("a successful response has a result and no error")
        if not self.ok and (self.error is None or self.result is not None):
            raise ValueError("a failed response has an error and no result")
        return self

    @classmethod
    def success(cls, result: AdminResult) -> Self:
        return cls(ok=True, result=result)

    @classmethod
    def failure(cls, code: str, message: str = "") -> Self:
        return cls(ok=False, error=AdminFailure(code=code, message=message))

    def payload(self) -> dict[str, object]:
        """The JSON-ready dict the Lambda returns (the key shown, per ``IssuedResult``)."""
        data: dict[str, object] = self.model_dump(mode="json")
        # Drop only the unused top-level half; a client's revoked_at stays null.
        return {key: value for key, value in data.items() if value is not None}
