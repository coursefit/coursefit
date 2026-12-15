# U8 Benchmark: Business Rules

Types are in [domain-entities.md](domain-entities.md). Decisions refer to the [FD plan](../../plans/u8-benchmark-functional-design-plan.md).

## Scenarios (BR-SCN)

- **BR-SCN-1** Every file in `benchmark/scenarios/` is validated before any model call. Unknown fields are rejected. One bad file stops the benchmark with `ScenarioError` (fail fast: a run on broken input wastes money).
- **BR-SCN-2** `busy` and `goal` must pass the same U0 input models the services use (`SetBusyBlocksInput`, `StartPlanInput`), so a scenario can't hold input that the MCP tools would reject.
- **BR-SCN-3** Every `expected_courses` code must exist in the roster snapshot. Each must also have at least one section combination that fits the scenario's busy blocks and expected constraints (checked with U3). An expected course that can never be recommended is a scenario bug.
- **BR-SCN-4** Scenario text is synthetic. It holds no real student's data.
- **BR-SCN-5** The MVP set is S1, S2 and S7 (Q2 A). `--scenarios` selects a subset by ID. An unknown ID is an error.

## Responder (BR-RESP), risk R5 (Q3 A)

- **BR-RESP-1** Matching ignores case. A keyword matches when it appears in the question as a whole word or phrase.
- **BR-RESP-2** Entries are checked in file order and the first match wins. This keeps answers deterministic when a question touches two topics.
- **BR-RESP-3** If nothing matches, the responder returns `default_answer`, and the turn records `matched = "default"`. The report counts default answers per model. Many defaults mean the profile needs more keywords, not that the model is bad.
- **BR-RESP-4** The responder never calls a model and keeps no state between questions. The same question always gets the same answer, for every model.

## Running (BR-RUN)

- **BR-RUN-1** Fallback is off (D1, FR-9.1). Each model gets its own `OpenRouterGateway(allow_fallback=False)` with no fallback model.
- **BR-RUN-2** Each run starts from a fresh in-memory plan repository and a new client ID, with the shared snapshot roster and the verified rule file `rules/2026-27.yaml` (Q5 A). Runs share no plan state.
- **BR-RUN-3** Runs are sequential: scenario order within model order. Each `say` gets a deadline of now + 60 s (D2). There are no parallel calls, so one run's latency doesn't affect another's.
- **BR-RUN-4** A run ends with one outcome:
  - `results`: the last message's interview returned a `ResultsTurn`.
  - `conflict`: it returned a `ConflictTurn`. None of the MVP scenarios expects this, so the report flags it.
  - `no_shortlist`: 10 `say` calls in the run without results (D3). A question on the 10th call isn't answered, because no call is left to send the answer, so the responder's counts cover only answers actually sent. A `say` that returns an `AckTurn` (nothing to answer, no results) also ends the run as `no_shortlist`. *(Code Generation, 2026-12-15.)*
  - `failed`: an error was raised. The error code is recorded and the next run starts (D4).
  - `skipped_budget`: the spending cap was reached before the run started, so it made no model call (NFR-U8-C1).
- **BR-RUN-5** A scenario's later messages (S7's correction) are sent only after the previous message's interview ends with results. If it ends any other way, the run stops with that outcome.
- **BR-RUN-6** A question turn is answered through the responder, and the reply is sent with `say`. U8 never calls `get_recommendations` itself. The model decides when to stop asking, as in production.

## Metrics (BR-MET)

- **BR-MET-1** Latency is wall time around each `say` call, measured with a monotonic clock in seconds.
- **BR-MET-2** Shortlist latency is the latency of the `say` call that returned the final shortlist. That call is the one that follows "the student's last answer", which is what NFR-1.1 measures. `met_60s` is `shortlist_latency_s <= 60`.
- **BR-MET-3** Cost is the sum of `cost_usd` over every attempt, including failed attempts, because those are billed too. If any attempt reports no cost, the total is still shown, `cost_complete` is false, and the report marks the cost as a lower bound.
- **BR-MET-4** `questions_asked` counts the question turns in the run. `revealed` per turn is that turn's `interpretation_notes`.

## Checks (BR-CHK)

- **BR-CHK-1** Hard constraints (Q4 A): for every shortlist item, the recommended combination is checked with U3's `check_combination` against `blocked_time(plan, SP27_CALENDAR, ignore_course=course_id)` on the stored plan after the run. This is the same check as U5's scenario tests. Each failure is a `hard_constraint` violation.
- **BR-CHK-2** Every shortlist course must exist in the snapshot. Otherwise it is a `not_in_roster` violation. U4 already validates this (FR-5.10), so a violation here is a bug, not a model weakness.
- **BR-CHK-3** Every attempt must be answered by the run's model. Any other model ID is a `fallback_used` violation.
- **BR-CHK-4** `expected_hits` are the expected course codes on the shortlist, matched on subject plus catalog number, including cross-listings. This is a relevance signal, not a violation.
- **BR-CHK-5** `interpretation_ok`: each expected constraint must match exactly one stored binding constraint on `kind` and on every field the expectation sets (days, start, end, time). Extra stored constraints make it false. This shows whether the model read "I work Fridays after noon" (S1) and the correction (S7) correctly. It is not a violation, because U3 still enforces whatever was stored.

## Report (BR-REP)

- **BR-REP-1** Output goes to `benchmark/results/<UTC time>/`, as `report.json` (the full `BenchmarkReport`) and `report.md`. Existing results are never overwritten.
- **BR-REP-2** `report.md` contains:
  1. The run settings: models, scenarios, snapshot hash.
  2. A per-model summary: completed, failed, violations, median shortlist latency, met 60 s, total cost, mean questions, expected hits and default answers.
  3. A table with one row per scenario per model: outcome, questions, shortlist latency, met 60 s, cost, violations, expected hits and interpretation OK.
  4. The shortlists side by side per scenario, with the turn-by-turn questions and the revealed notes, for human reading (Q4 A).
  5. A "Done when" line: whether at least two models ran, and whether there were zero violations.
- **BR-REP-3** The command exits with 0 when every run has zero violations, 1 when any run has a violation, and 2 for setup errors (`ScenarioError`, `SnapshotError`, missing settings). Failed runs alone don't change the exit code, because they're reported as results. A `skipped_budget` run also gives 1 (NFR-U8-C3), and Ctrl-C gives 130 after writing the partial report (NFR-U8-L2).
- **BR-REP-4** Records and logs never contain the API key (D6, SECURITY-03 and SECURITY-12). Logs follow U1's structured logging and hold no message text.
