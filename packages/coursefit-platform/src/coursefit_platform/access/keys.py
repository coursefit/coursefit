"""API key format, generation, and hashing (BR-KEY-1 to BR-KEY-5; FD Q1).

A key is ``cfk_`` plus 32 random bytes in unpadded base64url. Only SHA-256 of the full key
string is stored: the key has 256 bits of entropy, so a fast hash is enough (SECURITY-12's
adaptive-hashing rule is for low-entropy passwords).
"""

import base64
import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from coursefit_contracts import ClientId
from coursefit_platform.db.secrets import SecretStr

KEY_PREFIX: Final = "cfk_"
KEY_PATTERN: Final = re.compile(r"^cfk_[A-Za-z0-9_-]{43}$")
_LABEL_FORBIDDEN: Final = re.compile(r"[\x00-\x1f\x7f]")
MAX_LABEL_LENGTH: Final = 64


def generate_key() -> str:
    """A new key from the operating system's random source."""
    raw = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    return KEY_PREFIX + raw


def is_well_formed(token: str | None) -> bool:
    return token is not None and KEY_PATTERN.fullmatch(token) is not None


def hash_key(key: str) -> bytes:
    """SHA-256 of the full key string (32 bytes)."""
    return hashlib.sha256(key.encode("ascii")).digest()


def clean_label(label: str) -> str:
    """Trimmed label of 1-64 characters with no control characters (BR-KEY-5)."""
    cleaned = label.strip()
    if not 1 <= len(cleaned) <= MAX_LABEL_LENGTH or _LABEL_FORBIDDEN.search(cleaned):
        raise ValueError("label must be 1-64 characters with no control characters")
    return cleaned


@dataclass(frozen=True)
class ClientInfo:
    """One client as ``list_clients`` shows it: never the key or its hash (U7 FD Q5)."""

    client_id: ClientId
    label: str
    created_at: datetime
    revoked_at: datetime | None


@dataclass(frozen=True)
class IssuedKey:
    """Returned once by ``issue_key``. The key is masked in ``repr`` and ``str`` (BR-KEY-3)."""

    client_id: ClientId
    api_key: SecretStr
    label: str
    created_at: datetime
