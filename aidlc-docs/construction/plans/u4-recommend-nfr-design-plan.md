# U4 Recommend NFR Design Plan

**Owner** Sai Vamsi Allada

**Unit** U4 Recommend, components C7–C10

## Inputs and inherited decisions

- The approved [NFR requirements](../u4-recommend/nfr-requirements/nfr-requirements.md) set a 45-second turn-wide model budget, a 20-course ranking cap, and safe per-attempt usage records.
- U4 runs in the existing request path. Use U1's structured logging and U6's deployment, credential injection, and error boundary. The MVP needs no new infrastructure or background job for recommendations.
- Use separate typed projections for each model task, pass only the required student context, and exclude calendar data and identity. Verify ranking IDs and citations against the submitted evidence. Keep prompts and provider response bodies out of logs. Unit verification will use fake transport and controllable time.

## Plan

- [x] 1. Review approved non-functional requirements and the U4/U5 handoff.
- [x] 2. Document design questions about deadline ownership, recovery, and index lifetime.
- [x] 3. Record the team's decisions and reasons. Resolve any ambiguity.
- [x] 4. Write `nfr-design-patterns.md` and `logical-components.md`, including deadline flow, error classification, prompt privacy, and verification.
- [x] 5. Check the U5 and U8 interfaces, requirements and story impact, and extension applicability. Present the design for approval.
- [x] 6. Record approval, update the interface references, and mark NFR Design complete.

**Approval** A — Saving only after the model work succeeds preserves the existing plan if a model call fails.

## Questions

Record a letter and a brief reason for each answer.

### Question 1

How should U4 share the turn-wide budget across interpretation, follow-up, term expansion, and ranking?

A) U5 creates one budget at the start of the turn and passes it through the U4 calls. Measure model work with a monotonic clock, including retry waits, and also honor the caller's overall request deadline. For turns that will produce a ranking, reserve 15 seconds of model budget for ranking before allowing earlier attempts to use the balance. Unused earlier time is available to ranking. (Recommended)

B) U5 creates the same shared budget, but each task gets a fixed, independent portion. Unused time stays unallocated so each task's maximum is predictable.

C) Other (describe after the answer tag).

[Answer]: A — A single 45-second budget keeps model calls within the turn’s limit and preserves 15 seconds for ranking when recommendations are due.

### Question 2

Which failures should trigger another provider attempt inside that budget?

A) Retry timeouts, network failures, provider throttling, transient server errors, and invalid structured responses. Stop immediately for credential or configuration errors that another attempt with the same configuration cannot fix. After a failed eligible retry, try the configured fallback if enabled and time remains. (Recommended)

B) Retry only transport and transient provider failures. Treat an invalid structured response as an immediate model error so it never triggers another billable attempt.

C) Other (describe after the answer tag).

[Answer]: A — Transient failures and invalid responses can recover on retry. Credential and configuration errors need a fix, so stopping immediately saves the remaining budget.

### Question 3

How should C7 reuse its BM25 index during the MVP?

A) Build the index from the supplied roster snapshot for each recommendation request and reuse it throughout that request, including widening. Benchmark before introducing shared cache state. (Recommended)

B) Keep an immutable index across requests and replace it when U2 reports a new snapshot identity. This avoids rebuilds and requires coordination on snapshot identity and invalidation.

C) Other (describe after the answer tag).

[Answer]: A — Reusing one BM25 index avoids rebuilding it as the search widens. Measuring build time will show whether a shared cache is worth adding.
