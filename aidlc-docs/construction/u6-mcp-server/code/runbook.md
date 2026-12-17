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

The independent target exercises U1–U5 and U7 packaging, bootstrap imports, SQL files, CA digest, rules and time zones. Trivy writes a CycloneDX inventory under `infra/.artifacts/` and rejects high and critical vulnerabilities. Run `infra/demo.sh build release` for the integrated release. It imports all five Lambda commands and checks the packaged settings with networking disabled. The [handler contract](../../plans/u6-mcp-server-code-generation-plan.md) and [timeout decision](../infrastructure-design/deployment-architecture.md) govern integration.

For the packaged migration smoke, start a disposable PostgreSQL 17 container with database `coursefit` and network alias `coursefit-image-db` on an internal Docker network. Set `test_network` to that network's name and export the database's generated fixture password as `POSTGRES_PASSWORD` in the test shell. Run `docker run --rm --network "$test_network" --platform linux/amd64 -i -e POSTGRES_PASSWORD --entrypoint python coursefit-u6:release - migration < infra/tests/test_image.py`. The check stubs Secrets Manager and uses local database transport. It bootstraps roles, applies all packaged migrations with the migrator role and confirms a second run applies zero. Remove the disposable container and network afterward.

## Release preflight

1. Confirm the intended AWS CLI profile using short-lived credentials. Set COURSEFIT_ACCOUNT to the independently verified 12-digit account ID. Review us-east-1 charges, credit expiration and coverage, evaluation date, alert destination, and stack changes. Do not put credentials, real email addresses or key values into Git. The script explicitly selects us-east-1.
2. Verify the applied capacity. The pending case alone does not release capacity. Initial reserved deployment needs at least 114 unreserved slots. Reuse existing reservations on updates. Keep the default limits at 10, 1, 1, 1 and 1. If the quota is insufficient, follow the temporary supervised AWS section after controls.
3. Confirm deployment permissions including CloudFormation, scoped IAM role creation and PassRole, IAM policy simulation, ECR, networking, secrets, RDS, logs, Lambda, scheduler, SNS, KMS and budgets. Do not grant the operator CLI these deployment permissions.

```bash
aws lambda get-account-settings --region us-east-1 --query AccountLimit
aws service-quotas list-requested-service-quota-change-history-by-quota --region us-east-1 --service-code lambda --quota-code L-B99A9384 --query 'RequestedQuotas[*].[DesiredValue,Status]'
```

## First deployment

1. Set COURSEFIT_EMAIL privately. Run `infra/demo.sh controls` once. Check the coursefit-demo-foundation stack, account-wide USD 25 gross monthly budget and actual alerts at 50%, 80% and 100%. The budget includes unrelated usage and excludes credits and refunds. Confirm the SNS email subscription. The control phase creates a KMS key and repository and can incur cost. It omits RDS and NAT. Alerts do not cap spending.
2. Supply `COURSEFIT_OPENROUTER_SECRET_ARN` pointing to the approved secret in the same account and region. Confirm the secret format with the MCP handler. Set `COURSEFIT_PRIMARY_MODEL` to a reviewed model ID. Set `COURSEFIT_FALLBACK_MODEL` only to enable a reviewed fallback model. Leaving it unset or empty on `deploy` disables fallback and clears any previously deployed fallback. Activation and rollback keep the deployed model settings. Keep the raw key in Secrets Manager. Verify checks, dates and budget before the next command.
3. Run `COURSEFIT_READY=yes infra/demo.sh deploy`. This command executes changes. It checks account, project tags and concurrency, tests and publishes the release, provisions the database and network, temporarily bootstraps roles, checks privileges and migrates. It stages the private app and invokes SP27 refresh. Failure after provisioning can leave hourly costs running.
4. Read the staged stack outputs below. Set COURSEFIT_ADMIN_FUNCTION from AdminName and COURSEFIT_REFRESH_FUNCTION from RosterName in the operator environment. Attach OperatorPolicy only to authorized MFA operators. Verify key issue and revoke using disposable keys. Confirm the actual SP27 snapshot, the swapped metric and the absence of credentials in CloudWatch. Confirm notification delivery and review any errors before enabling public traffic.

