# U4 Recommend Logical Components

| Component | Lifetime and responsibility |
|---|---|
| U5 conversation and recommendation services | Own the request deadline and create one U4 model budget per turn. Pass the same budget across interpretation, follow-up, expansion, and ranking. Save only after the model-dependent work succeeds. |
| U4 model budget | Turn-scoped state tracking remaining model time, the ranking reserve, and the caller deadline. Use a monotonic clock that tests can control. Never store it in the persisted plan. |
| C8 Model Gateway | Use an injected async HTTP client and configuration, with explicit ownership of client cleanup. Send providers a simplified schema for each task (same structure, types and enums, every field required, no length, count, pattern, format or range keywords), then validate the reply against the full task schema; classify failures, charge the budget, and emit safe telemetry. *(I-U4-2, 2026-12-15: every provider rejected the full `Interpretation` schema as too complex during U8's first live run.)* The fake gateway exposes the same call interface for U5 and U8. |
| C9 Interview Engine | Build interpretation and follow-up payloads. Apply validated operations locally and hand durable updates to U5. |
| C10 Recommender and C7 index | C10 reads U2 roster and catalog data, builds one C7 index, calls U3 for feasibility, and feeds bounded course evidence to C8. Index and feasibility results last for the recommendation request. |
| U1 observability and U6 error boundary | U1 accepts typed attempt metadata through the logging allow-list. U6 injects configuration and maps safe U4 model failures to the existing tool error. |
| U8 Benchmark | Drives U5 with configured model IDs and fallback disabled. Collects per-attempt usage where reported and evaluates ranking quality with the 20-course cap. |

## Handoff and carry-back

C8 structured completions and model-backed C9 and C10 methods need an explicit turn-budget parameter. C10 section options stays independent of the model budget because it performs deterministic checks. The component methods reference records the budget parameters and the C9 interpretation envelope.

S2 performs the version-checked save after the successful model-dependent result, as required by FR-8.2 and NFR-3.2. This aligns the pseudocode with the existing fail-closed rule. NFR-1.1 remains a 60-second demo target. No requirement or story wording changes are needed.

The deployment uses the existing infrastructure and request path. There is no U4 queue or shared index service. SECURITY-01/03/05/10/11/12/15 apply to U4's transport, logging, validation, dependencies, and failures. The existing U1 and U6 boundaries cover service authentication and deployed monitoring. Partial property-based testing applies to the deterministic behavior identified in the functional design.
