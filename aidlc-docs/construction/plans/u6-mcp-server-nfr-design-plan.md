# U6 MCP Server NFR Design Plan

**Owner** Uday Tyagi, for the tools and the handler. Aditya Mahesh Chandak owns Infrastructure Design.

**Unit** U6 MCP Server, `apps/mcp-server/src/coursefit_server/`, branch `u6-mcp-server`

## Inputs and inherited decisions

- Approved [NFR requirements](../u6-mcp-server/nfr-requirements/nfr-requirements.md):
  - the C1 request chain (H1);
  - our own adapter with one event loop and one session manager per instance (H2);
  - local mode on 127.0.0.1 (H3);
  - a 55 s tool deadline (P1) and a 50 ms warm budget (P2);
  - header-only keys (S1) and a 256 KB body limit (S3);
  - generic `ToolError` results (S5);
  - one access-log line per request through the I-U1-1 allow-list change (L1, L2);
  - three test layers and properties P-U6-1 and P-U6-2 (T1, T2);
  - only `mcp` added.
- **What the SDK 2.3.0 source shows** (read from the package, 2026-12-15):
  - `FastMCP` is now `mcp.server.mcpserver.MCPServer`. The low-level `mcp.server.lowlevel.Server` takes `on_list_tools` and `on_call_tool` handlers directly.
  - `MCPServer` validates tool arguments **before** the tool function runs. On a validation error it returns the Pydantic error text to the client, and that text can include the rejected input values.
  - The SDK logs tool failures with `logger.info("Tool %r failed: %r", ...)` and unexpected errors with `logger.exception`. These go to Python's standard logging, not through U1's redaction filter.
  - `StreamableHTTPSessionManager.run()` can be entered only once per instance (this confirms NFR-R Q1).
  - `streamable_http_app(...)` takes `max_request_body_size`. It enables DNS-rebinding protection by itself when the host is 127.0.0.1, which suits local mode.
  - The in-memory test transport carries **no HTTP headers**, so it can't exercise Bearer auth. The Streamable HTTP client uses `httpx2`.
- **U1 facts:**
  - `PlatformSettings.from_env` reads `COURSEFIT_DB_SECRET_ARN` (or `COURSEFIT_MIGRATOR_SECRET_ARN`) and `AWS_REGION`.
  - `Access.authenticate(bearer_token, source_ip)`, `check_rate_limit(client_id, tool)` and `require_plan_owner(client_id, plan_id)` already exist.
- **U4 fact:** `OpenRouterGateway(client, api_key=..., primary_model=..., fallback_model=...)` takes the key as a value. U6 has to read it from Secrets Manager.

## Categories evaluated

- **Resilience:** fail closed and no retries were settled in NFR-R (R1, R2). There is one call per invocation, so no request queue is needed. No question.
- **Scalability:** capped by reserved concurrency (10) and one database connection per instance (U1-NFR-L2). The handler is stateless (H4). No question.
- **Performance:** the 55 s deadline and the 50 ms budget are set. Startup order (build without I/O at init; database and roster on the first invocation) follows from U1-NFR-P3. No question.
- **Security:** which SDK layer runs the request chain (Q1), where authentication runs (Q2), and the SDK's own logs (Q3).
- **Logical components:** the adapter, the dispatcher, configuration, the job wrappers and the test harness (Q4). The environment variable names are proposed here and confirmed by Aditya in Infrastructure Design.

## Plan

- [x] 1. Review the approved NFR requirements, the SDK 2.3.0 source, and U1's settings and access interfaces.
- [x] 2. Ask the questions below, recording a letter and a reason for each (Team Standing Rule 3).
- [x] 3. Resolve any ambiguity.
- [x] 4. Write `u6-mcp-server/nfr-design/nfr-design-patterns.md` and `logical-components.md`, with the handoff to Aditya (entry points, environment variables, timeout).
- [x] 5. Rule 1 impact check, Rule 2 updates (component-methods.md C1, C12), and the extension compliance check. Present the completion message.
- [x] 6. Record approval and update aidlc-state.md.

**Approval** (2026-12-15): Continue to Next Stage. The NFR design matches the Q1–Q5 answers. Rule 1 follow-up approved: NFR-2.5 now says the body size is limited before parsing, in the MCP server's request gate.

**Answers** (2026-12-15): Q1–Q5 all A. The user gave reasons in chat, and each reason matched one option. Q5 was a follow-up to Q1 and amends NFR-R Q8 (tech-stack-decisions.md updated). No ambiguity remained.

