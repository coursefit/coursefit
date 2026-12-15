# U4 Recommend Code Summary

## Implemented behavior

| Area | Implementation |
|---|---|
| C7 Retrieval | `retrieval.py` builds a request-local BM25 index with a stable course-ID tie-break. C10 walks the ordered results until enough courses pass deterministic checks. |
| C8 Model gateway | `budget.py`, `model_types.py`, and `gateway.py` share a 45-second model budget, protect ranking time, validate structured responses, and apply bounded retry and fallback. `testing.py` provides the scripted gateway for U5 and U8. |
| C9 Interview | `interview.py` interprets proposals, separates direct preferences from inferred ones, preserves ambiguity, applies updates to a new validated plan, and decides whether to ask a follow-up. |
| C10 Recommendation | `catalog.py` and `recommender.py` use the merged U2 roster and catalog interfaces and U3's scheduling engine. The reranker sees at most 20 verified feasible courses. C10 verifies quotes and assembles up to five recommendations with section counts, credits, and rule metadata. |
| Workspace and observability | The package is in the locked uv workspace and strict mypy CI check. U1 logs have typed attempt metadata fields. Two U0 annotated-union adapter casts preserve runtime schemas while making the types explicit for the pinned mypy version. |

U5 creates the turn budget, supplies the assumption keys (from `Recommender.assumption_keys`, added by I-U4-1 in the U5 PR on 2026-12-15), and saves after model-dependent work succeeds. U8 can disable fallback and collect safe attempt records. The package README includes both handoffs.

## Design decisions during generation

- Keep earlier selections out of the new-course shortlist. Section options still use U3's existing behavior for switching a selected course.
- Apply the ranking reserve against both cumulative model time and the overall caller deadline.
- Use the real U2 interfaces on the merged base and exercise the verified Financial Accounting rule with an in-memory roster.
- Preserve U3's existing 50-option view and full total. The resolution of FR-6.2 and US-4.3 is already tracked in carry-back item #8. The implemented U4 shortlist wording was approved and carried back separately.

## Verification

| Check | Result |
|---|---|
| Locked uv install | Succeeded with Python 3.12.13 and uv 0.11.32 |
| Ruff lint and format | Passed |
| Strict mypy | Passed across 142 source files in U0–U4 |
| U4 tests | 21 passed in the developer profile and 21 passed in the CI profile |
| Full workspace regression, CI profile | 692 passed, including PostgreSQL tests, in 146.81 seconds |
| Dependency scan | No known vulnerabilities reported in scanned dependencies |
| BM25 build | 21.3 ms median across seven local builds over 4,000 synthetic courses |

U4 uses httpx's built-in MockTransport for HTTP fixtures. Automated tests exercise that transport, provider errors, fallback, caller cancellation, prompt projection, typed log redaction, plan and ranking invariants, and an interview-to-shortlist flow with verified catalog rules. Live OpenRouter verification requires a configured key and model. No live model timing or ranking-quality measurements are recorded here.

**I-U4-2 (2026-12-15, from U8):** U8's first live run found that every provider (Google, Anthropic, Bedrock, Azure) rejected the full `Interpretation` JSON schema with HTTP 400 ("Schema is too complex"). `OpenRouterGateway` now sends `provider_schema(schema)` instead: the same structure with every field required, without titles, defaults or length, count, pattern, format and range keywords. Replies are still validated against the full model, and a new test proves that a reply breaking a limit the provider wasn't told about is still rejected. The change is a separate commit in the U8 PR for Sai Vamsi Allada to review. U8's benchmark report holds the live timing and ranking results.
