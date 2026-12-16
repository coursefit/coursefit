"""Collects each model attempt's usage from ``OpenRouterGateway(on_attempt=...)`` (BR-MET-3).

The gateway reports every attempt, including failed ones and retries, which are billed too.
The runner opens a run and a turn; attempts land in whichever turn is open.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from coursefit_recommend.model_types import AttemptUsage, TaskName


@dataclass(frozen=True)
class CostTotal:
    known: float
    complete: bool

    @property
    def value(self) -> float | None:
        """The total, or None when any attempt reported no cost (shown as a lower bound)."""
        return self.known if self.complete else None


def total_cost(attempts: Sequence[AttemptUsage]) -> CostTotal:
    known = sum(a.cost_usd for a in attempts if a.cost_usd is not None)
    return CostTotal(known=known, complete=all(a.cost_usd is not None for a in attempts))


class UsageCollector:
    def __init__(self) -> None:
        self._run: list[AttemptUsage] = []
        self._turn: list[AttemptUsage] = []

    def __call__(self, task: TaskName, usage: AttemptUsage) -> None:
        self._run.append(usage)
        self._turn.append(usage)

    def start_run(self) -> None:
        self._run = []
        self._turn = []

    def start_turn(self) -> None:
        self._turn = []

    @property
    def run_attempts(self) -> tuple[AttemptUsage, ...]:
        return tuple(self._run)

    @property
    def turn_attempts(self) -> tuple[AttemptUsage, ...]:
        return tuple(self._turn)
