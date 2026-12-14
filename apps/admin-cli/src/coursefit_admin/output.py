"""The only place U7 writes to the terminal (BR-U7-OUT-1; ruff T20 bans ``print``).

stdout carries the command's result and nothing else, so it can be piped (for example
``keys issue | pbcopy``). Notes, warnings and errors go to stderr.
"""

from typing import TextIO

from coursefit_admin.errors import AdminError


class Output:
    def __init__(self, stdout: TextIO, stderr: TextIO) -> None:
        self.stdout = stdout
        self.stderr = stderr

    def result(self, line: str = "") -> None:
        """One line of the command's result, on stdout."""
        self.stdout.write(line + "\n")
        self.stdout.flush()

    def note(self, line: str) -> None:
        """One line for the operator, on stderr (not part of the result)."""
        self.stderr.write(line + "\n")
        self.stderr.flush()

    def warn(self, line: str) -> None:
        self.note(f"warning: {line}")

    def error(self, error: AdminError) -> None:
        self.note(error.line())
