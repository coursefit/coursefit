"""Shared monotonic budget for one sequential model turn."""

import math
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from time import monotonic

MODEL_SECONDS = 45.0
RANKING_RESERVE_SECONDS = 15.0


class TurnBudget:
    def __init__(
        self,
        *,
        deadline: float | None = None,
        reserve_ranking: bool = True,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._clock = clock
        self._deadline = deadline if deadline is not None else clock() + 60.0
        self._remaining = MODEL_SECONDS
        self._reserve = RANKING_RESERVE_SECONDS if reserve_ranking else 0.0
        self._started: float | None = None

    def release_ranking_reserve(self) -> None:
        self._reserve = 0.0

    def remaining(self, *, ranking: bool = False) -> float:
        now = self._clock()
        elapsed = 0.0 if self._started is None else now - self._started
        reserve = 0.0 if ranking else self._reserve
        return max(0.0, min(self._remaining - elapsed, self._deadline - now) - reserve)

    def attempt_timeout(self, remaining_attempts: int, *, ranking: bool = False) -> float:
        if remaining_attempts < 1:
            raise ValueError("remaining_attempts must be positive")
        timeout = self.remaining(ranking=ranking) / remaining_attempts
        return timeout if math.isfinite(timeout) else 0.0

    @contextmanager
    def measure(self) -> Iterator[None]:
        if self._started is not None:
            raise RuntimeError("a turn budget cannot be used by overlapping model calls")
        started = self._clock()
        self._started = started
        try:
            yield
        finally:
            self._remaining = max(0.0, self._remaining - (self._clock() - started))
            self._started = None
