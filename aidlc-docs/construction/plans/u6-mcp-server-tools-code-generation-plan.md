# U6 MCP Server (tools, handler and jobs): Code Generation Plan

**Driver**: Aryan Patel, taking over U6 tools and handler Code Generation from Uday Tyagi on 2026-12-16 with his agreement (he hadn't started the code). Uday's approved NFR Requirements and NFR Design are the source of truth.
**Branch**: `u6-mcp-server` (Uday's design commits, with master merged in).
**Companion plan**: Aditya's infrastructure plan, `u6-mcp-server-code-generation-plan.md` in PR #20. This file has a different name so the two don't collide.

## Unit context

- **Design inputs**: `aidlc-docs/construction/u6-mcp-server/nfr-requirements/` and `nfr-design/` (P1–P8, the test design), plus `component-methods.md` C1 and C12.
- **Contracts from infrastructure** (PR #20, `integration-handoff.md`):
  - `coursefit_server.lambda_handler.handler`
  - `coursefit_server.jobs.roster_refresh_handler` (`{"term": "SP27"}`)
  - `coursefit_server.jobs.plan_cleanup_handler` (`{}` → `{"deleted": n}`)
  - `coursefit_server.jobs.migrate_handler` (`{}` → `{"applied": [...]}`)
  - Environment variables: `COURSEFIT_DB_SECRET_ARN`, `COURSEFIT_MIGRATOR_SECRET_ARN`, `COURSEFIT_OPENROUTER_SECRET_ARN`, `COURSEFIT_PRIMARY_MODEL`, `COURSEFIT_FALLBACK_MODEL`, `COURSEFIT_RULES_PATH`.
- **Dependencies**:
  - U0: tool inputs and outputs.
  - U1: `Platform`, `Access`, `error_boundary`, `begin_invocation`, logs and metrics, `run_migrations`, `delete_idle`.
  - U2: `FileRuleCatalog`, `PostgresRosterRepository`, `RosterRefresher`, `AdvisoryLock`.
  - U4: `OpenRouterGateway`, `FakeModelGateway`.
  - U5: `PlanningServices`.
  - New runtime dependency: `mcp` 2.3.0. Local-only group: `uvicorn`.
- **Database entities**: none new. U6 uses U1's and C5's tables.
- **Stories**: US-6.1 (connect from a host), US-6.3 (authentication), and every tool's stories through C1 (US-1.1–1.3, 2.1, 2.3–2.5, 3.1–3.3, 4.1–4.6, 5.1–5.4, 6.2, 6.4); US-7.4 (refresh job). **Not this plan:** desktop host verification and AWS acceptance (Aditya and Uday, after deploy).

## Questions

### Question 1: MCP Lambda timeout
Uday's NFR Requirements (Q2) asked for 90 s. Aditya's infrastructure proposes 75 s. Both are above the 55 s tool deadline and the 60 s end-to-end target.

A) 75 s, as in the infrastructure. The tool deadline stays `monotonic() + 55`, and U5 subtracts its 3 s save reserve once. Update the U6 NFR docs and `logical-components.md` §2 to match (Rule 2).
B) 90 s, and ask Aditya to change the template.
X) Other (describe after the [Answer]: tag below)

[Answer]: A: 75 s, to match Aditya's infrastructure in PR #20. It's still well above the 55 s tool deadline and the 60 s end-to-end target, and it avoids changing the template on deadline day.

### Question 2: OpenRouter secret format in Secrets Manager
A) Accept either a plain string or JSON `{"api_key": "..."}`, and send the format to Sai and Aditya. A wrong or empty value fails startup with a message naming the variable, never the value.
B) JSON `{"api_key": "..."}` only.
X) Other (describe after the [Answer]: tag below)

[Answer]: A: Accept a plain string or {"api_key": "..."}, so a formatting mismatch between Sai and Aditya can't break startup. A bad value still fails fast without printing the key.

### Question 3: Fallback model when `COURSEFIT_FALLBACK_MODEL` is unset
A) No fallback: primary only. U4 already supports `fallback_model=None`. Sai sets the variable once he picks the model, with no code change.
B) Default to `anthropic/claude-sonnet-4.6`.
X) Other (describe after the [Answer]: tag below)

[Answer]: A: Primary only until Sai picks a fallback. U4 already supports no fallback, and Sonnet timed out in the benchmark, so defaulting to it would be a bad choice.

### Question 4: Order of work, with the deadline tonight
A) Build the demo path first, local mode included, so the product runs end to end as early as possible. Then the Lambda adapter and jobs, then the rest of the approved test design (properties and speed). If anything is unfinished at the deadline, the code summary says so plainly.
B) Follow the design's component order strictly.
X) Other (describe after the [Answer]: tag below)

[Answer]: A: Demo path first, because the deadline is tonight and the demo is 30% of the grade. Anything left unfinished gets recorded honestly in the code summary.

## Approval
[Answer]: Approved 2026-12-16: "it covers every NFR design decision and Aditya's handler contracts, and the code goes in apps/mcp-server."

## Steps

- [ ] **Step 1: Project setup.**
  - `apps/mcp-server/pyproject.toml`: package `coursefit_server`; runtime `mcp==2.3.0` plus the workspace packages; local group `uvicorn`; console script `coursefit-server`.
  - Register it in the root `pyproject.toml` (dev group, mypy path, pytest pythonpath) and add it to the CI mypy list.
  - Regenerate `uv.lock` and confirm the `mcp` 2.3.0 API facts in the NFR design (low-level `Server`, Streamable HTTP stateless JSON, `max_request_body_size`).
