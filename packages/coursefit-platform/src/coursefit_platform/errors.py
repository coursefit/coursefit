"""Exceptions U1 raises (domain-entities.md, section 4).

Each maps to a U0 ``ErrorCode`` in ``error_boundary`` (BR-ERR-2). Messages here are for
code and tests only; the caller only ever sees the fixed message from the error mapping.
"""


class PlatformError(Exception):
    """Base for every exception U1 raises on purpose."""


class Unauthenticated(PlatformError):
    """Missing, malformed, unknown, or revoked key. The cause is never revealed (BR-AUTH-4)."""


class RateLimited(PlatformError):
    """A per-client limit or the failed-login threshold refused the request."""

    def __init__(self, bucket: str) -> None:
        super().__init__(bucket)
        self.bucket = bucket


class NotFound(PlatformError):
    """The thing doesn't exist, or belongs to another client (BR-OWN-2)."""


class PlanLimitReached(PlatformError):
    """The client already has the maximum number of plans (BR-PL-2)."""


class VersionConflict(PlatformError):
    """Another request saved the plan first (BR-PL-5)."""


class StoredPlanInvalid(PlatformError):
    """A stored plan no longer validates against the U0 model (BR-PL-8). Maps to internal."""
