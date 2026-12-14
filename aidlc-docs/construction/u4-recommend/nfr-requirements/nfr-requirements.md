# U4 Recommend Non-Functional Requirements

## Performance and capacity

- **NFR-U4-1 · Turn budget.** The first model call and all later calls, retries, and fallback attempts in a recommendation-producing turn share up to **45 seconds of model work**. The end-to-end demo target is 60 seconds, leaving 15 seconds for roster and catalog access, feasibility, and response assembly. The design must preserve time for ranking where the turn has enough information to rank. Include time spent waiting between attempts in the model budget. NFR Design will specify how deadlines pass between U5 and U4 and how time is allocated among tasks.
- **NFR-U4-2 · Ranking pool.** Each ranking request contains at most **20 verified feasible courses**. Retrieval can widen past 20 search hits to find feasible candidates. The response shortlist still follows FR-5.9. U8 should assess ranking quality and latency with the cap in place.

## Failure behavior and observability

- **NFR-U4-3 · Bounded recovery.** Apply the configured primary attempt, one retry, and configured fallback within the shared budget. If the remaining time cannot support the next attempt, use the existing model error path. U8 can disable fallback. U5 preserves the prior persisted plan on model failure (FR-8.2, NFR-3.2).
- **NFR-U4-4 · Attempt metadata.** Use U1 structured events with task, configured model, elapsed time, outcome, fallback status, and provider-reported usage and cost when available. Preserve missing usage or cost as unknown. Preserve measured usage for benchmark aggregation, including reported usage from attempts whose responses fail validation. Use the enclosing request correlation ID. Keep student text, prompts, provider responses, request bodies, authorization headers, calendar busy blocks, and client identity out of logs.

## Model boundary and verification

- **NFR-U4-5 · Data exposure.** Use bounded task-specific request and response schemas. Send necessary preference and evidence data over verified HTTPS. Exclude calendar busy blocks and client identity. Treat student and catalog text as untrusted, including text that attempts to instruct the model to change eligibility rules. Enforce feasible IDs and citation grounding in code. Use injected credentials and the shared safe error boundary.
- **NFR-U4-6 · Verification.** Use a controllable clock and fake transport for the hard time limit and retry ordering. Test the ranking cap after feasibility filtering and test logs and prompts with sentinel data. Use the shared Hypothesis profiles for deterministic ranking-validation and plan-update invariants and round-trip tests for new serializable contract types where applicable. Separately record live benchmark latency and ranking quality with the selected model before the demo.

## Extension applicability

- **Security Baseline.** U4 addresses HTTPS and injected credentials (SECURITY-01/12), allow-listed logging (03), bounded validation (05), locked dependencies (10), untrusted input and verified outputs (11), and timeout and safe-error handling (15). U1 and U6 retain responsibility for service authentication, centralized retention and alerts, and deployment controls.
- **Property-Based Testing, Partial.** Apply PBT-02, PBT-03, PBT-07, PBT-08, and PBT-09 where applicable. The deterministic merge and ranking filters are candidates for invariant tests. Use fake responses for provider failure cases.
- **Resiliency Baseline.** Disabled. Product requirements for bounded retry and fallback still apply.
