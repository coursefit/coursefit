"""CI guard: the committed ``rules/2026-27.yaml`` must load (CG Step 16; NFR Design Q6).

Checks BR-C4-LD-1 to LD-10 on the real file, so a bad edit fails the PR before U7's
``catalog check`` exists. LD-9 (2 to 3 verified rules per program) was added by the
verification PR (Code Generation Question 1 A).
"""

from collections import Counter

import pytest
from c4_support import RULES_FILE

from coursefit_cornell.catalog import FileRuleCatalog, check_rule_file
from coursefit_cornell.catalog.loader import MAX_FILE_BYTES, load_rule_file
from coursefit_cornell.catalog.models import page_url
from coursefit_cornell.catalog.writer import dump_rule_file


@pytest.fixture(scope="module")
def data() -> bytes:
    return RULES_FILE.read_bytes()


def test_ld1_ld8_file_loads_strictly(data: bytes) -> None:
    """LD-1 and LD-8: size cap, strict YAML, full model validation, no RuleFileError."""
    assert len(data) <= MAX_FILE_BYTES
    rule_file = load_rule_file(RULES_FILE)
    assert rule_file.catalog_year == "2026-27"
    assert {p.id for p in rule_file.programs} == {"is-ba", "business-minor"}
    FileRuleCatalog.from_file(RULES_FILE)  # the service would start


def test_ld2_uniqueness() -> None:
    rules = load_rule_file(RULES_FILE).rules
    assert not [i for i, n in Counter(r.id for r in rules).items() if n > 1]
    assert not [
        h for h, n in Counter((r.program, r.source_heading) for r in rules).items() if n > 1
    ]
    for rule in rules:
        assert len({e.key for e in rule.courses}) == len(rule.courses)
        assert rule.id.startswith(rule.program + ".")


def test_ld4_urls_belong_to_their_program() -> None:
    rule_file = load_rule_file(RULES_FILE)
    pages = {p.id: p.source_url for p in rule_file.programs}
    for rule in rule_file.rules:
        assert page_url(rule.source_url).startswith(pages[rule.program])


def test_ld6_ld7_ld10_verified_rules_are_complete() -> None:
    for rule in load_rule_file(RULES_FILE).rules:
        assert (rule.status == "verified") == (rule.verification is not None)
        if rule.status == "verified":
            assert rule.courses and not rule.unmapped_notes
        listed = {e.key for e in rule.courses}
        assert {c.key for c in rule.review.entry_conditions} <= listed
        assert set(rule.review.own_listing_only) <= listed


def test_file_is_canonical(data: bytes) -> None:
    """Hand edits must keep the writer's exact form, so rescrapes give clean diffs (SC-6)."""
    assert dump_rule_file(load_rule_file(RULES_FILE)).encode("utf-8") == data


def test_no_interactive_technologies_rule_is_verified() -> None:
    """Known limitation: its bulleted 'Required Course' (CS 2110) isn't scraped (Step 10 review)."""
    for rule in load_rule_file(RULES_FILE).rules:
        if rule.id.startswith("is-ba.interactive-technologies"):
            assert rule.status != "verified"


def test_ld9_each_program_has_two_to_three_verified_rules() -> None:
    """BR-C4-LD-9: every program offers 2 to 3 verified rules (the demo shortlist).

    Calls ``check_rule_file``, the one LD-9 implementation U7's ``catalog check`` also uses.
    """
    result = check_rule_file(load_rule_file(RULES_FILE))
    assert result.ok, result
    assert {p.program for p in result.programs} == {"is-ba", "business-minor"}
