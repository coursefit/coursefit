# U6 MCP Server Non-Functional Requirements (tools and handler)

**Scope.** This document covers Uday Tyagi's part of U6: the 12 MCP tools (C1), the Lambda handler and its adapter, local mode, and the C12 job entry points in `apps/mcp-server/src/coursefit_server/`. Aditya Mahesh Chandak's part (`infra/`, the bundle build, AWS resources, alarms, retention and deploy) is decided in Infrastructure Design. Section 8 lists what that part needs from this one.

The decisions Q1–Q8 are in `aidlc-docs/construction/plans/u6-mcp-server-nfr-requirements-plan.md`. U6 has no Functional Design. Its contract is C1 in `aidlc-docs/inception/application-design/component-methods.md` and the U0 tool models.

## 1. Request handling

- **NFR-U6-H1 · The request chain.** Every tool runs `authenticate` → `check_rate_limit` → input validation → `require_plan_owner` (tools with a `plan_id`) → the U5 service, or `catalog.list_supported` for `list_requirements` → U1's `error_boundary` (C1). No tool skips a step. The order is fixed, so a bad key never reaches validation and an invalid input never reaches the database.
- **NFR-U6-H2 · The adapter.** (Q1) The Lambda handler is our own small adapter in front of the official SDK's server (SDK 2.x `MCPServer` or its low-level `Server`; `FastMCP` was the 1.x name). It runs in stateless Streamable HTTP mode with JSON responses (NFR-5.1, AD-1).
  - **One event loop per Lambda instance**, created on the first invocation and reused by every later one, with `await platform.begin_invocation()` first in each invocation. This confirms U1's item T-3.
  - **The session manager starts once per instance** and stays running across invocations. Mangum was rejected because it runs app startup and shutdown on every invocation.
  - The adapter turns the Function URL event (payload v2.0) into one ASGI request and the response back into the Function URL result. It passes on the source address for U1's failed-login throttling (BR-AF-3). It doesn't log the address.
- **NFR-U6-H3 · Local mode.** (Q1, Q8) The same MCP app and request chain can run on a developer's laptop against a local PostgreSQL 17, served over Streamable HTTP by uvicorn, declared in a local-only dependency group (NFR Design Q5).
  - It binds only to `127.0.0.1` and requires the same Bearer key, issued with the U7 `keys issue` command against the local database.
  - It reads the database URL and the OpenRouter key from the developer's environment. It is never used on AWS, and the Lambda handler never reads secrets from environment variables (U1-NFR-S5).
  - Purpose: development, host verification and a demo fallback if the AWS deploy isn't ready. Claude Code connects directly, and Claude Desktop connects through `mcp-remote`.
- **NFR-U6-H4 · Statelessness.** The tools hold no per-request or per-plan state between calls, so any instance can serve any call. The only per-instance state is the platform, the services, the event loop, the session manager and C5's roster cache.

## 2. Performance and time

- **NFR-U6-P1 · The tool deadline.** (Q2) Each model-backed tool (`say`, `get_recommendations`, `select_course`, `remove_course`) takes `deadline = time.monotonic() + 55` when the tool call starts and passes it to U5. U5 gives U4 a model deadline 3 s earlier (NFR-U5-P2).
  - 55 s, not 60 s, so CourseFit's reply arrives before a 60 s host cut-off, such as Codex's reported default. NFR-1.1 (60 s) still holds.
  - The host-setup guide tells users how to raise the host's tool timeout.
- **NFR-U6-P2 · U6's own time, warm.** (Q3) U6's own work in a tool call, excluding U1 and U5, takes at most **50 ms at p95** on a warm instance. That work is reading the event, MCP parsing, validation and building the reply. An in-process test measures it with fakes for U1 and U5 and the CI factor (`COURSEFIT_PERF_FACTOR`).
- **NFR-U6-P3 · Cold start.** (Q3) Cold start has no automated test, because a test including the database connection and the roster load would be flaky on shared CI runners. It is measured during host verification and the demo, and recorded in the code summary. The known parts are the database connect (at most 1 s, U1-NFR-P2) and the cold roster load (at most 3 s, NFR-C5-P2).
- **NFR-U6-P4 · Work per call.** Each tool calls at most one U5 method. The platform and `PlanningServices` are built once per instance, not per call (U5 README).

