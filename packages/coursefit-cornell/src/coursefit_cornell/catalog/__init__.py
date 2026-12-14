"""C4 Catalog Rules: verified requirement rules, matching, and the offline scraper.

Runtime (U4, U5, U6): ``FileRuleCatalog`` implements ``RuleCatalog``
(``list_supported``, ``get``, ``eligible_course_ids``, ``match``). U6 builds it once
per instance with ``FileRuleCatalog.from_file`` (fail closed on a bad file).

Offline (U7): ``load_rule_file``, ``dump_rule_file``, ``check_rule_file`` (BR-C4-LD-9), and the
scraper in ``coursefit_cornell.catalog.scraper``.
"""

from coursefit_cornell.catalog.catalog import (
    DEFAULT_PROGRAM_NAMES,
    SUPPORTED_CATALOG_YEAR,
    FileRuleCatalog,
    RuleCatalog,
)
from coursefit_cornell.catalog.check import ProgramCheck, RuleFileCheck, check_rule_file
from coursefit_cornell.catalog.conditions import ConditionKind, LetterGrade
from coursefit_cornell.catalog.errors import (
    CatalogError,
    CatalogYearMismatchError,
    NotACatalogPageError,
    RuleFileError,
    ScrapeConflictError,
)
from coursefit_cornell.catalog.loader import MAX_FILE_BYTES, load_rule_file
from coursefit_cornell.catalog.models import (
    CourseEntry,
    Program,
    ProgramId,
    RequirementRule,
    Review,
    ReviewCondition,
    ReviewEntryCondition,
    RuleCondition,
    RuleFile,
    RuleMatch,
    RuleStatus,
    Verification,
)
from coursefit_cornell.catalog.writer import dump_rule_file

__all__ = [
    "DEFAULT_PROGRAM_NAMES",
    "MAX_FILE_BYTES",
    "SUPPORTED_CATALOG_YEAR",
    "CatalogError",
    "CatalogYearMismatchError",
    "ConditionKind",
    "CourseEntry",
    "FileRuleCatalog",
    "LetterGrade",
    "NotACatalogPageError",
    "Program",
    "ProgramCheck",
    "ProgramId",
    "RequirementRule",
    "Review",
    "ReviewCondition",
    "ReviewEntryCondition",
    "RuleCatalog",
    "RuleCondition",
    "RuleFile",
    "RuleFileCheck",
    "RuleFileError",
    "RuleMatch",
    "RuleStatus",
    "ScrapeConflictError",
    "Verification",
    "check_rule_file",
    "dump_rule_file",
    "load_rule_file",
]
