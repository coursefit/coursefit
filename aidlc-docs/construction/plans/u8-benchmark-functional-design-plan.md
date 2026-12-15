# U8 Benchmark Functional Design Plan

**Owner**: Uday Tyagi

**Components**: C14 Benchmark Harness, S6 BenchmarkService

**Package**: `apps/benchmark` (`src/coursefit_bench/`), scenario files in `benchmark/scenarios/`

**Branch**: `u8-benchmark` (based on `u5-planning` at 0bfce0d)

**Scope (user direction, 2026-12-15)**: keep the MVP small. Two models and a few scenarios are enough.

## Inputs and boundaries

- The [unit definition](../../inception/application-design/unit-of-work.md) (U8), [C14](../../inception/application-design/components.md), [S6](../../inception/application-design/services.md) and the [C14 sketch](../../inception/application-design/component-methods.md) (`ProfileResponder`, `run_scenario`, `run_benchmark`, `check_hard_constraints`).
- Story US-7.6 and requirements FR-9.1, FR-9.2 and NFR-1.1 (60-second shortlist). Risk R5 (how follow-up questions are answered) is decided here.
- "Done when" (unit-of-work.md): a run against at least two models produces a comparable report with zero constraint violations.
- **Upstream code that U8 calls** (on `u5-planning`):
  - U5: `PlanningServices.build(plans, roster, catalog, gateway, clock=...)`, then `plan.start_plan`, `plan.set_busy_blocks`, `conversation.say(..., deadline=...)` and `selection.select_course`. `say` returns `QuestionTurn`, `ResultsTurn` or `ConflictTurn` (U0).
  - U4: `OpenRouterGateway(client, api_key=, primary_model=, allow_fallback=False, on_attempt=...)`. Each attempt reports `AttemptUsage` (model ID, outcome, latency, tokens, `cost_usd` from OpenRouter usage).
  - U3: the fit checks used to re-verify each shortlist (hard-constraint check).
  - U1 and U2: `InMemoryPlanRepository`, `InMemoryRosterRepository`, `RuleCatalog` loaded from `rules/2026-27.yaml`.
- `QuestionTurn.question` is free text with no topic key, so any scripted responder must match on the question's wording.
- U8 adds no logic to U3, U4 or U5. It only drives them and measures.

## Design defaults (not asked; follow existing decisions)

- **D1 Fallback off.** The gateway is built with `allow_fallback=False` and no fallback model (FR-9.1, D6). A run whose model fails is recorded as failed, not retried on another model.
- **D2 One student turn, one deadline.** Each `say` gets a deadline of now + 60 s (NFR-1.1). U5 already reserves its own budget inside that.
- **D3 Question cap.** A run stops after the interview ends (results or conflict) or after the cap U4 already enforces. The harness adds a safety cap of 10 turns so a run can't loop.
- **D4 Failures don't stop the benchmark.** A failed run (model unavailable, timeout, invalid input) is recorded with its error code, and the next run starts.
- **D5 Output.** One JSON file with every run record, plus a Markdown comparison table, written to a results folder named with the run's UTC time. Nothing is written to the database.
- **D6 Privacy.** Records hold the scenario's synthetic profile text and model output only. API keys never appear in records or logs (Security Baseline SECURITY-03, SECURITY-12).

## Plan

- [x] 1. Review the unit scope, requirements, story, and upstream interfaces.
- [x] 2. Draft the Functional Design plan and record unresolved decisions.
- [x] 3. Collect answers and reasons. Resolve any ambiguity.
- [x] 4. Write `domain-entities.md`: `Scenario`, `StudentProfile`, `ProfileResponder`, `RunRecord`, `TurnRecord`, `Violation`, `BenchmarkReport`.
- [x] 5. Write `business-rules.md`: scenario validation, responder rules, metric definitions (latency, cost, questions, 60-second target), constraint checks, failure handling, report rules.
- [x] 6. Write `business-logic-model.md`: the run pipeline (S6 steps 1-6), the report, the chosen scenarios and what each one tests, and testable properties.
- [x] 7. Update `component-methods.md` and `services.md` where a decision changes them. Check requirements and story impact (Team Standing Rule 1) and propose edits for approval.
- [x] 8. Present the design for approval.
- [x] 9. Record approval and mark Functional Design complete in `aidlc-state.md`.

## Questions

Record each answer as a letter **and a reason** (Team Standing Rule 3).

### Question 1: Which two models does the MVP benchmark compare?
FR-9.2 lists four candidates. Two are enough for the MVP. The pair decides what the comparison can tell us.

A) `google/gemini-3.1-flash-lite` and `anthropic/claude-sonnet-4.6`: one cheap, fast model and one strong model. This shows whether the extra cost buys better questions and shortlists. (Recommended)

B) `google/gemini-3.1-flash-lite` and `deepseek/deepseek-v4-flash`: the two cheapest. Lowest cost, but it can't show whether a stronger model is worth paying for.

C) `anthropic/claude-sonnet-4.6` and `anthropic/claude-opus-4.8`: the two strongest. Best quality, but the most expensive and slowest, so the 60-second target is most at risk.

