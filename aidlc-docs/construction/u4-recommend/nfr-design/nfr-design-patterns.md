# U4 Recommend Non-Functional Design Patterns

## Turn budget and attempts

U5 creates one turn-scoped model budget and passes it into C9 and C10. The budget starts at 45 seconds of cumulative model work. Charge elapsed monotonic time for each task's provider calls, response handling, and waits between attempts. Also clamp every attempt and wait to the caller's absolute monotonic request deadline. Time spent loading a roster or checking feasibility reduces time to the overall deadline. It is outside the model budget.

Protect 15 seconds for ranking while earlier calls run on any turn that can still produce a recommendation. Release the reservation when ranking starts or the turn resolves to a follow-up or conflict. Ranking can use unused earlier time. Earlier calls preserve the reserve in both the remaining model budget and the shorter caller deadline. Before each attempt, compute the smaller of the remaining task allowance and time to the caller deadline. Divide the available allowance among remaining eligible attempts to give a retry and fallback a chance to run. Recompute it after each failure. Enforce each attempt's wall-clock deadline through async cancellation in addition to HTTP timeouts. Skip further attempts when the budget or caller deadline is exhausted.

Try the primary, retry it once if eligible, and then try the configured fallback once if enabled. Retry timeouts, transient network failures, throttling, transient server errors, and malformed or schema-invalid structured replies. Credential and configuration errors stop the sequence immediately. Honor a usable provider retry delay only within the remaining budget. Propagate caller cancellation. If no attempt yields a valid reply, expose the shared `model_unavailable` error through U6. C10 performs semantic filtering after schema validation. A ranking with no evidence-backed items also uses the existing model error path. U5 saves the plan only after the model-dependent turn succeeds.

## Bounded retrieval

Build an immutable BM25 index once per recommendation request from the roster snapshot. Reuse it when widening. Restrict scores to eligible courses and reuse feasibility results within the request. Cap the reranker input at 20 verified feasible candidates after retrieval and scheduling checks. Measure index build time on a representative snapshot before considering a shared cache.

## Prompt safety and logging

Build separate typed payloads for interpretation, follow-up, expansion, and ranking. Project only the information relevant to the task. Pass editable constraint identifiers as opaque references where needed. Keep plan identifiers, client identity, stored calendar busy blocks, and selection state outside model payloads. Treat student and roster text as data, and validate the response before any plan edit or recommendation. U3 and U2 supply feasibility and catalog facts. Compare evidence quotes with the description sent to the reranker and keep only verified items.

Log one event per provider attempt through U1. Allow only an enumerated task and outcome, configured model ID, latency, fallback status, and validated numeric usage and cost values when reported. Missing values stay absent and benchmark aggregates distinguish unknown from zero. Pass the request correlation context and exclude prompt text, raw exception details, provider responses, and authorization headers. Use U1's existing validators for shared fields. Add narrowly typed validators for any new attempt fields that must survive the U1 filter.

## Verification

- Use a fake clock and HTTP transport to verify shared consumption across tasks, ranking reservation, attempt bounds, retry delays, immediate failures, fallback suppression, and external cancellation.
- Use fixtures with more than 20 feasible matches to verify the input cap. Verify index construction once per recommendation request and measure its build time.
- Check captured HTTP requests and logs with sentinel values for credentials, stored calendar data, identity, and provider replies. Verify the expected safe usage metadata survives U1's filter.
- Use the shared Hypothesis profiles for pure validation and state invariants. Keep live provider quality, latency, and cost evaluation in the U8 benchmark.