## 3. Security

- **NFR-U6-S1 · API key in the header only.** (Q6) The key is accepted only as `Authorization: Bearer <key>` (FR-1.1). It is never read from the URL, the query string or the body, so it can't leak through logged or displayed URLs (NFR-2.7).
  - If the R2 spike shows that Claude Desktop can't send the header, users run `mcp-remote` locally, which adds it. This needs no change to the server.
- **NFR-U6-S2 · Ownership.** Every tool with a `plan_id` calls `require_plan_owner` before the service. Another client's plan returns `not_found`, the same as a missing plan (NFR-2.4, SECURITY-08). U5's `plans.get(client_id, plan_id)` is a second guard.
- **NFR-U6-S3 · Body size.** (Q5) The handler rejects a request body over **256 KB** before parsing it, with HTTP 413 and a generic message. The largest valid call, `set_busy_blocks` with 100 weekly and 300 dated blocks, has to fit, and a test checks this (NFR-2.5).
- **NFR-U6-S4 · Input validation.** Tool inputs are the U0 Pydantic models, with extra fields rejected and U0's size limits applied. The tool's published JSON schema is generated from the same model, so hosts and the server agree.
- **NFR-U6-S5 · Errors.** Every failure reaches the caller as a `ToolError{code, message}` with U1's generic messages. That includes failures before any tool runs: a bad key, a rate limit, an oversized body or malformed MCP. There are no stack traces and no internal detail (NFR-2.9, SECURITY-09, SECURITY-15).
  - At startup U6 registers the U3, U4 and U5 exceptions with `register_error`, using the mappings in the U5 README.
  - Anything unregistered becomes `internal`.
- **NFR-U6-S6 · Tool descriptions.** The 12 tool descriptions carry the host guidance on busy blocks: send only times, never event titles or details (NFR-2.1). They don't trust or echo student text.

## 4. Logging and metrics

- **NFR-U6-L1 · Access log.** (Q4) The handler writes **one structured JSON line per HTTP request**, including requests that fail before any tool runs. The line holds the request ID, HTTP method, path, status, MCP method, tool name (when there is one), latency and error code. This meets SECURITY-02 without CloudFront.
  - Never logged: the key, its hash, the source address, the body or student text (U1-NFR-S8).
- **NFR-U6-L2 · U1 allow-list change (I-U1-1).** U1's log filter doesn't yet allow the HTTP fields (method, status, MCP method). The change adds them as fixed sets or numbers, never free text. It is made as its own commit in the U6 Code Generation PR, with Saksham Diwan as reviewer, the same way as I-U0-1 and I-U4-1. The exact field names are set in NFR Design.
- **NFR-U6-L3 · Per-tool metrics.** U1's `error_boundary` already emits `tool_latency_ms` and `tool_error`, and U1 emits `auth_failure`, `authz_denied`, `rate_limited` and `plan_version_conflict`. U6 adds no new metric names. NFR Design decides how a rejection before any tool runs (for example a 413) is counted under the existing names.
- **NFR-U6-L4 · Logging never fails a request** (U1-NFR-A4), and every line goes through `request_context` with the request ID.

## 5. Reliability

- **NFR-U6-R1 · Fail closed.** If the database, the roster or the model can't be reached, the tool returns `internal` or `model_unavailable` and nothing is saved (U1-NFR-A3, NFR-U5-R1).
- **NFR-U6-R2 · No retries in U6.** U6 doesn't retry a tool call, a version conflict or a model call. U4 handles model retry and fallback.
- **NFR-U6-R3 · Job entry points.** `roster_refresh_handler`, `plan_cleanup_handler` and `migrate_handler` are thin wrappers around U2's `RosterRefresher`, U1's plan cleanup and U1's `run_migrations`. Each one:
  - opens its own job or migration session profile (U1-NFR-T7 to T9);
  - returns counts only (C12);
  - reports failure rather than raising a stack trace into the logs.

## 6. Testing

