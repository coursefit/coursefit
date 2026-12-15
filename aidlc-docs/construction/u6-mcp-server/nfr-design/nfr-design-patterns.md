# U6 MCP Server NFR Design Patterns (tools and handler)

Decisions Q1–Q5 are in `aidlc-docs/construction/plans/u6-mcp-server-nfr-design-plan.md`. The requirements (NFR-U6-…) are in `../nfr-requirements/nfr-requirements.md`. The components named here are described in [logical-components.md](logical-components.md).

SDK facts come from reading `mcp` 2.3.0 on 2026-12-15. Code Generation re-checks them against the locked version.

## 1. Request path

```text
Function URL event (payload v2.0)
  -> LambdaAdapter.handle(event)            one event loop per instance (H2)
       platform.begin_invocation()
       -> ASGI request ->  HttpGate          (Q2)
            request_id, body limit 256 KB  -> 413
            authenticate(Bearer, source_ip) -> 401 / 429
            client_id into a context variable
            -> SDK Streamable HTTP app       stateless, JSON responses
                 initialize / tools/list    -> ToolRegistry schemas
                 tools/call                 -> ToolDispatcher (Q1)
                      check_rate_limit -> validate -> require_plan_owner
                      -> deadline (model tools) -> U5 service
                      -> error_boundary -> CallToolResult
            access-log line                 (L1)
  <- Function URL result
```

Text alternative: the adapter turns each Function URL event into one ASGI request. `HttpGate` assigns the request ID, enforces the body limit and authenticates every request. The SDK app then handles MCP. Tool calls go to our dispatcher, which runs the rest of the C1 chain. `HttpGate` writes the access-log line when the response is complete.

## 2. Patterns

### P1 · Our own dispatcher on the low-level server (Q1)

- The SDK's low-level `mcp.server.lowlevel.Server` is built with our `on_list_tools` and `on_call_tool` handlers. `MCPServer` (formerly FastMCP) is **not** used, because it validates arguments before our code runs and returns Pydantic error text that can contain input values.
- **`tools/list`** publishes the 12 tools from `ToolRegistry`. Each tool's `inputSchema` is the U0 input model's `model_json_schema()`, and its description includes the host guidance (NFR-U6-S6). No `outputSchema` is published: results and errors share one result shape, and hosts read the JSON text.
- **`tools/call`** runs under `request_context(request_id, tool)` and inside U1's `error_boundary`, in this fixed order:
  1. Look up the tool. An unknown name gives `invalid_input`.
  2. `access.check_rate_limit(client_id, tool)`. The client ID comes from `HttpGate`.
  3. `InputModel.model_validate(arguments)`. A `ValidationError` gives `invalid_input` with the message "Invalid arguments: <field paths>". It names at most 5 field paths, never values, within 300 characters, so a host can correct itself without student text being echoed.
  4. For a tool with a `plan_id`: `access.require_plan_owner(client_id, plan_id)`.
  5. For the 4 model-backed tools: `deadline = time.monotonic() + 55`, taken at step 1 (NFR-U6-P1).
  6. One U5 service call (or `catalog.list_supported` for `list_requirements`).
- **Result encoding.** A success becomes `CallToolResult(isError=False)`. Its `structuredContent` is the U0 result as JSON, and its one text item is the same JSON. A `ToolError` becomes `isError=True` in the same shape (`{code, message}`). The dispatcher never raises to the SDK, so the SDK's own failure logging never sees our exceptions.

### P2 · Authenticate before MCP (Q2)

- `HttpGate` is an ASGI middleware around the SDK app. For every HTTP request (including `initialize`, `tools/list` and notifications) it reads only `Authorization: Bearer <key>`, plus the source address from the event, and calls `access.authenticate`.
  - Unauthenticated: HTTP 401 with a generic JSON-RPC error body and `WWW-Authenticate: Bearer`.
  - Address blocked (BR-AF-3): HTTP 429 with a generic body.
  - Either way, the SDK app never runs.
- The key is never read from the URL or the body (NFR-U6-S1). U1 already emits `auth_failure` and `auth_ip_blocked`.
- The rate limit and ownership stay in the dispatcher (P1), because they need the tool name and plan ID.

### P3 · Body limit before parsing (NFR-U6-S3)

- `HttpGate` rejects a request whose body is over 256 KB with 413, before authentication, so an oversized request costs no database round trip. On Lambda the body is already in the event, so the check is on its decoded length. Locally it is the declared `Content-Length`, and the received bytes are counted while streaming.
- The SDK app is also given `max_request_body_size=256 * 1024`, as a second guard.

### P4 · One loop, one session manager, per instance (H2)

- The adapter creates one event loop on the instance's first invocation and runs every invocation on it with `loop.run_until_complete(...)`.
- On the first invocation it enters the SDK app's lifespan, which runs `StreamableHTTPSessionManager.run()`, inside a long-lived **keeper task** that is never exited. While Lambda freezes the instance, the keeper is idle. Stateless mode keeps no sessions, so nothing depends on background work while frozen.
- Each invocation awaits `platform.begin_invocation()` first (U1 T-3), then sends one ASGI request through `HttpGate`.
- **Startup order** (U1-NFR-P3):
  - At import, with no I/O: build `Platform.create(settings)`, `ToolRegistry`, the app and the logging configuration.
  - On the first invocation, inside the loop: read the OpenRouter secret, create the `httpx.AsyncClient` (bound to this loop) and the gateway, and build `PlanningServices`.
  - The roster cache loads on the first tool that needs it (C5).

