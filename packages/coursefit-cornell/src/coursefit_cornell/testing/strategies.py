"""Hypothesis strategies for the C4 catalog models (PBT-07).

They generate valid values only: every BR-C4-LD rule holds, so a generated
``RuleFile`` always loads. Texts include YAML-sensitive characters (``: # - ' "``,
"yes", "null", numbers) and non-ASCII letters, which is what the round trip checks.
"""

from datetime import date
from typing import Any

from hypothesis import strategies as st

from coursefit_contracts import Course, CourseKey
from coursefit_contracts.testing import strategies as cs
from coursefit_cornell.catalog.conditions import ConditionKind
from coursefit_cornell.catalog.models import (
    Program,
    RequirementRule,
    Review,
    RuleCondition,
    RuleFile,
    normalize_text,
)
from coursefit_cornell.catalog.scraper.normalize import slug

PROGRAM_PAGES: dict[str, str] = {
    "is-ba": "https://catalog.cornell.edu/programs/information-science-ba/",
    "business-minor": "https://catalog.cornell.edu/programs/business-minor/",
}
GRADES = ("A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "D-")
_TRICKY = (
    "yes",
    "no",
    "null",
    "~",
    "1.0",
    "0x1F",
    "2026-27",
    "- item",
    "a: b",
    "#tag",
    "'q'",
    '"d"',
)

_ALPHABET = st.sampled_from(list("abcdefgxyzABCXYZ0123456789 :#-'\",.&/()|éüßΩ"))


def rule_texts(max_size: int = 60) -> st.SearchStrategy[str]:
    """Already-normalized printable text without ``<`` or ``>``."""
    plain = st.text(_ALPHABET, min_size=1, max_size=max_size).map(normalize_text)
    return (plain | st.sampled_from(_TRICKY)).filter(bool)


def course_keys() -> st.SearchStrategy[CourseKey]:
    return cs.course_keys()


def source_hashes() -> st.SearchStrategy[str]:
    return st.from_regex(r"sha256:[0-9a-f]{64}", fullmatch=True)


def conditions(grade: str = "C") -> st.SearchStrategy[RuleCondition]:
    """One condition; every ``minimum_grade`` uses ``grade``, so a rule can't conflict."""
    return st.sampled_from(list(ConditionKind)).map(
        lambda kind: RuleCondition.model_validate(
            {"kind": kind, "grade": grade if kind is ConditionKind.MINIMUM_GRADE else None}
        )
    )


def condition_sets(grade: str = "C", max_size: int = 3) -> st.SearchStrategy[tuple[Any, ...]]:
    return st.lists(conditions(grade), max_size=max_size, unique_by=lambda c: c.kind).map(tuple)


@st.composite
def reviews(draw: st.DrawFn, listed: tuple[CourseKey, ...], grade: str = "C") -> Review:
    entry_conditions = []
    if listed:
        pairs = draw(
            st.lists(
                st.tuples(st.sampled_from(listed), conditions(grade)),
                max_size=4,
                unique_by=lambda p: (p[0], p[1].kind),
            )
        )
        entry_conditions = [
            {"key": key, "condition": cond, "basis": draw(rule_texts(30))} for key, cond in pairs
        ]
    review_conditions = [
        {"condition": cond, "basis": draw(rule_texts(30))}
        for cond in draw(condition_sets(grade, max_size=2))
    ]
    own = draw(st.lists(st.sampled_from(listed), max_size=2, unique=True)) if listed else []
    return Review.model_validate(
        {
            "conditions": review_conditions,
            "entry_conditions": entry_conditions,
            "dismissed_notes": draw(st.lists(rule_texts(40), max_size=2, unique=True)),
            "own_listing_only": own,
        }
    )


@st.composite
def requirement_rules(
    draw: st.DrawFn,
    program: str = "is-ba",
    *,
    verified: bool | None = None,
    category: str | None = None,
    keys: tuple[CourseKey, ...] | None = None,
) -> RequirementRule:
    """A valid rule; ``verified`` forces the status, ``keys`` fixes the course list."""
    category = category or draw(rule_texts(40))
    is_verified = draw(st.booleans()) if verified is None else verified
    grade = draw(st.sampled_from(GRADES))
    if keys is None:
        keys = tuple(
            draw(st.lists(course_keys(), min_size=1 if is_verified else 0, max_size=6, unique=True))
        )
    courses = [{"key": key, "conditions": draw(condition_sets(grade, 2))} for key in keys]
    status = (
        "verified" if is_verified else draw(st.sampled_from(["unverified", "removed_from_source"]))
    )
    return RequirementRule.model_validate(
        {
            "id": f"{program}.{slug(category) or 'category'}"[:64].rstrip("-."),
            "program": program,
            "category": category,
            "source_heading": f"Section | {category}",
            "source_url": PROGRAM_PAGES[program] + "#curriculumtextcontainer",
            "source_hash": draw(source_hashes()),
            "status": status,
            "verification": (
                {
                    "verified_by": draw(st.from_regex(r"[a-z][a-z0-9-]{0,10}", fullmatch=True)),
                    "verified_on": draw(st.dates(date(2026, 1, 1), date(2027, 12, 31))),
                }
                if is_verified
                else None
            ),
            "courses_required": draw(st.none() | st.integers(1, 5)),
            "courses": courses,
            "conditions": draw(condition_sets(grade, 2)),
            "unmapped_notes": (
                ()
                if is_verified
                else tuple(draw(st.lists(rule_texts(80), max_size=2, unique=True)))
            ),
            "review": draw(reviews(tuple(keys), grade)),
        }
    )


@st.composite
def rule_files(draw: st.DrawFn, max_rules: int = 6) -> RuleFile:
    """A valid file: unique IDs and headings, every rule's program listed."""
    program_ids = draw(
        st.lists(st.sampled_from(sorted(PROGRAM_PAGES)), min_size=1, max_size=2, unique=True)
    )
    programs = [
        Program(id=pid, name=pid.upper(), source_url=PROGRAM_PAGES[pid])  # type: ignore[arg-type]
        for pid in sorted(program_ids)
    ]
    categories = draw(
        st.lists(rule_texts(40), max_size=max_rules, unique_by=lambda c: slug(c) or "category")
    )
    rules = []
    seen: set[str] = set()
    for category in categories:
        rule = draw(requirement_rules(draw(st.sampled_from(program_ids)), category=category))
        if rule.id in seen:
            continue
        seen.add(rule.id)
        rules.append(rule)
    return RuleFile(catalog_year="2026-27", programs=tuple(programs), rules=tuple(rules))


@st.composite
def courses_for_rule(draw: st.DrawFn, rule: RequirementRule) -> Course:
    """A course whose own key or a cross-listing is one of the rule's keys about half the time."""
    base = draw(cs.courses())
    listed = [entry.key for entry in rule.courses]
    if not listed or draw(st.booleans()):
        return base
    target = draw(st.sampled_from(listed))
    data = base.model_dump()
    if draw(st.booleans()):
        data["subject"], data["catalog_number"] = target.subject, target.catalog_number
        data["cross_listings"] = [k for k in data["cross_listings"] if CourseKey(**k) != target]
    else:
        own = CourseKey(subject=base.subject, catalog_number=base.catalog_number)
        if own == target:
            return base
        data["cross_listings"] = [target.model_dump()] + [
            k for k in data["cross_listings"] if CourseKey(**k) != target
        ][:2]
    return Course.model_validate(data)
