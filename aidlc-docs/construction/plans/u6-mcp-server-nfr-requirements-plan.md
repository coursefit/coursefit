# U6 MCP Server NFR Requirements Plan

**Owner** Uday Tyagi, for the tools and the handler (`apps/mcp-server/src/coursefit_server/`). Aditya Mahesh Chandak owns `infra/`, the Lambda bundle build, the Infrastructure Design stage, deploy and the R2 spike.

**Unit** U6 MCP Server, components C1 MCP Interface, the Lambda handler, and the C12 job entry points. Branch `u6-mcp-server`, based on `u5-planning` (PR #18).

**Functional Design** was skipped for U6: the tool contract is fixed in U0 and component-methods.md C1. This stage therefore reads the C1 contract, the U5 wiring (`packages/coursefit-planning/README.md`) and the inherited NFRs.

## Scope of this stage

- **In scope (Uday)**: requirements on the tool layer and handler: the request chain, timing, the HTTP-to-MCP adapter, request size, logging, tests and dependencies. Also the needs that the code places on infrastructure, as handoffs to Aditya.
- **Out of scope (Aditya)**: the AWS resources, IaC tool, network layout, RDS sizing and pooling, alarms and retention. Those are decided in Infrastructure Design. Where a question here touches them, the answer records only what the app needs.

## Constraints already agreed

- **Request chain** (C1): `authenticate` → `check_rate_limit` → validate the input → `require_plan_owner` (tools with a plan) → the U5 service → `error_boundary`. U1 already provides each step (`Access`, `error_boundary`, `register_error`).
- **Time**:
  - Shortlist within 60 s of the student's last answer (NFR-1.1).
  - U6 sets the deadline when the tool call starts. U5 gives U4 a model deadline 3 s earlier (`SAVE_RESERVE`, U5 NFR-R Q2).
  - The MCP Lambda timeout must stay above 60 s (U5 handoff to Aditya).
  - U1's share of a call is at most 50 ms p95 warm, and the database connect is at most 1 s cold (U1-NFR-P1, P2). A cold roster load takes at most 3 s (NFR-C5-P2).
- **Event loop**: U1 needs one event loop per Lambda instance, reused by every invocation, with `await platform.begin_invocation()` first in each (U1 NFR Design §2, item T-3, waiting on Uday's confirmation).
- **Load**: up to 25 clients and 10 concurrent tool calls. Reserved concurrency is 10 for the MCP Lambda, with at most one database connection per instance (U1-NFR-L1, L2).
- **Rate limits** (U1 BR-RL-1): 60 calls a minute per key, and 10 a minute and 300 a day for the model-backed tools. Address blocking after 20 failed logins in 5 minutes (BR-AF-3) needs the caller's source address from the Function URL event.
- **Security**: Bearer API key on every request (FR-1.1), ownership on every plan tool (NFR-2.4), validated inputs and a body size limit (NFR-2.5), redacted logs (NFR-2.7, U1-NFR-S8), generic errors (NFR-2.9).
- **Transport and hosts**: MCP over Streamable HTTP, stateless, behind a Lambda Function URL (NFR-5.1, AD-1). Verified in Claude Desktop and in Claude Code or Codex (NFR-5.2).
- **Stack**: Python 3.12, the uv workspace, the official Python MCP SDK (NFR-4.1), Pydantic v2, pytest with pytest-asyncio, Hypothesis with the shared profiles, Ruff and strict mypy. The SDK is not yet in `uv.lock`.
- **Extensions**: Security Baseline enabled. Property-Based Testing Partial (PBT-02, 03, 07, 08 and 09 blocking). Resiliency Baseline disabled.

## Plan

- [x] 1. Review the C1 contract, the U5 wiring, and the inherited requirements (NFR-1 to NFR-5; U1, U2 C5, U4 and U5 NFRs; risks R1 and R2).
- [x] 2. Ask the questions below, recording a letter and a reason for each (Team Standing Rule 3).
- [x] 3. Resolve any ambiguity in the answers.
- [x] 4. Write `u6-mcp-server/nfr-requirements/nfr-requirements.md` and `tech-stack-decisions.md`, including a handoff list for Aditya.
- [x] 5. Rule 1 impact check (requirements.md, stories.md), and update other docs if needed (U1 T-3 confirmation, component-methods.md).
- [x] 6. Extension compliance check, then present the completion message.
- [x] 7. Record approval and update aidlc-state.md.

**Approval** (2026-12-15): Continue to Next Stage. The NFR requirements match the Q1–Q8 answers. Rule 1 follow-ups approved: NFR-2.3 gains the local-mode sentence, and a host check against local mode counts for US-6.1.

**Answers** (2026-12-15): Q1 A plus a local run mode, Q2 A, Q3 B, Q4 A, Q5 A, Q6 A, Q7 A, Q8 A. The user gave reasons in chat. Q8 was asked as a follow-up to Q1's local mode.

**Clarifications resolved without a new question**
- **Q8 and local mode.** The reason says only the SDK is needed, but local mode needs an HTTP server. The SDK (`mcp` 2.3.0 on PyPI) already depends on uvicorn and runs Streamable HTTP with it. So local mode uses the SDK's own runner, and U6 declares only `mcp` as a direct dependency, which matches the answer. Note: uvicorn still ships in the Lambda bundle as an SDK dependency, though the Lambda never runs it.
- **Q1 local mode and secrets.** U1-NFR-S5 bars passwords in environment variables, and NFR-2.3 puts secrets in Secrets Manager. Both are about the deployed system. Local mode reads the database URL and the OpenRouter key from the developer's environment, binds only to 127.0.0.1, and is never used on AWS. This is raised under Rule 1 as a possible clarifying note on NFR-2.3.

## Questions

Record a letter and a brief reason for each answer.

### Question 1: How the Lambda runs the MCP server

The official SDK's `FastMCP` produces a web app (ASGI). Something has to turn each Function URL event into a call to that app. Two facts limit the choice: U1 needs one event loop per instance (T-3), and the SDK's session manager can be started only once per process.

A) Official SDK `FastMCP` in stateless mode with JSON responses, plus a small adapter we write (about 100 lines). It keeps one event loop and one running session manager per instance, and turns the Function URL event into an ASGI request and back. No extra dependency, and we control every detail, but we own and test the adapter. (Recommended)

B) Official SDK plus Mangum, a common ASGI-to-Lambda library. Less code, but Mangum runs the app's startup and shutdown on every invocation, which conflicts with the start-once session manager, so it needs a workaround.

