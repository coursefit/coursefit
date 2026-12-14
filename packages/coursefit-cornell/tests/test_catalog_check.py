"""BR-C4-LD-9 as ``check_rule_file`` (U7 FD Q6): counts and problem codes per program."""

import pytest
from c4_support import RULES_FILE

from coursefit_cornell.catalog import RuleFile, check_rule_file, load_rule_file


def _with_verified(counts: dict[str, int]) -> RuleFile:
    """The real file with each program's verified rules trimmed or extended to ``counts``."""
    real = load_rule_file(RULES_FILE)
    rules = []
    kept = {program: 0 for program in counts}
    for rule in real.rules:
        if rule.status == "verified":
            if kept[rule.program] < counts[rule.program]:
                kept[rule.program] += 1
                rules.append(rule)
            else:
                rules.append(rule.model_copy(update={"status": "unverified", "verification": None}))
        else:
            rules.append(rule)
    for program, wanted in counts.items():
        # promote verifiable unverified rules (a course list, no unmapped notes) if more are wanted
        for i, rule in enumerate(rules):
            if kept[program] >= wanted:
                break
            if (
                rule.program == program
                and rule.status == "unverified"
                and rule.courses
                and not rule.unmapped_notes
            ):
                verification = next(
                    r.verification for r in real.rules if r.verification is not None
                )
                rules[i] = rule.model_copy(
                    update={"status": "verified", "verification": verification}
                )
                kept[program] += 1
        assert kept[program] == wanted, (program, kept[program])
    return RuleFile.model_validate({**real.model_dump(), "rules": [r.model_dump() for r in rules]})


@pytest.mark.parametrize(
    ("verified", "problem"),
    [
        (0, "too_few_verified"),
        (1, "too_few_verified"),
        (2, None),
        (3, None),
        (4, "too_many_verified"),
    ],
)
def test_counts_and_problem(verified: int, problem: str | None) -> None:
    result = check_rule_file(_with_verified({"is-ba": verified, "business-minor": 3}))
    by_program = {p.program: p for p in result.programs}
    assert by_program["is-ba"].verified == verified
    assert by_program["is-ba"].problem == problem
    assert by_program["business-minor"].problem is None
    assert result.ok is (problem is None)


def test_real_file_counts() -> None:
    result = check_rule_file(load_rule_file(RULES_FILE))
    assert [(p.program, p.verified, p.unverified) for p in result.programs] == [
        ("business-minor", 3, 3),
        ("is-ba", 3, 26),
    ]
    assert result.ok


def test_program_without_rules_is_too_few() -> None:
    real = load_rule_file(RULES_FILE)
    empty = RuleFile.model_validate({**real.model_dump(), "rules": []})
    result = check_rule_file(empty)
    assert [p.problem for p in result.programs] == ["too_few_verified", "too_few_verified"]
    assert not result.ok
