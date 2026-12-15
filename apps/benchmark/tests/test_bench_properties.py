"""Properties P-U8-1, 2, 3 and 6 (FD §6; NFR-U8-M3; PBT-02, 03, 07, 08, 09).

Generators live in this module (PBT-07). Example counts come from the shared ``dev`` and
``ci`` profiles in the root conftest (PBT-08); failures print a replay blob under ``ci``.
"""

from datetime import UTC, datetime

from bench_support import recommend, shipped_courses, timed_courses
from hypothesis import given
from hypothesis import strategies as st

from coursefit_bench.checks import check_hard_constraints
from coursefit_bench.records import (
    BenchmarkReport,
    FileHash,
    PackageVersion,
    Provenance,
    RunRecord,
    ShortlistItem,
    TurnRecord,
    Violation,
)
from coursefit_bench.responder import DEFAULT_MATCH, ScriptedResponder, _pattern
from coursefit_bench.scenarios import ScriptedAnswer, StudentProfile
from coursefit_bench.usage import UsageCollector, total_cost
from coursefit_contracts import Course, Meeting, SectionCombination
from coursefit_recommend import AttemptUsage
from coursefit_schedule.testing.builders import plan_with, weekly

# ---------------------------------------------------------------- generators

WORDS = ["time", "morning", "workload", "credits", "online", "lab", "data", "major", "hours"]
words = st.sampled_from(WORDS)
keyword = st.lists(words, min_size=1, max_size=2).map(" ".join)
answer_text = st.text(
    alphabet=st.characters(categories=("L", "N", "Zs", "P")), min_size=1, max_size=80
).filter(lambda s: s.strip())
profiles = st.builds(
    StudentProfile,
    answers=st.lists(
        st.builds(
            ScriptedAnswer,
            keywords=st.lists(keyword, min_size=1, max_size=4, unique=True).map(tuple),
            answer=answer_text,
        ),
        min_size=1,
        max_size=6,
    ).map(tuple),
    default_answer=answer_text,
)
filler = st.sampled_from(["what", "do", "you", "prefer", "?", "sometimes", "timetable", ","])
questions = st.lists(st.one_of(words, filler), max_size=12).map(" ".join)

safe_text = st.text(alphabet=st.characters(exclude_categories=["Cs"]), max_size=40)
seconds = st.floats(min_value=0, max_value=200, allow_nan=False)
costs = st.one_of(st.none(), st.floats(min_value=0, max_value=1, allow_nan=False))


# ---------------------------------------------------------------- P-U8-1 (PBT-03)


@given(profiles, questions)
def test_p_u8_1_responder_is_deterministic_and_first_match_wins(
    profile: StudentProfile, question: str
) -> None:
    responder = ScriptedResponder()
    first = responder.answer(profile, question)
    assert responder.answer(profile, question) == first  # same input, same answer
    matching = [
        (entry, k)
        for entry in profile.answers
        for k in entry.keywords
        if _pattern(k).search(question)
    ]
    if matching:
        entry, k = matching[0]
        assert (first.text, first.matched) == (entry.answer, k)
    else:
        assert (first.text, first.matched) == (profile.default_answer, DEFAULT_MATCH)


@given(profiles, questions)
def test_p_u8_1_a_question_naming_a_keyword_never_gets_the_default(
    profile: StudentProfile, question: str
) -> None:
    k = profile.answers[0].keywords[0]
    answered = ScriptedResponder().answer(profile, f"{question} {k.upper()}?")
    assert answered.matched != DEFAULT_MATCH


# ---------------------------------------------------------------- P-U8-2


TIMED = timed_courses(60)
BY_ID = {c.id: c for c in shipped_courses()}


@given(st.sampled_from(TIMED))
def test_p_u8_2_overlap_is_always_a_violation_and_a_fit_never_is(
    item: tuple[Course, SectionCombination, Meeting],
) -> None:
    course, combo, meeting = item
    rec = recommend(course, combo)
    assert check_hard_constraints([rec], plan_with(), BY_ID) == []
    assert meeting.start_time is not None and meeting.end_time is not None
    busy = [weekly(meeting.days[0], f"{meeting.start_time:%H:%M}", f"{meeting.end_time:%H:%M}")]
    found = check_hard_constraints([rec], plan_with(weekly=busy), BY_ID)
    assert [v.kind for v in found] == ["hard_constraint"]


