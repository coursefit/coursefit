"""Merge one program's candidates into the rule file by ``source_heading`` (BR-C4-SC-4/5/8).

Pure and deterministic: rules come out sorted by ID, so the order of the candidates
doesn't matter (commutativity), and merging the same candidates twice changes
nothing the second time (idempotence).
"""

from typing import Literal

from coursefit_contracts import CourseKey, RequirementId
from coursefit_cornell.catalog.conditions import ConditionKind
from coursefit_cornell.catalog.errors import CatalogYearMismatchError, ScrapeConflictError
from coursefit_cornell.catalog.models import (
    CatalogModel,
    ProgramId,
    RequirementRule,
    Review,
    RuleFile,
)
from coursefit_cornell.catalog.scraper.candidate import CandidateRule
from coursefit_cornell.catalog.scraper.normalize import rule_id

OWN_LISTING_ONLY: Literal["own_listing_only"] = "own_listing_only"


class OrphanedReviewItem(CatalogModel):
    """A review item dropped because its course left the list (BR-C4-SC-4).

    ``kind`` is the condition kind of a ``review.entry_conditions`` item, or
    ``own_listing_only`` for a ``review.own_listing_only`` key.
    """

    rule_id: RequirementId
    key: CourseKey
    kind: ConditionKind | Literal["own_listing_only"]


class MergeReport(CatalogModel):
    """What one merge changed, for the maintainer (FD domain-entities §4). IDs are sorted."""

    added: tuple[RequirementId, ...] = ()
    unchanged: tuple[RequirementId, ...] = ()
    reset_to_unverified: tuple[RequirementId, ...] = ()
    removed_from_source: tuple[RequirementId, ...] = ()
    orphaned_review_conditions: tuple[OrphanedReviewItem, ...] = ()


def _scraped_fields(candidate: CandidateRule) -> dict[str, object]:
    return {
        "program": candidate.program,
        "category": candidate.category,
        "source_heading": candidate.source_heading,
        "source_url": candidate.source_url,
        "source_hash": candidate.source_hash,
        "courses_required": candidate.courses_required,
        "courses": candidate.courses,
        "conditions": candidate.conditions,
    }


def _notes(candidate: CandidateRule, review: Review) -> tuple[str, ...]:
    dismissed = set(review.dismissed_notes)
    return tuple(note for note in candidate.unmapped_notes if note not in dismissed)


def _replace(
    rule: RequirementRule, candidate: CandidateRule
) -> tuple[RequirementRule, list[OrphanedReviewItem]]:
    """Changed page: new scraped content, unverified, review kept minus orphaned items."""
    listed = {entry.key for entry in candidate.courses}
    review = rule.review
    orphaned = [
        OrphanedReviewItem(rule_id=rule.id, key=item.key, kind=item.condition.kind)
        for item in review.entry_conditions
        if item.key not in listed
    ] + [
        OrphanedReviewItem(rule_id=rule.id, key=key, kind=OWN_LISTING_ONLY)
        for key in review.own_listing_only
        if key not in listed
    ]
    kept_review = review.model_copy(
        update={
            "entry_conditions": tuple(c for c in review.entry_conditions if c.key in listed),
            "own_listing_only": tuple(k for k in review.own_listing_only if k in listed),
        }
    )
    updated = RequirementRule.model_validate(
        {
            "id": rule.id,
            **_scraped_fields(candidate),
            "status": "unverified",
            "verification": None,
            "unmapped_notes": _notes(candidate, kept_review),
            "review": kept_review,
        }
    )
    return updated, orphaned


def _check_candidates(program: ProgramId, candidates: list[CandidateRule]) -> None:
    headings: set[str] = set()
    for candidate in candidates:
        if candidate.program != program:
            raise ScrapeConflictError(program=program, conflict="wrong_program")
        if candidate.source_heading in headings:
            raise ScrapeConflictError(program=program, conflict="duplicate_source_heading")
        headings.add(candidate.source_heading)


def merge_candidates(
    existing: RuleFile, program: ProgramId, candidates: list[CandidateRule]
) -> tuple[RuleFile, MergeReport]:
    """Apply BR-C4-SC-4 for one program; other programs' rules are left as they are.

    Raises ``CatalogYearMismatchError`` if a candidate's catalog year isn't the file's,
    and ``ScrapeConflictError`` if two candidates share a heading or a new rule's ID
    is already taken (BR-C4-ID-3: IDs are never reused, even for removed rules).
    """
    for candidate in candidates:
        if candidate.catalog_year != existing.catalog_year:
            raise CatalogYearMismatchError(
                expected=existing.catalog_year, found=candidate.catalog_year
            )
    _check_candidates(program, candidates)

    by_heading = {c.source_heading: c for c in candidates}
    taken = {rule.id for rule in existing.rules}
    rules: list[RequirementRule] = []
    added: list[str] = []
    unchanged: list[str] = []
    reset: list[str] = []
    removed: list[str] = []
    orphaned: list[OrphanedReviewItem] = []
    matched: set[str] = set()

    for rule in existing.rules:
        if rule.program != program:
            rules.append(rule)
            continue
        found = by_heading.get(rule.source_heading)
        if found is None:
            if rule.status != "removed_from_source":
                removed.append(rule.id)
            rules.append(
                rule.model_copy(update={"status": "removed_from_source", "verification": None})
            )
            continue
        matched.add(rule.source_heading)
        if rule.source_hash == found.source_hash and rule.status != "removed_from_source":
            unchanged.append(rule.id)
            notes = _notes(found, rule.review)
            # Same page text: only newly dismissed notes can change (BR-C4-SC-8).
            if notes != rule.unmapped_notes:
                rule = rule.model_copy(update={"unmapped_notes": notes})
            rules.append(rule)
            continue
        updated, dropped = _replace(rule, found)
        reset.append(rule.id)
        orphaned.extend(dropped)
        rules.append(updated)

    for candidate in candidates:
        if candidate.source_heading in matched:
            continue
        new_id = rule_id(program, candidate.category)
        if new_id in taken:
            raise ScrapeConflictError(
                program=program, conflict="duplicate_rule_id", requirement_id=new_id
            )
        taken.add(new_id)
        rules.append(
            RequirementRule.model_validate(
                {
                    "id": new_id,
                    **_scraped_fields(candidate),
                    "status": "unverified",
                    "unmapped_notes": candidate.unmapped_notes,
                }
            )
        )
        added.append(new_id)

    rules.sort(key=lambda rule: rule.id)
    merged = RuleFile.model_validate(
        {
            "schema_version": existing.schema_version,
            "catalog_year": existing.catalog_year,
            "programs": existing.programs,
            "rules": rules,
        }
    )
    report = MergeReport(
        added=tuple(sorted(added)),
        unchanged=tuple(sorted(unchanged)),
        reset_to_unverified=tuple(sorted(reset)),
        removed_from_source=tuple(sorted(removed)),
        orphaned_review_conditions=tuple(
            sorted(
                orphaned,
                key=lambda o: (o.rule_id, o.key.subject, o.key.catalog_number, str(o.kind)),
            )
        ),
    )
    return merged, report
