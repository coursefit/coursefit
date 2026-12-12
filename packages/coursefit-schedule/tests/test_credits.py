"""Credit arithmetic (BR-CR-1 to BR-CR-3; US-5.3)."""

from decimal import Decimal

from coursefit_contracts import SectionGroup
from coursefit_contracts.fixtures import (
    EMPTY_PLAN,
    HALF_CREDIT,
    LECTURE_WITH_LAB,
    PLAN_WITH_SELECTION,
    QUARTER_CREDIT,
    VARIABLE_CREDIT,
)
from coursefit_schedule import (
    SP27_CALENDAR,
    allowed_credits,
    blocked_time,
    credit_fit,
    feasible_options,
    remaining_credits,
)
from coursefit_schedule.testing.builders import plan_with

D = Decimal


def group(low: str, high: str) -> SectionGroup:
    return VARIABLE_CREDIT.groups[0].model_copy(
        update={"credits_min": D(low), "credits_max": D(high)}
    )


def test_allowed_values() -> None:
    assert allowed_credits(VARIABLE_CREDIT.groups[0]) == (D(1), D(2), D(3), D(4))
    assert allowed_credits(group("0.5", "1")) == (D("0.5"), D(1))
    assert allowed_credits(HALF_CREDIT.groups[0]) == (D("1.5"),)
    assert allowed_credits(QUARTER_CREDIT.groups[0]) == (D("0.25"),)
    assert allowed_credits(group("1.5", "3.5")) == (D("1.5"), D(2), D(3), D("3.5"))


def test_remaining() -> None:
    assert remaining_credits(EMPTY_PLAN) == D(15)
    assert remaining_credits(PLAN_WITH_SELECTION) == D(11)
    assert remaining_credits(plan_with(target=1)) == D(1)


def test_assumes_largest_that_fits() -> None:
    fit = credit_fit(VARIABLE_CREDIT.groups[0], D(3), None)
    assert fit.fits and fit.assumed_credits == D(3)  # US-5.3
    assert credit_fit(VARIABLE_CREDIT.groups[0], D(10), D(2)).assumed_credits == D(2)
    assert credit_fit(VARIABLE_CREDIT.groups[0], D("0.5"), None).fits is False


def test_fixed_credit_too_large() -> None:
    fit = credit_fit(LECTURE_WITH_LAB.groups[0], D(3), None)
    assert not fit.fits and fit.reason == "needs at least 4 credits; 3 available"


def test_feasible_options_respect_credits() -> None:
    plan = plan_with(target=3)
    blocked = blocked_time(plan, SP27_CALENDAR)
    assert feasible_options(LECTURE_WITH_LAB, plan, blocked).total == 0
    assert feasible_options(VARIABLE_CREDIT, plan, blocked).total == 1
    limited = plan_with(limit=1)
    assert feasible_options(HALF_CREDIT, limited, blocked_time(limited, SP27_CALENDAR)).total == 0
