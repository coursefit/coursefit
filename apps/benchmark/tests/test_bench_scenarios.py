"""Scenario files: validation before any model call (BR-SCN-1, 2, 5; NFR-U8-S3)."""

from datetime import time
from decimal import Decimal
from pathlib import Path

import pytest
from bench_support import scenario_data, write_scenario

from coursefit_bench.errors import ScenarioError
from coursefit_bench.scenarios import DEFAULT_GOAL, load_scenario, load_scenarios


def test_valid_file_loads(tmp_path: Path) -> None:
    scenario = load_scenario(write_scenario(tmp_path, scenario_data()))
    assert scenario.id == "S1"
    assert scenario.start_input == DEFAULT_GOAL
    assert scenario.profile.answers[0].keywords == ("time", "morning")
    expected = scenario.expected_constraints[0]
    assert expected.start == time(12, 0)
    assert expected.end is None and expected.time is None


def test_keywords_are_lowercased(tmp_path: Path) -> None:
    data = scenario_data()
    data["profile"]["answers"][0]["keywords"] = ["Time Of Day"]
    scenario = load_scenario(write_scenario(tmp_path, data))
    assert scenario.profile.answers[0].keywords == ("time of day",)


def test_goal_is_a_start_plan_input(tmp_path: Path) -> None:
    data = scenario_data(goal={"term": "SP27", "target_credits": 12})
    assert load_scenario(write_scenario(tmp_path, data)).start_input.target_credits == Decimal(12)


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"surprise": 1}, "surprise"),
        ({"messages": []}, "messages"),
        ({"messages": ["a", "b", "c", "d"]}, "messages"),
        ({"messages": ["x" * 2001]}, "messages.0"),
        ({"busy": {"weekly": [{"day": "MO", "start": "11:00", "end": "09:00"}]}}, "busy"),
        ({"busy": {"weekly": [], "extra": []}}, "busy.extra"),
        ({"goal": {"term": "FA26", "target_credits": 15}}, "goal.term"),
        ({"expected_courses": ["info2950"]}, "expected_courses.0"),
        ({"expected_constraints": [{"kind": "lunch"}]}, "expected_constraints.0.kind"),
        ({"story_refs": ["story 7"]}, "story_refs.0"),
    ],
)
def test_bad_fields_are_rejected(tmp_path: Path, changes: dict[str, object], field: str) -> None:
    path = write_scenario(tmp_path, scenario_data(**changes))
    with pytest.raises(ScenarioError) as info:
        load_scenario(path)
    assert info.value.message.startswith(f"scenario S1.yaml: {field}")


def test_profile_answer_over_limit_is_rejected(tmp_path: Path) -> None:
    data = scenario_data()
    data["profile"]["answers"][0]["answer"] = "y" * 2001
    with pytest.raises(ScenarioError, match="profile.answers.0.answer"):
        load_scenario(write_scenario(tmp_path, data))


def test_error_never_echoes_content(tmp_path: Path) -> None:
    student_text = "my private note 12345"
    data = scenario_data(messages=[student_text + "\x01"])
    with pytest.raises(ScenarioError) as info:
        load_scenario(write_scenario(tmp_path, data))
    assert student_text not in info.value.message


def test_id_must_match_file_name(tmp_path: Path) -> None:
    path = write_scenario(tmp_path, scenario_data(), name="S2")
    with pytest.raises(ScenarioError, match="match the file name"):
        load_scenario(path)


@pytest.mark.parametrize("text", ["not: [valid", "- a list\n- not a mapping\n"])
def test_bad_yaml(tmp_path: Path, text: str) -> None:
    path = tmp_path / "S1.yaml"
    path.write_text(text)
    with pytest.raises(ScenarioError, match="scenario S1.yaml"):
        load_scenario(path)


def test_yaml_tags_are_not_constructed(tmp_path: Path) -> None:
    path = tmp_path / "S1.yaml"
    path.write_text("!!python/object/apply:os.system ['true']\n")
    with pytest.raises(ScenarioError, match="not valid YAML"):
        load_scenario(path)


def test_load_all_in_id_order_and_select(tmp_path: Path) -> None:
    for sid in ("S10", "S2", "S7"):
        write_scenario(tmp_path, scenario_data(id=sid))
    assert [s.id for s in load_scenarios(tmp_path)] == ["S2", "S7", "S10"]
    assert [s.id for s in load_scenarios(tmp_path, ["S7", "S2", "S7"])] == ["S2", "S7"]


def test_unknown_id_is_an_error(tmp_path: Path) -> None:
    write_scenario(tmp_path, scenario_data())
    with pytest.raises(ScenarioError, match="unknown scenario ID: S9"):
        load_scenarios(tmp_path, ["S1", "S9"])


def test_one_bad_file_stops_everything_even_if_not_selected(tmp_path: Path) -> None:
    write_scenario(tmp_path, scenario_data())
    write_scenario(tmp_path, scenario_data(id="S2", messages=[]))
    with pytest.raises(ScenarioError, match="S2.yaml"):
        load_scenarios(tmp_path, ["S1"])


def test_missing_or_empty_folder(tmp_path: Path) -> None:
    with pytest.raises(ScenarioError, match="not found"):
        load_scenarios(tmp_path / "nope")
    with pytest.raises(ScenarioError, match="no .yaml files"):
        load_scenarios(tmp_path)