### P5 · Logging (Q3, L1–L4)

- **Access log.** `HttpGate` writes one `http_request` event per request through U1's logger: `request_id`, `http_method`, `http_path`, `http_status`, `mcp_method`, `tool` (when there is one), `latency_ms` and `error_code` (when there is one). It is written in a `finally` block, so a failure still produces a line, and a logging failure never fails the request (U1-NFR-A4).
- **`mcp_method`** is one of a fixed set: `initialize`, `notifications/initialized`, `tools/list`, `tools/call`, `ping`, `other`. It is read from the already-parsed JSON-RPC body; a body that doesn't parse gives `other`.
- **SDK log bridge.** A handler on the `mcp` logger (with propagation off) turns each record at WARNING or above into a fixed `sdk_log` event with `sdk_logger` (the logger name) and the level. If the record has an exception, only its type name is kept: no message text, arguments or frames. Records below WARNING are dropped.
- **Request ID.** The Function URL's `requestContext.requestId`. Locally, a random UUID.
- **Metrics.** U6 uses only U1's existing names. A rejection before any tool runs (401, 413, 429, unparsable body) emits `tool_error` with its `error_code` and no `tool` dimension, as U1 does when no tool is in the request context. Authentication failures are also counted by U1's `auth_failure`.

### P6 · Fail closed and no retry (R1, R2)

- Every exception inside a tool becomes a `ToolError` through U1's `error_boundary`. U3, U4 and U5 exceptions are registered at startup with the U5 README mappings. Anything unregistered becomes `internal`.
- An exception outside a tool (in the adapter or the gate) becomes HTTP 500 with a generic JSON-RPC error and is logged with the exception type only.
- U6 never retries.

### P7 · Configuration and secrets (H3, S5)

- **Lambda:** non-secret settings come from environment variables, and secrets from Secrets Manager by ARN: the database through U1's `PlatformSettings.from_env`, and the OpenRouter key through U6's `ServerSettings`. No secret value is ever an environment variable.
- **Local mode** (`coursefit-server local`): it reads a local database URL and the OpenRouter key from the developer's environment (NFR-2.3 as amended), builds U1's `Database` with static credentials, and serves the same `HttpGate`-wrapped app with uvicorn on `127.0.0.1` only. The SDK's DNS-rebinding protection is on for that host.
- Startup fails fast with a generic message naming the missing variable, never its value.

### P8 · Job entry points (R3)

- Each job handler reuses the same per-instance loop helper as P4. It calls `begin_invocation()`, then the U1 or U2 function, using its job or migration session profile (U1-NFR-T7 to T9).
- A job returns counts only. On an exception it logs the type, emits the job's failure metric where one exists (`roster_refresh_outcome`), and re-raises a generic `RuntimeError("job failed")` so Lambda records the failure with no stack trace containing data.

## 3. Test design (T1–T3; Q4)

- **One harness, `McpHarness`.** It builds the app with given fakes or Postgres-backed services, wraps it in `HttpGate`, and connects the SDK's MCP client through `streamable_http_client(url, http_client=httpx2.AsyncClient(transport=httpx2.ASGITransport(app)))`. There is no network and no port, and the Bearer header is real.
- **Tool tests (in memory).** U1's `FakeAccess` and `InMemoryPlanRepository`, U2's in-memory roster, and `FakeModelGateway`. They cover:
  - every tool's happy path;
  - an ownership test per plan tool (8 tools);
  - every registered error code reaching the client as `ToolError`;
  - `tools/list` matching C1 (12 names, U0 schemas);
  - a validation error naming fields but never values.
- **Handler tests.** Synthetic Function URL events through `LambdaAdapter`:
  - no key, a bad key, a blocked address;
  - 256 KB plus 1 byte, and the largest valid `set_busy_blocks`;
  - malformed JSON and a base64 body;
  - three invocations on one loop, with one session manager start;
  - the access-log line and SDK bridge redaction (captured logs contain no key, address, body or message text).
- **S1–S10 through MCP** on the disposable PostgreSQL 17, using U1's migrations and roles through a U6 fixture module (`tests/u6_db.py`, the same pattern as `u5_db.py`).
- **Properties.**
  - P-U6-1 drives `HttpGate` with generated bodies (valid, truncated and wrong-typed JSON-RPC, random bytes up to 300 KB) and checks that every response is well formed, with no traceback, file path or exception text.
  - P-U6-2 generates two clients and a tool call on the other client's plan, on Postgres, and checks for `not_found` with the plan's version unchanged.
- **Speed (P2).** 200 warm calls per tool through `McpHarness`, with U1 and U5 replaced by instant fakes. It checks that the p95 is at most 50 ms × `COURSEFIT_PERF_FACTOR`.
