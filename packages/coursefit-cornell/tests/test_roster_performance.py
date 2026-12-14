"""C5 speed targets NFR-C5-P2 and J3 on about 4,000 courses, best of 3, scaled by
COURSEFIT_PERF_FACTOR on shared CI runners. Also records the cache memory peak for the
Lambda memory setting (U6). Uses the ``roster_db`` fixture, so it is a ``db`` test."""

import os
import time
import tracemalloc
from collections.abc import Awaitable, Callable

from c5_support import all_fixture_courses

from coursefit_contracts import Course
from coursefit_cornell.roster import PostgresRosterRepository
from coursefit_platform.db import Database

PERF_FACTOR = float(os.environ.get("COURSEFIT_PERF_FACTOR", "1"))
N_COURSES = 4000


def scaled_courses() -> list[Course]:
    """About 4,000 courses: the real fixtures cloned under new IDs and subjects."""
    base = all_fixture_courses()
    out: list[Course] = []
    i = 0
    while len(out) < N_COURSES:
        for course in base:
            i += 1
            out.append(
                course.model_copy(
                    update={
                        "id": f"{800000 + i}-1",
                        "subject": f"S{chr(65 + i % 26)}{chr(65 + i // 26 % 26)}",
                    }
                )
            )
    return out[:N_COURSES]


async def _best_of_3(fn: Callable[[], Awaitable[object]]) -> float:
    best = float("inf")
    for _ in range(3):
        start = time.perf_counter()
        await fn()
        best = min(best, time.perf_counter() - start)
    return best


async def test_swap_cold_and_warm_reads(
    roster_db: Database, record_property: Callable[[str, object], None]
) -> None:
    courses = scaled_courses()
    repo = PostgresRosterRepository(roster_db)
    start = time.perf_counter()
    await repo.replace_snapshot("SP27", courses)
    swap_s = time.perf_counter() - start
    assert swap_s < 60 * PERF_FACTOR, f"swap {swap_s:.2f}s"  # well inside the 60 s statement limit

    cold_times = []
    for _ in range(3):
        fresh = PostgresRosterRepository(roster_db)
        start = time.perf_counter()
        loaded = await fresh.all_courses("SP27")
        cold_times.append(time.perf_counter() - start)
    assert len(loaded) == N_COURSES
    cold = min(cold_times)
    assert cold < 3.0 * PERF_FACTOR, f"cold {cold:.2f}s"

    warm = await _best_of_3(lambda: fresh.all_courses("SP27"))
    assert warm < 0.05 * PERF_FACTOR, f"warm {warm * 1000:.1f}ms"
    single = await _best_of_3(lambda: fresh.get_course("SP27", courses[1234].id))
    assert single < 0.05 * PERF_FACTOR, f"get_course {single * 1000:.1f}ms"
    # Cache memory, recorded for the Lambda memory setting (U6).
    tracemalloc.start()
    sized = PostgresRosterRepository(roster_db)
    await sized.all_courses("SP27")
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    for name, value in [
        ("swap_s", swap_s),
        ("cold_s", cold),
        ("warm_ms", warm * 1000),
        ("get_ms", single * 1000),
        ("cache_peak_mib", peak / 2**20),
    ]:
        record_property(name, round(value, 2))
    assert peak < 256 * 1024 * 1024, f"cache peak {peak / 2**20:.0f} MiB"
