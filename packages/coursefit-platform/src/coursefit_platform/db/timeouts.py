"""Database timeouts per session profile (U1-NFR-T1 to T9; NFR Design section 3)."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Final

CONNECT_TIMEOUT_SECONDS: Final = 5
"""U1-NFR-T1, every session."""

CHECK_TIMEOUT_SECONDS: Final = 1.0
"""Client-side limit on the per-invocation ``SELECT 1`` (NFR Design Q2)."""

MIGRATION_STATEMENT_TIMEOUT: Final = "60s"
"""Each migration sets its own limit (U1-NFR-T6)."""


def _ms(value: timedelta) -> int:
    return int(value / timedelta(milliseconds=1))


@dataclass(frozen=True)
class JobTimeouts:
    """Explicit limits for one job transaction (U1-NFR-T7).

    Every value must be at least 1 ms. The statement and idle limits must be below the job
    Lambda's remaining time (``deadline``), so the database gives up before Lambda kills the job mid-transaction.
    Zero ("no limit") is refused.
    """

    statement: timedelta
    lock: timedelta
    idle_in_transaction: timedelta

    def __post_init__(self) -> None:
        for name in ("statement", "lock", "idle_in_transaction"):
            value = getattr(self, name)
            if not isinstance(value, timedelta) or _ms(value) < 1:
                raise ValueError(f"{name} timeout must be at least 1 ms")

    def check_deadline(self, deadline: timedelta) -> None:
        """Raise ``ValueError`` unless the statement and idle limits are below ``deadline``.

        The lock limit only bounds a wait inside a statement, so the statement limit covers it.
        """
        for name in ("statement", "idle_in_transaction"):
            if getattr(self, name) >= deadline:
                raise ValueError(f"{name} timeout must be below the job's remaining time")

    def as_settings(self) -> tuple[tuple[str, str], ...]:
        """``(setting, value)`` pairs for ``set_config(..., true)``."""
        return (
            ("statement_timeout", f"{_ms(self.statement)}ms"),
            ("lock_timeout", f"{_ms(self.lock)}ms"),
            ("idle_in_transaction_session_timeout", f"{_ms(self.idle_in_transaction)}ms"),
        )


REQUEST_TIMEOUTS: Final = JobTimeouts(
    statement=timedelta(seconds=2),
    lock=timedelta(seconds=1),
    idle_in_transaction=timedelta(seconds=5),
)
"""The request path's limits, set at connect (U1-NFR-T2) and as role defaults (T4)."""

PLAN_CLEANUP_TIMEOUTS: Final = JobTimeouts(
    statement=timedelta(seconds=30),
    lock=timedelta(seconds=5),
    idle_in_transaction=timedelta(seconds=30),
)
"""U1's own job (U1-NFR-T8)."""


def request_startup_options() -> str:
    """The libpq ``options`` string for the request profile. Built only from constants."""
    return " ".join(f"-c {name}={value}" for name, value in REQUEST_TIMEOUTS.as_settings())
