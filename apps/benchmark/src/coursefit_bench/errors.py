"""Setup errors (domain-entities.md §5). Each one stops the benchmark before any model call.

Messages name the file and the field, never file content or a key value (BR-REP-4).
"""


class BenchSetupError(Exception):
    """A problem with the benchmark's inputs. The CLI exits with 2 (BR-REP-3)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ScenarioError(BenchSetupError):
    """A scenario file failed validation (BR-SCN-1 to 5)."""


class SnapshotError(BenchSetupError):
    """The roster snapshot file is missing, too large or not valid ``Course`` JSON."""
