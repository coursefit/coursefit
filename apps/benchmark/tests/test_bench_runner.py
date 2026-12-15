"""The runner with a scripted model: outcomes, metrics, checks, budget, repeats, interrupts.

Covers BR-RUN-1 to 6, BR-MET-1 to 4, BR-CHK-3, NFR-U8-C1, R2, R5, L1, L2, and the
properties P-U8-4 (10-call cap) and P-U8-5 (a failure doesn't stop the benchmark).
"""

import asyncio
from datetime import time
from functools import cache

import pytest
from bench_support import (
    RULE_FILE,
    SHIPPED_SCENARIOS,
    OnAttempt,
    Reply,
    ScriptGateway,
    scripted,
    shipped_courses,
)

from coursefit_bench.records import RunRecord
from coursefit_bench.responder import ScriptedResponder
from coursefit_bench.runner import (
    MAX_SAY_CALLS,
    BenchRun,
    GatewayFactory,
    _interview,
    _Run,
    run_benchmark,
    run_scenario,
)
from coursefit_bench.scenarios import Scenario, load_scenarios
from coursefit_bench.usage import UsageCollector
from coursefit_contracts import BlockingConstraint, ConflictTurn, Course, TurnResult, Weekday
from coursefit_contracts._base import ContractModel
from coursefit_cornell.catalog import FileRuleCatalog
from coursefit_cornell.roster import InMemoryRosterRepository
from coursefit_recommend import ModelUnavailable
from coursefit_recommend.model_types import (
    ConstraintProposal,
    FollowUp,
    Interpretation,
    RankedItem,
    Ranking,
    SearchTerms,
    TaskName,
)

FR = Weekday.FR


@cache
def catalog() -> FileRuleCatalog:
    return FileRuleCatalog.from_file(RULE_FILE)


@cache
def scenarios() -> dict[str, Scenario]:
    return {s.id: s for s in load_scenarios(SHIPPED_SCENARIOS)}


def course(code: str) -> Course:
    subject, number = code.split()
    return next(c for c in shipped_courses() if (c.subject, c.catalog_number) == (subject, number))


def rank(code: str) -> Ranking:
    target = course(code)
    quote = " ".join(target.description.split()[:6])
    return Ranking(
        items=(
            RankedItem(
                course_id=target.id, explanation="Fits your interests.", evidence_quotes=(quote,)
            ),
        )
    )


def friday(end: time) -> ConstraintProposal:
    return ConstraintProposal(
        operation="add",
        kind="blocked_time",
        days=(FR,),
        start=time(12),
        end=end,
        interpretation="Busy every Friday afternoon",
    )


S1_STEPS: tuple[tuple[TaskName, ContractModel | BaseException], ...] = (
    (
        "interpret",
        Interpretation(
            interests=("data",),
            constraint_ops=(friday(time(23, 59)),),
            notes=("Read as: busy every Friday from 12:00",),
        ),
    ),
    ("follow_up", FollowUp(question="Do you prefer morning classes?", why_it_matters="Sections")),
    ("interpret", Interpretation(answered_question=True, wants_results=True)),
    ("expand_terms", SearchTerms(terms=("data science",))),
    ("rank", rank("INFO 2950")),
)


async def one_run(
    scenario_id: str, reply: Reply, *, answered_by: str | None = None, cost: float | None = 0.001
) -> tuple[RunRecord, ScriptGateway]:
    usage = UsageCollector()
    gateway = ScriptGateway(reply, usage, model_id="m/a", answered_by=answered_by, cost=cost)
    courses = shipped_courses()
    record = await run_scenario(
        scenarios()[scenario_id],
        "m/a",
        ScriptedResponder(),
        roster=InMemoryRosterRepository(courses),
        courses={c.id: c for c in courses},
        catalog=catalog(),
        gateway=gateway,
        usage=usage,
    )
    return record, gateway


