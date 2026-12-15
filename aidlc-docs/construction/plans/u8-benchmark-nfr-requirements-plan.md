# U8 Benchmark NFR Requirements Plan

**Owner**: Uday Tyagi

**Unit**: U8 Benchmark, C14 and S6 (`apps/benchmark`), branch `u8-benchmark`

**Depth**: light, covering cost and reproducibility (unit-of-work.md, Construction Stage Applicability).

## Constraints already agreed

- **FD (approved 2026-12-15)**: two models, S1, S2 and S7, six runs per benchmark, run one at a time. Fallback off. Scripted responder. In-memory plans and a roster snapshot file. Tests use `FakeModelGateway` in CI. The live run is manual.
- **Time**: NFR-1.1 asks for a shortlist within 60 s of the student's last answer. U5 gives U4 a model deadline 3 s before the caller's (NFR-U5-P2), and U4 keeps 15 s of its 45 s model budget for ranking (NFR-U4-1).
- **Gateway (U4)**: it sets no temperature or seed, so each model uses its provider defaults. A failed attempt is retried once on the same model, even with the fallback off (FR-8.2). Retries count toward cost and latency.
- **Logging (U1)**: structured JSON with only listed fields. U4 emits per-attempt model events with no message text (NFR-U4-4).
- **Stack**: Python 3.12, the uv workspace, Pydantic v2, httpx, PyYAML (already used by U2), pytest with pytest-asyncio, Hypothesis with the shared profiles, Ruff and strict mypy. The CLI uses the standard library's `argparse`, like U7.
- **Extensions**: Security Baseline enabled. Property-Based Testing Partial (PBT-02, 03, 07, 08 and 09 blocking). Resiliency Baseline disabled.

## Plan

- [x] 1. Review the approved functional design and the inherited requirements (NFR-1.1, NFR-2.7, U4 and U5 NFRs).
- [x] 2. Ask the questions below, recording a letter and a reason for each (Team Standing Rule 3).
- [x] 3. Resolve any ambiguity in the answers.
- [x] 4. Write `u8-benchmark/nfr-requirements/nfr-requirements.md` and `tech-stack-decisions.md`.
- [x] 5. Rule 1 impact check (requirements.md, stories.md), and update other docs if needed.
- [x] 6. Extension compliance check, then present the completion message.
- [x] 7. Record approval and update aidlc-state.md.

**Answers** (2026-12-15): Q1 A, Q2 A, Q3 A, Q4 A, each with a reason given in chat. No ambiguity remained.

## Questions

Record a letter and a brief reason for each answer.

### Question 1: Spending limit

A live benchmark spends real money on OpenRouter. Six runs should cost well under a dollar, but a looping model or a typo in `--models` (for example an expensive model) could cost more.

A) A spending cap with `--max-cost`, defaulting to $5. Before each run, the harness compares the cost so far with the cap. Once the cap is reached, it skips the remaining runs, marks them `skipped_budget` in the report, and exits with 1. A run already in progress finishes, so the cap can be exceeded by at most one run. (Recommended)

B) No cap. Report the cost only. Simplest, but nothing stops a runaway bill.

C) A cap per run instead of per benchmark. This needs cost checks inside U5's turn loop, which U8 doesn't control.

[Answer]: A: a $5 default cap protects us from a looping model or a typo picking an expensive model, while six normal runs cost well under a dollar. Checking between runs keeps it inside U8 without touching U5's turn loop.

### Question 2: Reproducibility

Real models give different answers each time, even with the same input. "Reproducible" can mean the same inputs, or the same outputs.

A) Same inputs, production settings. Run the models exactly as students get them (no temperature override), with one run per scenario and model by default and an optional `--repeat N`. Each report records what it ran on: the git commit, the model IDs, the snapshot hash, a hash of each scenario file, and the start time. (Recommended)

B) Force temperature 0 for the benchmark. Outputs vary less, but it needs a new U4 gateway option, and it measures a setting students never get.

C) Always run three repeats and report the median. Steadier numbers, at three times the cost and time.

[Answer]: A: we want to know how models behave for real students, so production settings with no temperature override. Recording the commit, model IDs and file hashes makes every report traceable, and --repeat is there if we need steadier numbers.

### Question 3: What the 60-second check measures

The harness calls the U5 services in process, so its timing leaves out what production adds: the MCP host, API Gateway and Lambda, and the network between them.

A) Measure in process and compare against 60 s. The report notes that production adds overhead, and it also shows the margin (60 s minus the shortlist latency). Model calls dominate, so the extra is small, and the U6 deployment checks real end-to-end time. (Recommended)

B) Compare against 50 s instead, keeping 10 s for production overhead. Safer, but it fails models that would actually meet the target.

C) Run the benchmark through the deployed MCP server. This measures production exactly, but needs U6 deployed, an API key and network access, which goes against the offline design (FD Q5).

[Answer]: A: model calls dominate the time, so in-process timing is fair, and showing the margin makes the gap visible. A 50-second limit would fail models that meet the target, and running through the deployed server breaks the offline design.

### Question 4: Benchmark results in git

Reports hold synthetic scenario text, model output, latency and cost. They hold no personal data and no keys.

A) Ignore `benchmark/results/` in git, except for the one report the team uses to choose the demo model, which is committed on purpose with a note in the U8 code summary. The repository stays small, and the decision keeps its evidence. (Recommended)

B) Commit every report. A full history, but the repository fills with trial runs.

C) Commit nothing. Results live only on the machine that ran them, so the model choice has no evidence in the repository.

[Answer]: A: committing only the report used to choose the demo model keeps evidence for that decision without filling the repository with trial runs. Reports hold no personal data or keys, so the committed one is safe.

## Follow-on changes (Team Standing Rule 2)

- FD updated to match: the `skipped_budget` outcome and `repeat` field (domain-entities, BR-RUN-4), `provenance` and `interrupted` on the report, exit codes 1 for a budget skip and 130 for Ctrl-C (BR-REP-3), and `--repeat` and `--max-cost` in the command (business-logic-model §1).
- NFR-U8-L2 (write a partial report on Ctrl-C) was added as a default without a question. It is small and only protects money already spent.
- Rule 1: no requirement or story changes. NFR-1.1 and FR-9.1 are unchanged; the cost cap and provenance go beyond them without contradicting them.