# ---------------------------------------------------------------- P-U8-3


@given(st.lists(costs, max_size=12))
def test_p_u8_3_cost_is_the_sum_of_attempts(attempt_costs: list[float | None]) -> None:
    collector = UsageCollector()
    collector.start_run()
    for cost in attempt_costs:
        collector("rank", AttemptUsage("m/a", "success", 1.0, False, cost_usd=cost))
    total = total_cost(collector.run_attempts)
    assert total.known == sum(c for c in attempt_costs if c is not None)
    assert total.complete == (None not in attempt_costs)
    assert total.value == (total.known if total.complete else None)


# ---------------------------------------------------------------- P-U8-6 (PBT-02)

turns = st.builds(
    TurnRecord,
    index=st.integers(1, 10),
    sent=safe_text,
    source=st.sampled_from(["scenario", "responder"]),
    matched=st.one_of(st.none(), safe_text),
    kind=st.sampled_from(["question", "results", "conflict", "ack", "error"]),
    question=st.one_of(st.none(), safe_text),
    revealed=st.lists(safe_text, max_size=3).map(tuple),
    latency_s=seconds,
    cost_usd=costs,
)
items = st.builds(
    ShortlistItem,
    rank=st.integers(1, 5),
    course_id=safe_text,
    course_code=safe_text,
    title=safe_text,
    combination_id=safe_text,
    explanation=safe_text,
)
violations = st.builds(
    Violation,
    kind=st.sampled_from(["hard_constraint", "not_in_roster", "fallback_used"]),
    course_id=st.one_of(st.none(), safe_text),
    detail=safe_text,
)
records = st.builds(
    RunRecord,
    scenario_id=st.sampled_from(["S1", "S2", "S7"]),
    model_id=st.sampled_from(["m/a", "m/b"]),
    repeat=st.integers(1, 5),
    outcome=st.sampled_from(["results", "conflict", "no_shortlist", "failed", "skipped_budget"]),
    error_code=st.one_of(st.none(), st.sampled_from(["model_unavailable", "internal"])),
    turns=st.lists(turns, max_size=3).map(tuple),
    questions_asked=st.integers(0, 10),
    shortlist=st.lists(items, max_size=3).map(tuple),
    shortlist_latency_s=st.one_of(st.none(), seconds),
    met_60s=st.one_of(st.none(), st.booleans()),
    cost_usd=costs,
    known_cost_usd=st.floats(min_value=0, max_value=5, allow_nan=False),
    cost_complete=st.booleans(),
    violations=st.lists(violations, max_size=2).map(tuple),
    interpretation_ok=st.one_of(st.none(), st.booleans()),
)
T0 = datetime(2026, 12, 15, 5, tzinfo=UTC)
PROVENANCE = Provenance(
    git_commit="abc",
    git_dirty=False,
    models_requested=("m/a", "m/b"),
    models_answered=("m/a",),
    snapshot=FileHash(name="roster.json", sha256="0" * 64),
    scenario_files=(FileHash(name="S1.yaml", sha256="1" * 64),),
    rule_file=FileHash(name="2026-27.yaml", sha256="2" * 64),
    repeat=1,
    max_cost_usd=5.0,
    python_version="3.12.0",
    package_versions=(PackageVersion(name="coursefit-bench", version="0.1.0"),),
    started_at=T0,
    finished_at=T0,
)


@given(st.lists(records, max_size=4), st.booleans())
def test_p_u8_6_report_json_round_trips(runs: list[RunRecord], interrupted: bool) -> None:
    report = BenchmarkReport(
        started_at=T0,
        models=("m/a", "m/b"),
        scenarios=("S1", "S2", "S7"),
        snapshot="roster.json sha256:" + "0" * 64,
        provenance=PROVENANCE,
        interrupted=interrupted,
        runs=tuple(runs),
        summary=(),
        zero_violations=all(not r.violations for r in runs),
    )
    assert BenchmarkReport.model_validate_json(report.model_dump_json()) == report
