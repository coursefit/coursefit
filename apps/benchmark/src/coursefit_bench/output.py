"""The only place U8 writes to the terminal (ruff T20 bans ``print``).

stdout carries the command's result. Notes and errors go to stderr. Neither ever carries
message text from a run or a key value (NFR-U8-S1, S4); those go only to the report file.
"""

from typing import TextIO


class Output:
    def __init__(self, stdout: TextIO, stderr: TextIO) -> None:
        self.stdout = stdout
        self.stderr = stderr

    def result(self, line: str = "") -> None:
        self.stdout.write(line + "\n")
        self.stdout.flush()

    def note(self, line: str) -> None:
        self.stderr.write(line + "\n")
        self.stderr.flush()

    def error(self, line: str) -> None:
        self.note(f"error: {line}")