async def test_s1_question_then_results() -> None:
    record, gateway = await one_run("S1", scripted(*S1_STEPS))
    assert record.outcome == "results"
    r = record
    assert gateway.calls == ["interpret", "follow_up", "interpret", "expand_terms", "rank"]
    assert [(t.kind, t.source) for t in r.turns] == [
        ("question", "scenario"),
        ("results", "responder"),
    ]
    first, second = r.turns
    assert first.question == "Do you prefer morning classes?"
    assert first.revealed == ("Read as: busy every Friday from 12:00",)
    assert second.matched == "morning"
    assert second.sent.startswith("Late mornings or afternoons")
    assert r.questions_asked == 1 and r.default_answers == 0
    assert [i.course_code for i in r.shortlist] == ["INFO 2950"]
    assert r.expected_hits == ("INFO 2950",)
    assert r.expected_total == 3
    assert r.interpretation_ok is True
    assert r.violations == ()
    assert r.shortlist_latency_s == second.latency_s
    assert r.met_60s is True
    assert r.attempts == 5 and r.answering_models == ("m/a",)
    assert r.cost_complete is True
    assert r.cost_usd == pytest.approx(0.005)
    assert first.cost_usd == pytest.approx(0.002)
    assert second.cost_usd == pytest.approx(0.003)


async def test_missing_cost_marks_the_run_incomplete() -> None:
    record, _ = await one_run("S1", scripted(*S1_STEPS), cost=None)
    assert record.cost_usd is None and record.cost_complete is False
    assert record.known_cost_usd == 0


async def test_model_failure_is_recorded_not_raised() -> None:
    record, _ = await one_run("S1", scripted(("interpret", ModelUnavailable())))
    r = record
    assert r.outcome == "failed"
    assert r.error_code == "model_unavailable"
    assert [t.kind for t in r.turns] == ["error"]
    assert r.attempts == 1 and r.cost_usd == 0.001  # billed too
    assert r.shortlist == () and r.met_60s is None


async def test_p_u8_4_a_model_that_asks_forever_stops_at_ten_calls() -> None:
    def forever(task: TaskName, n: int) -> ContractModel:
        return Interpretation(clarification="Which Fridays do you mean exactly?")

    record, _ = await one_run("S2", forever)
    assert record.outcome == "no_shortlist"
    assert len(record.turns) == MAX_SAY_CALLS
    assert record.default_answers == MAX_SAY_CALLS - 1


async def test_conflict_ends_the_run() -> None:
    # U5 rarely returns a conflict through a scripted model (async courses always fit),
    # so the runner's branch is driven directly with a stand-in for say.
    conflict = ConflictTurn(
        blocking_constraints=(
            BlockingConstraint(
                source="constraint", description="No classes after 00:01", affected_course_count=300
            ),
        )
    )
    sent: list[str] = []

    async def say(text: str, source: str, matched: str | None) -> TurnResult:
        sent.append(text)
        return conflict

    outcome = await _interview(scenarios()["S7"], ScriptedResponder(), _Run(), say)
    assert outcome == "conflict"
    assert sent == [scenarios()["S7"].messages[0]]  # the correction is never sent


S7_STEPS: tuple[tuple[TaskName, ContractModel | BaseException], ...] = (
    (
        "interpret",
        Interpretation(
            interests=("applied ai",),
            constraint_ops=(friday(time(23, 59)),),
            wants_results=True,
        ),
    ),
    ("expand_terms", SearchTerms(terms=("artificial intelligence", "applied ai"))),
    ("rank", rank("INFO 4730")),
    (
        "interpret",
        Interpretation(
            constraint_ops=(
                ConstraintProposal(
                    operation="edit",
                    reference=1,
                    kind="blocked_time",
                    days=(FR,),
                    start=time(12),
                    end=time(14),
                    interpretation="Busy Fridays 12:00-14:00",
                ),
            ),
            notes=("Changed: Fridays now end at 14:00",),
        ),
    ),
    ("expand_terms", SearchTerms(terms=("artificial intelligence", "applied ai"))),
    ("rank", rank("INFO 1720")),
)


async def test_s7_correction_is_sent_after_results_and_applied() -> None:
    record, _ = await one_run("S7", scripted(*S7_STEPS))
    r = record
    assert r.outcome == "results"
    assert [t.sent for t in r.turns] == list(scenarios()["S7"].messages)
    assert [i.course_code for i in r.shortlist] == ["INFO 1720"]
    assert r.expected_hits == ("INFO 1720",)
    assert r.interpretation_ok is True
    assert r.violations == ()


