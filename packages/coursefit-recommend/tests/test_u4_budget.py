import pytest

from coursefit_recommend import TurnBudget


def test_tasks_share_model_time_without_charging_roster_work() -> None:
    now = 0.0

    def clock() -> float:
        return now

    budget = TurnBudget(deadline=60, clock=clock)
    assert budget.remaining() == 30
    with budget.measure():
        now += 12
        assert budget.remaining() == 18
        assert budget.attempt_timeout(3) == 6
    now += 6
    assert budget.remaining() == 18
    budget.release_ranking_reserve()
    assert budget.remaining() == 33
    with budget.measure():
        now += 33
    assert budget.remaining() == 0


def test_caller_deadline_and_overlapping_scope() -> None:
    now = 0.0

    def clock() -> float:
        return now

    budget = TurnBudget(deadline=3, clock=clock, reserve_ranking=False)
    assert budget.attempt_timeout(3) == 1
    with budget.measure(), pytest.raises(RuntimeError), budget.measure():
        pytest.fail("overlapping calls must fail")
    now = 3
    assert budget.remaining(ranking=True) == 0


def test_ranking_reserve_also_protects_the_request_deadline() -> None:
    budget = TurnBudget(deadline=17, clock=lambda: 0)
    assert budget.remaining() == 2
    assert budget.remaining(ranking=True) == 17
