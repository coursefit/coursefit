# U4 Recommend Technology Decisions

| Area | Choice | Rationale |
|---|---|---|
| Runtime and packaging | Python 3.12 and the existing uv workspace | Shares dependency locking, CI, and package interfaces with U0, U1, and U3. |
| Structured inputs and outputs | Pydantic v2 and U0 contracts | Validates model output and keeps task payloads separate from private plan fields. |
| Hosted inference | OpenRouter over verified HTTPS using async httpx | Uses the approved provider and supports explicit deadlines, transport substitution in tests, and provider usage reporting. Model IDs remain configurable for the U8 benchmark. |
| Search | BM25 behind the C7 retriever interface | Implements the approved lexical retrieval behavior while preserving the existing interface. |
| Logging | U1 structured logger | Reuses request correlation and sensitive-data filtering. U4 provides only the attempt metadata allowed by NFR-U4-4. |
| Tests and checks | pytest, pytest-asyncio, httpx MockTransport, Hypothesis, Ruff, and strict mypy | Covers HTTP responses, budget exhaustion, deterministic invariants, and workspace checks without requiring live credentials in automated tests. |

Code Generation will update the shared lock and CI configuration where U4 dependencies and checks require it. U8 uses the same gateway interface to run live model comparisons.
