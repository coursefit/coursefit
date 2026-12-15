# U8 Benchmark: Code Generation Plan

**This plan is the single source of truth for U8 Code Generation.** Steps run in order, and each is checked off as soon as it's done.

- **Rule 2:** any design decision made while coding updates the U8 design documents first, before the next step, and is logged in `audit.md`. If an interface changes, `component-methods.md` is updated too.
- **Rule 1:** each such change is checked against `requirements.md` and `stories.md`, and any impact is raised with the user before continuing.

**Approval** (2026-12-15): Approved. "It covers every design decision, keeps code in apps/benchmark/ and benchmark/, reuses U2's roster client instead of writing a new one, and the live run is capped at $5 with a check that the key never appears in results." Stop and report if the live run finds a violation.

**Code approval** (2026-12-15): Continue to Next Stage. "The code matches the plan, CI is green on PR #19, and the U4 schema fix is isolated for Sai's review." US-7.6 criteria ticked. Demo model: `google/gemini-3.1-flash-lite`, based on the committed report. Build and Test is not started: it runs once for the whole team after U6.

## Unit context

- **Unit:** U8 Benchmark, component C14 Benchmark Harness and service S6.
  - App `apps/benchmark`, distribution `coursefit-bench`, import name `coursefit_bench`, script `coursefit-bench`.
  - Shared assets at the root: `benchmark/scenarios/`, `benchmark/data/`, and `benchmark/results/` (git-ignored, NFR-U8-D1).
- **Owner:** Uday Tyagi. Branch `u8-benchmark`, based on `u5-planning`. One PR after the last step (CG Q3).
- **Project type:** greenfield uv workspace. Code goes in `apps/benchmark/`. U8 changes no other owner's package. Nothing goes in `aidlc-docs/` except the code summary.
- **Depends on** (all used as they are; U8 adds no logic to them):
  - U0 `coursefit-contracts`: `Course`, `SetBusyBlocksInput`, `StartPlanInput`, `QuestionTurn`, `ResultsTurn`, `ConflictTurn`, `Recommendation`, `ErrorCode`, `ContractModel`, strategies.
  - U1 `coursefit-platform`: `InMemoryPlanRepository`, `get_logger`, `SettingsError`.
  - U2 `coursefit-cornell`: `InMemoryRosterRepository`, `FileRuleCatalog`, `RosterClient`, `map_class`.
  - U3 `coursefit-schedule`: `blocked_time`, `check_combination`, `feasible_combinations`, `SP27_CALENDAR`.
  - U4 `coursefit-recommend`: `OpenRouterGateway`, `AttemptUsage`, `FakeModelGateway`, `ModelUnavailable`.
  - U5 `coursefit-planning`: `PlanningServices.build`, `PlanningInputError`.
- **Consumers:** none in code. The team reads the report to choose the demo model; U4 uses it for prompt tuning.
- **Stories and requirements:** US-7.6; FR-9.1, FR-9.2; NFR-1.1 (60-second shortlist).
- **Database entities:** none. Plans are in memory and the roster is a file (FD Q5).
- **Design inputs**, approved 2026-12-15, under `u8-benchmark/`: `functional-design/` and `nfr-requirements/`. NFR Design and Infrastructure Design are SKIP.

## Decisions made for this plan (Rule 2, done before this plan was written)

- **Snapshot source (CG Q1, Q2).** U2's saved fixtures hold only 11 classes, none data-related. The snapshot is fetched once from the public Class Roster API for INFO, CS, STSCI, COMM and ORIE, with C5's `RosterClient` and `map_class`, by a new `coursefit-bench snapshot` command. No new HTTP client. Updated: `domain-entities.md` (RosterSnapshotFile), `business-logic-model.md` §1, the FD plan's design notes, `tech-stack-decisions.md`, and `component-methods.md` (C14 `build_snapshot`).
- **API key for the live run (CG Q4).** The code reads `OPENROUTER_API_KEY` from the environment only (NFR-U8-S1). For the live run, the shell loads `coursefit/.env` (git-ignored) into the environment with `set -a; . ./.env; set +a`. The key is never printed, logged or committed, and its value is never read into this conversation.
- **Rule 1:** no requirement or story impact. FR-9.1 and US-7.6 don't name the data source.

## Layers that do not apply

