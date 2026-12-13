"""Property tests for every FD business-logic-model §4 property (PBT-02/03/04/05; CG Step 14).

Example counts and seeds come from the root conftest profiles (PBT-08, PBT-09).
"""

import re
from typing import Any

from c4_support import BUSINESS_MINOR_URL, PROPERTY_SETTINGS
from hypothesis import assume, given
from hypothesis import strategies as st

from coursefit_contracts import Course, CourseKey
from coursefit_cornell.catalog import FileRuleCatalog
from coursefit_cornell.catalog.errors import ScrapeConflictError
from coursefit_cornell.catalog.loader import parse_rule_file
from coursefit_cornell.catalog.models import ProgramId, RequirementRule, RuleFile
from coursefit_cornell.catalog.scraper import CandidateRule, merge_candidates, scrape_program
from coursefit_cornell.catalog.scraper.merge import MergeReport
from coursefit_cornell.catalog.scraper.run import PROGRAMS
from coursefit_cornell.catalog.writer import dump_rule_file
from coursefit_cornell.testing import strategies as cs

PROGRAM: ProgramId = "business-minor"
ASSUMPTION_KEY = re.compile(r"^[a-z][a-z0-9_]{0,63}$")  # U0 BR-PL-5


# ---------------------------------------------------------------- generators
def _candidate(
    heading: str,
    category: str,
    keys: list[CourseKey],
    source_hash: str,
    notes: tuple[str, ...] = (),
) -> CandidateRule:
    return CandidateRule.model_validate(
        {
            "program": PROGRAM,
            "catalog_year": "2026-27",
            "category": category,
            "source_heading": heading,
            "source_url": BUSINESS_MINOR_URL + "#curriculumtextcontainer",
            "source_hash": source_hash,
            "courses": [{"key": k} for k in keys],
            "unmapped_notes": list(notes),
        }
    )


def _other_hash(old: str) -> st.SearchStrategy[str]:
    return cs.source_hashes().filter(lambda h: h != old)


@st.composite
def merge_inputs(draw: st.DrawFn) -> tuple[RuleFile, list[CandidateRule]]:
    """A file plus candidates that keep, change, drop, or add categories of one program."""
    rule_file = draw(cs.rule_files())
    candidates: list[CandidateRule] = []
    for rule in rule_file.rules:
        if rule.program != PROGRAM:
            continue
        action = draw(st.sampled_from(["same", "changed", "dropped"]))
        if action == "dropped":
            continue
        keys = [e.key for e in rule.courses]
        source_hash = rule.source_hash
        notes = rule.unmapped_notes  # the same page gives the same notes
        if action == "changed":
            keys = draw(st.lists(st.sampled_from(keys), unique=True)) if keys else []
            keys += draw(st.lists(cs.course_keys(), max_size=2, unique=True))
            keys = list(dict.fromkeys(keys))
            source_hash = draw(_other_hash(rule.source_hash))
            dismissed = (
                draw(st.lists(st.sampled_from(rule.review.dismissed_notes), unique=True))
                if rule.review.dismissed_notes
                else []
            )
            notes = tuple(dict.fromkeys([*dismissed, "A new footnote."]))
        candidates.append(_candidate(rule.source_heading, rule.category, keys, source_hash, notes))
    headings = {c.source_heading for c in candidates}
    for category in draw(st.lists(cs.rule_texts(30), max_size=3, unique=True)):
        heading = "New | " + category
        if heading in headings:
            continue
        headings.add(heading)
        keys = draw(st.lists(cs.course_keys(), max_size=3, unique=True))
        candidates.append(_candidate(heading, category, keys, draw(cs.source_hashes())))
    if all(p.id != PROGRAM for p in rule_file.programs):
        programs = sorted((*rule_file.programs, PROGRAMS[PROGRAM]), key=lambda p: p.id)
        rule_file = rule_file.model_copy(update={"programs": tuple(programs)})
    return rule_file, candidates