- [ ] **Step 2: I-U1-1 (for Saksham, own commit).** U1's log allow-list gains `http_method`, `http_path`, `http_status`, `mcp_method` and `sdk_logger`, with accept and reject tests. Update U1 `domain-entities.md`.
- [ ] **Step 3: `settings.py`.**
  - `ServerSettings`: Lambda variables plus local variables.
  - Read the OpenRouter secret (Question 2).
  - Fail fast, naming the variable only.
- [ ] **Step 4: `tools/registry.py`.** The 12 `ToolSpec`s: name, U0 input model, description with host guidance, `needs_plan`, `model_backed`, the service call.
- [ ] **Step 5: `tools/dispatch.py`.**
  - `on_list_tools` and `on_call_tool`.
  - The chain: rate limit → validate → ownership → deadline (+55 s) → service → `error_boundary`.
  - Validation errors name at most 5 field paths, never values.
  - Results encoded as `CallToolResult` (P1).
- [ ] **Step 6: `http/gate.py` and `logging_bridge.py`.**
  - `HttpGate`: request ID, 256 KB limit (413), Bearer authentication (401 or 429), `client_id` context variable, `http_request` access log in `finally`.
  - The `mcp` logger bridge (P5).
- [ ] **Step 7: `app.py` and `runtime.py`.**
  - `build_app`: low-level `Server` plus stateless JSON Streamable HTTP at `/mcp`, wrapped in `HttpGate`.
  - `ServerRuntime`: one loop, a keeper task for the session manager, startup order P4, error registration (`PlanningInputError` → `invalid_input`).
- [ ] **Step 8: `local.py` (`coursefit-server local`).**
  - uvicorn on `127.0.0.1` only, with DNS-rebinding protection.
  - `COURSEFIT_LOCAL_DATABASE_URL` and `OPENROUTER_API_KEY` from the environment.
  - This is the demo path.
- [ ] **Step 9: Tool tests (in memory).** `McpHarness` (SDK client over `httpx2.ASGITransport`). Covers:
  - every tool's happy path;
  - an ownership test per plan tool;
  - each error code reaching the client;
  - `tools/list` matches C1;
  - a validation error names fields, never values.
- [ ] **Step 10: `lambda_handler.py`.** The Function URL event (payload v2.0) to ASGI and back, on the runtime loop, calling `begin_invocation()` first (P4).
- [ ] **Step 11: `jobs/`.**
  - `roster_refresh_handler`: `RosterRefresher(..., lock=AdvisoryLock(db))`, deadline = remaining time − 10 s, client closed, counts only.
  - `plan_cleanup_handler`: `delete_idle(30 days)`.
  - `migrate_handler`: migrator profile, `run_migrations`.
  - Each with a generic `RuntimeError("job failed")` on failure (P8).
- [ ] **Step 12: Handler and job tests.** Synthetic Function URL events:
  - no key, a bad key, a blocked address;
  - 256 KB + 1, and the largest valid `set_busy_blocks`;
  - malformed JSON, base64 body;
  - three calls on one loop;
  - log redaction.
  
  Jobs with fakes, and the roster job's lock and deadline.
- [ ] **Step 13: S1–S10 through MCP on Postgres** (`tests/u6_db.py`, the U5 pattern).
- [ ] **Step 14: Properties and speed.**
  - P-U6-1: `HttpGate` with generated bodies.
  - P-U6-2: cross-client `not_found` on Postgres.
  - Speed: p95 ≤ 50 ms × `COURSEFIT_PERF_FACTOR` over 200 warm calls per tool.
- [ ] **Step 15: Verify and smoke test.**
  - `uv lock --check`, ruff, format, strict mypy (CI list plus U6), pytest in both profiles with Docker, pip-audit.
  - Run `coursefit-server local` against a local Postgres with the real roster and an MCP client: initialize, `tools/list`, `start_plan`, `say`.
- [ ] **Step 16: Documentation (Rule 2).**
  - `apps/mcp-server/README.md`: local run, connecting Claude Desktop or Claude Code, variables, getting an OpenRouter key; no real keys.
  - `aidlc-docs/construction/u6-mcp-server/code/code-summary.md`.
  - `component-methods.md` C1 and C12 if anything changes.
  - U6 NFR docs updated for Questions 1–3.
  - Rule 1 check.
- [ ] **Step 17: State, audit, push, present.** Update the U6 line in `aidlc-state.md`, log in `audit.md`, commit and push, present the completion message. Ask before opening a PR.

## Story traceability

| Story | Steps |
|---|---|
| US-6.1 connect from a host (local mode) | 7, 8, 15 |
| US-6.3 authentication, isolation | 5, 6, 9, 12, 14 |
| Tool stories via C1 (US-1.x to 6.4) | 4, 5, 9, 13 |
| US-7.4 roster refresh job | 11, 12 |
| NFR-U6 security, logging, limits | 2, 5, 6, 12, 14 |

## Scope
17 steps, about 10 modules in `apps/mcp-server/src/coursefit_server/`, one U1 interface commit, about 6 test files. Roughly 1,200–1,600 lines of source plus tests.