- **Frontend, API layer, migrations and IaC:** not applicable. U8 is a local command-line app.
- **Deployment:** none. It runs from a checkout with `uv run coursefit-bench`.

## Files

```text
pyproject.toml                       # dev group, uv source, mypy_path, pytest pythonpath (Step 1)
.github/workflows/ci.yml             # mypy step adds apps/benchmark (Step 1)
.gitignore                           # benchmark/results/ (Step 1)
apps/benchmark/
  pyproject.toml, README.md
  src/coursefit_bench/
    __init__.py, py.typed
    errors.py        # ScenarioError, SnapshotError
    snapshot.py      # load_snapshot (+ SHA-256), build_snapshot (C5 RosterClient + map_class)
    scenarios.py     # Scenario, StudentProfile, ScriptedAnswer, ExpectedConstraint; load_scenarios
    responder.py     # ProfileResponder, ScriptedResponder, ResponderAnswer
    records.py       # TurnRecord, RunRecord, ShortlistItem, Violation, ModelSummary, Provenance, BenchmarkReport
    usage.py         # UsageCollector (on_attempt sink)
    checks.py        # check_hard_constraints, expected_hits, interpretation_ok, check_expected_courses (BR-SCN-3)
    runner.py        # run_scenario, run_benchmark (budget, repeat, failures, interrupt)
    report.py        # summarise, provenance, write_report (report.json, report.md)
    cli.py           # argparse: run, snapshot; exit codes 0/1/2/130
  tests/
    bench_support.py                 # fake gateway scripts, tiny roster, scenario builders
    test_bench_snapshot.py, test_bench_scenarios.py, test_bench_responder.py,
    test_bench_usage.py, test_bench_checks.py, test_bench_runner.py,
    test_bench_report.py, test_bench_cli.py, test_bench_properties.py,
    test_bench_no_key.py, test_bench_performance.py, test_bench_shipped_files.py
benchmark/
  data/roster-SP27.json              # fetched once (Step 2), committed
  scenarios/S1.yaml, S2.yaml, S7.yaml
  results/<UTC>/report.json, report.md   # git-ignored; the deciding report is force-added (Step 13)
```

## Steps

- [x] **Step 1. Skeleton.**
  - Create `apps/benchmark`: `pyproject.toml` with the workspace dependencies contracts, platform, cornell, schedule, recommend and planning, plus httpx, Pydantic and PyYAML (all already in the lock, NFR-U8-S5); script `coursefit-bench`; `py.typed`; empty `__init__`.
  - Root: add to the dev group, the uv sources, `mypy_path` and pytest `pythonpath`; add `apps/benchmark` to the CI mypy step; add `benchmark/results/` to `.gitignore`. Run `uv lock`.
  - Check: `uv run python -c "import coursefit_bench"` and `uv lock --check` shows no new third-party package.
- [x] **Step 2. Snapshot** (CG Q1, Q2; NFR-U8-S3).
  - `errors.py`, and `snapshot.py`: `load_snapshot(path) -> (courses, sha256)` raises `SnapshotError` for a missing file or invalid `Course` JSON; `build_snapshot(subjects, term, out)` uses C5's `RosterClient.search_classes` and `map_class`, skips classes C5 skips, sorts by course ID, and refuses to overwrite without `--force`.
  - Tests (respx, no network): mapping output loads back through `load_snapshot`; bad JSON and a missing file give `SnapshotError`; no overwrite.
  - **Network, once:** run `coursefit-bench snapshot` for INFO, CS, STSCI, COMM, ORIE (about 5 requests at one per second), write `benchmark/data/roster-SP27.json`, record the course count and hash here.
  - **Result (2026-12-15):** 5 requests, 304 classes fetched, 304 courses, 0 skipped (COMM 36, CS 99, INFO 72, ORIE 50, STSCI 47); 556 KB; SHA-256 `436f3ba7fad8d93278d228f9122e8518c3dc4cf965b47932c73d6b5795c80b46`.
- [x] **Step 3. Scenario models and loader** (BR-SCN-1, 2, 4, 5; NFR-U8-S3).
  - Pydantic models that forbid extra fields; `goal` and `busy` validated with U0 `StartPlanInput` and `SetBusyBlocksInput`; `yaml.safe_load`; IDs match file names; unknown `--scenarios` ID is an error. `ScenarioError` names the file and field, never the content.
  - Tests: valid file, unknown field, bad busy block, ID mismatch, too many messages, answer over 2,000 characters.
