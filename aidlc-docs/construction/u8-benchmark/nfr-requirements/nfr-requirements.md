# U8 Benchmark: NFR Requirements

Light depth: cost and reproducibility (unit-of-work.md). Decisions refer to the [NFR plan](../../plans/u8-benchmark-nfr-requirements-plan.md) (Q1-Q4) and the [functional design](../functional-design/business-rules.md). Each requirement has an ID so Code Generation can test it.

## Cost (NFR-U8-C)

- **NFR-U8-C1 Spending cap (Q1 A).** `--max-cost` sets a cap in US dollars. The default is 5.00, and it must be greater than 0. Before each run, the harness compares the cost so far with the cap. Once the cost reaches the cap, every remaining run is recorded with outcome `skipped_budget` and makes no model call. A run already in progress finishes, so the total can exceed the cap by at most one run's cost.
- **NFR-U8-C2 Cost of unknown size.** A run whose cost is incomplete (some attempt reported no cost, BR-MET-3) adds its known part to the total. The report says that the cap was checked against a lower bound.
- **NFR-U8-C3 Exit code.** Any `skipped_budget` run makes the exit code 1, the same as a violation, because the benchmark didn't finish (this extends BR-REP-3).
- **NFR-U8-C4 Expected size.** A default benchmark is 6 runs, with at most 10 `say` calls per run (D3) and at most 2 attempts per model step (one retry, FR-8.2). The report shows the total cost and the cost per run for each model, so the team can see the "cost per completed interview" (requirements.md §4, item 3).

## Reproducibility (NFR-U8-R)

- **NFR-U8-R1 Same inputs, production settings (Q2 A).** The benchmark builds the gateway exactly as production does, apart from the fallback (off, D1). It adds no temperature, seed or other sampling override.
- **NFR-U8-R2 Repeats.** `--repeat N` (1-5, default 1) runs each scenario and model pair N times. The report then shows the median and the range of the shortlist latency and the cost for each pair, plus the outcome of every repeat.
- **NFR-U8-R3 Provenance.** Every report records:
  - the git commit, plus a flag for uncommitted changes
  - the model IDs as requested, and the model IDs that answered
  - the SHA-256 of the snapshot file, of each scenario file, and of the rule file
  - `--repeat`, `--max-cost`, and the start and end times in UTC
  - the Python version and the `coursefit-*` package versions
- **NFR-U8-R4 Fixed inputs.** The same scenario files, snapshot and rule file always produce the same scripted answers and the same checks (P-U8-1). Only model output may differ between runs.
- **NFR-U8-R5 Fixed order.** Runs follow model order, then scenario order, then repeat order. They run one at a time (BR-RUN-3).

## Performance (NFR-U8-P)

- **NFR-U8-P1 What the 60-second check measures (Q3 A).** Shortlist latency is measured in process (BR-MET-2) and compared against 60 s (NFR-1.1). The report shows the margin (60 s minus the shortlist latency) for each run. It also notes that production adds the overhead of the MCP host, API Gateway, Lambda and the network, which U6's deployment checks measure.
- **NFR-U8-P2 Harness overhead.** The harness's own work per run (loading, checks, recording) takes at most 1 s with `FakeModelGateway` and the MVP snapshot. A test checks this, so the latency figures are model and U5 time.
- **NFR-U8-P3 Load time.** Validating the scenarios and loading the snapshot takes at most 5 s, before any model call.

## Security and privacy (NFR-U8-S)

- **NFR-U8-S1 API key.** `OPENROUTER_API_KEY` is read from the environment only. It never appears in reports, logs, error messages or exception text. A test runs a benchmark with a known fake key and searches all output for it (P-U8-7). *(SECURITY-03, SECURITY-12)*
- **NFR-U8-S2 Synthetic data only.** Scenario files hold only made-up student text (BR-SCN-4), so reports hold no personal data.
- **NFR-U8-S3 Validated input.** Scenario files are parsed with `yaml.safe_load` and validated with Pydantic models that reject unknown fields. Busy blocks and goals use U0's input models (BR-SCN-2). The snapshot file is validated as U0 `Course` records. *(SECURITY-05)*
- **NFR-U8-S4 Logging.** Logs use U1's structured logger and allowed fields. They hold no message text and no model output; those go only in the report file. *(SECURITY-03)*
- **NFR-U8-S5 Dependencies.** U8 adds no third-party dependency. It uses packages already in the workspace lock, which `pip-audit` already checks. *(SECURITY-10)*

## Results storage (NFR-U8-D)

- **NFR-U8-D1 Git (Q4 A).** `benchmark/results/` is in `.gitignore`. The one report used to choose the demo model is committed on purpose (with `git add -f`), and the U8 code summary names it.
- **NFR-U8-D2 No overwrite.** Each benchmark writes to a new folder named with its UTC start time. An existing folder is never reused (BR-REP-1).

## Reliability (NFR-U8-L)

- **NFR-U8-L1 Isolation of runs.** A failed run never stops the benchmark (D4), and it never changes another run's state (BR-RUN-2).
- **NFR-U8-L2 Partial results.** If the benchmark is interrupted (Ctrl-C), the harness writes the report for the runs completed so far, marked `interrupted`, and exits with 130.

## Maintainability and testing (NFR-U8-M)

- **NFR-U8-M1 CI without network.** Every automated test uses `FakeModelGateway` and runs without network access or a key. The live benchmark is a manual command (FD §6).
- **NFR-U8-M2 Quality gates.** Ruff, strict mypy and pytest pass in the workspace CI, the same as for the other units.
- **NFR-U8-M3 Property tests (PBT Partial).** P-U8-1 (responder determinism) and P-U8-6 (report round trip, PBT-02) use Hypothesis with the shared profiles (PBT-08, PBT-09). Generators for questions and records are kept in the test module (PBT-07).
- **NFR-U8-M4 Adding to the benchmark.** A new scenario is a new YAML file, and a new model is a `--models` value. Neither needs a code change.

## Not required (out of scope for the MVP)

Running in parallel, a dashboard, an LLM judge (FD Q4), scheduled benchmark runs, and storing results outside the repository.
