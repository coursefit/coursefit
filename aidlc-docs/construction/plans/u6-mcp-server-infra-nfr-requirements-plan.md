# U6 MCP Server — NFR Requirements plan

Aditya owns AWS, the bundle, deployment and the R2 spike. Uday owns tools, handlers, jobs and end-to-end tests. Functional Design is skipped because U0 fixes the contract.

## Progress

- [x] Review the [unit scope](../../inception/application-design/unit-of-work.md), C1 and C12, NFR-1 through NFR-5 and the U6 story map.
- [x] Compare the [database handoff](../u1-platform/nfr-requirements/database-handoff.md) with U2, U5 and [U7](../u7-admin-cli/nfr-requirements/nfr-requirements.md).
- [x] Prepare the questions below.
- [x] Validate answers and reasons. Resolve conflicts with the owners.
- [x] Specify load, latency, availability and cost targets and verification methods.
- [x] Specify security, alerting, job failure behavior, host compatibility and bundle checks.
- [x] Write nfr-requirements.md and tech-stack-decisions.md under construction/u6-mcp-server/infra/nfr-requirements/. Include Security Baseline coverage and Hypothesis (PBT-09) for applicable pure functions and serialization (PBT-02, 03, 07, 08).
- [x] Check requirements and story impact. R2 updated with approval. Shared host wording follow-up in the NFR Design plan.
- [x] Obtain explicit stage approval and update U6 state before NFR Design.

## Constraints to carry forward

- U1 targets 25 clients and 10 concurrent calls. Use one connection per warm instance. Ten MCP slots plus one each for refresh, cleanup and migration total 13. The proposed admin function adds one. Keep PostgreSQL 17 private, single-AZ, encrypted, with verified TLS and seven days of backups.
- U5 takes a monotonic deadline of request start plus 60 seconds, including its three-second save reserve. Set the MCP Lambda timeout above that in Infrastructure Design. Measure end-to-end shortlist latency separately.
- U2 C5 supersedes the 15-minute refresh placeholder with 10 minutes. Keep zero async retries, accept the U7 SP27 event and alarm on a snapshot older than 36 hours or two consecutive failures to swap. Test the C4 rules path in the bundle.
- Verify stateless Streamable HTTP through the Function URL in ChatGPT Desktop (Codex) and Claude Desktop. Claude Code is optional. Derive the body limit from U0 maximum inputs plus protocol overhead. Check authentication, throttling, validation, ownership and safe errors across all 12 tools. Alarm on repeated auth failures and denials. Keep secrets and student text out of logs. Retain logs at least 90 days. Resolve SECURITY-02 access logging in Infrastructure Design.
- Check the bundle for the RDS CA, time zone data, pinned dependencies and an SBOM. Keep migration credentials separate from runtime access. Leave IaC selection and bootstrap mechanics to Infrastructure Design.

## Decisions

Enter a letter and a reason on each answer line. For Other, describe the alternative and why.

## Question 1

Can U6 accept U7's proposed operator access path for the demo (database handoff A, US-7.1 and US-7.4)?

A) Accept the private IAM-only admin Lambda with MFA for operators, the app secret, one concurrent invocation and a 60-second timeout. Use the shared bundle and allow operators to invoke only admin and roster refresh.

B) Reopen the access path with U7 before committing to an admin Lambda. Identify the constraint that needs to change.

C) Other (describe below).

[Answer]: A: Adopt U7’s existing design to keep RDS private, maintain least-privilege access, and avoid unnecessary rework. The additional Lambda and database connection are acceptable for our expected demo workload.

## Question 2

If Claude Desktop cannot send the API-key header directly, what counts as success for the R2 spike (NFR-5.2 and US-6.1)?

A) Accept a reviewed local bridge that injects the header without exposing the key in logs or command arguments. Verify a successful tool call and rejection of an invalid key through the bridge.

B) Require native header support. Record a failed native test as a blocker for host verification and revisit the design with the team.

C) Other (describe below).

[Answer]: C: Prioritize native API-key authentication using the Authorization Bearer header, which Claude Desktop now officially supports. Verify authentication, invalid-key rejection, and per-user session isolation across supported MCP clients. Consider a local bridge only if native integration fails during testing. Avoid introducing additional dependencies unless necessary.

## Question 3

What AWS spending constraint should guide the demo deployment, including private network egress and RDS (R3)?

A) Plan for a temporary environment. Give the demo window and maximum total spend, including any retained resources.

B) Use an existing team environment. Give the region and incremental spending limit or describe the team's budget policy.

C) Other (describe the available budget or estimate review process below).

[Answer]: C: Use my existing AWS account and available credits to fund a temporary deployment. Retain the approved architecture to minimize additional engineering work and avoid changes to other units. Configure AWS budget alerts, verify credit eligibility, and tear down resources after project evaluation. A detailed cost optimization exercise is unnecessary for the demo.

## Review decisions — 2026-12-16

Q1 — Continue to NFR Design

[Answer]: A: Approve the requirements to focus demo recording and end-to-end verification on ChatGPT Desktop (Codex) and Claude Desktop. Claude Code is optional.

Q2 — Update R2

[Answer]: A: Both clients document native Bearer support. Verify authentication, discovery, invalid-key rejection, isolation and complete planning on each before considering a bridge for a native failure.
