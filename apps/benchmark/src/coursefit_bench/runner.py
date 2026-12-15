"""Runs scenarios against models through the U5 services (business-logic-model.md §2).

One gateway per model, fallback off (BR-RUN-1). Each run gets a fresh in-memory plan store
and client ID over the shared snapshot roster (BR-RUN-2). Runs are sequential: model, then
scenario, then repeat (BR-RUN-3, NFR-U8-R5). A failed run is recorded and the next one
starts (D4). The spending cap is checked before each run (NFR-U8-C1).
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
from pydantic import ValidationError

from coursefit_bench.checks import (
    check_fallback,
    check_hard_constraints,
    course_code,
    expected_hits,
    interpretation_ok,
)
from coursefit_bench.records import (
    Outcome,
    RunRecord,
    ShortlistItem,
    TurnKind,
    TurnRecord,
    Violation,
)
from coursefit_bench.responder import DEFAULT_MATCH, ProfileResponder, ScriptedResponder
from coursefit_bench.scenarios import Scenario
from coursefit_bench.usage import UsageCollector, total_cost
from coursefit_contracts import (
    ConflictTurn,
    Course,
    ErrorCode,
    QuestionTurn,
    Recommendation,
    ResultsTurn,
    SayInput,
    SetBusyBlocksInput,
    TurnResult,
)
from coursefit_cornell.catalog import RuleCatalog
from coursefit_cornell.roster import InMemoryRosterRepository
from coursefit_planning import PlanningInputError, PlanningServices
from coursefit_platform.errors import NotFound, VersionConflict
from coursefit_platform.observability import get_logger
from coursefit_platform.testing import InMemoryPlanRepository
from coursefit_recommend import ModelGateway, ModelUnavailable, OpenRouterGateway
from coursefit_recommend.model_types import AttemptUsage, TaskName

MAX_SAY_CALLS = 10
"""Safety cap on ``say`` calls per run (D3)."""
TURN_DEADLINE_S = 60.0
"""Each ``say`` gets now + 60 s (D2, NFR-1.1)."""
SHORTLIST_TARGET_S = 60.0

OnAttempt = Callable[[TaskName, AttemptUsage], None]
GatewayFactory = Callable[[str, OnAttempt], ModelGateway]
Clock = Callable[[], float]

_log = get_logger("bench.runner")


def openrouter_factory(client: httpx.AsyncClient, api_key: str) -> GatewayFactory:
    """Production's gateway, with the fallback off and usage reported (BR-RUN-1, NFR-U8-R1)."""

    def make(model_id: str, on_attempt: OnAttempt) -> ModelGateway:
        return OpenRouterGateway(
            client,
            api_key=api_key,
            primary_model=model_id,
            allow_fallback=False,
            on_attempt=on_attempt,
        )

    return make


def error_code(exc: BaseException) -> str:
    """A U0 ``ErrorCode`` value for a failed run. Never a message or a stack trace (D4)."""
    if isinstance(exc, ModelUnavailable):
        return ErrorCode.MODEL_UNAVAILABLE.value
    if isinstance(exc, PlanningInputError | VersionConflict | ValidationError):
        return ErrorCode.INVALID_INPUT.value
    if isinstance(exc, NotFound):
        return ErrorCode.NOT_FOUND.value
    return ErrorCode.INTERNAL.value


@dataclass
class _Run:
    """Mutable state while one run is in progress."""

    turns: list[TurnRecord] = field(default_factory=list)
    questions: int = 0
    defaults: int = 0
    results: ResultsTurn | None = None
    results_latency: float | None = None


def _shortlist(recs: Sequence[Recommendation]) -> tuple[ShortlistItem, ...]:
    return tuple(
        ShortlistItem(
            rank=i,
            course_id=r.course_id,
            course_code=course_code(r.subject, r.number),
            title=r.title,
            combination_id=r.recommended_combination.id,
            explanation=r.explanation,
        )
        for i, r in enumerate(recs, start=1)
    )


