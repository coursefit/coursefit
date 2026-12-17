# U6 deployment and manual teardown

[Resource design](infrastructure-design.md) · [Shared infrastructure](../../shared-infrastructure.md)

## Release order

Local release validation checks all five image commands and the packaged settings, catalog, migrations and CA before any deployment. Exercise the packaged bootstrap and normal migration separately on disposable PostgreSQL 17. Use synthetic Secrets Manager responses and local-only database transport in that check. Verify the migration rerun applies nothing. AWS IAM, TLS and live resources are verified at the deployment gate.

1. While quota is pending, verify all five handler imports with Uday and U7, including coursefit_admin.lambda_handler.handler. Use SAM CLI and a Linux container builder. Validate SAM, lint and scan CloudFormation, and inspect change sets. Build once from uv.lock with Linux psycopg binaries, pinned boto3, catalog rules, time zone data and checksum-verified RDS CA. Smoke-test every image command. Run workspace and in-process tests, scan the image and generate an SBOM.
2. Confirm identity, us-east-1, applied concurrency headroom, credit eligibility, evaluation end date and private email destination. Verify RDS availability and stack ownership. Establish budget alerts before hourly resources.
3. Deploy a tagged CloudFormation foundation for ECR, networking, database, secrets, retained logs and notifications. Publish the scanned image with immutable tags and verify its digest. Supply OpenRouter credentials privately. Confirm SNS delivery.
4. Deploy migration capacity first. Temporarily grant the migrate function bootstrap access to the master and both role secrets. Run U1 bootstrap once. Even on failure, remove temporary grants and environment references. Verify denial. Run normal migrations synchronously and check the function result before routing traffic.
5. Deploy the SAM application with schedules initially disabled. Test private admin access, seed SP27 and check the snapshot. Enable schedules and the Function URL after readiness checks. Verify reservations, auth failures, alarm delivery and logging. Run the [desktop matrix](../infra/nfr-design/logical-components.md) on one approved desktop client before marking US-6.1 complete.

**Rollback.** Stop on migration failure and keep the previous application running. For later failures disable schedules and revert to the previous verified digest with backward-compatible schema. Never reverse database changes automatically. Close the URL and remove unused hourly resources after failed initial deployment.

## Manual teardown after evaluation

1. Confirm the account, region, demo stack identities and evaluation completion. Save sanitized evidence and confirm authorization to delete demo data.
2. Disable schedules and public access. Revoke demo keys, wait for running jobs to finish and delete the application stack. Confirm Lambda network interfaces are released.
3. Remove the demo database with automated backups retained for their remaining seven-day window. Check for independent final snapshots. Remove demo-only secrets and images after rollback is no longer needed. Keep log groups with 90-day retention.
4. Delete the foundation stack. Verify removal of NAT gateway, Elastic IP, endpoint, VPC, ECR repository and deployment artifacts. Inspect failed deletions individually. Preserve unrelated account resources.
5. Check billing after usage posts. Record retained log and backup expiry dates. Verify no hourly resources remain and retire demo-only notifications and budget after the final review.

## Implementation boundaries

Use one foundation stack with an initial controls-only phase and a one-way expansion to include network and database. Keep migration in a separate instance of the SAM template so releasing a new migration never removes the running app. Put the RDS-managed credential together with the verified RDS endpoint at bootstrap time in a temporary image command. U1's ordinary secret reader requires a host which the managed credential may omit. Remove that command override and elevated grants before normal migration. No new database entities.

Use the approved infrastructure timeouts of 75 and 600 seconds for MCP and roster. The 600-second C5 job specification supersedes the 900-second placeholder. Allow Uday's tighter 55-second planning deadline within the 60-second end-to-end target. Verify actual handler behavior before release. The external team handoff still needs confirmation.

## Q1 amendment — 2026-12-16

The approved temporary exception supersedes the reserved-only preflight for explicit demo releases. Stage privately, verify actual concurrency configuration and database capacity, restore migration-only operation and recheck the quota before activation. Pause before updating a live unreserved app or restoring reservations. Keep a partially restored deployment private. The operator must monitor the entire window. No silent mode switching.
