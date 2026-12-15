"""Run records and the report (domain-entities.md §3).

Frozen models that reject unknown fields, so ``report.json`` loads back into an equal
``BenchmarkReport`` (P-U8-6). Records hold synthetic scenario text and model output only,
never a key (BR-REP-4).
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

Detail = Annotated[str, StringConstraints(max_length=300)]
TurnKind = Literal["question", "results", "conflict", "ack", "error"]
Outcome = Literal["results", "conflict", "no_shortlist", "failed", "skipped_budget"]
ViolationKind = Literal["hard_constraint", "not_in_roster", "fallback_used"]


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TurnRecord(Record):
    index: int = Field(ge=1)
    sent: str
    source: Literal["scenario", "responder"]
    matched: str | None = None
    kind: TurnKind
    question: str | None = None
    revealed: tuple[str, ...] = ()
    latency_s: float = Field(ge=0)
    cost_usd: float | None = None


class ShortlistItem(Record):
    rank: int = Field(ge=1)
    course_id: str
    course_code: str
    title: str
    combination_id: str
    explanation: str


class Violation(Record):
    kind: ViolationKind
    course_id: str | None = None
    detail: Detail


class RunRecord(Record):
    scenario_id: str
    model_id: str
    repeat: int = Field(ge=1)
    outcome: Outcome
    error_code: str | None = None
    turns: tuple[TurnRecord, ...] = ()
    questions_asked: int = Field(default=0, ge=0)
    default_answers: int = Field(default=0, ge=0)
    shortlist: tuple[ShortlistItem, ...] = ()
    shortlist_latency_s: float | None = None
    met_60s: bool | None = None
    total_latency_s: float = Field(default=0.0, ge=0)
    cost_usd: float | None = 0.0
    known_cost_usd: float = Field(default=0.0, ge=0)
    """The sum of the costs that were reported; ``cost_usd`` is null when any is missing."""
    cost_complete: bool = True
    attempts: int = Field(default=0, ge=0)
    answering_models: tuple[str, ...] = ()
    violations: tuple[Violation, ...] = ()
    expected_hits: tuple[str, ...] = ()
    expected_total: int = Field(default=0, ge=0)
    interpretation_ok: bool | None = None


class ModelSummary(Record):
    model_id: str
    runs: int
    completed: int
    failed: int
    skipped_budget: int
    violations: int
    median_shortlist_latency_s: float | None
    min_shortlist_latency_s: float | None
    max_shortlist_latency_s: float | None
    met_60s: int
    total_cost_usd: float | None
    known_cost_usd: float
    cost_per_run_usd: float | None
    mean_questions: float | None
    expected_hits: int
    expected_total: int
    default_answers: int


class FileHash(Record):
    name: str
    sha256: str


class PackageVersion(Record):
    name: str
    version: str


class Provenance(Record):
    """What the report ran on (NFR-U8-R3)."""

    git_commit: str
    git_dirty: bool | None
    models_requested: tuple[str, ...]
    models_answered: tuple[str, ...]
    snapshot: FileHash
    scenario_files: tuple[FileHash, ...]
    rule_file: FileHash
    repeat: int
    max_cost_usd: float
    python_version: str
    package_versions: tuple[PackageVersion, ...]
    started_at: AwareDatetime
    finished_at: AwareDatetime


class BenchmarkReport(Record):
    started_at: AwareDatetime
    models: tuple[str, ...]
    scenarios: tuple[str, ...]
    snapshot: str
    provenance: Provenance
    interrupted: bool = False
    runs: tuple[RunRecord, ...]
    summary: tuple[ModelSummary, ...]
    zero_violations: bool
    budget_skips: int = 0
    cost_lower_bound: bool = False
    """True when the cap was checked against a total with a missing cost (NFR-U8-C2)."""


def utc_folder_name(moment: datetime) -> str:
    """``2026-12-15T05-05-00Z``: sortable and safe on every file system (BR-REP-1)."""
    return moment.strftime("%Y-%m-%dT%H-%M-%SZ")
