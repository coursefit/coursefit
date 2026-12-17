# U6 logical components and verification

[Design patterns](nfr-design-patterns.md) · [Existing contracts](../../../../inception/application-design/component-methods.md)

## Request and job boundaries

| Component | Responsibility | Failure behavior |
|---|---|---|
| Function URL and Lambda adapter (Aditya and Uday) | Receive stateless Streamable HTTP, bind the warm loop, establish invocation scope, check transport limits and serialize safe protocol responses. | Reject invalid transport before tool dispatch. Map uncaught failures to generic errors. |
| C1 FastMCP tools (Uday) | Expose the 12 U0 contracts. Authenticate initialization and discovery as well as calls. Pass identity from U1 and the original deadline into U5. Include recovery guidance in tool descriptions. | Isolate user state, preserve safe errors and never replay a call. |
| U1 platform | Maintain connection health, key checks, rate limits, ownership, versioned plan persistence and redacted telemetry. | Replace stale connections before work. Deny failed access checks. Propagate conflicts without replay. |
| U5 planning and U2–U4 dependencies | Load current owned state, use cached course data, enforce scheduling constraints, run bounded model work and save selections before refresh. | Preserve committed changes and distinguish an acknowledgement from a failed save. |
| C12 jobs (Uday) and schedules (Aditya) | Daily SP27 refresh and cleanup of plans inactive for 30 days. Accept U7 asynchronous refresh. Allow ten minutes for refresh, one minute for cleanup. | Zero async refresh retries. Retain the previous valid snapshot if refresh fails. |
| Private operator functions (Aditya with U7 and U1) | Shared bundle, isolated entry points. MFA-authorized operators invoke admin or refresh only. Admin uses the app secret and a one-minute timeout. Migration has separate credentials and five minutes. | Deny public and cross-account admin access. Never log issued credentials. |
| CloudWatch (Aditya) | Track tool duration, errors, throttles, active connections, version conflicts and model attempts. | Test delivery for 20 authentication failures or 5 authorization denials in five minutes, a snapshot older than 36 hours or two successive failures to swap. |

Infrastructure Design owns exact resource settings, access-log coverage, egress, deployment and teardown. Before provisioning verify account credit eligibility and budget alerts. Keep unrelated account resources outside the teardown inventory.

## Desktop acceptance record (Q3 and Q4)

Run all checks using a single client on the deployed AWS endpoint. Choose ChatGPT Desktop (Codex), Claude Desktop, or Antigravity Desktop and use native Bearer authentication. Use synthetic student data and two disposable identities. Claude Code is optional for development. Local smoke results count as development evidence.

| Client | Version | Release revision | Date | Overall result |
|---|---|---|---|---|
| Antigravity Desktop | 2.41.1 | `98409f4` (image `sha256:6bd8937ac6415ee3937e2283e7a855d32b22193d51910557f75d8ef2b708ce3d`) | 2026-12-17 | PASS |

| Check | Result and evidence |
|---|---|
| Valid key initializes the connection and discovers all 12 tools | PASS — `coursefit` registered in Antigravity Desktop 2.41.1 using native Bearer auth against `/mcp` and discovered all 12 tools (`734.7 ms` in transport probe). |
| Missing, invalid and revoked keys yield no private data | PASS — Antigravity Desktop blocks registration when given a missing/invalid key (exposing no private data); live transport checks confirmed HTTP `401` for missing, invalid, and revoked keys, HTTP `400` for malformed JSON, and HTTP `429` (`auth_ip_blocked`) after 20 failures. |
| Each of the two identities can only list, read, modify and delete its own plans | PASS — Verified on Antigravity Desktop with two disposable keys (`antigravity-e2e-student-1` and `antigravity-e2e-student-2`) and via live two-actor MCP probes (`not_found` on cross-user `get_plan`/`say`/`end_plan`, emitting `CourseFit/authz_denied`). Both disposable keys revoked after verification. |
| Start SP27, set goal and availability, complete the interview, receive a shortlist, select a course, then resume the saved plan and confirm the selection | PASS — Complete SP27 student workflow and saved-plan resume succeeded end-to-end on Antigravity Desktop 2.41.1 against the live AWS endpoint (`google/gemini-3.1-flash-lite`, fallback disabled). |
| Student workflow recording reviewed for sensitive data | PASS — Recording hygiene confirmed: key setup, account settings, and negative auth tests are excluded from demo recordings. |

Reconnect with the same identity to resume the saved plan on the chosen client. If it blocks invalid input locally, record the limitation and test rejection at the transport boundary. Consider a reviewed bridge only after documenting a native failure.

**Recording.** Show the full student flow on the chosen client. Keep key setup, account settings and negative tests out of the recording.

**Separate security evidence.** Record build, client version, time, synthetic actor label, test case, expected and actual outcome, pass/fail and sanitized correlation ID. Include authentication failures, cross-user attempts, rate limits, malformed inputs, log redaction and recovery after an uncertain save. Exclude credentials and personal data. Keep US-6.1 unchecked until the complete deployed pass succeeds.

## Capacity check

The existing private migration function temporarily runs a read-only database check before unreserved activation. It uses only the migrator secret and U1 TLS configuration. No new network path, handler dependency or permanent function. Return counts only and restore the migration command even on failure. The public endpoint and both schedules stay disabled throughout the check.
