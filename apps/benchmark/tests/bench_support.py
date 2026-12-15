"""Shared builders for U8 tests. No network, no key, no cost (NFR-U8-M1)."""

from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).parents[3]
SHIPPED_SCENARIOS = REPO / "benchmark" / "scenarios"
SHIPPED_SNAPSHOT = REPO / "benchmark" / "data" / "roster-SP27.json"
RULE_FILE = REPO / "rules" / "2026-27.yaml"

BASE_SCENARIO: dict[str, Any] = {
    "id": "S1",
    "title": "Busy schedule plus a plain-language constraint",
    "story_refs": ["US-2.4", "US-4.1"],
    "busy": {"weekly": [{"day": "MO", "start": "09:00", "end": "11:00"}]},
    "messages": ["I work Fridays after noon, and I'm interested in data analysis."],
    "profile": {
        "answers": [
            {"keywords": ["time", "morning"], "answer": "I prefer afternoons."},
            {"keywords": ["workload", "hours"], "answer": "A moderate workload."},
        ],
        "default_answer": "No strong preference.",
    },
    "expected_courses": [],
    "expected_constraints": [{"kind": "blocked_time", "days": ["FR"], "start": "12:00"}],
}


def scenario_data(**changes: Any) -> dict[str, Any]:
    data = deepcopy(BASE_SCENARIO)
    data.update(changes)
    return data


def write_scenario(folder: Path, data: dict[str, Any], name: str | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name or data['id']}.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    return path
