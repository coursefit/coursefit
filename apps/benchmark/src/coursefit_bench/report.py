"""The comparison report (BR-REP-1 to 4; NFR-U8-R3, P1, C2, C4, D2).

``report.json`` is the full ``BenchmarkReport``; ``report.md`` is built with plain string
formatting for people to read. Each benchmark writes a new folder named by its UTC start
time; an existing folder is never reused.
"""

import hashlib
import platform
import statistics
import subprocess  # noqa: S404  (fixed arguments, no shell; tech-stack-decisions.md)
from collections.abc import Sequence
from importlib import metadata
from pathlib import Path

from coursefit_bench.records import (
    BenchmarkReport,
    FileHash,
    ModelSummary,
    PackageVersion,
    Provenance,
    RunRecord,
)
from coursefit_bench.runner import SHORTLIST_TARGET_S, BenchRun
from coursefit_bench.snapshot import Snapshot

PACKAGES = (
    "coursefit-bench",
    "coursefit-contracts",
    "coursefit-platform",
    "coursefit-cornell",
    "coursefit-schedule",
    "coursefit-recommend",
    "coursefit-planning",
)
PRODUCTION_NOTE = (
    "Shortlist latency is measured in process. Production adds the MCP host, API Gateway, "
    "Lambda and network overhead, which U6's deployment checks measure (NFR-U8-P1)."
)


# ---------------------------------------------------------------- provenance