C) Official SDK under uvicorn with the AWS Lambda Web Adapter (a layer that runs a normal web server inside Lambda). The app is an ordinary server, but it changes the bundle Aditya builds, adds a layer, and adds start-up time.

[Answer]: A, plus a local run mode — A small adapter keeps one event loop and starts the session manager once, which Mangum breaks, without changing Aditya's bundle. Also add a local mode that runs the same server on a laptop against local Postgres, so we can develop, verify hosts and demo even if the AWS deploy isn't ready.

### Question 2: The deadline and host timeouts

U5's README says to set the deadline at the call start plus 60 s. Some hosts cut off a tool call on their own. Codex's default per-tool timeout is reported as 60 s, which would race with a 60 s deadline. This will be confirmed during host verification.

A) The deadline is the call start plus 55 s for the model-backed tools, so a reply always arrives before a 60 s host cut-off. The host-setup guide also tells users how to raise the host timeout. The 60 s target in NFR-1.1 still holds. Ask Aditya for a Lambda timeout of 90 s. (Recommended)

B) Keep 60 s as the U5 README says, and require users to raise the host timeout in the setup guide. This gives the model 5 s more, but a user who skips the setting sees a host timeout, not a result.

C) Other (describe).

[Answer]: A — A 55-second deadline guarantees students get CourseFit's reply instead of a host timeout when Codex cuts calls at 60 seconds. NFR-1.1's 60-second target still holds. We'll ask Aditya for a 90-second Lambda timeout so the deadline is always reached first.

### Question 3: Time for U6's own work

U6 adds work around each call: reading the HTTP event, MCP parsing, validation, building the reply, and on a cold start importing the code and building the services.

A) Warm: U6's own work, excluding U1 and U5, is at most 50 ms p95, measured in an in-process test. Cold start: at most 6 s before the first tool runs (imports, platform, services), with the database connect (1 s) and the cold roster load (3 s) inside that 6 s. (Recommended)

B) Warm target only. A cold start is measured in the demo and not tested.

C) No U6 target. Rely on U1's `tool_latency_ms` and the U8 benchmark.

[Answer]: B — The warm 50 ms target is cheap to test reliably in process. A cold-start test that includes database connection and roster loading would be flaky on shared CI runners, so we'll measure cold start during the demo and host verification instead.

### Question 4: Access logging for the Function URL (SECURITY-02)

