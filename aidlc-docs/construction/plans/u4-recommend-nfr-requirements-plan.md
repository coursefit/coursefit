# U4 Recommend NFR Requirements Plan

**Owner** Sai Vamsi Allada

**Unit** U4 Recommend, components C7–C10

## Constraints already agreed

- The end-to-end demo target is a shortlist within 60 seconds of the student's last answer (NFR-1.1).
- OpenRouter uses a configured primary model, one retry on failure, then a configured fallback. U8 can disable fallback for benchmark runs (FR-8.2, US-7.5). Model failures preserve persisted state (NFR-3.2).
- Model requests use task-specific inputs and exclude calendar busy-block data and client identity. Student and roster text are untrusted, and structured model output must be validated (NFR-2.6). U1 structured logging excludes free text, request bodies, and credentials.
- Use the Python 3.12 uv workspace, Pydantic, httpx, pytest, respx, Hypothesis, Ruff, and strict mypy. Reuse the shared Hypothesis profiles for blocking property testing rules. Build against U0 fixtures while U2 integration is pending.
- U4 runs inside the existing application and uses U1's observability. Infrastructure sizing and deployment are handled by U6. The Resiliency Baseline extension is disabled.

## Plan

- [x] 1. Review the approved functional design and inherited requirements.
- [x] 2. Draft unit-level performance, capacity, and observability questions.
- [x] 3. Record the team's answers and reasons. Resolve any ambiguity.
- [x] 4. Write `nfr-requirements.md` and `tech-stack-decisions.md`.
- [x] 5. Check security and partial property-based testing requirements, then present the documents for approval.
- [x] 6. Record approval and update the U4 stage tracker.

**Approval** A — The 45-second budget, 20-course cap, and privacy-safe attempt logs give us clear targets to design and test against.

## Questions

Record a letter and a brief reason for each answer.

### Question 1

How much of the 60-second demo target should be available for model work on a turn that produces recommendations? Specific attempt deadlines are set in NFR Design.

A) Up to 45 seconds total for model work in the turn. Reserve the remaining 15 seconds for data access, feasibility, and the tool response. Give ranking priority as the deadline approaches. (Recommended)

B) Up to 50 seconds total for model work. Reserve the remaining 10 seconds for the rest of the turn, giving slow models more time.

C) Other (describe after the answer tag).

[Answer]: A — A 45-second model budget leaves 15 seconds for data access, feasibility checks, and response assembly within the 60-second target.

### Question 2

How many verified feasible course descriptions should U4 send in a single ranking request?

A) Up to 20. Let BM25 widen through matching courses to find feasible candidates, then cap the set sent to the model. Benchmark shortlist quality and latency at that size. (Recommended)

B) Up to 40. Give the model more choices to rank and accept a larger prompt and potentially longer runtime.

C) Other (describe after the answer tag).

[Answer]: A — A cap of 20 verified feasible courses bounds the model input. Benchmarking can show whether that cap gives the model enough candidates to produce a strong shortlist within the time budget.

### Question 3

How should U4 record usage so the team can diagnose fallback and U8 can compare interview cost?

A) Record safe metadata per attempt: task, configured model, duration, outcome, and usage or cost if the provider reports it. Preserve unknown cost as unknown. Include fallback metadata and aggregate measured usage for benchmark runs. (Recommended)

B) Record one summary per model task with the final outcome, total duration, fallback status, and aggregate usage when reported. Keep individual attempts out of the event stream.

C) Other (describe after the answer tag).

[Answer]: A — Safe metadata for each attempt makes retries, fallback, latency, and reported costs measurable while keeping student inputs and model responses out of the logs.