- **NFR-U6-T1 · Test layers.** (Q7)
  - **Tool tests in memory.** The SDK's MCP client calls every tool over in-process HTTP (NFR Design Q4) against the real server, with U1's `FakeAccess` and `InMemoryPlanRepository`, U2's in-memory roster and `FakeModelGateway`.
    - An ownership test for every plan tool.
    - A check that every registered error reaches the client as a `ToolError` with its code.
    - A check that the tool list and schemas match C1.
  - **Handler tests.** Synthetic Function URL events through the adapter: no key, a bad key, a body over 256 KB, the largest valid `set_busy_blocks`, malformed MCP JSON, and one event loop reused across several invocations.
  - **S1–S10 through MCP** on the disposable PostgreSQL 17 with U1's migrations and roles (U1-NFR-Q1, Q2).
- **NFR-U6-T2 · Properties.** (Q7) Two Hypothesis properties (PBT-03), with generators under PBT-07:
  - **P-U6-1 Safe reply:** any request body yields a well-formed HTTP response whose content is a valid MCP reply or a `ToolError`, with no stack trace, file path or exception text.
  - **P-U6-2 No cross-client access:** a call by one client on another client's plan returns `not_found` and leaves the plan and its version unchanged.
  - P-U6-2 uses Postgres and U1's database-backed counts (25 in dev, 50 in CI). P-U6-1 is pure and uses U0's profile counts. Failing seeds are printed and replayable (PBT-08).
- **NFR-U6-T3 · Host verification.** It is done by hand and recorded in the code summary, in Claude Desktop and in Claude Code or Codex (NFR-5.2). The deployed URL is preferred, and a check against local mode also counts for US-6.1 (approved 2026-12-15).

## 7. Maintainability

- **NFR-U6-M1 · Thin tools.** Each tool body only maps the U0 input to one service call. No eligibility, fit or ranking logic lives in U6.
- **NFR-U6-M2 · Quality gates.** Ruff, Ruff format, strict mypy, pip-audit and the lock check, the same as the other units.

## 8. Handoffs

- **To Aditya (Infrastructure Design):**
  - MCP Lambda timeout of **90 s** (Q2). *Changed in U6 Code Generation (2026-12-16, CG Q1 A) to **75 s**, matching the infrastructure in PR #20. Still above the 55 s tool deadline and the 60 s end-to-end target.*
  - The Function URL in BUFFERED mode with auth type NONE, since auth is in code (AD-1).
  - Three job entry points plus the MCP handler in the same bundle. The handler names are fixed in NFR Design.
  - Log retention of at least 90 days for the access log (NFR-2.7).
  - Alarms on `auth_failure` and `authz_denied` (U1-NFR-S9).
  - uvicorn will be in the bundle as a dependency of the SDK, though the Lambda never runs it.
- **To Saksham (U1):** I-U1-1, the allow-list change for the access-log fields (NFR-U6-L2). T-3 is confirmed: one event loop per instance.
- **To the U5 docs:** the deadline is now start + 55 s. The U5 README, NFR documents and component-methods.md are updated.

## 9. Extension applicability

| Rule | Status | Note |
|---|---|---|
| SECURITY-02 | Compliant | Access log in the handler (NFR-U6-L1); retention in Infrastructure Design |
| SECURITY-03, 14 | Compliant | Redacted logs through U1's filter, metrics for alarms (L1–L4) |
| SECURITY-05 | Compliant | U0 models plus the 256 KB body limit (S3, S4) |
| SECURITY-08 | Compliant | `require_plan_owner` on every plan tool, tested per tool and by P-U6-2 (S2) |
| SECURITY-09, 15 | Compliant | Generic `ToolError`, fail closed, P-U6-1 (S5, R1) |
| SECURITY-10 | Compliant | Only `mcp` added, pinned and scanned (tech-stack-decisions.md) |
| SECURITY-11 | Compliant | Header-only keys and per-key rate limits through U1 (S1, H1) |
| SECURITY-12 | Compliant | Secrets from Secrets Manager on AWS; environment variables only in local mode (H3) |
| SECURITY-01, 06, 07, 13 | N/A here | TLS, IAM, network and bundle checks belong to Infrastructure Design (Aditya) and U1 |
| PBT-03, 07, 08, 09 | Compliant (planned) | P-U6-1 and P-U6-2 (T2) |
| PBT-02 | N/A | No new serialized types; U0's round trip covers the tool models |
| Resiliency Baseline | Disabled | Skipped |
