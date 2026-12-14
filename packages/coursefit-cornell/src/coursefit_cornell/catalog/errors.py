"""C4 exceptions (FD domain-entities §5).

Messages are built only from codes, field paths, and identifiers that C4 has
already validated. They never include a value from the rule file or the saved
page, because the Lambda runtime prints an init failure's message outside U1's
log filter (NFR Design Q4, nfr-design-patterns §5).
"""

import re

_CODE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_PATH = re.compile(r"^[a-z_][a-z0-9_.]{0,127}$")
_RULE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_YEAR = re.compile(r"^[0-9]{4}-[0-9]{2}$")


def _code(value: str) -> str:
    return value if _CODE.fullmatch(value) else "invalid_code"


def _rule_id(value: str | None) -> str | None:
    return value if value is not None and _RULE_ID.fullmatch(value) else None


class CatalogError(Exception):
    """Base class for C4 errors."""


class RuleFileError(CatalogError):
    """The rule file can't be read or fails validation (BR-C4-LD-1 to LD-10).

    The service doesn't start (FD Q9). ``error`` is a code such as
    ``duplicate_key`` or ``string_pattern_mismatch``; ``field`` is a dotted path
    such as ``rules.3.courses.0.key``; ``rule_id`` is set only if it is a valid ID.
    """

    def __init__(
        self,
        *,
        error: str,
        field: str = "file",
        rule_id: str | None = None,
        line: int | None = None,
        column: int | None = None,
    ) -> None:
        self.error = _code(error)
        self.field = field if _PATH.fullmatch(field) else "file"
        self.rule_id = _rule_id(rule_id)
        self.line = line
        self.column = column
        parts = ["rule file invalid:"]
        if self.rule_id is not None:
            parts.append(f"rule {self.rule_id},")
        parts.append(f"field {self.field}, error {self.error}")
        if line is not None and column is not None:
            parts[-1] += f", line {line}, column {column}"
        super().__init__(" ".join(parts))


class NotACatalogPageError(CatalogError):
    """The saved HTML has no Curriculum tab or no requirement lists (BR-C4-SC-1, SC-2)."""

    def __init__(self, reason: str) -> None:
        self.reason = _code(reason)
        super().__init__(f"not a catalog program page: {self.reason}")


class CatalogYearMismatchError(CatalogError):
    """The page's edition is missing or isn't the rule file's catalog year (BR-C4-SC-2)."""

    def __init__(self, *, expected: str, found: str | None) -> None:
        self.expected = expected if _YEAR.fullmatch(expected) else "invalid"
        self.found = found if found is not None and _YEAR.fullmatch(found) else None
        shown = self.found if self.found is not None else "missing"
        super().__init__(f"catalog year mismatch: expected {self.expected}, found {shown}")


class ScrapeConflictError(CatalogError):
    """Two candidates in one program would share an ID or a source heading (BR-C4-SC-4)."""

    def __init__(self, *, program: str, conflict: str, requirement_id: str | None = None) -> None:
        self.program = _code(program.replace("-", "_"))
        self.conflict = _code(conflict)
        self.requirement_id = _rule_id(requirement_id)
        detail = f", rule {self.requirement_id}" if self.requirement_id else ""
        super().__init__(f"scrape conflict in {self.program}: {self.conflict}{detail}")