D) Other (describe after the answer tag).

[Answer]: A: comparing one cheap, fast model with one strong model shows whether paying more buys better follow-up questions and shortlists. Two cheap models can't show that, and two expensive ones put the 60-second target at risk.

### Question 2: Which scenarios does the MVP run?
The story map says U8 runs all ten (S1-S10). Several of them mostly test the deterministic code (U2, U3), which U5's tests already cover with a fake model. The scenarios worth running against real models are the ones where the model's questions and ranking matter.

A) Three: S1 (busy schedule plus a plain-language work constraint), S2 (empty schedule, no requirement), and S7 (a misread constraint corrected). All three exercise the interview and ranking. (Recommended)

B) Two: S1 and S2. Smallest and cheapest, but nothing tests how a model handles a correction.

C) Four: S1, S2, S7 and S8 (a double-count assumption overridden). This adds assumption handling, at about a third more cost and effort.

D) All ten, as the story map says.

[Answer]: A: S1, S2 and S7 are where the model's questions and ranking matter, including how it handles a correction. The other scenarios mostly test deterministic code that U5's tests already cover with a fake model.

### Question 3: How are the model's follow-up questions answered? (risk R5)
In a run, the model asks the "student" questions. The answers must come from a fixed student profile so runs are comparable.

A) Scripted answers. Each scenario profile lists answers keyed by keywords (for example "time", "morning" leads to "I prefer afternoons"), plus a default answer ("No strong preference.") when nothing matches. This needs no extra model, is free and repeatable, but an oddly worded question may get the default answer. (Recommended)

B) Simulated student. A separate, fixed model answers each question from the profile text. It handles any wording, but it adds cost and its own randomness, and a weak simulator can make a good model look bad.

C) Answers in fixed order. The profile has an ordered list of answers, given one per question, ignoring what was asked. This is the simplest, but answers can mismatch the questions, which makes the comparison unfair.

D) Other (describe after the answer tag).

[Answer]: A: scripted answers are free, repeatable and identical across models, so the comparison is fair. A simulated student adds cost and randomness, and fixed-order answers can mismatch the questions.

### Question 4: How is shortlist quality judged?
FR-9.1 asks for metrics (latency, cost, questions, what answers revealed, the shortlist). The project vision also wants to compare relevance.

A) Automatic checks plus human reading. The harness checks hard constraints (zero violations required) and the 60-second target. Each scenario also lists a few expected course IDs, and the report shows how many of them made the shortlist. The team reads the shortlists side by side to decide. (Recommended)

B) Automatic checks only (constraints, time, cost, question count). The team judges relevance by reading. Less setup, but no relevance number.

C) Add an LLM judge that scores each shortlist against the profile. It gives a number, but adds cost and another model's bias.

D) Other (describe after the answer tag).

[Answer]: A: hard-constraint and timing checks catch real failures automatically, and expected course IDs give a simple relevance number. Reading shortlists side by side covers what numbers miss, without an LLM judge's cost and bias.

### Question 5: Which course data does the benchmark use?
The model can only recommend courses that are in the roster data the run loads.

A) A saved roster snapshot file. The harness loads a Spring 2027 snapshot from a JSON file into memory (`InMemoryRosterRepository`), with plans in memory too. It runs offline, every run sees the same courses, and no Postgres is needed. The snapshot is saved once with the U7 `roster snapshot` command, or from U2's INFO and BIOG test fixtures if that isn't ready. (Recommended)

B) The live database. The harness uses Postgres and the roster the deployed service uses. This is closest to production, but needs a database, and the data can change between runs.

C) U0's small fixture courses only. Fast and fixed, but too few courses to show differences in relevance.

D) Other (describe after the answer tag).

[Answer]: A: a saved Spring 2027 snapshot gives every run the same courses, works offline and needs no Postgres, so results are comparable and easy to rerun. Falling back to U2's fixtures keeps us unblocked.

## Requirements and story impact (Team Standing Rule 1), approved 2026-12-15

- FR-9.2: added the MVP pair. Reason: "the requirement should match what the MVP actually runs, so graders and teammates see the real scope, and the wording still allows the other two candidates to be added later as model entries."
- Story map and unit-of-work.md (U8): MVP is S1, S2 and S7 against two models. Reason: "keeps the Inception docs consistent with the approved U8 scope instead of describing work we didn't do, and U5's tests already cover all ten scenarios with the fake model."
- US-7.6: no change needed.

## Design notes

- The roster snapshot file is built from U2's saved INFO and BIOG roster responses (the fallback named in Q5), because U7's `roster snapshot` writes to Postgres rather than to a file. *Superseded in Code Generation (2026-12-15, CG Q1 and Q2): those fixtures hold only 11 classes, so the snapshot is fetched once for INFO, CS, STSCI, COMM and ORIE with C5's `RosterClient` and saved as a file.*
- S7's scripted correction is "until 2pm" rather than the US-2.5 example "until 5pm", so the expected-course check has Friday mid-afternoon sections to find. The behavior tested is the same.
