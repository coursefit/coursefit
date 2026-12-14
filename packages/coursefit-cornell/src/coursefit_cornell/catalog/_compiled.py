"""Per-rule lookup index built once at load time (NFR Design Q2, §2; C4-NFR-P3, P4).

Internal to C4. ``compile_rule`` precomputes, for each listed course, the
effective conditions (BR-C4-AS-1, AS-6), the assumption-key slug, and whether
the course may match through a cross-listing (BR-C4-MT-2). ``match_rule`` then
needs a few dictionary lookups per candidate, and nothing is cached across calls.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from coursefit_contracts import Assumption, Course, CourseKey
from coursefit_cornell.catalog.conditions import (
    COURSES_REQUIRED,
    CROSS_LISTING,
    OVERRIDABLE_KINDS,
    ConditionKind,
    assumption_key,
    course_slug,
    format_course_key,
    render_statement,
)
from coursefit_cornell.catalog.models import NO_MATCH, RequirementRule, RuleCondition, RuleMatch

KeyTuple = tuple[str, str]

_KIND_ORDER = {kind: position for position, kind in enumerate(ConditionKind)}
_OVERRIDABLE = frozenset(kind.value for kind in OVERRIDABLE_KINDS)


def _key_tuple(key: CourseKey) -> KeyTuple:
    return (key.subject, key.catalog_number)


@dataclass(frozen=True, slots=True)
class CompiledEntry:
    key: CourseKey
    display: str
    slug: str
    conditions: tuple[RuleCondition, ...]
    """Effective conditions: one per kind, in ConditionKind order."""
    cross_listable: bool
    unique_credit_key: str | None


@dataclass(frozen=True, slots=True)
class CompiledRule:
    rule: RequirementRule
    entries: Mapping[KeyTuple, CompiledEntry]
    keys: frozenset[CourseKey]


def effective_conditions(
    category: tuple[RuleCondition, ...], entry: tuple[RuleCondition, ...]
) -> tuple[RuleCondition, ...]:
    """One condition per kind, category-wide first, ordered by kind (BR-C4-AS-1, AS-6).

    Two ``minimum_grade`` conditions with different grades can't reach here:
    the model rejects them (BR-C4-LD-10).
    """
    by_kind: dict[ConditionKind, RuleCondition] = {}
    for condition in category + entry:
        by_kind.setdefault(condition.kind, condition)
    return tuple(sorted(by_kind.values(), key=lambda c: _KIND_ORDER[c.kind]))


def compile_rule(rule: RequirementRule) -> CompiledRule:
    category = rule.category_conditions()
    own_only = set(rule.review.own_listing_only)
    reviewed: dict[CourseKey, list[RuleCondition]] = {}
    for item in rule.review.entry_conditions:
        reviewed.setdefault(item.key, []).append(item.condition)
    entries: dict[KeyTuple, CompiledEntry] = {}
    for entry in rule.courses:  # linear in the course list (C4-NFR-P2)
        scraped_and_reviewed = entry.conditions + tuple(reviewed.get(entry.key, ()))
        conditions = effective_conditions(category, scraped_and_reviewed)
        has_unique = any(c.kind is ConditionKind.UNIQUE_CREDIT for c in conditions)
        entries[_key_tuple(entry.key)] = CompiledEntry(
            key=entry.key,
            display=format_course_key(entry.key),
            slug=course_slug(entry.key),
            conditions=conditions,
            cross_listable=entry.key not in own_only,
            unique_credit_key=(
                assumption_key(ConditionKind.UNIQUE_CREDIT.value, entry.key) if has_unique else None
            ),
        )
    return CompiledRule(
        rule=rule,
        entries=MappingProxyType(entries),
        keys=frozenset(entry.key for entry in rule.courses),
    )


def _find_entry(compiled: CompiledRule, course: Course) -> tuple[CompiledEntry, bool] | None:
    own = compiled.entries.get((course.subject, course.catalog_number))
    if own is not None:
        return own, False
    via = sorted(
        _key_tuple(key)
        for key in course.cross_listings
        if (entry := compiled.entries.get(_key_tuple(key))) is not None and entry.cross_listable
    )
    if via:
        return compiled.entries[via[0]], True
    return None


def _assumption(
    kind: str,
    *,
    compiled: CompiledRule,
    entry: CompiledEntry,
    course: Course,
    grade: str | None = None,
) -> Assumption:
    rule = compiled.rule
    return Assumption(
        key=assumption_key(kind, entry.key),
        statement=render_statement(
            kind,
            course=f"{course.subject} {course.catalog_number}",
            entry=entry.display,
            category=rule.category,
            grade=grade,
            n=rule.courses_required,
        ),
        course_id=course.id,
        requirement_id=rule.id,
        overridable=kind in _OVERRIDABLE,
    )


def match_rule(compiled: CompiledRule, course: Course, overrides: Mapping[str, bool]) -> RuleMatch:
    """BR-C4-MT-1 to MT-4 and AS-1 to AS-7 (FD business-logic-model §2)."""
    found = _find_entry(compiled, course)
    if found is None:
        return NO_MATCH
    entry, via = found

    if entry.unique_credit_key is not None and overrides.get(entry.unique_credit_key) is False:
        return RuleMatch(
            matched=False,
            matched_key=entry.key,
            via_cross_listing=via,
            excluded_by=entry.unique_credit_key,
            assumptions=(
                _assumption(
                    ConditionKind.UNIQUE_CREDIT.value, compiled=compiled, entry=entry, course=course
                ),
            ),
        )

    assumptions = [
        _assumption(
            condition.kind.value,
            compiled=compiled,
            entry=entry,
            course=course,
            grade=condition.grade,
        )
        for condition in entry.conditions
    ]
    if via:
        assumptions.append(
            _assumption(CROSS_LISTING, compiled=compiled, entry=entry, course=course)
        )
    if compiled.rule.courses_required is not None:
        assumptions.append(
            _assumption(COURSES_REQUIRED, compiled=compiled, entry=entry, course=course)
        )
    return RuleMatch(
        matched=True,
        matched_key=entry.key,
        via_cross_listing=via,
        assumptions=tuple(assumptions),
    )
