# U6 MCP Server — Non-functional requirements

Approved 2026-12-16. These are acceptance criteria, not live test results. See the [decision record](../../../plans/u6-mcp-server-infra-nfr-requirements-plan.md) and [database handoff](../../../u1-platform/nfr-requirements/database-handoff.md). Aditya owns infrastructure, packaging, deployment and R2. Uday owns tools, handlers, jobs and integration tests.

## Request path and capacity

- **U6-P1** Support 25 demo clients and 10 concurrent MCP calls. Reserve 10 MCP invocations and one each for refresh, cleanup, migration and admin. Reuse one U1 connection per warm instance. The resulting 14 active slots are a sizing estimate. Monitor actual RDS connections including idle ones. Exercise ten concurrent calls and verify isolation and bounded errors under overload.
- **U6-P2** Start the monotonic clock at request entry. Pass start plus 60 seconds to U5, preserving its three-second save reserve. Set the MCP Lambda timeout above 60 seconds. Measure end-to-end time from the last answer to the shortlist, including host overhead, against NFR-1.1. Report cold and warm results separately, including failures. Verify U1 warm p95 at most 50 ms and cold TLS connection at most one second excluding secret retrieval.
- **U6-P3** Use cached roster data. Respect C5's one Cornell request per second. Verify failed updates leave consistent state, including a saved selection surviving a failed refresh (NFR-3.2).

## Native client verification (R2, Q2)

Use stateless Streamable HTTP over HTTPS with `Authorization: Bearer <api-key>`. [Anthropic documents fixed request headers](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities). Use [ChatGPT Desktop (Codex)](https://developers.openai.com/codex/mcp/) and [Claude Desktop](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities) as the primary demo and recording clients. Claude Code is optional. Run the full checklist independently on each required client against the deployed endpoint. Record client versions, outcomes and sanitized request IDs for each.

1. With separate personal credentials A and B, initialize and discover all 12 tools. As A, start a plan, set a goal and availability, complete the interview, obtain a shortlist, select a course and confirm the saved selection after resuming. Also verify same-user resume across hosts.
2. Confirm B cannot list A's plan or read, change or delete it by ID. Confirm A's data remains unchanged. Repeat with identities reversed.
3. Check missing, malformed, unknown and revoked keys. Require generic denial without data. Check rejected requests at the transport boundary if a host prevents sending malformed credentials.
4. Document any native failure before considering a local bridge. A bridge requires separate review of key handling and the same tests. No bridge dependency or host acceptance is implied by this draft.

## Security and observability

| Security Baseline | Requirement and verification |
|---|---|
| 01, 07 | Private single-AZ PostgreSQL 17, encrypted storage and backups, TLS 1.2+ on every hop, verified RDS hostname and pinned CA bundle. Enforce SSL and restrict port 5432 to Lambda security groups. Test rejection of untrusted connections. |
| 02, 03 | In Infrastructure Design account for access logging on every intermediary and Function URL request visibility. Check redacted JSON logs for timestamp, request ID, level, message, outcome and latency. Retain at least 90 days. Exclude headers, keys, bodies, student text and busy blocks. |
| 04 | No browser UI. Review applicable HTTP protections for the MCP endpoint in NFR Design. Disable unnecessary cross-origin access. |
| 05, 08 | Bound decoded request bytes before parsing. Derive the limit from maximum U0 payloads plus protocol overhead and test just above it. Enforce U1 auth, per-client limits, strict Pydantic inputs and ownership before service calls. Reject client-supplied identity. Test all 12 tools including list filtering and owner assignment. |
| 06, 12 | Use least-privilege roles, Secrets Manager and U1 hashed revocable keys. Isolate bootstrap and migration rights. Test denied secret access. Follow Q1 below. |
| 09, 15 | Fail closed. Map validation errors to generic invalid input and unexpected errors to internal errors without stack traces or raw exception text. Test dependency outages and malformed input. |
| 10, 13 | Build from the lockfile, scan dependencies and IaC, produce an SBOM and verify artifact integrity before deployment. Smoke-test the exact bundle. |
| 11, 14 | Preserve U4 evidence checks and data minimization. Enforce U1 limits and test alarm delivery as described below. |

Use U1's fixed windows of 60 calls per client per minute, including at most 10 model calls per minute and 300 per day. Pass the trusted source address to U1 for its 20-failure five-minute block. Proposed alarm defaults from U1 are 20 auth_failure events or 5 authz_denied events in five minutes. Verify notification delivery and tool latency/error metrics without personal data.

## Operations and demo lifecycle

- **U6-O1 (Q1)** Accept U7's private admin Lambda. Allow MFA-authenticated operators to invoke only admin and roster refresh. No public admin endpoint or cross-account access. Use the app secret only, 60-second timeout and one concurrent invocation. Verify issue and revoke with disposable credentials.
- **U6-O2** Schedule daily SP27 refresh and cleanup of plans inactive for 30 days. Accept U7's asynchronous SP27 invocation with zero async retries. Use C5's 10-minute refresh timeout, 60 seconds for cleanup and five minutes for migration. Alarm on snapshots older than 36 hours or two consecutive refreshes without a swap. Verify cleanup preserves active plans. Use seven-day automated backups. HA and DR are out of scope.
- **U6-O3 (Q3)** Use temporary resources in Aditya's existing account. Before provisioning, check [AWS credit status, balance, dates and applicable products](https://docs.aws.amazon.com/us_en/awsaccountbilling/latest/aboutv2/credit-details-reference.html). Identify uncovered charges. Record the demo budget, notification recipient and evaluation end date during Infrastructure Design. Configure AWS Budgets alerts and verify delivery. Alerts do not cap spending. No detailed optimization exercise.
- **U6-O4** Inventory demo resources separately from existing account assets. After evaluation, remove temporary compute, schedules, network resources, database and secrets. Check for residual charges and document retained logs and backups with expiry dates. Preserve required retention. Never remove unrelated resources.

## U6-P1 and U6-O1 temporary AWS exception — 2026-12-16

[Decision A](../../../plans/u6-demo-concurrency-proposal.md) permits supervised AWS demos without reservations across all five functions while regional capacity is inadequate. Default reservations, normal load targets and the 60-second end-to-end requirement remain. The 14-slot estimate and guaranteed isolation do not apply during the exception. No local substitute, warmers, database pooling changes or relaxation of rate limits. Live desktop acceptance remains required.
