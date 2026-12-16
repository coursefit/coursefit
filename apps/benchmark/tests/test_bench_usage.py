"""UsageCollector and cost totals (BR-MET-3). The property P-U8-3 is in test_bench_properties."""

from coursefit_bench.usage import UsageCollector, total_cost
from coursefit_recommend import AttemptUsage
from coursefit_recommend.model_types import AttemptOutcome


def usage(cost: float | None, outcome: AttemptOutcome = "success") -> AttemptUsage:
    return AttemptUsage(
        model_id="m/a",
        outcome=outcome,
        latency_ms=10.0,
        used_fallback=False,
        cost_usd=cost,
    )


def test_turn_and_run_attempts() -> None:
    collector = UsageCollector()
    collector.start_run()
    collector("interpret", usage(0.01))
    collector.start_turn()
    collector("rank", usage(0.02, "timeout"))  # a failed attempt is billed too
    collector("rank", usage(0.03))
    assert len(collector.run_attempts) == 3
    assert len(collector.turn_attempts) == 2
    assert total_cost(collector.turn_attempts).value == 0.05
    collector.start_run()
    assert not collector.run_attempts


def test_missing_cost_gives_a_lower_bound() -> None:
    total = total_cost([usage(0.01), usage(None)])
    assert total.complete is False
    assert total.value is None
    assert total.known == 0.01


def test_no_attempts_cost_nothing() -> None:
    total = total_cost([])
    assert (total.value, total.complete) == (0, True)
