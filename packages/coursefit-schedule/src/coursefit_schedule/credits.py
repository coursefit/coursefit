"""Credit arithmetic (BR-CR-1 to BR-CR-3; FR-5.5, FR-5.6; FD Q5)."""

import math
from dataclasses import dataclass
from decimal import Decimal

from coursefit_contracts import Plan, SectionGroup


@dataclass(frozen=True, slots=True)
class CreditFit:
    """Whether a group's credits fit, and the value CourseFit assumes (FR-5.6)."""

    fits: bool
    assumed_credits: Decimal | None
    allowed: tuple[Decimal, ...]
    reason: str | None = None


def format_credits(value: Decimal) -> str:
    """``4`` rather than ``4.00``; ``1.5`` stays ``1.5``."""
    text = format(value.normalize(), "f")
    return text


def allowed_credits(group: SectionGroup) -> tuple[Decimal, ...]:
    """Whole numbers from min to max, plus the min and max themselves (BR-CR-1).

    1-4 allows 1, 2, 3, 4; 0.5-1 allows 0.5 and 1; a fixed 1.5 allows only 1.5.
    """
    low, high = group.credits_min, group.credits_max
    values = {low, high}
    values.update(Decimal(n) for n in range(math.ceil(low), math.floor(high) + 1))
    return tuple(sorted(v for v in values if low <= v <= high))


def remaining_credits(plan: Plan) -> Decimal:
    """``max(0, target - selected)`` (BR-CR-2)."""
    return max(Decimal(0), plan.goal.target_credits - plan.selected_credits)


def credit_fit(
    group: SectionGroup, remaining: Decimal, per_course_limit: Decimal | None
) -> CreditFit:
    """Largest allowed value within ``min(remaining, per_course_limit)`` (BR-CR-3)."""
    allowed = allowed_credits(group)
    cap = remaining if per_course_limit is None else min(remaining, per_course_limit)
    fitting = [v for v in allowed if v <= cap]
    if fitting:
        return CreditFit(True, max(fitting), allowed)
    return CreditFit(
        False,
        None,
        allowed,
        f"needs at least {format_credits(allowed[0])} credits; {format_credits(cap)} available",
    )