def _merge(rule_file: RuleFile, candidates: list[CandidateRule]) -> tuple[RuleFile, MergeReport]:
    try:
        return merge_candidates(rule_file, PROGRAM, candidates)
    except ScrapeConflictError:
        assume(False)  # a generated new category collided with an existing ID
        raise


@st.composite
def rule_and_course(draw: st.DrawFn) -> tuple[RequirementRule, Course]:
    rule = draw(cs.requirement_rules(verified=True))
    return rule, draw(cs.courses_for_rule(rule))


# ---------------------------------------------------------------- PBT-02 round trip
@PROPERTY_SETTINGS
@given(cs.rule_files())
def test_round_trip(rule_file: RuleFile) -> None:
    text = dump_rule_file(rule_file)
    parsed = parse_rule_file(text.encode("utf-8"))
    assert parsed == rule_file
    assert dump_rule_file(parsed) == text


# ---------------------------------------------------------------- merge properties
@PROPERTY_SETTINGS
@given(merge_inputs())
def test_merge_is_idempotent(inputs: tuple[RuleFile, list[CandidateRule]]) -> None:
    once, _ = _merge(*inputs)
    twice, report = _merge(once, inputs[1])
    assert twice == once
    assert dump_rule_file(twice) == dump_rule_file(once)
    assert not report.added and not report.reset_to_unverified


@PROPERTY_SETTINGS
@given(merge_inputs(), st.randoms(use_true_random=False))
def test_merge_is_commutative(inputs: tuple[RuleFile, list[CandidateRule]], rnd: Any) -> None:
    rule_file, candidates = inputs
    shuffled = list(candidates)
    rnd.shuffle(shuffled)
    assert _merge(rule_file, candidates) == _merge(rule_file, shuffled)


@PROPERTY_SETTINGS
@given(merge_inputs())
def test_merge_safety(inputs: tuple[RuleFile, list[CandidateRule]]) -> None:
    before = {r.id: r for r in inputs[0].rules}
    merged, _ = _merge(*inputs)
    after = {r.id: r for r in merged.rules}
    assert set(before) <= set(after)
    for rule_id, rule in after.items():
        old = before.get(rule_id)
        if rule.status == "verified":
            assert old is not None and old.source_hash == rule.source_hash
    for rule_id, old in before.items():
        if old.program != PROGRAM:
            assert after[rule_id] == old


@PROPERTY_SETTINGS
@given(merge_inputs())
def test_review_preserved_except_reported_orphans(
    inputs: tuple[RuleFile, list[CandidateRule]],
) -> None:
    merged, report = _merge(*inputs)
    after = {r.id: r for r in merged.rules}
    expected_orphans = set()
    for old in inputs[0].rules:
        new = after[old.id]
        listed = {e.key for e in new.courses}
        assert new.review.conditions == old.review.conditions
        assert new.review.dismissed_notes == old.review.dismissed_notes
        assert new.review.entry_conditions == tuple(
            c for c in old.review.entry_conditions if c.key in listed
        )
        assert new.review.own_listing_only == tuple(
            k for k in old.review.own_listing_only if k in listed
        )
        expected_orphans |= {
            (old.id, c.key.subject, c.key.catalog_number, c.condition.kind.value)
            for c in old.review.entry_conditions
            if c.key not in listed
        }
        expected_orphans |= {
            (old.id, k.subject, k.catalog_number, "own_listing_only")
            for k in old.review.own_listing_only
            if k not in listed
        }
        if old.program == PROGRAM and new.status != "removed_from_source":
            assert not set(new.unmapped_notes) & set(new.review.dismissed_notes)
    reported = {
        (o.rule_id, o.key.subject, o.key.catalog_number, str(o.kind))
        for o in report.orphaned_review_conditions
    }
    assert reported == expected_orphans
    assert len(report.orphaned_review_conditions) == len(reported)


# ---------------------------------------------------------------- catalog properties
@PROPERTY_SETTINGS
@given(cs.rule_files())
def test_only_verified_rules_are_returned(rule_file: RuleFile) -> None:
    catalog = FileRuleCatalog.from_rules(rule_file.rules)
    by_id = {r.id: r for r in rule_file.rules}
    for summary in catalog.list_supported("2026-27"):
        found = catalog.get(summary.id)
        assert found is not None and by_id[summary.id].status == "verified"
    for rule in rule_file.rules:
        assert (catalog.get(rule.id) is not None) == (rule.status == "verified")


