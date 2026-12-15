"""Error codes and exit codes shared by every command (FD domain-entities §6, §7).

A command reports a failure by raising ``AdminError(code, message)``. The runner prints
``error: <code>: <message>`` on stderr and exits with the code's status. Messages hold
only what §7 allows: argument and variable names, paths the operator typed, the client
ID the operator typed, and C4/C5/AWS reason codes. Never a value from a library.
"""

from enum import IntEnum
from typing import Final


class Exit(IntEnum):
    OK = 0
    FAILED = 1
    USAGE = 2
    CONFIG = 3
    ALREADY_RUNNING = 4
    INTERRUPTED = 130


ERROR_EXITS: Final[dict[str, Exit]] = {
    # usage (2)
    "usage": Exit.USAGE,
    "invalid_label": Exit.USAGE,
    "html_must_be_a_saved_file": Exit.USAGE,
    "invalid_input": Exit.USAGE,  # the admin handler refused the event (NFR S3)
    # configuration or environment (3)
    "not_configured": Exit.CONFIG,
    "mode_conflict": Exit.CONFIG,
    "db_unavailable": Exit.CONFIG,
    "file_not_found": Exit.CONFIG,
    "file_unreadable": Exit.CONFIG,
    "roster_unavailable": Exit.CONFIG,
    "aws_unavailable": Exit.CONFIG,
    "aws_access_denied": Exit.CONFIG,
    "admin_unavailable": Exit.CONFIG,
    # the operation ran and failed (1)
    "not_found": Exit.FAILED,
    "rule_file_invalid": Exit.FAILED,
    "not_a_catalog_page": Exit.FAILED,
    "catalog_year_mismatch": Exit.FAILED,
    "scrape_conflict": Exit.FAILED,
    "internal": Exit.FAILED,
    # other
    "already_running": Exit.ALREADY_RUNNING,
    "interrupted": Exit.INTERRUPTED,
}


class AdminError(Exception):
    """A failure with a fixed code and a safe message."""

    def __init__(self, code: str, message: str = "") -> None:
        if code not in ERROR_EXITS:
            raise ValueError(f"unknown admin error code {code!r}")
        super().__init__(code)
        self.code = code
        self.message = message

    @property
    def exit(self) -> Exit:
        return ERROR_EXITS[self.code]

    def line(self) -> str:
        return f"error: {self.code}: {self.message}" if self.message else f"error: {self.code}"
