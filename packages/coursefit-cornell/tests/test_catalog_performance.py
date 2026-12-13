"""C4-NFR-P1 to P4: load and match timings (CG Step 15).

Best of 3 runs, as in U3, so one noisy run doesn't fail the build. CI sets
``COURSEFIT_PERF_FACTOR=2`` for shared runners.
"""

import time
from collections.abc import Callable
from pathlib import Path

import yaml
from c4_support import PERF_FACTOR, RULES_FILE, course, file_data, rule, rule_data

from coursefit_contracts import Course
from coursefit_cornell.catalog import FileRuleCatalog
from coursefit_cornell.catalog.loader import MAX_FILE_BYTES, load_rule_file
from coursefit_cornell.catalog.models import MAX_COURSES_PER_RULE, MAX_RULES


def _best_of_3(action: Callable[[], object]) -> float:
    best = float("inf")
    for _ in range(3):
        start = time.perf_counter()
        action()
        best = min(best, time.perf_counter() - start)
    return best


def test_p1_real_rule_file_loads_within_100_ms() -> None:
    assert _best_of_3(lambda: FileRuleCatalog.from_file(RULES_FILE)) <= 0.100 * PERF_FACTOR


def _max_size_file(path: Path) -> None:
    """A valid file just under the 1 MiB cap: 200 verified rules with long course lists."""
    per_rule = MAX_COURSES_PER_RULE
    rules = []
    for index in range(MAX_RULES):
        courses = [
            {"key": f"AB {n:04d}", "conditions": [{"kind": "letter_grade"}]}
            for n in range(per_rule)
        ]
        rules.append(rule_data(f"business-minor.rule-{index:03d}", courses))
    text = yaml.safe_dump(file_data(*rules), sort_keys=False)
    while len(text.encode()) > MAX_FILE_BYTES:
        per_rule = per_rule * 9 // 10
        for data in rules:
            data["courses"] = data["courses"][:per_rule]
        text = yaml.safe_dump(file_data(*rules), sort_keys=False)
    padding = MAX_FILE_BYTES - len(text.encode())
    path.write_text(text + "#" * max(padding - 1, 0) + "\n" if padding else text)


def test_p2_file_at_the_cap_loads_within_1_second(tmp_path: Path) -> None:
    path = tmp_path / "big.yaml"
    _max_size_file(path)
    assert MAX_FILE_BYTES - 1024 < path.stat().st_size <= MAX_FILE_BYTES
    assert len(load_rule_file(path).rules) == MAX_RULES
    assert _best_of_3(lambda: FileRuleCatalog.from_file(path)) <= 1.0 * PERF_FACTOR


def _candidates() -> list[Course]:
    """500 courses: own-key hits, cross-listing hits, and misses."""
    result = []
    for n in range(500):
        if n % 3 == 0:
            result.append(course(f"AB {n % 300:04d}", course_id=f"9{n:05d}-1"))
        elif n % 3 == 1:
            result.append(course(f"XY {n:04d}", f"AB {n % 300:04d}", course_id=f"9{n:05d}-1"))
        else:
            result.append(course(f"ZZ {n:04d}", course_id=f"9{n:05d}-1"))
    return result


def test_p3_matching_500_candidates_within_5_ms() -> None:
    target = rule(
        "is-ba.big",
        [f"AB {n:04d}" for n in range(MAX_COURSES_PER_RULE)],
        conditions=[{"kind": "unique_credit"}, {"kind": "letter_grade"}],
        courses_required=2,
    )
    catalog = FileRuleCatalog.from_rules([target])
    candidates = _candidates()
    overrides = {"unique_credit__ab_0003": False}

    def run() -> None:
        for candidate in candidates:
            catalog.match(target, candidate, overrides)

    matched = sum(catalog.match(target, c, {}).matched for c in candidates)
    assert matched == 334
    assert _best_of_3(run) <= 0.005 * PERF_FACTOR


def test_p4_lookups_are_precomputed() -> None:
    catalog = FileRuleCatalog.from_rules(
        [rule(f"is-ba.rule-{n:03d}", ("INFO 1200",)) for n in range(MAX_RULES)]
    )
    first = catalog.list_supported("2026-27")
    assert catalog.list_supported("2026-27") == first and first is not catalog.list_supported(
        "2026-27"
    )

    def run() -> None:
        for n in range(1_000):
            catalog.list_supported("2026-27")
            catalog.get(f"is-ba.rule-{n % MAX_RULES:03d}")

    assert _best_of_3(run) <= 0.050 * PERF_FACTOR