```bash
aws cloudformation describe-stacks --region us-east-1 --stack-name coursefit-demo-app --query 'Stacks[0].Outputs'
COURSEFIT_SEED_VERIFIED=yes infra/demo.sh activate
infra/demo.sh verify
```

5. Verify reports five concurrency values and the endpoint. Independently test the [client matrix](../infra/nfr-design/logical-components.md), job schedules, cleanup, throttling and alarm delivery. Check pre-handler rejections separately. Record the chosen desktop client, version and checklist results. The CLI cannot certify live user workflows.

The roster Lambda uses a 900-second maximum async event age and zero function-error retries. A throttled event can wait in Lambda's async queue for up to 15 minutes before it expires. The roster handler has a separate 600-second execution timeout. Use the roster `AsyncEventsDropped` alarm and check the latest swap before issuing another refresh. [Lambda async error handling](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-error-handling.html)

## Temporary supervised AWS mode

[Decision A](../../plans/u6-demo-concurrency-proposal.md) permits one supervised demo window when regional capacity is insufficient. AWS is mandatory. Normal mode defaults to reserved. Use the same account, deployment and email checks in either mode. Do not change the policy by editing the stack manually.

After the controls step, choose **one** path. Omit COURSEFIT_CONCURRENCY for reserved deployment. For the temporary path, use the commands below in place of the normal deploy and activate commands, stopping at each checkpoint. The initial private stage accepts 14–113 unreserved slots only. The 14 minimum is an operational minimum, not a guarantee. Existing reserved stacks cannot be downgraded.

```bash
COURSEFIT_CONCURRENCY=demo COURSEFIT_READY=yes infra/demo.sh deploy
```

Verify the seed and operator checks from the first deployment section. Confirm Uday wired AdvisoryLock, no concurrent admin or migration activity, and a named operator is watching the demo. Confirm the U1 connection reuse, rate limits, alarms and job delivery checks. Keep public access off until ready to record.

```bash
COURSEFIT_CONCURRENCY=demo COURSEFIT_SEED_VERIFIED=yes infra/demo.sh activate
COURSEFIT_CONCURRENCY=demo infra/demo.sh verify
```

Activation checks that all five functions have absent reservations, temporarily selects the read-only capacity command on the private migration function, restores migration mode and rechecks regional headroom. It rejects missing data, a changed quota or fewer free database sessions than the shared pool plus five. With 50 unreserved slots, at least 55 free are required after deducting observed sessions and all PostgreSQL/RDS reserved allowances. This is a snapshot. If restoration fails, keep the URL closed and restore the normal migration command before retrying. Save only the counts and test results.

**During the demo** use synthetic data, disposable credentials, one presenter and sequential desktop sessions. Bearer authentication and transactional per-key limits cannot cap concurrent connection attempts. Unauthenticated requests can consume capacity. Watch Lambda ConcurrentExecutions, Throttles and Errors, RDS DatabaseConnections, completion metrics and the quota. Inspect missed jobs and duplicate delivery. Never automatically repeat writes. Run pause immediately on pressure, changed quota or completion. There is no automatic expiry. Pause removes the URL and disables schedules, so verify the CloudFormation update finished and account for in-flight work. A previously issued URL can change on reactivation.

```bash
infra/demo.sh pause
```

**Restore** once actual unreserved headroom covers the AWS floor plus any missing reservations. Start from the staged app. Leave COURSEFIT_CONCURRENCY unset. The reserve command reuses the image, updates migration then the application and verifies 1 plus 10/1/1/1. If interrupted, leave the app private and rerun reserve. Reconfirm the snapshot and checks before activating.

```bash
infra/demo.sh reserve
COURSEFIT_SEED_VERIFIED=yes infra/demo.sh activate
infra/demo.sh verify
```

Run the full desktop checklist against the resulting endpoint on one approved desktop client. Confirm successful discovery, isolation and planning again. For unreserved updates, pause before redeploying, then repeat capacity and activation checks. Live image rollback is reserved-only. A failed demo verification requires pause and private recovery. Follow normal teardown after evaluation.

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
