# coursefit-bench (U8 Benchmark)

`coursefit-bench` compares models on a few fixed scenarios (US-7.6). Each scenario runs through the same U5 planning services the MCP tools use, with the fallback model turned off, so every answer comes from the model being tested. For each run it records:

- latency, including whether the shortlist arrived within 60 seconds (NFR-1.1)
- cost
- the follow-up questions the model asked, and what each answer revealed
- the final shortlist

It then re-checks every recommendation against the student's busy time and constraints with U3.

The design is in `aidlc-docs/construction/u8-benchmark/`.

## What it needs

- A checkout with `uv sync --all-packages` done. Run every command from the repository root.
- For `run`: `OPENROUTER_API_KEY` in the environment. Nothing else: no database, no AWS.
- For `snapshot`: network access to Cornell's public Class Roster API (no key).

## Commands

```text
uv run coursefit-bench run [--models M1,M2] [--scenarios S1,S2,S7] [--repeat 1] [--max-cost 5.00]
                           [--snapshot benchmark/data/roster-SP27.json]
uv run coursefit-bench snapshot [--subjects INFO,CS,STSCI,COMM,ORIE] [--out ...] [--force]
```

- `run` uses these defaults: the two MVP models (`google/gemini-3.1-flash-lite` and `anthropic/claude-sonnet-4.6`), every scenario in `benchmark/scenarios/`, one repeat, and a $5 spending cap. That makes six runs, which cost well under a dollar.
- `snapshot` fetches the Spring 2027 roster once, at one request per second, using U2's `RosterClient` and field mapping. The file is committed, so it only needs rerunning to refresh the data. It refuses to replace an existing file unless you pass `--force`.

### Setting the key

The key is read from the environment only. It is never printed, logged or written to a report. To load it from the git-ignored `.env` without echoing it:

```sh
set -a; . ./.env; set +a
uv run coursefit-bench run
```

### Exit codes

| Code | Meaning |
|---|---|
| 0 | Every run finished with zero constraint violations. Failed runs are reported as results and don't change the code. |
| 1 | At least one violation, or the spending cap skipped at least one run. |
| 2 | Setup error before any model call: a bad scenario file, snapshot, rule file or model ID, or a missing key. |
| 130 | Interrupted with Ctrl-C. The report for the runs completed so far is still written, marked as interrupted. |

## Reading the report

Each benchmark writes a new folder, `benchmark/results/<UTC start time>/`, containing:

- `report.json`: every run record, for scripts.
- `report.md`: for people. It has these sections:
  - the settings, with file hashes and the git commit
  - a summary per model
  - a table with one row per run, including the margin to 60 s
  - the shortlists side by side, with each conversation turn by turn
  - a "Done when" line: at least two models ran, and there were zero violations

Some numbers to know when reading it:

- **Violations** are hard failures: a shortlist course that clashes with the plan, a course not in the snapshot, or an answer from a model other than the one under test.
- **Expected hits** count how many of the scenario's expected courses made the shortlist. They are a relevance signal, not a pass or fail.
- **Interpretation OK** says whether the stored constraints match what the scenario expected, for example "Fridays after noon".
- **Default answers** count follow-up questions that the scripted profile had no keyword for. Many default answers mean the profile needs more keywords. They don't mean the model is bad.
- **Cost** marked `>=` is a lower bound, because a provider didn't report the cost of some attempts.
- **Shortlist latency** is measured in process. Production adds MCP host, API Gateway, Lambda and network time.

`benchmark/results/` is git-ignored. The one report the team used to choose the demo model is committed on purpose with `git add -f`, and the U8 code summary names it.

## Adding a scenario or a model

- **A model:** pass it with `--models`. Any OpenRouter model ID that supports structured outputs works.
- **A scenario:** add `benchmark/scenarios/S<n>.yaml`, where the `id` must match the file name. Copy an existing file. It holds:
  - the student's messages (one to three)
  - optional busy blocks and goal, which are validated like the MCP tool inputs
  - a profile of keyword answers, checked in order with the first match winning, plus a default answer
  - expected courses and expected constraints

  An expected course must be in the snapshot and must fit the scenario's busy time and expected constraints, or the benchmark stops before spending anything. Scenario text must be made up: never use a real student's words.

Neither needs a code change.

## Tests

```sh
uv run pytest apps/benchmark
uv run mypy apps/benchmark
```

Every test uses a scripted fake model, so the tests need no network access and no key, and cost nothing. One test runs the real OpenRouter gateway against a mocked endpoint with a known fake key, then checks that the key appears nowhere in the reports, logs or output.
