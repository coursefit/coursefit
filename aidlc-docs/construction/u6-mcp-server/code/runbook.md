# CourseFit U6 operator runbook

Run from the repository root. Local commands require no AWS credentials. Everything after the local checks section is for an authorized release only. Keep program output containing account metadata outside Git.

## Local checks

Use Python 3.12, uv 0.11.32, Bash, jq, AWS CLI v2, Docker with Buildx, Trivy 0.76.1 and ShellCheck 0.11.0. Start Docker Desktop. Install the two isolated Python tools once.

```bash
uv tool install --python 3.12 aws-sam-cli==1.175.0
uv tool install --python 3.12 cfn-lint==1.63.0
uv sync --locked --all-packages
shellcheck infra/demo.sh
infra/demo.sh check
infra/demo.sh build independent
```

The independent target exercises U1–U5 and U7 packaging, bootstrap imports, SQL files, CA digest, rules and time zones. Trivy writes a CycloneDX inventory under `infra/.artifacts/` and rejects high and critical vulnerabilities. The independent image is never pushed by the script. After integrating the real MCP workspace member and its lockfile, run `infra/demo.sh build release`. Require all five command imports and the MCP test suite. Resolve overlapping NFR documents with Uday before merging. The [handler contract](../../plans/u6-mcp-server-code-generation-plan.md) and [timeout decision](../infrastructure-design/deployment-architecture.md) govern integration.

## Release preflight

1. Confirm the intended AWS CLI profile using short-lived credentials. Set COURSEFIT_ACCOUNT to the independently verified 12-digit account ID. Review us-east-1 charges, credit expiration and coverage, evaluation date, alert destination, and stack changes. Do not put credentials, real email addresses or key values into Git. The script explicitly selects us-east-1.
2. Verify the applied capacity. The pending case alone does not release capacity. Initial deployment needs at least 114 unreserved slots. Reuse existing reservations on updates. Keep the five limits at 10, 1, 1, 1 and 1.
3. Confirm deployment permissions including CloudFormation, scoped IAM role creation and PassRole, IAM policy simulation, ECR, networking, secrets, RDS, logs, Lambda, scheduler, SNS, KMS and budgets. Do not grant the operator CLI these deployment permissions.

```bash
aws lambda get-account-settings --region us-east-1 --query AccountLimit
aws service-quotas list-requested-service-quota-change-history-by-quota --region us-east-1 --service-code lambda --quota-code L-B99A9384 --query 'RequestedQuotas[*].[DesiredValue,Status]'
```

## First deployment

1. Set COURSEFIT_EMAIL privately. Run `infra/demo.sh controls` once. Check the coursefit-demo-foundation stack, account-wide USD 25 gross monthly budget and actual alerts at 50%, 80% and 100%. The budget includes unrelated usage and excludes credits and refunds. Confirm the SNS email subscription. The control phase creates a KMS key and repository and can incur cost. It omits RDS and NAT. Alerts do not cap spending.
2. Supply COURSEFIT_OPENROUTER_SECRET_ARN pointing to the approved secret in the same account and region. Confirm the secret format with the MCP handler. Set COURSEFIT_PRIMARY_MODEL and COURSEFIT_FALLBACK_MODEL to reviewed model IDs. Keep the raw key in Secrets Manager. Verify checks, dates and budget before the next command.
3. Run `COURSEFIT_READY=yes infra/demo.sh deploy`. This command executes changes. It checks account, project tags and concurrency, tests and publishes the release, provisions the database and network, temporarily bootstraps roles, checks privileges and migrates. It stages the private app and invokes SP27 refresh. Failure after provisioning can leave hourly costs running.
4. Read the staged stack outputs below. Set COURSEFIT_ADMIN_FUNCTION from AdminName and COURSEFIT_REFRESH_FUNCTION from RosterName in the operator environment. Attach OperatorPolicy only to authorized MFA operators. Verify key issue and revoke using disposable keys. Confirm the actual SP27 snapshot, the swapped metric and the absence of credentials in CloudWatch. Confirm notification delivery and review any errors before enabling public traffic.

```bash
aws cloudformation describe-stacks --region us-east-1 --stack-name coursefit-demo-app --query 'Stacks[0].Outputs'
COURSEFIT_SEED_VERIFIED=yes infra/demo.sh activate
infra/demo.sh verify
```

5. Verify reports five concurrency values and the endpoint. Independently test the [client matrix](../nfr-design/logical-components.md), job schedules, cleanup, throttling and alarm delivery. Check pre-handler rejections separately. Store sanitized evidence for both desktop clients. The CLI cannot certify live user workflows.

## Updates and recovery

- Rerun `COURSEFIT_READY=yes infra/demo.sh deploy` from a reviewed checkout. On a live stack this updates traffic after migration without a second activation. Preserve the previous digest in `infra/.artifacts/previous-image`. A failed change set must be inspected before retry.
- If bootstrap failed, verify the migration stack is in migrate mode, the master and app grants are absent and the command override is gone. If cleanup failed, immediately remove elevated grants before proceeding. After correcting the cause, only before an app stack exists, run `COURSEFIT_RETRY_BOOTSTRAP=yes COURSEFIT_READY=yes infra/demo.sh deploy`. Do not replay a migration or refresh blindly. Check committed state first.
- For a regression after a live update, confirm schema compatibility, the prior digest and stack ownership. Pause schedules if needed. Run `infra/demo.sh rollback` then `infra/demo.sh verify`. This restores the saved app image using the current template. It cannot reverse schema or infrastructure changes. Restore reviewed template changes separately.

## Manual teardown after evaluation

Run `infra/demo.sh teardown` for inventory only. Compare lists with the three coursefit-demo stacks and check for active jobs. Disable schedules and access, revoke demo keys, save redacted evidence and obtain deletion authorization. Execute from the verified account only.

```bash
infra/demo.sh teardown "--delete-${COURSEFIT_ACCOUNT}"
```

The confirmed command removes application, migration and foundation stacks in that order and empties only the verified foundation image repository. It deletes the demo database without a final snapshot. Confirm retention of existing automated backups for their remaining seven-day window. Logs are retained with 90-day event expiry. Check any retained log groups, pending KMS key deletion, NAT, Elastic IP, network interfaces, endpoint, repository, budget and subscription. Inspect failed stack events manually. Review billing after delayed usage posts. Remove separately managed demo-only secrets only with permission. Never remove shared account resources.