- [x] **Step 4. Responder** (BR-RESP-1 to 4).
  - `ScriptedResponder`: case-insensitive whole-word or phrase match, file order, first match wins, `default_answer` with `matched = "default"`, no state, no model.
  - Tests: word boundaries ("time" doesn't match "sometimes"), phrase keywords, first-match order, default.
- [x] **Step 5. Records and usage** (domain-entities §3; BR-MET-3).
  - `records.py` (all `extra="forbid"`, frozen) and `usage.py`: `UsageCollector` appends each `AttemptUsage` to the current run and turn; per-turn and per-run cost sums with `cost_complete`.
  - Tests: sums, a missing cost gives null and `cost_complete = false`, failed attempts are counted.
- [x] **Step 6. Checks** (BR-CHK-1 to 5, BR-SCN-3).
  - `check_hard_constraints` (U3 `check_combination` against `blocked_time(plan, SP27_CALENDAR, ignore_course=...)`), `not_in_roster`, `fallback_used`, `expected_hits` (subject plus number, cross-listings included), `interpretation_ok`, and `check_expected_courses` (each expected course exists and has a fitting combination for the scenario's busy blocks plus expected constraints).
  - Tests: an overlapping shortlist item gives a violation and a fitting one doesn't; cross-listed hit; extra stored constraint makes `interpretation_ok` false.
- [x] **Step 7. Scenario files S1, S2, S7** (business-logic-model §4).
  - Write the three YAML files with synthetic text only (BR-SCN-4). Profiles cover time of day, workload, interests, credits, format, labs and a default.
  - Pick the expected courses from the snapshot: S1 2-3 data-related courses that fit the MWF morning blocks and Friday after noon; S2 2-3 broadly popular courses; S7 one course whose only fitting section meets Friday after 14:00. Record the picks and why in this plan.
  - Test (`test_bench_shipped_files.py`): the shipped scenarios load and pass BR-SCN-3 against the shipped snapshot.
  - **Picks (2026-12-15):**
    - S1 (busy MWF 08:00-10:00, Fridays from 12:00): INFO 2950 Introduction to Data Science (Friday 10:10 discussion), INFO 3300 Visual Data Analytics for the Web (TR 10:10), INFO 3950 Advanced Data Analytics (TR 14:55). All data courses that fit. MWF busy ends at 10:00 rather than 11:00 so INFO 2950's 10:10 discussion still fits.
    - S2 (empty schedule): INFO 1260 Choices and Consequences in Computing (cross-listed CS 1340), CS 1110 Introduction to Computing, INFO 1300 Introductory Design and Programming for the Web. Broad first-year courses.
    - S7: INFO 1720 Introduction to Applied AI. Its Friday discussions are at 12:20, 14:30 and 15:35, so "Fridays after noon" hides it and "until 2pm" brings it back (pinned by a test).
- [x] **Step 8. Runner** (business-logic-model §2; BR-RUN-1 to 6; BR-MET-1, 2, 4; NFR-U8-C1, C2, R2, R5, L1, L2).
  - `run_scenario`: fresh `InMemoryPlanRepository` and client ID per run, `say` with deadline now + 60 s, responder loop, 10-call cap, outcomes, timing with `perf_counter`, errors recorded by `ErrorCode` only.
  - `run_benchmark`: one `OpenRouterGateway(allow_fallback=False, on_attempt=collector)` per model with a caller-owned `httpx.AsyncClient`; model, then scenario, then repeat order; spending cap checked before each run (`skipped_budget`); Ctrl-C stops and returns a partial report marked `interrupted`. A gateway factory parameter lets tests pass `FakeModelGateway`.
  - Tests with `FakeModelGateway`: results, conflict, no_shortlist (P-U8-4), failed then next run continues (P-U8-5), S7 second message only after results, budget skip, repeats, fallback model answering gives `fallback_used`.
- [x] **Step 9. Report and CLI** (BR-REP-1 to 4; NFR-U8-R3, P1, D2, C3).
  - `report.py`: `ModelSummary` (median and range with repeats), provenance (git commit and dirty flag via `subprocess` with fixed args and no shell, `unknown` if git is missing; hashes of snapshot, scenarios and rule file; settings; versions; times), `report.json` and `report.md` (settings, per-model summary, per-run table with 60-second margin, side-by-side shortlists with turns and revealed notes, production-overhead note, "Done when" line). New folder per run, never overwritten.
  - `cli.py`: `run` and `snapshot`; `--models`, `--scenarios`, `--snapshot`, `--repeat` (1-5), `--max-cost` (> 0); exit 0, 1 (violation or budget skip), 2 (setup errors, before any model call), 130 (Ctrl-C after writing the partial report). Output goes through one reviewed stdout helper (Ruff T20).
  - Tests: exit codes, missing key gives 2 and names the variable only, no overwrite, markdown sections present.
- [x] **Step 10. Properties and cross-cutting tests** (FD §6; NFR-U8-M3, S1, S4, P2, P3).
  - Properties with Hypothesis and the shared profiles: P-U8-1 responder determinism and default (PBT-03), P-U8-2 checker, P-U8-3 cost sum, P-U8-6 report JSON round trip (PBT-02). Generators live in the test module (PBT-07).
  - P-U8-7: a full fake benchmark with a known fake key; the key appears in no report file, log record or exception text. Logs hold no message text.
  - Speed: harness overhead per run at most 1 s with the fake gateway and the shipped snapshot; scenario load plus snapshot load at most 5 s (scaled by `COURSEFIT_PERF_FACTOR` like the other units).
- [x] **Step 11. README.** `apps/benchmark/README.md`: what it measures, the two commands, how to set the key (environment only, `.env` loading), cost cap, reading the report, adding a scenario or model (NFR-U8-M4), running the tests.
- [x] **Step 12. Full verification.** Results (2026-12-15, local uv 0.10.0; CI pins 0.11.32): `uv lock --check` and `uv sync --locked --all-packages` OK; ruff and ruff format pass (216 files); strict mypy has no issues (212 source files, CI list plus `apps/benchmark`); pip-audit finds no known vulnerabilities; catalog check `ok`; whole-workspace pytest with `CI=1`, the `ci` Hypothesis profile and Docker Postgres: **954 passed** (103 in `apps/benchmark`). U8 speed: loading plus validation about 0.05 s (limit 5 s), one fake-model run about 0.05 s (limit 1 s). `uv lock --check`, `uv sync --locked --all-packages`, ruff, ruff format, strict mypy (CI list plus `apps/benchmark`), whole-workspace pytest (`ci` profile), pip-audit. Record the results here.
- [x] **Step 13. Live run** (CG Q4; unit "Done when").
  - Load `.env` into the shell environment without printing it, then `uv run coursefit-bench run` with the defaults: 2 models × 3 scenarios = 6 runs, cap $5.
  - Check the report: at least two models, zero violations. If a violation or a setup problem shows up, stop and report it before any rerun.
  - Search the results folder for the key value (must be absent), then commit the report with `git add -f` (NFR-U8-D1). Record the cost, latencies and outcome here.
  - **Attempt 1 (2026-12-15T05:51:54Z): blocked by U4, not a U8 defect.** All 6 runs ended `failed` (`model_unavailable`) on their first model call, with 0 violations. Diagnosis (3 more single calls, attempt outcome and provider error text only): every provider returned HTTP 400 for U4's `interpret` structured-output schema. Google said "too many states for serving", and Anthropic, Bedrock and Azure said "Schema is too complex." The `Interpretation` JSON schema is about 3.8 KB, with 10 `anyOf`, 10 `maxItems`, 9 `maxLength`, 2 `pattern`, 3 `format` and 2 min/max bounds. U4's code summary notes that live OpenRouter verification was never run. Rejected requests reported no cost. The failed report stays git-ignored. Waiting for the user's decision on the U4 fix.
  - **Decision (CG Q5, 2026-12-15):** A, fix it in U4 as its own commit. "This bug breaks every real model call, including the demo, so it has to be fixed now. Simplifying only what we send to providers, while still validating every reply locally against the full model, keeps the rules just as strict. One separate commit for Sai to review, like I-U4-1, avoids waiting on another PR."
  - **Attempt 2 (2026-12-15T06:15:04Z, after I-U4-2), committed as `benchmark/results/2026-12-15T06-15-04Z/`:** exit 0, **zero violations, two models ran: "Done when" met.** The key was found in no results file.
    - `google/gemini-3.1-flash-lite`: S1, S2 and S7 all returned results. Shortlist latency 4.2-5.5 s (median 5.4 s). Total cost $0.0207. Expected hits 0/7. Interpretation OK false for S1 and S7.
    - `anthropic/claude-sonnet-4.6`: S2 returned results in 42.5 s. S1 failed (`model_unavailable`) after 5 questions, when `rank` hit U4's 20 s attempt limit twice. S7 reached the 10-call cap (`no_shortlist`), repeatedly asking about degree requirements, which the S7 profile has no answer for. Its cost is a lower bound, because the timed-out attempts reported none ($0.0916 for S7 alone).
    - Findings for the team: Sonnet is too slow for U4's ranking budget. Neither model's shortlists hit the expected courses. Both models asked repeated questions that the profiles answered off-topic (for example, "requirement" and "program" questions, and Gemini's Friday lunch-window question in S7). That is a profile-coverage issue (BR-RESP-3), not a model fault.
- [x] **Step 14. Code summary and wrap-up.** Done 2026-12-15: merged `origin/master` (PR #18 had merged), reverified with 1029 passing, wrote the code summary, and opened the PR to `master`. Rule 1: proposed US-7.6 ticks to the user (not edited).
  - Write `aidlc-docs/construction/u8-benchmark/code/code-summary.md`: files, verification, the live-run results and the committed report's path, decisions, open items.
  - Rule 1 check and propose which US-7.6 criteria to tick. Extension compliance. Update `aidlc-state.md`.
  - Push, then open one PR: to `master` if PR #18 has merged, otherwise to `u5-planning` so the diff shows only U8 (CG Q3).

## Story traceability

| Story or requirement | Steps |
|---|---|
| US-7.6 Compare models on fixed scenarios | 3, 4, 7, 8, 9, 13 |
| FR-9.1 Fallback off; per-run metrics | 5, 6, 8, 9 |
| FR-9.2 Candidate models (MVP pair) | 8, 9, 13 |
| NFR-1.1 Shortlist within 60 s | 8, 9, 13 |

## Extension compliance to check at Step 14

- **Security Baseline:** SECURITY-03 and 12 (Step 10 no-key and no-message-text tests), 05 (Steps 2, 3), 10 (lock and pip-audit, no new dependency), 11 (subprocess without a shell). Network-facing rules are N/A for a local command.
- **PBT (Partial):** PBT-02 (P-U8-6), PBT-03 (P-U8-1), PBT-07, 08 and 09 (Step 10).

---

# Questions

Answered in chat on 2026-12-15, each with a letter and a reason (Rule 3).

## Question 1: Where does the SP27 snapshot come from?

A) Fetch once with C5's `RosterClient` and `map_class` and save a JSON file under `benchmark/`. (Recommended) B) U7 `roster snapshot` into Postgres, then export. C) U0's fake courses.

[Answer]: A: "Fetch a small Spring 2027 snapshot (INFO, CS, STSCI, COMM, ORIE) once with C5's existing RosterClient and map_class, and save it as a JSON file under benchmark/. Don't write a new client. Reason: 11 fixture classes are too few to show relevance differences; the roster API is public and needs no key, and a saved file keeps the benchmark offline and repeatable per FD Q5."

## Question 2: Which subjects does the snapshot hold?

A) INFO, CS, STSCI. (Recommended) B) INFO only. C) INFO, CS, STSCI, BIOG, ORIE. D) Other.

[Answer]: D (INFO, CS, STSCI, COMM, ORIE): "These cover the data, tech and communication interests in S1, S2 and S7, so the expected-course checks have real matches, while keeping the snapshot small and the fetch quick at one request per second."

## Question 3: When does the U8 PR open?

A) One PR at the end. (Recommended) B) Draft PR early.

[Answer]: A: "U8 changes no other owner's package, so an early draft PR gives reviewers nothing to do. One PR after the full verification is simpler, and teammates review it once."

## Question 4: Is the live run part of Code Generation?

A) Yes, as the last step. (Recommended) B) Defer to Build and Test.

[Answer]: A: "Include the live run in Code Generation. The OpenRouter key is in coursefit/.env as OPENROUTER_API_KEY (git-ignored). Load it from there when running, and never print, log or commit it. Run the six live runs and commit the one report we use to choose the demo model, as decided in NFR Q4."
