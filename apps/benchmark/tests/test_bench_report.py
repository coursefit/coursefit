"""The report: summary, exit codes, folders, markdown, provenance (BR-REP-1 to 4, NFR-U8-R3)."""

import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from bench_support import RULE_FILE, SHIPPED_SCENARIOS, SHIPPED_SNAPSHOT

from coursefit_bench.records import BenchmarkReport, RunRecord, ShortlistItem, TurnRecord, Violation
from coursefit_bench.report import (
    PRODUCTION_NOTE,
    build_report,
    exit_code,
    git_state,
    load_report,
    render_markdown,
    summarise,
    write_report,
)
from coursefit_bench.runner import BenchRun
from coursefit_bench.snapshot import load_snapshot

T0 = datetime(2026, 12, 15, 5, 0, tzinfo=UTC)


def run(model: str = "m/a", outcome: str = "results", **changes: object) -> RunRecord:
    base: dict[str, object] = {
        "scenario_id": "S1",
        "model_id": model,
        "repeat": 1,
        "outcome": outcome,
        "turns": (
            TurnRecord(
                index=1,
                sent="I work Fridays after noon.",
                source="scenario",
                kind="results",
                revealed=("Read as: busy every Friday from 12:00",),
                latency_s=12.0,
                cost_usd=0.01,
            ),
        ),
        "shortlist": (
            ShortlistItem(
                rank=1,
                course_id="INFO-2950",
                course_code="INFO 2950",
                title="Introduction to Data Science",
                combination_id="c1",
                explanation="Data | analysis",
            ),
        ),
        "shortlist_latency_s": 12.0,
        "met_60s": True,
        "total_latency_s": 12.0,
        "cost_usd": 0.01,
        "known_cost_usd": 0.01,
        "attempts": 3,
        "answering_models": (model,),
        "expected_hits": ("INFO 2950",),
        "expected_total": 3,
        "interpretation_ok": True,
    }
    base.update(changes)
    return RunRecord.model_validate(base)


def bench(*runs: RunRecord, interrupted: bool = False) -> BenchRun:
    return BenchRun(
        runs=runs,
        started_at=T0,
        finished_at=T0,
        interrupted=interrupted,
        spent_known_usd=sum(r.known_cost_usd for r in runs),
        cost_lower_bound=any(not r.cost_complete for r in runs),
    )


def report_of(*runs: RunRecord, interrupted: bool = False) -> BenchmarkReport:
    return build_report(
        bench(*runs, interrupted=interrupted),
        models=list(dict.fromkeys(r.model_id for r in runs)) or ["m/a"],
        scenario_ids=["S1"],
        snapshot=load_snapshot(SHIPPED_SNAPSHOT),
        scenario_files=[SHIPPED_SCENARIOS / "S1.yaml"],
        rule_file=RULE_FILE,
        repeat=1,
        max_cost=5.0,
    )


def test_summary_per_model() -> None:
    runs = [
        run(shortlist_latency_s=10.0),
        run(shortlist_latency_s=30.0, repeat=2),
        run(outcome="failed", shortlist=(), shortlist_latency_s=None, met_60s=None, repeat=3),
        run(outcome="skipped_budget", known_cost_usd=0.0, cost_usd=0.0, repeat=4),
        run(model="m/b", cost_usd=None, cost_complete=False, known_cost_usd=0.02),
    ]
    a, b = summarise(["m/a", "m/b"], runs)
    assert (a.runs, a.completed, a.failed, a.skipped_budget) == (4, 2, 1, 1)
    assert a.median_shortlist_latency_s == 20.0
    assert (a.min_shortlist_latency_s, a.max_shortlist_latency_s) == (10.0, 30.0)
    assert a.met_60s == 2
    assert a.total_cost_usd == pytest.approx(0.03)
    assert a.cost_per_run_usd == pytest.approx(0.01)  # skipped runs don't count
    assert b.total_cost_usd is None and b.known_cost_usd == 0.02


@pytest.mark.parametrize(
    ("runs", "interrupted", "code"),
    [
        ([run()], False, 0),
        ([run(outcome="failed", shortlist=())], False, 0),  # failures alone are results
        ([run(violations=(Violation(kind="hard_constraint", detail="x"),))], False, 1),
        ([run(), run(outcome="skipped_budget")], False, 1),
        ([run()], True, 130),
    ],
)
def test_exit_codes(runs: list[RunRecord], interrupted: bool, code: int) -> None:
    assert exit_code(report_of(*runs, interrupted=interrupted)) == code


def test_new_folder_each_time_and_round_trip(tmp_path: Path) -> None:
    report = report_of(run(), run(model="m/b"))
    first = write_report(report, tmp_path / "results")
    second = write_report(report, tmp_path / "results")
    assert first.name == "2026-12-15T05-00-00Z"
    assert second.name == "2026-12-15T05-00-00Z-2"
    assert load_report(first / "report.json") == report


def test_markdown_sections() -> None:
    report = report_of(run(), run(model="m/b"))
    text = render_markdown(report)
    for heading in (
        "## Settings",
        "## Summary by model",
        "## Runs",
        "## Shortlists",
        "## Done when",
    ):
        assert heading in text
    assert report.snapshot in text
    assert PRODUCTION_NOTE in text
    assert "Read as: busy every Friday from 12:00" in text
    assert "Data \\| analysis" in text  # table cells are escaped
    assert "At least two models ran: yes (2)" in text
    assert "Zero constraint violations: yes" in text
    assert "| 48.0 |" in text  # margin to 60 s


def test_provenance_records_files_and_versions() -> None:
    p = report_of(run()).provenance
    assert p.snapshot.sha256 == load_snapshot(SHIPPED_SNAPSHOT).sha256
    assert [f.name for f in p.scenario_files] == ["S1.yaml"]
    assert p.rule_file.name == "2026-27.yaml"
    assert {v.name for v in p.package_versions} >= {"coursefit-bench", "coursefit-planning"}
    assert p.models_answered == ("m/a",)


def test_git_missing_gives_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_git(*args: object, **kwargs: object) -> None:
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "run", no_git)
    assert git_state() == ("unknown", None)


def test_git_is_called_without_a_shell(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[dict[str, object]] = []

    def fake(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append({"args": args, **kwargs})
        return subprocess.CompletedProcess(args, 0, stdout="abc\n" if "HEAD" in args else "")

    monkeypatch.setattr(subprocess, "run", fake)
    assert git_state() == ("abc", False)
    assert all(call.get("shell") in (None, False) for call in seen)
    assert seen[0]["args"] == ["git", "rev-parse", "HEAD"]