def file_hash(path: Path) -> FileHash:
    return FileHash(name=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def _git(*args: str) -> str | None:
    try:
        done = subprocess.run(  # noqa: S603
            ["git", *args],  # noqa: S607  (git from PATH, fixed arguments)
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout


def git_state() -> tuple[str, bool | None]:
    """The commit and whether there are uncommitted changes; ``unknown`` without git."""
    commit = _git("rev-parse", "HEAD")
    if commit is None:
        return "unknown", None
    status = _git("status", "--porcelain")
    return commit.strip(), (None if status is None else bool(status.strip()))


def package_versions() -> tuple[PackageVersion, ...]:
    found = []
    for name in PACKAGES:
        try:
            found.append(PackageVersion(name=name, version=metadata.version(name)))
        except metadata.PackageNotFoundError:
            found.append(PackageVersion(name=name, version="unknown"))
    return tuple(found)


# ---------------------------------------------------------------- summary


def _median(values: Sequence[float]) -> float | None:
    return statistics.median(values) if values else None


def summarise(models: Sequence[str], runs: Sequence[RunRecord]) -> tuple[ModelSummary, ...]:
    """One summary per model, in run order (BR-REP-2, NFR-U8-R2, NFR-U8-C4)."""
    summaries = []
    for model_id in models:
        mine = [r for r in runs if r.model_id == model_id]
        ran = [r for r in mine if r.outcome != "skipped_budget"]
        completed = [r for r in mine if r.outcome == "results"]
        latencies = [r.shortlist_latency_s for r in completed if r.shortlist_latency_s is not None]
        known = sum(r.known_cost_usd for r in ran)
        complete = all(r.cost_complete for r in ran)
        summaries.append(
            ModelSummary(
                model_id=model_id,
                runs=len(mine),
                completed=len(completed),
                failed=sum(r.outcome == "failed" for r in mine),
                skipped_budget=sum(r.outcome == "skipped_budget" for r in mine),
                violations=sum(len(r.violations) for r in mine),
                median_shortlist_latency_s=_median(latencies),
                min_shortlist_latency_s=min(latencies, default=None),
                max_shortlist_latency_s=max(latencies, default=None),
                met_60s=sum(bool(r.met_60s) for r in completed),
                total_cost_usd=known if complete else None,
                known_cost_usd=known,
                cost_per_run_usd=(known / len(ran)) if ran and complete else None,
                mean_questions=statistics.fmean(r.questions_asked for r in ran) if ran else None,
                expected_hits=sum(len(r.expected_hits) for r in mine),
                expected_total=sum(r.expected_total for r in mine),
                default_answers=sum(r.default_answers for r in mine),
            )
        )
    return tuple(summaries)


def build_report(
    bench: BenchRun,
    *,
    models: Sequence[str],
    scenario_ids: Sequence[str],
    snapshot: Snapshot,
    scenario_files: Sequence[Path],
    rule_file: Path,
    repeat: int,
    max_cost: float,
) -> BenchmarkReport:
    commit, dirty = git_state()
    answered = tuple(dict.fromkeys(m for r in bench.runs for m in r.answering_models))
    provenance = Provenance(
        git_commit=commit,
        git_dirty=dirty,
        models_requested=tuple(models),
        models_answered=answered,
        snapshot=FileHash(name=snapshot.path.name, sha256=snapshot.sha256),
        scenario_files=tuple(file_hash(p) for p in scenario_files),
        rule_file=file_hash(rule_file),
        repeat=repeat,
        max_cost_usd=max_cost,
        python_version=platform.python_version(),
        package_versions=package_versions(),
        started_at=bench.started_at,
        finished_at=bench.finished_at,
    )
    return BenchmarkReport(
        started_at=bench.started_at,
        models=tuple(models),
        scenarios=tuple(scenario_ids),
        snapshot=f"{snapshot.path.name} sha256:{snapshot.sha256}",
        provenance=provenance,
        interrupted=bench.interrupted,
        runs=bench.runs,
        summary=summarise(models, bench.runs),
        zero_violations=all(not r.violations for r in bench.runs),
        budget_skips=sum(r.outcome == "skipped_budget" for r in bench.runs),
        cost_lower_bound=bench.cost_lower_bound,
    )


def exit_code(report: BenchmarkReport) -> int:
    """130 interrupted; 1 a violation or a budget skip; else 0 (BR-REP-3, NFR-U8-C3)."""
    if report.interrupted:
        return 130
    if not report.zero_violations or report.budget_skips:
        return 1
    return 0


# ---------------------------------------------------------------- writing


def write_report(report: BenchmarkReport, results_dir: Path) -> Path:
    """Write ``report.json`` and ``report.md`` to a new folder; never overwrite (BR-REP-1)."""
    stamp = report.started_at.strftime("%Y-%m-%dT%H-%M-%SZ")
    folder = results_dir / stamp
    suffix = 1
    results_dir.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            folder.mkdir()
            break
        except FileExistsError:
            suffix += 1
            folder = results_dir / f"{stamp}-{suffix}"
    (folder / "report.json").write_text(report.model_dump_json(indent=2) + "\n")
    (folder / "report.md").write_text(render_markdown(report))
    return folder


def load_report(path: Path) -> BenchmarkReport:
    return BenchmarkReport.model_validate_json(path.read_text())


# ---------------------------------------------------------------- markdown


def _num(value: float | None, digits: int = 1, unit: str = "") -> str:
    return "-" if value is None else f"{value:.{digits}f}{unit}"


def _money(value: float | None, known: float | None = None) -> str:
    if value is not None:
        return f"${value:.4f}"
    return f">= ${known:.4f}" if known is not None else "-"


def _yes(value: bool | None) -> str:
    return "-" if value is None else ("yes" if value else "no")


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def render_markdown(report: BenchmarkReport) -> str:
    lines: list[str] = []
    add = lines.append
    p = report.provenance
    add(f"# CourseFit model benchmark, {report.started_at:%Y-%m-%d %H:%M} UTC")
    add("")
    if report.interrupted:
        add("**Interrupted:** this report covers only the runs completed before Ctrl-C.")
        add("")

    add("## Settings")
    add("")
    add(f"- Models: {', '.join(report.models)}")
    add(f"- Scenarios: {', '.join(report.scenarios)}")
    add(f"- Snapshot: `{report.snapshot}`")
    add(f"- Rule file: `{p.rule_file.name}` sha256:{p.rule_file.sha256}")
    for f in p.scenario_files:
        add(f"- Scenario file `{f.name}` sha256:{f.sha256}")
    dirty = {True: " (uncommitted changes)", False: "", None: ""}[p.git_dirty]
    add(f"- Commit: `{p.git_commit}`{dirty}")
    add(f"- Repeat: {p.repeat}; spending cap: ${p.max_cost_usd:.2f}")
    add(f"- Models that answered: {', '.join(p.models_answered) or '-'}")
    add(f"- Python {p.python_version}; finished {p.finished_at:%Y-%m-%d %H:%M:%S} UTC")
    add("")

    add("## Summary by model")
    add("")
    add(
        "| Model | Runs | Completed | Failed | Skipped (cap) | Violations | Median shortlist s "
        "| Range s | Met 60 s | Total cost | Cost per run | Mean questions | Expected hits "
        "| Default answers |"
    )
    add("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for s in report.summary:
        span = (
            f"{_num(s.min_shortlist_latency_s)}-{_num(s.max_shortlist_latency_s)}"
            if s.min_shortlist_latency_s is not None
            else "-"
        )
        add(
            f"| {s.model_id} | {s.runs} | {s.completed} | {s.failed} | {s.skipped_budget} "
            f"| {s.violations} | {_num(s.median_shortlist_latency_s)} | {span} "
            f"| {s.met_60s}/{s.completed} | {_money(s.total_cost_usd, s.known_cost_usd)} "
            f"| {_money(s.cost_per_run_usd)} | {_num(s.mean_questions)} "
            f"| {s.expected_hits}/{s.expected_total} | {s.default_answers} |"
        )
    add("")
    if report.cost_lower_bound:
        add(
            "Some attempts reported no cost, so totals marked `>=` are lower bounds, and the "
            "spending cap was checked against a lower bound (NFR-U8-C2)."
        )
        add("")

    add("## Runs")
    add("")
    add(
        "| Scenario | Model | Repeat | Outcome | Questions | Shortlist s | Margin to 60 s "
        "| Met 60 s | Cost | Violations | Expected hits | Interpretation OK |"
    )
    add("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in report.runs:
        margin = (
            None if r.shortlist_latency_s is None else SHORTLIST_TARGET_S - r.shortlist_latency_s
        )
        outcome = r.outcome + (f" ({r.error_code})" if r.error_code else "")
        add(
            f"| {r.scenario_id} | {r.model_id} | {r.repeat} | {outcome} | {r.questions_asked} "
            f"| {_num(r.shortlist_latency_s)} | {_num(margin)} | {_yes(r.met_60s)} "
            f"| {_money(r.cost_usd, r.known_cost_usd)} | {len(r.violations)} "
            f"| {len(r.expected_hits)}/{r.expected_total} | {_yes(r.interpretation_ok)} |"
        )
    add("")
    add(PRODUCTION_NOTE)
    add("")
    flagged = [r for r in report.runs if r.violations or r.outcome == "conflict"]
    if flagged:
        add("### Flagged runs")
        add("")
        for r in flagged:
            for v in r.violations:
                add(
                    f"- {r.scenario_id} / {r.model_id} #{r.repeat}: {v.kind} {v.course_id or ''} "
                    f"({_cell(v.detail)})"
                )
            if r.outcome == "conflict":
                add(
                    f"- {r.scenario_id} / {r.model_id} #{r.repeat}: conflict (no MVP scenario "
                    "expects one)"
                )
        add("")

    add("## Shortlists and conversations")
    add("")
    for scenario_id in report.scenarios:
        add(f"### {scenario_id}")
        add("")
        for r in (x for x in report.runs if x.scenario_id == scenario_id):
            add(f"#### {r.model_id}, repeat {r.repeat}: {r.outcome}")
            add("")
            for t in r.turns:
                who = "Student" if t.source == "scenario" else f"Profile ({t.matched})"
                add(f"{t.index}. {who}: {_cell(t.sent)}")
                for note in t.revealed:
                    add(f"   - Read as: {_cell(note)}")
                if t.question:
                    add(f"   - Model asks: {_cell(t.question)}")
                add(f"   - {t.kind}, {t.latency_s:.1f} s")
            if r.shortlist:
                add("")
                add("| Rank | Course | Title | Hit | Explanation |")
                add("|---|---|---|---|---|")
                for item in r.shortlist:
                    hit = "yes" if item.course_code in r.expected_hits else ""
                    add(
                        f"| {item.rank} | {item.course_code} | {_cell(item.title)} | {hit} "
                        f"| {_cell(item.explanation)} |"
                    )
            add("")

    add("## Done when")
    add("")
    ran_models = {r.model_id for r in report.runs if r.outcome != "skipped_budget"}
    add(
        f"- At least two models ran: {'yes' if len(ran_models) >= 2 else 'no'} "
        f"({len(ran_models)})"
    )
    add(f"- Zero constraint violations: {'yes' if report.zero_violations else 'no'}")
    add("")
    return "\n".join(lines)