async def test_s7_correction_is_not_sent_if_the_first_message_fails() -> None:
    record, _ = await one_run("S7", scripted(("interpret", ModelUnavailable())))
    assert [t.sent for t in record.turns] == [scenarios()["S7"].messages[0]]


async def test_another_model_answering_is_a_violation() -> None:
    record, _ = await one_run("S1", scripted(*S1_STEPS), answered_by="m/other")
    kinds = [v.kind for v in record.violations]
    assert kinds == ["fallback_used"]


# ---------------------------------------------------------------- run_benchmark


def factory(reply: Reply, cost: float | None = 0.001) -> GatewayFactory:
    def make(model_id: str, on_attempt: OnAttempt) -> ScriptGateway:
        return ScriptGateway(reply, on_attempt, model_id=model_id, cost=cost)

    return make


async def bench(
    reply_for: dict[str, Reply], ids: list[str], **kwargs: object
) -> tuple[BenchRun, list[tuple[int, int]]]:
    seen: list[tuple[int, int]] = []

    def make(model_id: str, on_attempt: OnAttempt) -> ScriptGateway:
        return ScriptGateway(reply_for[model_id], on_attempt, model_id=model_id)

    result = await run_benchmark(
        list(reply_for),
        [scenarios()[i] for i in ids],
        courses=shipped_courses(),
        catalog=catalog(),
        gateway_factory=make,
        on_run=lambda record, done, total: seen.append((done, total)),
        **kwargs,  # type: ignore[arg-type]
    )
    return result, seen


async def test_order_and_p_u8_5_a_failure_does_not_stop_the_next_run() -> None:
    # One gateway per model, shared across that model's scenarios: S1 fails, S2 then runs.
    steps = (("interpret", ModelUnavailable()), *S1_STEPS)
    result, seen = await bench({"m/a": scripted(*steps), "m/b": scripted()}, ["S1", "S1"])
    runs = result.runs
    assert [(r.model_id, r.outcome) for r in runs] == [
        ("m/a", "failed"),
        ("m/a", "results"),
        ("m/b", "failed"),
        ("m/b", "failed"),
    ]
    assert seen == [(1, 4), (2, 4), (3, 4), (4, 4)]
    assert result.interrupted is False


async def test_repeats_follow_scenario_order() -> None:
    result, _ = await bench({"m/a": scripted()}, ["S1", "S2"], repeat=2)
    assert [(r.scenario_id, r.repeat) for r in result.runs] == [
        ("S1", 1),
        ("S1", 2),
        ("S2", 1),
        ("S2", 2),
    ]


async def test_spending_cap_skips_the_remaining_runs() -> None:
    expensive: dict[str, Reply] = {"m/a": scripted(*S1_STEPS)}
    result = await run_benchmark(
        ["m/a"],
        [scenarios()["S1"], scenarios()["S2"], scenarios()["S7"]],
        courses=shipped_courses(),
        catalog=catalog(),
        gateway_factory=factory(expensive["m/a"], cost=0.2),
        max_cost=0.5,
    )
    outcomes = [r.outcome for r in result.runs]
    assert outcomes == ["results", "skipped_budget", "skipped_budget"]  # 5 x 0.2 = 1.0 >= 0.5
    assert result.runs[1].attempts == 0 and result.runs[1].turns == ()
    assert result.spent_known_usd == 1.0


async def test_ctrl_c_returns_the_completed_runs_marked_interrupted() -> None:
    def cancel_on_second_run(task: TaskName, n: int) -> ContractModel | BaseException:
        if n == 1:
            return ModelUnavailable()
        current = asyncio.current_task()
        assert current is not None
        current.cancel()
        return Interpretation()

    async def main() -> BenchRun:
        result, _ = await bench({"m/a": cancel_on_second_run}, ["S1", "S2", "S7"])
        return result

    result = await asyncio.create_task(main())
    assert result.interrupted is True
    assert [r.outcome for r in result.runs] == ["failed"]