@PROPERTY_SETTINGS
@given(rule_and_course())
def test_match_oracle(pair: tuple[RequirementRule, Course]) -> None:
    rule, course = pair
    keys = {e.key for e in rule.courses}
    own_only = set(rule.review.own_listing_only)
    expected = course.key in keys or any(x in keys - own_only for x in course.cross_listings)
    assert FileRuleCatalog.from_rules([rule]).match(rule, course, {}).matched == expected


@PROPERTY_SETTINGS
@given(rule_and_course(), st.data())
def test_overrides_never_add_matches(
    pair: tuple[RequirementRule, Course], data: st.DataObject
) -> None:
    rule, course = pair
    catalog = FileRuleCatalog.from_rules([rule])
    base = catalog.match(rule, course, {})
    keys = [a.key for a in base.assumptions] + [data.draw(cs.course_keys()).subject.lower() + "_x"]
    overrides = data.draw(st.dictionaries(st.sampled_from(keys), st.booleans(), max_size=4))
    result = catalog.match(rule, course, overrides)
    if not base.matched:
        assert not result.matched
    effective = {
        k
        for k, v in overrides.items()
        if v is False and k.startswith("unique_credit__") and k in keys
    }
    if not effective:
        assert result == base
    else:
        assert not result.matched and result.excluded_by in effective


@PROPERTY_SETTINGS
@given(rule_and_course())
def test_assumption_keys_are_valid_and_unique(pair: tuple[RequirementRule, Course]) -> None:
    rule, course = pair
    result = FileRuleCatalog.from_rules([rule]).match(rule, course, {})
    produced = [a.key for a in result.assumptions]
    assert all(ASSUMPTION_KEY.fullmatch(k) for k in produced)
    assert len(produced) == len(set(produced))


# ---------------------------------------------------------------- hash stability
_SPACES = st.sampled_from([" ", "  ", "\n", "\t", " ", " \n  "])


def _block(codes: list[str], gap: str, attribute: str) -> str:
    rows = "".join(
        f'<tr{attribute}><td class="codecol">{gap}<a href="/x">{code.replace(" ", gap)}</a>{gap}</td>'
        f'<td>{gap}Title{gap}</td><td class="hourscol">3</td></tr>'
        for code in codes
    )
    return (
        f'<html><body><span>2026-2027 Edition</span><div id="curriculumtextcontainer">'
        f"<h4{attribute}>{gap}Finance{gap}</h4><script>var x = {len(gap)};</script>"
        f'<table class="sc_courselist"><tbody>{rows}</tbody></table></div></body></html>'
    )


@PROPERTY_SETTINGS
@given(
    st.lists(cs.course_keys(), min_size=1, max_size=5, unique=True),
    _SPACES,
    st.sampled_from(["", ' class="odd"', ' data-x="1" title="t"']),
    st.data(),
)
def test_source_hash_stability(
    keys: list[CourseKey], gap: str, attribute: str, data: st.DataObject
) -> None:
    codes = [f"{k.subject} {k.catalog_number}" for k in keys]
    (plain,) = scrape_program(_block(codes, " ", ""), BUSINESS_MINOR_URL, PROGRAM)
    (noisy,) = scrape_program(_block(codes, gap, attribute), BUSINESS_MINOR_URL, PROGRAM)
    assert noisy.source_hash == plain.source_hash
    position = data.draw(st.integers(0, len(keys) - 1))
    replacement = data.draw(cs.course_keys().filter(lambda k: k not in keys))
    changed_codes = list(codes)
    changed_codes[position] = f"{replacement.subject} {replacement.catalog_number}"
    (changed,) = scrape_program(_block(changed_codes, " ", ""), BUSINESS_MINOR_URL, PROGRAM)
    assert changed.source_hash != plain.source_hash
