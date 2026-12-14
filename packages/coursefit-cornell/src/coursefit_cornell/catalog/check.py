"""BR-C4-LD-9: each program offers 2 to 3 verified rules (the demo set).

This is the one implementation of LD-9 (U7 FD Q6). U7's ``catalog check`` and the C4
rule-file test both call ``check_rule_file``. It lives in C4 because a package can't
import an app. Loading (``load_rule_file``) already enforces every other rule, including a
verified rule's verification record (LD-6) and its ``source_url`` under the program page.
"""

from collections import Counter
from typing import Final, Literal

from coursefit_cornell.catalog.models import CatalogModel, ProgramId, RuleFile

MIN_VERIFIED_PER_PROGRAM: Final = 2
MAX_VERIFIED_PER_PROGRAM: Final = 3

ProgramProblem = Literal["too_few_verified", "too_many_verified"]


class ProgramCheck(CatalogModel):
    program: ProgramId
    verified: int
    unverified: int
    problem: ProgramProblem | None = None


class RuleFileCheck(CatalogModel):
    """Per-program counts, in program ID order; ``ok`` when no program has a problem."""

    programs: tuple[ProgramCheck, ...]

    @property
    def ok(self) -> bool:
        return all(program.problem is None for program in self.programs)


def check_rule_file(rule_file: RuleFile) -> RuleFileCheck:
    verified = Counter(rule.program for rule in rule_file.rules if rule.status == "verified")
    total = Counter(rule.program for rule in rule_file.rules)
    checks: list[ProgramCheck] = []
    for program in sorted(rule_file.programs, key=lambda listed: listed.id):
        count = verified[program.id]
        problem: ProgramProblem | None = None
        if count < MIN_VERIFIED_PER_PROGRAM:
            problem = "too_few_verified"
        elif count > MAX_VERIFIED_PER_PROGRAM:
            problem = "too_many_verified"
        checks.append(
            ProgramCheck(
                program=program.id,
                verified=count,
                unverified=total[program.id] - count,
                problem=problem,
            )
        )
    return RuleFileCheck(programs=tuple(checks))
