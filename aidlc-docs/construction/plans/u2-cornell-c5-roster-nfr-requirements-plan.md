# U2 C5 Roster Data: NFR Requirements Plan

**Unit**: U2 Cornell, component C5 Roster Data (`coursefit_cornell.roster`)
**Owner**: Aryan Patel
**Depth**: Standard. C5 is the system's only network client to Cornell, holds the largest table, and runs as a scheduled job, so timeouts, rate limits, freshness, and read speed matter.

## Inputs
- `aidlc-docs/construction/u2-cornell/c5-roster/functional-design/` (approved 2026-12-13)
- U1's database handoff and NFR requirements (U1-NFR-T7 and T9: the refresh sets its own job limits; placeholders are a 15-minute Lambda and a 120 s statement timeout; request-path reads wait at most 1 s for a lock)
- `requirements.md`: NFR-1.1, NFR-1.2, NFR-2.6, NFR-2.7, NFR-2.10, FR-7.3 (as changed), FR-7.4
- Inherited from U0 and U3: Python 3.12, uv, ruff, strict mypy, Hypothesis profiles, CI with a speed-test factor

## Plan Steps
- [x] 1. Analyze the functional design for NFR impact
- [x] 2. Collect answers (letter plus reason)
- [x] 3. Resolve any ambiguous answers
- [x] 4. Write `nfr-requirements.md`: performance, reliability, security, maintainability, testability, monitoring
- [x] 5. Write `tech-stack-decisions.md`
- [x] 6. Check against SECURITY and PBT rules, then present the completion message

## Already decided (inherited; no question)
- PBT-09: Hypothesis with the shared profiles. Strict mypy and ruff. CI runs the new package's tests automatically.
- Lock file and pip-audit (SECURITY-10).

---

# Questions

## Question 1
What time limits should the refresh job use? U1 requires them, and Aditya sets the Lambda timeout in U6 infrastructure.

A) Lambda timeout **10 minutes**. A refresh is about 110 requests at 1 per second, roughly 2 minutes, or up to about 5 minutes with retries. The fetch phase stops starting new requests at **7 minutes** and fails the refresh rather than running out of time. The swap transaction uses statement **60 s**, lock wait **5 s**, and idle-in-transaction **10 s**, all inside the remaining deadline. (Recommended)

B) Keep U1's placeholders: a 15-minute Lambda and a 120 s statement timeout

C) Other (please describe after [Answer]: tag below)

[Answer]: A: a refresh takes about 2 min (about 5 with retries), so 10 min leaves headroom; stopping new fetches at 7 min fails cleanly instead of timing out mid-swap, and the short swap limits meet U1's lock rule

## Question 2
How should C5 make HTTP requests to Cornell?

A) `httpx` with TLS verification on (never disabled), a **10 s** connect-and-read timeout, and **2 retries** with 2 s and 4 s backoff, both counted against the 1-request-per-second limit. A **generic User-Agent**, `CourseFit-roster-sync (Cornell INFO 5940 course project)`, with no personal names or emails. Only the two public endpoints. (Recommended)

B) The same, but with no retries: a failed subject is carried forward and retried the next day

C) Other (please describe after [Answer]: tag below)

[Answer]: A: retries ride out brief Cornell errors without losing a day's freshness, and they count toward 1 req/s; TLS always on; a generic User-Agent leaks no personal details

## Question 3
How fast must reads be? U4 calls `all_courses` on every recommendation. At about 4,000 SP27 courses, parsing JSONB through U0 on every request could take seconds.

A) **A per-Lambda-instance cache of the parsed courses, keyed by the active snapshot ID.** Each request reads the one-row `roster_active` pointer, which is cheap, and reloads only when the ID has changed. Snapshot rows never change after they're written, so the cache can't go stale or mix snapshots. Targets: `all_courses` warm **≤ 50 ms**, cold load **≤ 3 s**; `get_course` and `resolve_cross_listing` **≤ 50 ms**. (Recommended)

B) No cache: query and parse on every request

C) Other (please describe after [Answer]: tag below)

[Answer]: A: parsing about 4,000 courses on every request would eat the 60 s budget; snapshot rows never change, so a cache keyed by snapshot ID can't go stale or mix snapshots

## Question 4
How should a stale or failing roster be noticed?

A) Each refresh emits counts-only metrics through U1's `emit_metric`: outcome, requests, failed subjects, skipped classes, and duration. Each read path emits the **snapshot age**. Aditya (U6 infrastructure) alarms when the snapshot is **older than 36 hours** (one daily refresh missed) or when two refreshes in a row fail. (Recommended)

B) Logs only, with no alarm

C) Other (please describe after [Answer]: tag below)

[Answer]: A: a missed daily refresh should be noticed before the demo; 36 h allows one missed run, and counts-only metrics keep logs free of course text and student data

## Question 5
What should C5's tests run against?

A) **About 12 trimmed real SP27 class objects** from the Dec 12 sample, committed under `packages/coursefit-cornell/tests/fixtures/roster/`. They're public Cornell data, roughly 100 KB, and cover every example case. They're served through **respx**, so no test touches the network. Generated `RawClass` strategies cover the property tests. Postgres tests use U1's disposable-Postgres fixture. (Recommended)

B) Synthetic data only, with no real roster JSON in the repository

C) Other (please describe after [Answer]: tag below)

[Answer]: A: real SP27 shapes catch mapping bugs that synthetic data misses; it's public data, respx keeps tests offline, and generated data still covers the property tests

## Approval
**NFR Requirements approved 2026-12-13**: A: every NFR answer is reflected with its reason; the job limits replace U1's placeholders and meet its lock rule; reads stay fast with a cache that can't go stale; and the alarms and offline tests cover freshness and real roster quirks.
