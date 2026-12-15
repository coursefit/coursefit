# U8 Benchmark: Domain Entities

U8 is the benchmark app (`apps/benchmark`, package `coursefit_bench`). It drives the U5 services in process against real models with the fallback off, and writes a comparison report. Its types are internal to the app. No U0 contract changes. Decisions refer to the [FD plan](../../plans/u8-benchmark-functional-design-plan.md) (Q1-Q5, D1-D6). Rule IDs refer to [business-rules.md](business-rules.md).

## 1. Inputs

### `ModelSpec`
| Field | Type | Notes |
|---|---|---|
| `model_id` | str | An OpenRouter model ID, matching U4's model pattern `[A-Za-z0-9._:/-]{1,100}`. |

The MVP defaults are `google/gemini-3.1-flash-lite` and `anthropic/claude-sonnet-4.6` (Q1 A). `--models` can name others (FR-9.2).

### `Scenario` (one YAML file per scenario in `benchmark/scenarios/`)
| Field | Type | Notes |
|---|---|---|
| `id` | str | `S1`, `S2` or `S7` (Q2 A). Matches the file name. |
| `title` | str | From the stories' demo scenario table. |
| `story_refs` | tuple[str, ...] | For example `US-2.4`, `US-4.1`. |
| `goal` | dict or null | Optional `StartPlanInput` fields. All three MVP scenarios start with no requirement. |
| `busy` | dict or null | Optional `SetBusyBlocksInput` fields (weekly and dated blocks). Null means an empty schedule (S2). |
| `messages` | tuple[str, ...], 1-3 items | The student's own messages, in order. The first opens the interview. Each later one is sent after the previous message's interview has ended (S7's correction). |
| `profile` | `StudentProfile` | Answers to follow-up questions (Q3 A). |
| `expected_courses` | tuple[str, ...], 0-10 items | Course codes such as `INFO 2950` that a good shortlist should include (Q4 A). |
| `expected_constraints` | tuple[`ExpectedConstraint`, ...] | The binding constraints the plan should hold after the last message. Empty means "no check". |

### `StudentProfile`
| Field | Type | Notes |
|---|---|---|
| `answers` | tuple[`ScriptedAnswer`, ...], 1-20 items | Checked in order. The first match wins (BR-RESP-2). |
| `default_answer` | str | Used when nothing matches. Default: `"No strong preference."` |

### `ScriptedAnswer`
| Field | Type | Notes |
|---|---|---|
| `keywords` | tuple[str, ...], 1-10 items | Lowercase words or short phrases. |
| `answer` | str, at most 2,000 characters | Within U0's `SayInput.message` limit. |

### `ExpectedConstraint`
| Field | Type | Notes |
|---|---|---|
| `kind` | str | A U0 constraint kind, such as `blocked_time` or `no_class_before`. |
| `days` | tuple[str, ...] | Optional, for example `["FR"]`. |
| `start`, `end`, `time` | time or null | Compared with the stored constraint's fields. Null means "don't compare". |

### `RosterSnapshotFile`
A JSON array of U0 `Course` records for SP27, loaded into `InMemoryRosterRepository` (Q5 A). The MVP file is `benchmark/data/roster-SP27.json`. It is fetched once from Cornell's public Class Roster API for the subjects INFO, CS, STSCI, COMM and ORIE, with C5's existing `RosterClient` (one request per second) and `map_class`, by the `coursefit-bench snapshot` command. The file is committed, so every run sees the same courses and runs stay offline. *(Changed in Code Generation, 2026-12-15, CG Q1 and Q2: U2's saved fixtures hold only 11 classes, none data-related, too few for the S1 and S7 expected-course checks.)* U7's `roster snapshot` writes to Postgres, not a file, so it isn't the source.

## 2. Collaborators

### `ProfileResponder` (Protocol, from component-methods.md)
```python
class ProfileResponder(Protocol):
    def answer(self, profile: StudentProfile, question: str) -> ResponderAnswer
```
The MVP implementation is `ScriptedResponder` (Q3 A). It is synchronous and needs no model. The C14 sketch had `async def ... -> str`, and component-methods.md is updated to match.

### `ResponderAnswer`
| Field | Type | Notes |
|---|---|---|
| `text` | str | The reply sent with `say`. |
| `matched` | str | The matched keyword, or `"default"`. Shows how well the profile covered the question. |

### `UsageCollector`
Passed to `OpenRouterGateway(on_attempt=...)`. It appends each `AttemptUsage` (model ID, outcome, latency, tokens, `cost_usd`) to the run in progress. One gateway is built per model, with `allow_fallback=False` and no fallback model (D1).

## 3. Outputs

### `TurnRecord` (one per `say` call)
| Field | Type | Notes |
|---|---|---|
| `index` | int | Starting at 1. |
| `sent` | str | The scenario message or the scripted answer. |
| `source` | `"scenario"` or `"responder"` | Where `sent` came from. |
| `matched` | str or null | For responder turns: the matched keyword or `"default"`. |
| `kind` | `"question"`, `"results"`, `"conflict"` or `"error"` | The U0 `TurnResult` kind. |
| `question` | str or null | The model's follow-up question, if any. |
| `revealed` | tuple[str, ...] | The turn's `interpretation_notes`: what this message revealed (FR-9.1). |
| `latency_s` | float | Wall time of the `say` call. |
| `cost_usd` | float or null | The sum over this turn's attempts. Null if any attempt reported no cost. |

### `RunRecord` (one per scenario per model)
| Field | Type | Notes |
|---|---|---|
| `scenario_id`, `model_id` | str | |
| `outcome` | `"results"`, `"conflict"`, `"no_shortlist"`, `"failed"` or `"skipped_budget"` | BR-RUN-4. `skipped_budget` comes from the spending cap (NFR-U8-C1). |
| `repeat` | int | Starting at 1 (`--repeat`, NFR-U8-R2). |
| `error_code` | str or null | A U0 `ErrorCode` value for failed runs. Never a stack trace. |
| `turns` | tuple[`TurnRecord`, ...] | |
| `questions_asked` | int | Follow-up questions the model asked across the run. |
| `shortlist` | tuple[`ShortlistItem`, ...] | The final `ResultsTurn`'s recommendations. |
| `shortlist_latency_s` | float or null | The latency of the turn that returned the final shortlist (BR-MET-2). |
| `met_60s` | bool or null | `shortlist_latency_s <= 60`. Null when there is no shortlist. |
| `total_latency_s` | float | All `say` calls in the run. |
| `cost_usd` | float or null | The sum over all attempts. Null if any attempt reported no cost. |
| `cost_complete` | bool | False when one or more attempts reported no cost. |
| `attempts` | int | Model calls made. |
| `answering_models` | tuple[str, ...] | Distinct model IDs that answered. Must be exactly `(model_id,)` (BR-CHK-3). |
| `violations` | tuple[`Violation`, ...] | BR-CHK-1 to 3. |
| `expected_hits` | tuple[str, ...] | The expected course codes that made the shortlist. |
| `interpretation_ok` | bool or null | Whether the stored constraints match `expected_constraints`. Null when none are expected. |

### `ShortlistItem`
`rank`, `course_id`, `course_code` (for example `INFO 2950`), `title`, `combination_id`, and the recommendation's explanation, copied from U0's `Recommendation`.

### `Violation`
| Field | Type | Notes |
|---|---|---|
| `kind` | `"hard_constraint"`, `"not_in_roster"` or `"fallback_used"` | |
| `course_id` | str or null | |
| `detail` | str, at most 300 characters | From U3's check result, for example which block it overlaps. |

### `BenchmarkReport`
| Field | Type | Notes |
|---|---|---|
| `started_at` | UTC datetime | Also names the results folder. |
| `models`, `scenarios` | tuple[str, ...] | In run order. |
| `snapshot` | str | The roster file name and its SHA-256, so runs on different data can't be compared by mistake. |
| `provenance` | `Provenance` | Git commit and a dirty flag, file hashes, settings, versions and times (NFR-U8-R3). |
| `interrupted` | bool | True when the run was stopped early with Ctrl-C (NFR-U8-L2). |
| `runs` | tuple[`RunRecord`, ...] | |
| `summary` | tuple[`ModelSummary`, ...] | One per model (BR-REP-2). |
| `zero_violations` | bool | True when no run has any violation ("Done when"). |

### `ModelSummary`
`model_id`, `runs`, `completed` (outcome `results`), `failed`, `violations`, `median_shortlist_latency_s`, `met_60s` (count out of completed runs), `total_cost_usd` (null if any run's cost is incomplete), `mean_questions`, and `expected_hits` against `expected_total`.

## 4. Relationships

```text
BenchmarkReport 1 ── * RunRecord ── 1 Scenario (by id)
                                 └─ 1 ModelSpec (by id)
RunRecord 1 ── * TurnRecord
RunRecord 1 ── * ShortlistItem
RunRecord 1 ── * Violation
Scenario  1 ── 1 StudentProfile 1 ── * ScriptedAnswer
Scenario  1 ── * ExpectedConstraint
```

Text alternative: a report has many run records. Each run record names one scenario and one model, and holds its turns, its shortlist items and its violations. Each scenario has one student profile, with its scripted answers, and zero or more expected constraints.

## 5. Errors

| Error | When | Effect |
|---|---|---|
| `ScenarioError` | A scenario file fails validation (BR-SCN-1 to 4) | The benchmark stops before any model call. The message names the file and the field. |
| `SnapshotError` | The roster file is missing or isn't valid `Course` JSON | Stops before any model call. |
| `SettingsError` (U1) | `OPENROUTER_API_KEY` is missing | Stops before any model call. Names the variable, never a value. |
| U4 `ModelUnavailable`, U5 `PlanningInputError`, U1 `VersionConflict` | During a run | Recorded as a failed run with its error code (BR-RUN-4). The next run starts. |
