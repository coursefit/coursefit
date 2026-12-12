"""Identifier types (Functional Design Q1-Q3; BR-ID-1 to BR-ID-6)."""

from collections.abc import Iterable
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, Field, StringConstraints

# BR-ID-1: UUIDs, generated as UUID4 (Q2). Serialized as strings in JSON.
ClientId = UUID
PlanId = UUID
ConstraintId = UUID

# BR-ID-2: one ID per roster listing, "<crseId>-<crseOfferNbr>", e.g. "364037-1" (Q1).
# Cross-listed listings have different IDs; they are linked through Course.cross_listings.
CourseId = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,10}-[0-9]{1,3}$", max_length=64)]

# BR-ID-3: roster class number (classNbr).
ClassNumber = Annotated[int, Field(ge=1, le=999_999)]

# BR-ID-5: requirement IDs from the verified rule file (U2).
RequirementId = Annotated[
    str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$", max_length=64)
]


def combination_id(class_numbers: Iterable[int]) -> str:
    """Build the canonical CombinationId: class numbers ascending, unique, joined by '+'.

    The result does not depend on input order (BR-ID-4, Q3).
    """
    numbers = sorted(set(class_numbers))
    if not numbers:
        raise ValueError("a combination needs at least one class number")
    if any(n < 1 or n > 999_999 for n in numbers):
        raise ValueError("class numbers must be between 1 and 999999")
    return "+".join(str(n) for n in numbers)


def parse_combination_id(value: str) -> tuple[int, ...]:
    """Inverse of :func:`combination_id`: return the class numbers in ascending order."""
    numbers = tuple(int(part) for part in value.split("+"))
    if combination_id(numbers) != value:
        raise ValueError("combination ID is not in canonical form")
    return numbers


def _check_combination_id(value: str) -> str:
    parse_combination_id(value)
    return value


# BR-ID-4 / BR-ID-6: canonical form, at most 64 characters.
CombinationId = Annotated[
    str,
    StringConstraints(pattern=r"^[0-9]{1,6}(\+[0-9]{1,6})*$", max_length=64),
    AfterValidator(_check_combination_id),
]
