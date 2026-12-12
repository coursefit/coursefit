"""Helpers shared by the U1 tests (Code Generation Step 8.2).

Hypothesis settings for database-backed properties (U1-NFR-Q3): 25 examples in the ``dev``
profile and 50 in ``ci``; P2c uses 10 because each example opens concurrent sessions.
Seeds are printed and replayed as configured in the root ``conftest.py``.
"""

import asyncio
import io
import json
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from hypothesis import HealthCheck, settings

from coursefit_platform.observability.logs import configure_logging

_CI = os.environ.get("HYPOTHESIS_PROFILE", "dev") == "ci"

DB_SETTINGS = settings(
    max_examples=50 if _CI else 25,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
"""For properties that touch Postgres."""

P2C_SETTINGS = settings(
    max_examples=10,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
"""For P2c, which opens up to 15 concurrent sessions per example."""


async def avoid_window_edge(seconds: int = 60, margin: float = 8.0) -> None:
    """Wait if fewer than ``margin`` seconds remain in the current UTC window.

    Rate-limit and failed-login tests count within one window; crossing into the next
    mid-test would split the counts.
    """
    now = datetime.now(UTC)
    into = (now.minute * 60 + now.second + now.microsecond / 1e6) % seconds
    if seconds - into < margin:
        await asyncio.sleep(seconds - into + 0.5)


class CapturedLogs:
    """Log lines written through ``configure_logging`` during a test, parsed as JSON."""

    def __init__(self, stream: io.StringIO) -> None:
        self._stream = stream

    @property
    def text(self) -> str:
        return self._stream.getvalue()

    @property
    def lines(self) -> list[dict[str, Any]]:
        return [json.loads(line) for line in self.text.splitlines() if line]

    def events(self) -> list[str]:
        return [str(line.get("event")) for line in self.lines]


@contextmanager
def captured_logs(level: int = logging.DEBUG) -> Iterator[CapturedLogs]:
    """Install the production log handler on a string buffer; restore the root afterwards."""
    root = logging.getLogger()
    saved_handlers, saved_level = list(root.handlers), root.level
    stream = io.StringIO()
    configure_logging(level, stream)
    try:
        yield CapturedLogs(stream)
    finally:
        for handler in list(root.handlers):
            root.removeHandler(handler)
        for handler in saved_handlers:
            root.addHandler(handler)
        root.setLevel(saved_level)
