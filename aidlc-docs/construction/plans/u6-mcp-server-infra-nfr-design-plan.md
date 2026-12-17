# U6 NFR Design plan

- [x] Review approved U6 requirements, U1 connection reuse, U5 deadlines and both desktop verification paths.
- [x] Resolve the decisions below with a letter and reason for each.
- [x] Document resilience, scaling, latency and security patterns in nfr-design-patterns.md.
- [x] Define handler, service, job and telemetry boundaries in logical-components.md. Include both desktop test paths.
- [x] Check extension coverage and requirements and story impact. Q4 applied.
- [x] Obtain approval before Infrastructure Design.

## Question 1

How should the handler manage warm connections under the ten-call concurrency limit (performance, scale and logical components)?

A) Reuse one event loop and U1 connection per warm instance. Keep identity, deadlines and request data scoped to each invocation. Test sequential calls from different users.

B) Create a fresh loop per invocation. This simplifies cleanup but U1 may reconnect each time, putting the warm latency target at risk.

C) Other (describe below).

[Answer]: A: Reuse the event loop and database connection across warm Lambda invocations to minimize connection overhead and latency. Ensure request-specific state is isolated and stale connections are handled appropriately. This also aligns with U1’s existing design.

## Question 2

How should U6 handle uncertain outcomes after a timeout (resilience and session integrity)?

A) Avoid automatic tool replay. Return a safe error when possible and reload saved state before another mutation. This protects committed selections but may require an extra read.

B) Retry only explicitly side-effect-free reads once within the original deadline. Keep the same mutation safeguards. This may mask transient failures but adds latency and load.

C) Other (describe below).

[Answer]: A: Avoid automatic request retries to prevent duplicate operations and unintended changes to saved plans. Return a user-friendly error and retrieve the latest persisted state before attempting another modification.

## Question 3

How should the team capture security and workflow evidence on both desktop clients?

A) Record the successful workflow using synthetic data. Keep sanitized pass/fail results and request IDs separately for invalid keys and cross-user attempts. This minimizes recording exposure.

B) Also record negative cases in a separate sanitized clip using disposable identities. This gives reviewers more visible evidence but requires extra redaction review.

C) Other (describe below).

[Answer]: A: Keep the demo recording focused on the end-to-end student experience. Maintain separate test evidence for authentication failures, session isolation, and other security checks to demonstrate compliance without complicating the recording.

## Question 4 — Shared documentation follow-up

Align D1, NFR-5.2, US-6.1 and the U6 unit description with the selected demo pair?

A) Require ChatGPT Desktop (Codex) and Claude Desktop for the demo and recording. Make Claude Code optional. Leave verification unchecked until both pass.

B) Keep the broader shared wording and enforce the narrower choice in U6 and R2 only.

C) Other (describe below).

[Answer]: A: Update all four references to consistently reflect ChatGPT Desktop (Codex) and Claude Desktop as the required clients, with Claude Code remaining optional. Keep verification pending until both clients have passed end-to-end testing.

## Approval — 2026-12-16

[Answer]: B: Approve the NFR design as it aligns with the existing unit implementations, security requirements, and intended demo workflow. Proceed to Infrastructure Design, prioritizing a simple AWS deployment that leverages our available credits and avoids unnecessary architectural changes or operational complexity.
