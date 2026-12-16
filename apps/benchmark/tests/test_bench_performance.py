"""Speed (NFR-U8-P2, P3): the harness adds little, so latency figures are model and U5 time.

Best of 3, with limits scaled by ``COURSEFIT_PERF_FACTOR`` (2 on shared CI runners), as in
the other units' speed tests.
"""

import os
import time
from collections.abc import Callable

from bench_support import (
    S1_STEPS,
    SHIPPED_SCENARIOS,
    SHIPPED_SNAPSHOT,
    ScriptGateway,
    catalog,
    scenarios,
    scripted,
    shipped_courses,
)

from coursefit_bench.checks import check_expected_courses
from coursefit_bench.responder import ScriptedResponder
from coursefit_bench.runner import run_scenario
from coursefit_bench.scenarios import load_scenarios
from coursefit_bench.snapshot import load_snapshot
from coursefit_bench.usage import UsageCollector
from coursefit_cornell.roster import InMemoryRosterRepository

PERF_FACTOR = float(os.environ.get("COURSEFIT_PERF_FACTOR", "1"))


def test_p3_loading_and_validation_under_5_s() -> None:
    def load() -> None:
        found = load_scenarios(SHIPPED_SCENARIOS)
        snapshot = load_snapshot(SHIPPED_SNAPSHOT)
        for scenario in found:
            check_expected_courses(scenario, snapshot.courses)

    best = min(_timed(load) for _ in range(3))
    assert best <= 5.0 * PERF_FACTOR, best


async def test_p2_one_run_with_a_fake_model_under_1_s() -> None:
    courses = shipped_courses()
    roster = InMemoryRosterRepository(courses)
    by_id = {c.id: c for c in courses}
    timings = []
    for _ in range(3):
        usage = UsageCollector()
        gateway = ScriptGateway(scripted(*S1_STEPS), usage)
        started = time.perf_counter()
        record = await run_scenario(
            scenarios()["S1"],
            "fake/model",
            ScriptedResponder(),
            roster=roster,
            courses=by_id,
            catalog=catalog(),
            gateway=gateway,
            usage=usage,
        )
        timings.append(time.perf_counter() - started)
        assert record.outcome == "results"
    assert min(timings) <= 1.0 * PERF_FACTOR, timings


def _timed(fn: Callable[[], None]) -> float:
    started = time.perf_counter()
    fn()
    return time.perf_counter() - started
