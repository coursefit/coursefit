"""The runtime rule catalog (C4): verified rules only, immutable after construction.

U6 builds one ``FileRuleCatalog`` per Lambda instance at cold start, after
``configure_logging()`` and ``Platform.create``, and passes it to services
(NFR Design Q1, §1). A bad file raises ``RuleFileError`` and fails the init
(fail closed, FD Q9). Tests use ``FileRuleCatalog.from_rules``.
"""

from collections.abc import Iterable, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final, Protocol

from coursefit_contracts import Course, CourseKey, RequirementSummary
from coursefit_cornell.catalog._compiled import CompiledRule, compile_rule, match_rule
from coursefit_cornell.catalog.errors import RuleFileError
from coursefit_cornell.catalog.loader import load_rule_file_with_hash
from coursefit_cornell.catalog.models import ProgramId, RequirementRule, RuleMatch
from coursefit_platform.observability import get_logger

SUPPORTED_CATALOG_YEAR: Final = "2026-27"

DEFAULT_PROGRAM_NAMES: Final[Mapping[ProgramId, str]] = MappingProxyType(
    {"is-ba": "Information Science (BA)", "business-minor": "Business (Minor)"}
)
"""Display names for ``from_rules`` (the page titles); ``from_file`` uses the file's names."""

_log = get_logger("coursefit.catalog")


class RuleCatalog(Protocol):
    """C4's interface for U4 and U5 (component-methods.md, C4)."""

    def list_supported(self, catalog_year: str) -> list[RequirementSummary]: ...

    def get(self, requirement_id: str) -> RequirementRule | None: ...

    def eligible_course_ids(self, rule: RequirementRule) -> set[CourseKey]: ...

    def match(
        self, rule: RequirementRule, course: Course, overrides: Mapping[str, bool]
    ) -> RuleMatch: ...


class FileRuleCatalog:
    """Verified rules from one rule file, with a compiled index per rule (BR-C4-VF-1)."""

    __slots__ = ("_compiled", "_rules", "_summaries")

    def __init__(
        self, rules: Iterable[RequirementRule], program_names: Mapping[ProgramId, str]
    ) -> None:
        verified = [rule for rule in rules if rule.status == "verified"]
        self._rules: Mapping[str, RequirementRule] = MappingProxyType(
            {rule.id: rule for rule in verified}
        )
        self._compiled: Mapping[str, CompiledRule] = MappingProxyType(
            {rule.id: compile_rule(rule) for rule in verified}
        )
        summaries = [
            RequirementSummary.model_validate(
                {
                    "id": rule.id,
                    "program": program_names.get(rule.program, DEFAULT_PROGRAM_NAMES[rule.program]),
                    "category": rule.category,
                    "catalog_year": SUPPORTED_CATALOG_YEAR,
                    "source_url": rule.source_url,
                }
            )
            for rule in verified
        ]
        summaries.sort(key=lambda s: (s.program, s.category, s.id))
        self._summaries: tuple[RequirementSummary, ...] = tuple(summaries)

    # ------------------------------------------------------------ construction
    @classmethod
    def from_rules(cls, rules: Iterable[RequirementRule]) -> "FileRuleCatalog":
        """For tests: keeps verified rules, needs no file, logs nothing."""
        return cls(rules, DEFAULT_PROGRAM_NAMES)

    @classmethod
    def from_file(cls, path: Path) -> "FileRuleCatalog":
        """Load, validate (fail closed), keep verified rules, compile, and log (§1, §8)."""
        try:
            rule_file, digest = load_rule_file_with_hash(path)
        except RuleFileError as exc:
            _log.error("catalog_rule_file_invalid", exc=exc)
            raise
        names = {program.id: program.name for program in rule_file.programs}
        catalog = cls(rule_file.rules, names)
        statuses = [rule.status for rule in rule_file.rules]
        _log.info(
            "catalog_rules_loaded",
            verified_count=statuses.count("verified"),
            unverified_count=statuses.count("unverified"),
            removed_count=statuses.count("removed_from_source"),
            rules_sha256=digest,
        )
        return catalog

    # ------------------------------------------------------------ RuleCatalog
    def list_supported(self, catalog_year: str) -> list[RequirementSummary]:
        """Verified categories, sorted by program then category (BR-C4-VF-3)."""
        return list(self._summaries) if catalog_year == SUPPORTED_CATALOG_YEAR else []

    def get(self, requirement_id: str) -> RequirementRule | None:
        """The verified rule, or ``None`` if unknown or not verified (BR-C4-VF-2)."""
        return self._rules.get(requirement_id)

    def eligible_course_ids(self, rule: RequirementRule) -> set[CourseKey]:
        """The rule's listed course keys (BR-C4-MT-6). Cross-listings still go through ``match``."""
        return set(self._compiled_for(rule).keys)

    def match(
        self, rule: RequirementRule, course: Course, overrides: Mapping[str, bool]
    ) -> RuleMatch:
        """Whether ``course`` counts toward ``rule``, with assumptions (BR-C4-MT, AS)."""
        return match_rule(self._compiled_for(rule), course, overrides)

    def _compiled_for(self, rule: RequirementRule) -> CompiledRule:
        compiled = self._compiled.get(rule.id)
        if compiled is not None and compiled.rule is rule:
            return compiled
        return compile_rule(rule)  # a test-built or foreign rule: same result, not cached