async def run_scenario(
    scenario: Scenario,
    model_id: str,
    responder: ProfileResponder,
    *,
    roster: InMemoryRosterRepository,
    courses: dict[str, Course],
    catalog: RuleCatalog,
    gateway: ModelGateway,
    usage: UsageCollector,
    repeat: int = 1,
    timer: Clock = time.perf_counter,
    deadline_clock: Clock = time.monotonic,
) -> RunRecord:
    """One scenario against one model (business-logic-model.md §2, steps 1-6)."""
    usage.start_run()
    plans = InMemoryPlanRepository()
    services = PlanningServices.build(plans, roster, catalog, gateway)
    client_id = uuid4()
    plan_id: UUID | None = None
    run = _Run()
    outcome: Outcome = "results"
    failure: str | None = None

    async def say(text: str, source: str, matched: str | None) -> TurnResult:
        if plan_id is None:  # say is only called after start_plan succeeded
            raise RuntimeError("no plan")
        usage.start_turn()
        started = timer()
        kind: TurnKind = "error"
        question: str | None = None
        revealed: tuple[str, ...] = ()
        try:
            turn = await services.conversation.say(
                client_id,
                SayInput(plan_id=plan_id, message=text),
                deadline=deadline_clock() + TURN_DEADLINE_S,
            )
            kind = turn.kind
            if isinstance(turn, QuestionTurn):
                question = turn.question
            if not isinstance(turn, ConflictTurn):
                revealed = tuple(turn.interpretation_notes)  # what this message revealed
            return turn
        finally:
            latency = timer() - started
            run.turns.append(
                TurnRecord(
                    index=len(run.turns) + 1,
                    sent=text,
                    source="scenario" if source == "scenario" else "responder",
                    matched=matched,
                    kind=kind,
                    question=question,
                    revealed=revealed,
                    latency_s=latency,
                    cost_usd=total_cost(usage.turn_attempts).value,
                )
            )
            run.results_latency = latency if kind == "results" else run.results_latency

    try:
        summary = await services.plan.start_plan(client_id, scenario.start_input)
        plan_id = summary.plan_id
        if scenario.busy is not None:
            await services.plan.set_busy_blocks(
                client_id,
                SetBusyBlocksInput(
                    plan_id=plan_id, weekly=scenario.busy.weekly, dated=scenario.busy.dated
                ),
            )
        outcome = await _interview(scenario, responder, run, say)
    except Exception as exc:  # recorded, never re-raised (D4); BaseException still stops us
        outcome = "failed"
        failure = error_code(exc)

    stored = await plans.get(client_id, plan_id) if plan_id is not None else None
    final = run.results.recommendations if outcome == "results" and run.results else ()
    attempts = usage.run_attempts
    answering = tuple(dict.fromkeys(a.model_id for a in attempts))
    violations: list[Violation] = check_fallback(model_id, answering)
    if stored is not None and final:
        violations += check_hard_constraints(final, stored, courses)
    cost = total_cost(attempts)
    shortlist_latency = run.results_latency if final else None
    record = RunRecord(
        scenario_id=scenario.id,
        model_id=model_id,
        repeat=repeat,
        outcome=outcome,
        error_code=failure,
        turns=tuple(run.turns),
        questions_asked=run.questions,
        default_answers=run.defaults,
        shortlist=_shortlist(final),
        shortlist_latency_s=shortlist_latency,
        met_60s=None if shortlist_latency is None else shortlist_latency <= SHORTLIST_TARGET_S,
        total_latency_s=sum(t.latency_s for t in run.turns),
        cost_usd=cost.value,
        known_cost_usd=cost.known,
        cost_complete=cost.complete,
        attempts=len(attempts),
        answering_models=answering,
        violations=tuple(violations),
        expected_hits=expected_hits(scenario.expected_courses, final, courses),
        expected_total=len(scenario.expected_courses),
        interpretation_ok=(
            interpretation_ok(scenario.expected_constraints, stored)
            if stored is not None and outcome != "failed"
            else None
        ),
    )
    _log.info(
        "bench_run_finished",
        model_id=model_id,
        reason=outcome,
        error_code=failure,
        question_count=run.questions,
        result_count=len(final),
        latency_ms=record.total_latency_s * 1000,
    )
    return record


