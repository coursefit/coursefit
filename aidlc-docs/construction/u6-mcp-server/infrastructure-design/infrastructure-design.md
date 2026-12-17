# U6 infrastructure design

[Decision record](../../plans/u6-mcp-server-infrastructure-design-plan.md) · [Deployment and teardown](deployment-architecture.md) · [Shared resources](../../shared-infrastructure.md)

## Regional capacity

Use us-east-1 explicitly on every deployment operation. Leave the local CLI default unchanged. AWS reports CASE_OPENED for the owner's request for 1,000 concurrent executions on December 16, 2026. This is regional capacity, not the application's concurrency target. Build and test locally while pending. Before initial provisioning require 114 unreserved slots for the [100-slot AWS floor](https://docs.aws.amazon.com/lambda/latest/dg/configuration-concurrency.html) plus 14 reservations. On updates count only additional reservations. Stop reserved deployment if capacity is insufficient. See the explicit exception below. Never drop limits to bypass this check.

## Compute and events

AWS SAM and CloudFormation manage five Python 3.12 Linux x86_64 functions. Use one immutable ECR digest with a separate image command, execution role, log group and security group per function. Starting memory and MCP timeout below are sizing proposals to validate under load.

| Function | Reserved | MiB | Seconds | Trigger and authority |
|---|---|---|---|---|
| MCP | 10 | 1024 | 75 | HTTPS Function URL only. App and OpenRouter secrets. U5 deadline stays at 60 seconds. |
| Roster | 1 | 1024 | 600 | EventBridge Scheduler daily at 06:00 UTC and U7 asynchronous SP27 invoke. App secret and Cornell access. |
| Cleanup | 1 | 512 | 60 | EventBridge Scheduler daily at 07:00 UTC. App secret. Delete plans inactive for 30 days. |
| Migrate | 1 | 512 | 300 | Deployment identity only. Migrator secret after one-time bootstrap. |
| Admin | 1 | 512 | 60 | MFA operator invocation only. App secret. No external model or roster access. |

Proposed UTC times avoid overlap. Disable flexible windows. Scope each scheduler role to its own target. Set Scheduler delivery retries and Lambda async function-error retries to zero for refresh and cleanup. Cap the roster event age in Lambda's async queue at 900 seconds so a throttled refresh can only wait 15 minutes. Alarm on invocation errors, dropped events and missing daily completion. Keep the prior snapshot if refresh fails. Limit Cornell fetches to one per second. Permit operator invocation only for admin and roster.

MCP requires `COURSEFIT_PRIMARY_MODEL` and accepts an optional `COURSEFIT_FALLBACK_MODEL`. Deploy with an empty `FallbackModel` stack parameter when the operator leaves the fallback unset or empty. SAM then omits the environment variable. A nonempty parameter passes the configured model ID to MCP. Keep the OpenRouter secret reference required.

## Network and persistence

Use a dedicated IPv4 VPC with DNS enabled. In AZ A place one public NAT gateway with an Elastic IP in a public subnet routed to an internet gateway. Place MCP and roster in a private subnet in A with a default route to NAT. Permit outbound HTTPS for Cornell, OpenRouter and Secrets Manager. Only grant each role its own secret reads. Restrict application destinations in code. Security groups alone cannot restrict HTTPS by hostname.

Place admin, migration and cleanup in an isolated application subnet with no default internet route. Use a private DNS Secrets Manager interface endpoint in A on TCP 443 from the function groups. This additional endpoint keeps private jobs off the internet and incurs an hourly charge. Use two isolated DB subnets across A and B. Place single-AZ PostgreSQL 17 in A, initially db.t4g.micro with 20 GiB gp3 subject to regional availability. No public IP, proxy or inbound access from operators. Allow TCP 5432 only from the five function groups. Require TLS 1.2+, verified endpoint hostname and RDS CA, force SSL, encrypted storage and seven-day automated backups. Monitor actual connections including idle warm instances.

## Request controls and audit

Use the direct Function URL with AWS auth type NONE so the desktop clients can supply their own Bearer credentials. Only the MCP function has public invocation permission, restricted to the URL path of invocation. Require U1 authentication for initialization, discovery and calls. Enforce U1 throttles, strict U0 schemas, size bounds before parsing, owner checks and generic errors. Reject unexpected origins and disable unnecessary CORS. Keep no-store and nosniff headers.

No separate network intermediary is proposed. Emit redacted structured access events at handler entry and completion, including rejected calls. Compare request IDs and Lambda metrics against test traffic. Platform rejection before invocation cannot produce application logs. Test that gap explicitly and enable access logging on any future intermediary. Retain CloudWatch logs for 90 days. Never log headers, bodies, keys or student data.

## Cost and notifications

Proposed budget scope is monthly account-wide gross spend in USD to include untagged costs. This includes unrelated usage. Use AWS Budgets actual unblended cost excluding credits and refunds. Alert the private operator address at 50%, 80% and 100% of $25 ($12.50, $20 and $25). Monitor cumulative demo spend separately across a month boundary. Notifications can lag and do not stop resources. Tag demo resources for attribution. Recheck eligibility before deployment.

Send CloudWatch alarms through a dedicated SNS email subscription to the same operator. Confirm the subscription and deliver a test event. Alarm at 20 auth failures or five authorization denials in five minutes, snapshot age over 36 hours or two consecutive failed swaps. Track errors, throttles, tool latency, RDS connections and storage. Test missing-job alarms independently of the jobs themselves.

## Extension coverage at design stage

- SECURITY-01, 06, 07, 12 — encrypted private database, scoped roles, TLS and separate secrets. Bootstrap elevation is temporary.
- SECURITY-02, 03, 14 — direct endpoint, redacted request logs, alarms and retention. Intermediary logging is N/A until an intermediary exists.
- SECURITY-04, 05, 08, 09, 11, 15 — HTTP protections, validated input, deny-by-default ownership and safe errors. HTML-only controls are N/A for MCP.
- SECURITY-10, 13 — lock, scan, SBOM and digest checks in the deployment procedure.
- PBT-02, 03, 07, 08, 09 — no new pure functions or serialization in this design. Retain the approved Hypothesis adapter tests. Other PBT rules advisory. Resiliency Baseline disabled.

## Implementation security review

Encrypt the SNS topic with a dedicated rotating KMS key so CloudWatch can publish encrypted alarm notifications. Include key cost in the budget and schedule deletion with the foundation. Only the MCP and roster groups allow internet destinations on TCP 443 because OpenRouter and Cornell use changing public endpoints. Trivy AWS-0104 flags this intentional destination range. Limit the exception to these two rules and verify the two groups, port and route boundaries in tests. Use non-root image defaults for local checks.

For a successful daily roster refresh, use the U2 swapped metric. Alarm after two daily periods without a swap. Monitor invocation gaps, invocation errors and dropped events separately. Aggregate U1's tool-specific authorization denials across tools. Check all alarms against actual CloudWatch telemetry when deployed.

## Approved AWS demo exception — 2026-12-16

Under [decision A](../../plans/u6-demo-concurrency-proposal.md), use an independent SAM ConcurrencyMode parameter. The reserved default keeps 10/1/1/1/1. Explicit demo mode omits the five properties with AWS::NoValue only for an insufficient pool. Do not downgrade any existing reservation. Track the parameter in both stacks and verify actual values before activation. Charge only missing slots against the 100-slot AWS floor. Never infer an existing reservation from stack existence.

For the temporary deployment, require at least 14 unreserved slots for the intended workload. Before public exposure subtract PostgreSQL superuser, reserved and RDS internal allowances and all observed sessions including idle sessions from max_connections. Require room for the entire observed shared pool plus five spare sessions for operational variation. This conservative point-in-time check does not cap future demand. Reject missing evidence. A quota change during a live demo requires immediate operator intervention. Pause closes the URL and disables schedules without a capacity prerequisite. Restore normal settings privately on both stacks before reactivation.
