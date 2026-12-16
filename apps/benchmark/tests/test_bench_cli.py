"""The command: setup errors exit 2 before any model call; results exit 0 or 1 (BR-REP-3)."""

from pathlib import Path

import pytest
from bench_support import (
    RULE_FILE,
    S1_STEPS,
    SHIPPED_SCENARIOS,
    SHIPPED_SNAPSHOT,
    OnAttempt,
    Reply,
    ScriptGateway,
    scenario_data,
    scripted,
    write_scenario,
)

from coursefit_bench.cli import KEY_VARIABLE, main
from coursefit_bench.report import load_report
from coursefit_bench.runner import GatewayFactory


class Factory:
    """Counts gateways and calls, so tests can prove no model call happened."""

    def __init__(self, reply: Reply, *, answered_by: str | None = None, cost: float = 0.001):
        self.reply = reply
        self.answered_by = answered_by
        self.cost = cost
        self.gateways: list[ScriptGateway] = []

    def __call__(self, model_id: str, on_attempt: OnAttempt) -> ScriptGateway:
        gateway = ScriptGateway(
            self.reply, on_attempt, model_id=model_id, answered_by=self.answered_by, cost=self.cost
        )
        self.gateways.append(gateway)
        return gateway

    @property
    def calls(self) -> int:
        return sum(len(g.calls) for g in self.gateways)


def args(tmp_path: Path, *extra: str) -> list[str]:
    return [
        "run",
        "--models",
        "m/a",
        "--scenarios",
        "S1",
        "--snapshot",
        str(SHIPPED_SNAPSHOT),
        "--scenario-dir",
        str(SHIPPED_SCENARIOS),
        "--rules",
        str(RULE_FILE),
        "--results",
        str(tmp_path / "results"),
        *extra,
    ]


def only_report(tmp_path: Path) -> Path:
    (folder,) = (tmp_path / "results").iterdir()
    return folder


def test_clean_run_exits_0_and_writes_the_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    factory = Factory(scripted(*S1_STEPS))
    assert main(args(tmp_path), factory=factory) == 0
    out = capsys.readouterr()
    assert "zero violations: yes" in out.out
    assert "[1/1] S1 m/a #1: results" in out.err
    folder = only_report(tmp_path)
    assert (folder / "report.md").exists()
    assert load_report(folder / "report.json").zero_violations


def test_a_violation_exits_1(tmp_path: Path) -> None:
    factory = Factory(scripted(*S1_STEPS), answered_by="m/other")
    assert main(args(tmp_path), factory=factory) == 1


def test_a_budget_skip_exits_1(tmp_path: Path) -> None:
    factory: GatewayFactory = Factory(scripted(*S1_STEPS), cost=1.0)
    code = main(args(tmp_path, "--repeat", "2", "--max-cost", "0.5"), factory=factory)
    assert code == 1
    report = load_report(only_report(tmp_path) / "report.json")
    assert [r.outcome for r in report.runs] == ["results", "skipped_budget"]


def test_missing_key_exits_2_naming_only_the_variable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(KEY_VARIABLE, raising=False)
    assert main(args(tmp_path)) == 2
    assert f"missing required environment variable {KEY_VARIABLE}" in capsys.readouterr().err
    assert not (tmp_path / "results").exists()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (["--models", "bad model!"], "invalid model ID"),
        (["--scenarios", "S9"], "unknown scenario ID: S9"),
        (["--snapshot", "missing.json"], "snapshot missing.json: file not found"),
        (["--rules", "missing.yaml"], "rule file missing.yaml: missing or invalid"),
    ],
)
def test_setup_errors_exit_2_before_any_model_call(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], change: list[str], message: str
) -> None:
    factory = Factory(scripted(*S1_STEPS))
    assert main([*args(tmp_path), *change], factory=factory) == 2
    assert message in capsys.readouterr().err
    assert factory.calls == 0


def test_a_broken_scenario_file_exits_2(tmp_path: Path) -> None:
    folder = tmp_path / "scenarios"
    write_scenario(folder, scenario_data(expected_courses=["ZZZZ 9999"], busy=None))
    factory = Factory(scripted(*S1_STEPS))
    assert main([*args(tmp_path), "--scenario-dir", str(folder)], factory=factory) == 2
    assert factory.calls == 0


@pytest.mark.parametrize("bad", [["--repeat", "6"], ["--repeat", "0"], ["--max-cost", "0"]])
def test_option_limits(tmp_path: Path, bad: list[str]) -> None:
    with pytest.raises(SystemExit) as info:
        main([*args(tmp_path), *bad], factory=Factory(scripted()))
    assert info.value.code == 2


def test_interrupt_writes_the_partial_report_and_exits_130(tmp_path: Path) -> None:
    import asyncio

    from coursefit_contracts._base import ContractModel
    from coursefit_recommend import ModelUnavailable
    from coursefit_recommend.model_types import Interpretation, TaskName

    def stop_on_second_run(task: TaskName, n: int) -> ContractModel | BaseException:
        if n == 1:
            return ModelUnavailable()
        current = asyncio.current_task()
        if current is not None:
            current.cancel()  # what Ctrl-C does to asyncio.run's main task
        return Interpretation()

    code = main(args(tmp_path, "--repeat", "3"), factory=Factory(stop_on_second_run))
    assert code == 130
    report = load_report(only_report(tmp_path) / "report.json")
    assert report.interrupted is True
    assert [r.outcome for r in report.runs] == ["failed"]