async def _interview(
    scenario: Scenario,
    responder: ProfileResponder,
    run: _Run,
    say: Callable[[str, str, str | None], Awaitable[TurnResult]],
) -> Outcome:
    """Send each scenario message and answer follow-ups until results (BR-RUN-4 to 6)."""
    calls = 0
    for message in scenario.messages:
        text, source, matched = message, "scenario", None
        while True:
            calls += 1
            turn = await say(text, source, matched)
            if isinstance(turn, QuestionTurn):
                run.questions += 1
                if calls >= MAX_SAY_CALLS:
                    return "no_shortlist"  # D3; an answer that can't be sent isn't asked for
                reply = responder.answer(scenario.profile, turn.question)
                run.defaults += reply.matched == DEFAULT_MATCH
                text, source, matched = reply.text, "responder", reply.matched
                continue
            if isinstance(turn, ResultsTurn):
                run.results = turn
                if calls >= MAX_SAY_CALLS and message != scenario.messages[-1]:
                    return "no_shortlist"  # no call left for the next message
                break  # the next scenario message, if any (BR-RUN-5)
            if isinstance(turn, ConflictTurn):
                return "conflict"
            return "no_shortlist"  # an ack with nothing to answer
    return "results"


def skipped_run(scenario: Scenario, model_id: str, repeat: int) -> RunRecord:
    """A run the spending cap stopped before any model call (NFR-U8-C1)."""
    return RunRecord(
        scenario_id=scenario.id,
        model_id=model_id,
        repeat=repeat,
        outcome="skipped_budget",
        cost_usd=0.0,
        expected_total=len(scenario.expected_courses),
    )


@dataclass(frozen=True)
class BenchRun:
    """What ``run_benchmark`` produced; ``report.py`` turns it into a ``BenchmarkReport``."""

    runs: tuple[RunRecord, ...]
    started_at: datetime
    finished_at: datetime
    interrupted: bool
    spent_known_usd: float
    cost_lower_bound: bool


async def run_benchmark(
    models: Sequence[str],
    scenarios: Sequence[Scenario],
    *,
    courses: Sequence[Course],
    catalog: RuleCatalog,
    gateway_factory: GatewayFactory,
    responder: ProfileResponder | None = None,
    repeat: int = 1,
    max_cost: float = 5.0,
    on_run: Callable[[RunRecord, int, int], None] | None = None,
) -> BenchRun:
    """Every model × scenario × repeat, in that order (NFR-U8-R5).

    Ctrl-C (task cancellation) stops after the run in progress is abandoned and returns
    the runs completed so far with ``interrupted=True`` (NFR-U8-L2).
    """
    responder = responder or ScriptedResponder()
    roster = InMemoryRosterRepository(courses)
    by_id = {c.id: c for c in courses}
    started = datetime.now(UTC)
    total = len(models) * len(scenarios) * repeat
    runs: list[RunRecord] = []
    spent = 0.0
    lower_bound = False
    interrupted = False
    try:
        for model_id in models:
            usage = UsageCollector()
            gateway = gateway_factory(model_id, usage)
            for scenario in scenarios:
                for n in range(1, repeat + 1):
                    if spent >= max_cost:
                        record = skipped_run(scenario, model_id, n)
                    else:
                        record = await run_scenario(
                            scenario,
                            model_id,
                            responder,
                            roster=roster,
                            courses=by_id,
                            catalog=catalog,
                            gateway=gateway,
                            usage=usage,
                            repeat=n,
                        )
                        spent += record.known_cost_usd  # NFR-U8-C2: the known part
                        lower_bound = lower_bound or not record.cost_complete
                    runs.append(record)
                    if on_run is not None:
                        on_run(record, len(runs), total)
    except asyncio.CancelledError:
        interrupted = True
        task = asyncio.current_task()
        if task is not None:
            task.uncancel()
    return BenchRun(
        runs=tuple(runs),
        started_at=started,
        finished_at=datetime.now(UTC),
        interrupted=interrupted,
        spent_known_usd=spent,
        cost_lower_bound=lower_bound,
    )