## Questions

Record a letter and a brief reason for each answer.

### Question 1: Which SDK layer runs the tools

`MCPServer` validates arguments before our code runs, so validation would come before authentication, which breaks the C1 order. Its error text includes the rejected values, which can be student text, and that breaks NFR-U6-S5.

A) Use the low-level `Server` with our own `tools/list` and `tools/call` handlers. We publish each tool's schema from its U0 model and run the whole chain in C1 order (authenticate → rate limit → validate → ownership → service → error boundary) in one small dispatcher. Errors go back as our `ToolError` with U1's generic messages. This means a bit more code, but we control the order and every message. (Recommended)

B) Use `MCPServer` with its tool decorator, plus authentication in front of it. Less code, but validation still runs before the rate limit, and Pydantic error text, including input values, reaches the client.

C) Use `MCPServer` with each tool taking one untyped `dict` argument that we validate ourselves. This keeps the decorator, but the published schemas become vague, so hosts fill the arguments in less reliably.

[Answer]: A — Only the low-level Server lets us run C1's order exactly (authenticate before validating) and return our own generic ToolError messages. MCPServer would leak student input in validation errors, and untyped dicts would make hosts fill in tool arguments less reliably.

### Question 2: Where authentication runs

A) Before MCP. The adapter checks the Bearer key on **every** HTTP request, including `initialize` and `tools/list`. A missing or bad key gets HTTP 401 with a generic body, and the MCP layer never sees the request. The rate limit and ownership checks stay per tool in the dispatcher, because they need the tool name and plan ID. This matches FR-1.1 ("every MCP request must carry a key"). (Recommended)

B) Only inside `tools/call`. A host can list the tools without a key, but anyone who finds the URL can also probe the server, and failures before any tool runs aren't counted as authentication failures.

[Answer]: A — FR-1.1 says every MCP request carries a key, so checking it before MCP keeps unauthenticated callers from listing tools or probing the server. Rate limits and ownership stay per tool because they need the tool name and plan ID.

### Question 3: The SDK's own log lines

The SDK writes its own log lines through Python's standard logging. Some include exception text, which can contain the caller's input, and stack traces. On Lambda these would reach CloudWatch without U1's redaction.

A) Route the SDK's loggers (`mcp.*`) through a small bridge to U1's logger. Each record becomes a fixed `sdk_log` event with only the level, the logger name and the exception type: no message text and no stack frames. Below WARNING, records are dropped. We still see that the SDK had a problem, without the risk. (Recommended)

B) Silence the SDK's loggers completely. No risk, but problems inside the SDK become invisible.

C) Leave them as they are. This breaks NFR-2.7 and U1-NFR-S8.

[Answer]: A — The bridge keeps SDK problems visible as fixed sdk_log events while dropping message text and stack traces that could contain student input. Silencing would hide real failures, and leaving them unchanged breaks NFR-2.7.

### Question 4: How the tool tests reach the server

The SDK's in-memory transport carries no HTTP headers, so tests that use it would skip the Bearer check.

A) Tool tests run the SDK's own MCP client over Streamable HTTP against our app, inside the test process: an in-process HTTP transport with no network and no port. They use real headers, the real adapter and the real chain, and still run fast. The handler tests (synthetic Function URL events) and the Postgres S1–S10 tests use the same harness. (Recommended)

B) Use the in-memory transport with a test-only hook that injects the client ID. This is a bit faster, but it skips the header path, which the handler tests would then have to cover separately.

[Answer]: A — Running the real MCP client over in-process HTTP tests the actual Bearer header, adapter and chain without a network or port. One shared harness for tools, handler and S1–S10 tests means less test code and no gap in coverage.

### Question 5 (follow-up to Q1): How local mode gets uvicorn

The low-level `Server` has no built-in web runner, so local mode calls uvicorn itself. uvicorn is already locked as an SDK dependency, but importing an undeclared package is fragile.

A) Declare uvicorn in a local-only development dependency group, pinned to the version already locked. Nothing new to audit, and the Lambda bundle is unchanged. This amends NFR-R Q8: the runtime still declares only `mcp`. (Recommended)

B) Import the SDK's copy without declaring it.

C) Declare it as a runtime dependency.

[Answer]: A — Declaring uvicorn explicitly means an SDK update can't silently break local mode, which is our demo fallback. Keeping it in a local-only dev group pinned to the already-locked version adds nothing new to audit and leaves the Lambda bundle unchanged, so the runtime still declares only mcp.
