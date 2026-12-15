# U8 Benchmark: Business Logic Model

U8 answers one question with evidence (US-7.6): does a stronger model ask better questions and give better shortlists, quickly enough and at an acceptable cost? It runs a few fixed scenarios against two models, with the fallback off, through the same U5 services that the MCP tools use. Types are in [domain-entities.md](domain-entities.md). Rule IDs are in [business-rules.md](business-rules.md).

## 1. Command

```text
coursefit-bench run [--models M1,M2] [--scenarios S1,S2,S7] [--snapshot benchmark/data/roster-SP27.json]
                    [--repeat 1] [--max-cost 5.00]
```
The defaults are the two MVP models (Q1 A), all scenario files (S1, S2, S7, Q2 A) and the MVP snapshot (Q5 A). `--repeat` and `--max-cost` were added in NFR Requirements (NFR-U8-R2, NFR-U8-C1). It needs `OPENROUTER_API_KEY` and nothing else: no database and no AWS.

```text
coursefit-bench snapshot [--subjects INFO,CS,STSCI,COMM,ORIE] [--out benchmark/data/roster-SP27.json]
```
Run once to build the snapshot file (CG Q1 and Q2). It uses C5's `RosterClient` and `map_class`, needs network access but no key, and refuses to overwrite an existing file unless `--force` is given. `run` never touches the network except for model calls.

## 2. Pipeline

```text
run_benchmark(models, scenarios)
  1. Load and validate      scenarios (BR-SCN-1..3), snapshot, rule file, settings
                            any error -> exit 2, no model call
  2. For each model:        gateway = OpenRouterGateway(allow_fallback=False,
                                                        on_attempt=collector)
       For each scenario:   record = run_scenario(scenario, model, responder)
  3. Summarise              ModelSummary per model, zero_violations
  4. Write                  benchmark/results/<UTC>/report.json and report.md
  5. Exit                   0 clean, 1 if any violation (BR-REP-3)
```

`run_scenario` follows the S6 steps in services.md:

```text
1. services = PlanningServices.build(InMemoryPlanRepository(), snapshot_roster,
                                     catalog, gateway)        # fresh per run (BR-RUN-2)
2. plan = start_plan(goal);  set_busy_blocks(busy) if given
3. for message in scenario.messages:
       turn = say(message, deadline = now + 60 s)
       while turn is a QuestionTurn and say calls < 10:
           reply = responder.answer(profile, turn.question)
           turn  = say(reply.text, deadline = now + 60 s)
       if turn is not a ResultsTurn: stop with that outcome     (BR-RUN-4, 5)
4. record turns, latency and cost from the collector           (BR-MET)
5. stored = plans.get(plan);  violations = check_hard_constraints(record, stored)
6. expected_hits, interpretation_ok                            (BR-CHK-4, 5)
Any raised error -> outcome failed, error code recorded, next run  (D4)
```

## 3. Sequence of one run (S1)

```mermaid
sequenceDiagram
    participant H as Harness
    participant S as U5 services
    participant G as Gateway (fallback off)
    participant R as ScriptedResponder
    H->>S: start_plan and set_busy_blocks
    H->>S: say "I work Fridays after noon..."
    S->>G: interpret, then follow_up
    G-->>H: usage via on_attempt
    S-->>H: QuestionTurn
    H->>R: answer(profile, question)
    R-->>H: scripted reply
    H->>S: say reply
    S->>G: interpret, expand_terms, rank
    S-->>H: ResultsTurn (shortlist latency measured here)
    H->>H: U3 check on each item, expected hits, constraint match
```

Text alternative: the harness creates the plan and its busy blocks, then sends the opening message. The services call the model through a gateway with the fallback off, and report each attempt's usage back to the harness. While the services return a question, the harness gets a scripted answer and sends it. When results come back, the harness records that call's latency as the shortlist latency, then checks every recommendation with U3 and scores the expected courses and the stored constraints.

## 4. MVP scenarios (Q2 A)

| ID | Messages | Busy | What it tests in the model | Checks beyond hard constraints |
|---|---|---|---|---|
| S1 | "I work Fridays after noon, and I'm interested in data analysis." | Weekly MWF morning blocks (like U5's S1 test) | Reading a plain-language constraint, asking useful questions, ranking under constraints (US-2.4, US-4.1) | Expected constraint: `blocked_time` on FR from 12:00. Expected courses: 2-3 data-related INFO courses that fit. |
| S2 | "Just show me some interesting courses, I don't have a requirement." | None (empty schedule) | Ranking with little information, and whether it asks first or answers first (US-2.2, US-1.3) | No expected constraints. Expected courses: 2-3 broadly popular courses that fit. |
| S7 | 1: "I work Fridays after noon." 2: "Actually, I only work until 2pm on Fridays." | None | Applying a correction to an existing constraint, then refreshing the shortlist (US-2.5) | Expected constraint: exactly one `blocked_time` on FR, 12:00-14:00. Expected courses: one course whose only fitting section meets Friday after 14:00. It is hidden before the correction and should come back after it. |

Each profile answers the common topics: time of day, workload, interests, credits, format (in person or online) and lab tolerance, plus a default. The exact expected course codes are picked from the snapshot during Code Generation, and BR-SCN-3 validates them.

S7 differs from U5's S7 test, which stores a misread constraint by hand. A real model can't be forced to misread, so the benchmark scripts the student's own correction (the US-2.5 example). This tests the same behavior: an edit lands on the existing constraint, and the shortlist is recomputed. The correction ends at 2pm rather than the story's 5pm example, because Friday mid-afternoon sections are common and Friday-evening ones are rare, which gives the expected-course check something to find.

## 5. How the comparison answers US-7.6

| US-7.6 criterion | Where it is met |
|---|---|
| Each scenario per model, fallback off | Pipeline step 2, BR-RUN-1, BR-CHK-3 |
| Model ID, latency, cost, question count, what each answer revealed, final shortlist | `RunRecord` and `TurnRecord`; BR-MET-1 to 4 |
| Follow-ups answered from a fixed profile | `ScriptedResponder`, BR-RESP-1 to 4 |
| A results file that compares models, including the 60-second target | `report.md` and `report.json`, BR-REP-2, BR-MET-2 |
| Unit "Done when": at least two models, zero violations | The `zero_violations` flag and the "Done when" line in the report, exit code 0 |

## 6. Testable properties (for Code Generation)

These tests run with `FakeModelGateway`, with no network and no cost.

- **P-U8-1** The responder is deterministic: the same profile and question always give the same answer, and any question gets either a matched answer or the default (property-based, over generated questions).
- **P-U8-2** A shortlist built to overlap a busy block always produces a `hard_constraint` violation, and a fitting one never does. This tests the checker, not the model.
- **P-U8-3** The cost total equals the sum of the attempts' costs. When any attempt cost is missing, `cost_complete` is false.
- **P-U8-4** A run never exceeds 10 `say` calls, even when the fake model asks forever.
- **P-U8-5** A failing run (the fake gateway raises `ModelUnavailable`) is recorded as `failed`, and the next run still executes.
- **P-U8-6** A report round-trips: `report.json` loads back into an equal `BenchmarkReport`.
- **P-U8-7** No record or log line contains the API key value.

One live smoke run (two models, three scenarios: six runs) is a manual step, not CI, because it costs money and needs the key.
