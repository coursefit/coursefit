"""Helpers for U7 tests: run the CLI in process and capture what it prints."""

import io
import json
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from coursefit_admin.cli import main
from coursefit_admin.deps import Deps
from coursefit_platform.observability import configure_metrics


@dataclass(frozen=True)
class CliResult:
    code: int
    stdout: str
    stderr: str

    @property
    def stdout_lines(self) -> list[str]:
        return self.stdout.splitlines()

    @property
    def stderr_lines(self) -> list[str]:
        return self.stderr.splitlines()


def run_cli(
    argv: Sequence[str], *, env: Mapping[str, str] | None = None, deps: Deps | None = None
) -> CliResult:
    """Run ``coursefit-admin`` with ``argv``; restore the root logger afterwards.

    The CLI installs U1's log handler on the root logger, which would otherwise outlive
    the test (and pytest's own capture handlers).
    """
    root = logging.getLogger()
    saved_handlers, saved_level = list(root.handlers), root.level
    stdout, stderr = io.StringIO(), io.StringIO()
    try:
        code = main(list(argv), env=dict(env or {}), stdout=stdout, stderr=stderr, deps=deps)
    finally:
        configure_metrics()  # back to the default, so other tests see metrics on stdout
        for handler in list(root.handlers):
            root.removeHandler(handler)
        for handler in saved_handlers:
            root.addHandler(handler)
        root.setLevel(saved_level)
    return CliResult(code=code, stdout=stdout.getvalue(), stderr=stderr.getvalue())


# ------------------------------------------------------------------ roster fixtures (read-only)
REPO = Path(__file__).resolve().parents[3]
ROSTER_FIXTURES = REPO / "packages/coursefit-cornell/tests/fixtures/roster"


def search_response(subject: str) -> dict[str, Any]:
    """C5's committed SP27 search envelope for ``subject`` (public data), or an empty one."""
    path = ROSTER_FIXTURES / f"search_SP27_{subject}.json"
    if not path.exists():
        return {"status": "success", "data": {"classes": []}, "message": None}
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


class FakeClock:
    """A monotonic clock and sleeper that never really waits."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds
