"""Helpers for U7 tests: run the CLI in process and capture what it prints."""

import io
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from coursefit_admin.cli import main
from coursefit_admin.runner import Deps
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
