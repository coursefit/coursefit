# U6 NFR design patterns

[Approved requirements](../nfr-requirements/nfr-requirements.md) · [Decisions Q1–Q4](../../../plans/u6-mcp-server-infra-nfr-design-plan.md) · [Component boundaries and evidence](logical-components.md)

## Warm execution and isolation (Q1, U6-P1)

Create one event loop per Lambda execution environment. Run the FastMCP adapter and U1 platform on that loop. Reuse the immutable catalog, schema registry and U1 connection holder. Keep the transport stateless. Never retain a previous caller's key, identity, plan, request context or response in the server instance.

1. Capture the monotonic start time and a fresh request ID. Establish invocation-local logging context. Call `await platform.begin_invocation()` before dispatch. U1 checks connection health and replaces a stale connection before business work. On setup failure, end the call safely.
2. Authenticate each request, including initialization and discovery. Run tool calls through the C1 controls below. Keep database operations serialized on the single U1 connection. Do not leave an open transaction around a model call.
3. Finish or cancel and await request-owned tasks on exit, including timeout and error paths. Release transaction scope and clear context in cleanup. Discard an unusable connection. Never run a later request with unfinished work from the previous one.

Verify on a single warm instance with A, B, invalid credentials and A again. Compare request IDs, ownership results and absence of leaked context. Force a stale connection between calls and check a single successful dispatch after recovery. A loop-change warning on the normal warm path fails the reuse test.

## Deadlines and uncertain outcomes (Q2, U6-P2 and P3)

Pass request start plus 60 seconds as the absolute monotonic deadline to model-backed U5 services. U5 reserves three seconds for persistence and response. Preserve U4's existing attempt budget. U6 adds no automatic retries for reads, writes or model-backed tools. Pre-dispatch connection recovery cannot repeat a tool call.

| Observed outcome | U6 and client behavior |
|---|---|
| Selection committed but shortlist refresh failed | Preserve U5's acknowledgement and saved plan. Offer a fresh shortlist without repeating the selection. |
| Timeout, lost response or connection loss after dispatch | Never infer rollback. When a reply is possible, return a safe error such as “We couldn’t confirm the change. Check your saved plan before making another edit.” On transport failure give the same guidance through tool descriptions. |
| Version conflict | Preserve U1's public error mapping. Retrieve the latest owned plan and reassess the intended change. |
| State cannot be read | Stop the edit. Respect authorization failures and avoid disclosing whether another user's plan exists. |

Before another edit after uncertainty, use a new authenticated `get_plan` call. For a lost creation response or uncertain deletion, use `list_plans` first and resolve ambiguous matches with the user. Compare the saved state with the intended outcome. Only issue a fresh modification if still needed. U5 reloads persisted state and uses version checks on writes. No client-specific recovery flag lives in Lambda memory.

Inject a lost reply after a successful save. Assert one service dispatch, one persisted selection and a successful owner read. Also test failure before commit, a failed recovery read and concurrent changes. A fresh read must not trigger a mutation.

## Capacity and monitoring

For 25 demo clients, reserve ten MCP slots and one each for admin, refresh, cleanup and migration. Monitor real RDS sessions including idle connections. Load-test ten simultaneous calls and check that overload produces bounded errors without replay. Report warm U1 p95 against 50 ms, cold TLS setup against one second excluding secret lookup, and total last-answer-to-shortlist time against 60 seconds on each host. Include failed and timed-out attempts. Keep Cornell fetches within C5's one-request-per-second policy.

## Security Baseline design coverage

Each row describes a design control. Deployment evidence remains pending.

| Rules | Design control and check |
|---|---|
| 01, 07 | TLS 1.2 or newer, verified RDS hostname and pinned CA, private encrypted PostgreSQL and backups. Restrict database ingress to Lambda security groups. Test denied external access. |
| 02, 03 | Require access logs on any intermediary. Correlate Function URL requests with structured application events. Verify coverage in Infrastructure Design. Allow only safe metadata, never request bodies, headers, credentials, student text or busy blocks. Retain logs at least 90 days. |
| 04 | API-only endpoint. Reject unexpected Origin values, avoid permissive CORS, set no-store and nosniff on responses and enforce HTTPS. Browser page controls are inapplicable because U6 serves no HTML. |
| 05, 08 | Enforce a decoded byte ceiling before parsing, derived from maximum U0 inputs plus MCP envelope overhead. Test boundary and oversized inputs. Authenticate, rate-limit, validate strict tool schema, require ownership where applicable, then call U5. Derive identity from U1 only. Test all 12 tools. |
| 06, 12 | Use scoped IAM roles and Secrets Manager. Keep app, migration and bootstrap privileges separate. Use revocable hashed keys. Verify invalid and revoked keys and forbidden secret reads. |
| 09, 15 | Use U1’s async error boundary for tools and a generic outer handler for transport errors. Suppress raw exceptions and validation details. Fail closed on unavailable identity, ownership or persistence checks. |
| 10, 13 | Lock dependencies, scan dependencies and IaC, generate the bundle SBOM and verify artifact integrity. Smoke-test deployed handler imports, rules, CA and time zone data. |
| 11, 14 | Preserve U4 evidence validation. Enforce U1 client limits of 60 calls per minute and 10 model calls per minute, 300 per day. Use trusted source addresses for U1 failure throttling. Verify alarms and data minimization. |

## Extension checks

Partial PBT applies to deterministic adapters. Use Hypothesis (09) to round-trip valid envelopes (02), check invariants for redaction and rejection before dispatch (03), generate boundary sizes and Unicode (07) and preserve shrinking and reproducible synthetic failures (08). PBT-01, 04, 05, 06 and 10 are advisory. Use integration tests for warm reuse, persistence and client behavior. Resiliency Baseline is disabled.

## Temporary demo isolation — 2026-12-16

The approved U6-P1 exception permits shared capacity only in a short supervised AWS session. Use one presenter and sequential clients. Authentication and per-key windows cannot limit connections made at invocation start. Require C5 AdvisoryLock explicitly, keep U1 migration locking and serialize admin actions. Preserve error alarms and zero configured retries. Watch account concurrency, RDS sessions, throttles and job completion. Stop access on pressure, quota change or end of demo.
