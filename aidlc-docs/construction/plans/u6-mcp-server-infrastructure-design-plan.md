# U6 Infrastructure Design plan

[Logical components](../u6-mcp-server/infra/nfr-design/logical-components.md) · [Design patterns](../u6-mcp-server/infra/nfr-design/nfr-design-patterns.md) · [Database handoff](../u1-platform/nfr-requirements/database-handoff.md)

## Progress

- [x] Map the approved design to AWS service candidates. Functional Design was skipped because U0 defines the contract.
- [x] Check account region, concurrency headroom and active credit product lists without changing AWS resources.
- [x] Identify decisions and assess requirements and stories. No edits required for the proposed architecture.
- [x] Validate answers and identify the quota dependency. Record any pending quota increase as a deployment prerequisite.
- [x] Write infrastructure-design.md and deployment-architecture.md under construction/u6-mcp-server/infrastructure-design/. Document shared dependencies in construction/shared-infrastructure.md.
- [x] Include regional preflight, network routes, logging coverage, security controls, bundle checks, bootstrap, migration ordering, deployment, rollback, budget alerts and teardown.
- [x] Review Security Baseline and partial PBT applicability and recheck requirements and stories. No changes needed.
- [x] Obtain approval before Code Generation.

## Read-only preflight — 2026-12-16

The configured region is ap-south-1. Lambda reported 50 total and 50 unreserved in ap-south-1, us-east-1 and us-east-2. The [AWS reservation rule](https://docs.aws.amazon.com/lambda/latest/dg/configuration-concurrency.html) leaves 100 unreserved. The approved 10 + 1 + 1 + 1 + 1 design requires at least 114 unreserved before the initial reservations. Check again before deployment. Never silently omit the caps. AWS declined 150. The owner subsequently requested 1,000 in us-east-1. Verified CASE_OPENED on 2026-12-16. Check applied capacity before deployment.

Active credits list Lambda, RDS, VPC, data transfer, Secrets Manager, CloudWatch, SNS, ECR and S3. Recheck credit dates, balance and exact charge eligibility including scheduling and retained resources before deployment. Do not store billing identifiers, balances, credentials or email addresses here. Budget notifications are advisory. No provisioning performed.

## Proposed baseline

- Keep the Function URL with native Bearer authentication and structured, redacted request logs. Check access logging for every intermediary and explicitly test visibility of denied calls. No extra gateway in this proposal.
- Use one isolated demo VPC. Keep PostgreSQL 17 private and single-AZ with a two-AZ subnet group, encrypted storage and seven-day backups. Permit database traffic only from Lambda security groups. Use one public NAT gateway for required outbound calls. Avoid adding a proxy or permanent compute.
- Use one immutable Python 3.12 Linux image for MCP, roster, cleanup, migration and admin. Pin the digest and test each handler. Start with 1024 MiB for MCP and roster, 512 MiB for the others. Test against workload and deadlines. Proposed timeouts in the same order are 75, 600, 60, 300 and 60 seconds.
- Invoke U1 bootstrap once with temporary access to the master and role secrets. Remove elevated access and verify denial before ordinary migrations. Run migrations before routing traffic. Keep the U7 admin function IAM-only.
- Schedule daily EventBridge refresh and cleanup with no automatic refresh retries. Keep U7 manual refresh. Use CloudWatch alarms, 90-day log retention and sanitized evidence. Test both required desktop clients. Remove temporary resources after evaluation and track expiry of retained data.

## Decisions

Enter a letter and reason per question. C always permits a custom answer.

## Question 1 — Deployment region and concurrency

Which region should receive the regional quota increase, allowing 14 reservations plus headroom?

A) us-east-1, to keep the deployment near Cornell. Check regional permissions before provisioning.

B) ap-south-1, to keep the current CLI default. Measure latency to Cornell and the demo clients.

C) Other (give the region or alternative and reason). Changing the reservation strategy requires revisiting U1 and U6 capacity controls.

[Answer]: A: Use us-east-1. I have already manually requested a Lambda concurrency quota increase to 1,000, as AWS did not accept 150. The request is pending approval (CASE_OPENED). Preserve the existing reserved concurrency design and continue implementation while awaiting approval.

## Question 2 — Compute and shared infrastructure

How should the temporary environment be packaged and isolated?

A) A dedicated AWS SAM / CloudFormation deployment using a shared ECR image and separate function roles. This adds SAM tooling but avoids separate infrastructure state management.

B) Plain CloudFormation and AWS CLI with the same ECR image. This avoids SAM installation but needs explicit build and release scripting.

C) Other (describe below).

[Answer]: A: Use AWS SAM CLI with CloudFormation and a shared ECR container image for all five Lambda functions. Prioritize rapid implementation, reproducible deployments, and straightforward teardown.

## Question 3 — Networking and storage

Which network and database setup should the design use?

A) The isolated VPC, one NAT gateway and private single-AZ RDS described above. This adds hourly charges but gives predictable teardown.

B) Reuse an existing suitable VPC and outbound route with dedicated private RDS and security groups. Verify isolation, capacity and teardown boundaries first.

C) Other (describe below).

[Answer]: A: Use a dedicated demo VPC, a single NAT Gateway, private single-AZ PostgreSQL 17 RDS, and restricted security groups. Retain the existing connection management approach without RDS Proxy. My available AWS credits make this architecture acceptable.

## Question 4 — Messaging, monitoring and cost

How should the temporary deployment notify operators and end?

A) Daily schedules, one operator notification destination for CloudWatch alarms and AWS Budgets alerts, a proposed USD 25 gross spend budget with 50%, 80% and 100% alerts, and manual teardown immediately after evaluation. Confirm the recipient and evaluation date privately before provisioning.

B) Keep the same schedules and teardown but use separate operations and budget recipients or a different budget. Specify the preferred limit and rationale.

C) Other (describe below).

[Answer]: A: Configure a $25 gross spending budget with alerts at 50%, 80%, and 100%, CloudWatch alarms, email notifications, and the required EventBridge schedules. Document a simple manual teardown procedure for after project evaluation.

## Infrastructure Design approval — 2026-12-16

[Answer]: B: Approve the infrastructure design, including the private Secrets Manager endpoint and account-wide monthly budget alerts. The design aligns with our existing architecture and demo requirements. Proceed to Code Generation and prepare the implementation plan while AWS processes the concurrency quota increase. Prioritize simplicity, rapid implementation, and reproducible deployment and teardown.