A Function URL has no gateway access logs. Application Design left this open: log in code, or put CloudFront in front.

A) The handler writes one structured access-log line per HTTP request: request ID, method, path, status, MCP method and tool name, latency and outcome. It never logs the key, the source address, the body or student text. That meets SECURITY-02 with no extra AWS resource. Aditya keeps the 90-day retention. (Recommended)

B) Leave access logging to Infrastructure Design (CloudFront or similar). No handler code, but more infrastructure on a tight schedule.

C) No access log beyond U1's per-tool logs. Requests that fail before a tool runs (bad MCP, bad auth) would then have no request record.

[Answer]: A — One structured line per request meets SECURITY-02 without adding CloudFront to an already tight schedule. Excluding keys, source addresses, bodies and student text keeps the log safe, and requests that fail before any tool runs still leave a record.

### Question 5: Request body size limit (NFR-2.5)

A Function URL accepts bodies up to 6 MB. The largest valid call is `set_busy_blocks` with 100 weekly and 300 dated blocks, which is well under 100 KB of JSON.

A) The handler rejects a body over 256 KB before parsing it, with HTTP 413 and a generic message, and counts it under `tool_error`. A test checks that the largest valid `set_busy_blocks` call fits. (Recommended)

B) Rely on the 6 MB Function URL limit plus Pydantic's list and length limits. Less code, but oversized bodies are still read and parsed.

C) A different limit (give the number).

[Answer]: A — Valid calls stay under 100 KB, so 256 KB gives generous room while rejecting oversized bodies before we spend time parsing them. A test proving the largest valid set_busy_blocks call fits prevents us from blocking real users.

### Question 6: API key when a host can't send a header (risk R2)

The R2 spike (Aditya) checks whether Claude Desktop can send `Authorization: Bearer <key>` to a remote server. No result is recorded yet.

A) The key is accepted only in the `Authorization` header. If Claude Desktop can't send it, users run the `mcp-remote` local proxy, which adds the header. Keys never appear in URLs, so they don't end up in logs or browser history. (Recommended)

B) Also accept the key in the URL (path or query) as a fallback. Simpler for users, but the key appears wherever URLs are logged or shown, which breaks NFR-2.7.

C) Wait for the spike before deciding. The NFR document records both A and B as options.

[Answer]: A — Keys in URLs leak into logs and history, which breaks NFR-2.7. Header-only is safest, and mcp-remote is a well-known fallback if Claude Desktop can't send headers. Waiting for the spike would block U6 on Aditya's schedule.

### Question 7: Test layers and properties

A) Three layers:
   - **Tool tests in memory**: the SDK's in-memory client calls every tool against the server, using U1's `FakeAccess` and `InMemoryPlanRepository`, U2's in-memory roster, and `FakeModelGateway`. These include an ownership test for every plan tool and a check that every error becomes a `ToolError`.
   - **Handler tests**: synthetic Function URL events through the adapter: no key, bad key, oversized body, bad MCP JSON, and one event loop across invocations.
   - **S1–S10 through MCP on the disposable Postgres**.

   Two Hypothesis properties (PBT-03): any request body gets a well-formed response with no stack trace or internal detail; and a call for a plan the caller doesn't own always returns `not_found` with no change saved. Generators follow PBT-07, and the counts use U1's database-backed profile. (Recommended)

B) The same layers with example tests only, and no properties.

C) In-memory tool tests only. Handler and Postgres checks happen during deploy and host verification.

[Answer]: A — The three layers prove what matters: every tool works and is ownership-checked, the handler rejects bad requests safely, and S1–S10 work end to end through MCP. The two properties guard against leaking internals and cross-student access, which are our most serious failure modes.

### Question 8: Local mode and new dependencies

Question 1's answer adds a local mode: the same server on a laptop against local Postgres. How should it run, and what do we add? (Asked in chat after Q1; replaces the earlier dependency-only question.)

A) Add only the official `mcp` SDK as a runtime dependency, pinned in `uv.lock` and scanned by pip-audit. Local mode serves the same app on 127.0.0.1 with Bearer auth. Claude Code connects directly, and Claude Desktop connects through `mcp-remote`. (Recommended)

B) Local mode over stdio: no HTTP and no auth, so it differs from production and doesn't exercise the adapter or headers.

C) Add uvicorn as a normal runtime dependency.

[Answer]: A — Only the official MCP SDK is needed, since our own adapter replaces Mangum and uvicorn. Fewer dependencies means less to audit and a smaller Lambda bundle for Aditya.
