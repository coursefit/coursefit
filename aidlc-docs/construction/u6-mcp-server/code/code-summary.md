# U6 infrastructure — local implementation checkpoint

Branch u6-infrastructure, December 16, 2026. [Plan](../../plans/u6-mcp-server-code-generation-plan.md) · [Integration handoff](integration-handoff.md) · [Operator runbook](runbook.md) · [Desktop test matrix](../infra/nfr-design/logical-components.md)

## Delivered

- The foundation separates controls from hourly networking and RDS. The application and migration stacks share one SAM template and image digest. The CLI checks account, region, project ownership, IAM isolation and available concurrency before rollout.
- The image builds against the locked workspace. The independent target exercises the existing packages without substituting any MCP implementation. The release target requires the real app. CycloneDX and Trivy reports stay in the ignored infra/.artifacts directory.
- The deployment script separates the first private deployment from activation. Teardown defaults to inventory. Tests exercise restoration of migration privileges, refusal paths, rollback and teardown ordering with fake AWS responses.

## Evidence

| Check | Result |
|---|---|
| Repository suite | 1,029 passed using the existing CI profile including PostgreSQL containers. Initial default run missed the U2 catalog threshold by 35 ms. All four catalog performance cases passed separately at the original threshold. |
| Infrastructure suite | 35 passed separately, including temporary demo mode and capacity checks. No AWS credentials used in the tests. |
| Static checks | ShellCheck, Ruff lint and format, mypy on 220 sources, catalog validation and pip-audit passed. |
| Templates | SAM validate with lint and cfn-lint for us-east-1 passed. Trivy config passed locally and with the CI scanner container. Live parameter values were unavailable to static scans. |
| Independent image | Linux amd64 build, offline smoke, SBOM and high/critical vulnerability scan passed after package updates. No release image or live stack tested. |

### PR #20 follow-up validation

The local suite passed all 1,071 tests under the CI Hypothesis and performance settings, including 42 infrastructure tests and disposable PostgreSQL. Regressions cover the 900-second roster async age, zero function-error retries and deployments with an unset, empty or explicit fallback. On redeploy, an empty fallback override clears the previous setting. SAM omits the environment variable when that override is empty.

SAM validation, the offline SAM transform, CloudFormation lint, the Trivy high/critical configuration scan, Bash syntax, ShellCheck, Ruff, strict mypy and the catalog rule check passed. The SAM transform produced the roster event invocation configuration for `$LATEST` and preserved the conditional environment mapping. The scan used local checks with live parameter values unavailable.

SECURITY-09, 12, 14 and 15 pass for this change. The optional model defaults to disabled, the secret ARN remains mandatory, and roster event expiry preserves dropped-event monitoring. SECURITY-01–08, 10–11 and 13 are N/A for this patch because the corresponding controls were outside the change. PBT-02, 03, 07, 08 and 09 are N/A for the new configuration because it adds no pure domain logic or serialization. The repository Hypothesis tests ran with their existing CI profile. Resiliency Baseline is disabled.

### PR #21 development smoke checkpoint

The real OpenRouter smoke passed on PR #21 at `d7659ba` in a detached worktree. The MCP SDK called the local app in process against disposable PostgreSQL 17 seeded with the committed 304-course SP27 benchmark snapshot. The demo model was `google/gemini-3.1-flash-lite`. After setting Friday afternoon busy time for a synthetic three-credit plan, the first `say` returned a nonempty follow-up in 2.64 seconds. The second `say` answered the follow-up and returned a three-course shortlist in 5.76 seconds. This checkpoint is development evidence. See the [approved AWS criteria for integration](../../plans/u6-pr20-follow-up-questions.md#desktop-acceptance-references).

PR #21's existing MCP conversation test passed on disposable PostgreSQL 17 with a scripted model. It exercised a first question and a subsequent shortlist through MCP.

## Security and extension status

SECURITY-01, 06, 07, 12 are mapped to encryption, private networking, restricted IAM and temporary bootstrap grants. SECURITY-02, 03 and 14 require live logging and notification evidence. SECURITY-04, 05, 08, 09, 11 and 15 require actual handler validation. SECURITY-10 and 13 passed the independent build checks and require the same checks on the final digest. Two narrowly scoped AWS-0104 exceptions allow TCP 443 for MCP and roster against dynamic external endpoints. No new application serialization or pure domain logic in this slice. PBT-02, 03, 07, 08 and 09 remain applicable to the handler suite. Resiliency disabled.

## Step 13 integrated release

Integrated master at `f4fbb8c`. The reviewed U6 handlers are part of master. PR #20 carries the infrastructure, approved documentation, and integration checks.

| Check | Result |
|---|---|
| Local release image | Linux/amd64 image ID `sha256:6bd8937ac6415ee3937e2283e7a855d32b22193d51910557f75d8ef2b708ce3d`. Offline checks imported all five Lambda handlers and the bootstrap and capacity commands, loaded packaged rules and migrations, verified the RDS CA and exercised the required primary and optional fallback settings. |
| Packaged bootstrap and migration | Fresh isolated PostgreSQL 17. The packaged bootstrap handler created roles with synthetic Secrets Manager responses and local database transport. The normal handler used the migrator secret, applied all five migrations, and applied zero on rerun. The AWS IAM and TLS checks belong to Step 17. |
| Repository and template tests | 1,118 passed with CI Hypothesis and performance settings and disposable PostgreSQL. All seven template tests passed separately on the final revision, including the new command and bootstrap-only credentials regression added after full-suite collection. |
| Package and static checks | Lock synced. Ruff, ShellCheck, strict mypy on 243 files, catalog validation, SAM validation and CloudFormation lint passed. CycloneDX SBOM generated. Trivy reported zero high or critical findings in the image and infrastructure configuration scans. |

The full S1–S10 set passed at the U5 service layer and through the local MCP server.

## S1–S10 MCP replay

The SDK sent Streamable HTTP requests through the integrated MCP app, including the HTTP gate, dispatcher, authentication and ownership checks. Disposable PostgreSQL 17 stored the roster and plans. Scripted model responses followed the U5 scenarios. The separate real-key `say` smoke remains development evidence.

| Scenario | Result |
|---|---|
| S1 | Passed. Friday constraint persisted and affected candidates after a follow-up. |
| S2 | Passed. Empty schedule and no requirement returned a shortlist. |
| S3 | Passed. Conflicting required lab was excluded and an infeasible selection was rejected. |
| S4 | Passed. Unsupported requirement was rejected without creating or changing a plan. |
| S5 | Passed. A second selection changed candidate fit and remaining credits. |
| S6 | Passed. Busy time and the asynchronous-course exclusion produced a conflict without ranking. |
| S7 | Passed. The corrected time replaced the misread constraint in one turn. |
| S8 | Passed. A double-count override made the requirement unsatisfiable. |
| S9 | Passed. A variable-credit selection persisted at two credits. |
| S10 | Passed. A later MCP session recovered the plan, selection and pending question. |

All 47 MCP tests passed locally. The disposable test fixture now clears rate-limit counters before client rows between tests. Production code was unchanged. Ruff and strict mypy passed.

The local checks cover applicable Security Baseline controls for packaged dependency provenance and integrity, request validation and ownership, and separation of bootstrap and normal database secrets. AWS role enforcement, TLS, monitoring and redacted live evidence remain part of Step 17. Existing Hypothesis invariants ran under the CI profile. Partial PBT rules for new pure logic and serialization are N/A to the new configuration checks. Resiliency Baseline is disabled.

## Step 17 live AWS verification

Authorized deployment completed on `us-east-1` in **reserved concurrency mode** (`10 / 1 / 1 / 1 / 1`, 1,000 unreserved executions available) using release image `sha256:6bd8937ac6415ee3937e2283e7a855d32b22193d51910557f75d8ef2b708ce3d`, primary model `google/gemini-3.1-flash-lite`, and fallback disabled. Live deployment surfaced an AWS `iam simulate-principal-policy` response shape difference (`ResourceSpecificResults` under a single `EvaluationResults` item); fixed in `98409f4` with regression coverage in `infra/tests/test_demo.py`. All three live stacks (`coursefit-demo-foundation`, `coursefit-demo-migration`, `coursefit-demo-app`) remain intact and running for evaluation; no teardown was performed.

| Verification area | Sanitized live result |
|---|---|
| Controls & alerts | Account-wide USD 25 monthly unblended budget (excluding credits and refunds) `HEALTHY`. All 16 CloudWatch alarms wired to `coursefit-demo-alerts`. Live 20+ invalid-auth burst transitioned `coursefit-demo-Auth` to `ALARM` and delivered the SNS alert email to the operator. |
| RDS & measured capacity | Private, encrypted single-AZ PostgreSQL 17.9 (`db.t4g.micro`, 7-day backups). Read-only `Mode=capacity` probe (immediately restored to `Mode=migrate`) measured `maximum=79`, `reserved=9`, `observed=11` → **59 free sessions** vs **14 total reserved Lambda slots**. |
| Lambdas, jobs & schedules | All 5 caps and timeouts verified (`Mcp` 10/75s, `Roster` 1/600s, `Cleanup` 1/60s, `Migrate` 1/300s, `Admin` 1/60s). `SP27` roster swapped **4,608 courses** across 173 subjects (`0` failures, `175.5s`). Cleanup returned `{"deleted": 0}`. `RosterDaily` and `CleanupDaily` `ENABLED`. |
| Admin CLI & IAM isolation | `coursefit-admin keys issue/list/revoke` succeeded in AWS mode (`key_issued`/`key_revoked` logged with zero key material). All 4 non-admin Lambda roles returned `implicitDeny` on `Admin` `InvokeFunction`. `OperatorPolicy` enforces `aws:MultiFactorAuthPresent=true`. All 5 log groups verified at 90-day retention with zero credentials or keys logged. |
| Transport security, isolation & latency | Missing/invalid/revoked Bearer keys → HTTP `401`; malformed JSON → HTTP `400`; 20+ failed auth burst → U1 `auth_ip_blocked` HTTP `429` (~5.5 ms warm Lambda). Valid key initialized `coursefit` and discovered all 12 tools (`734.7 ms`). Live `start_plan` (`1.33s`) and `say` (`2.57s` server / `2.82s` E2E, `used_fallback=false`) completed well within the 60s target. Two-actor isolation verified (`not_found` on cross-user `get_plan`/`say`/`end_plan`, emitting `CourseFit/authz_denied`). |
| Desktop E2E acceptance | **PASS** on **Antigravity Desktop 2.41.1** (native Bearer auth, 12-tool discovery, full SP27 workflow through shortlist/selection and saved-plan resume, two-identity isolation, negative auth, recording hygiene). See [Desktop acceptance record](../infra/nfr-design/logical-components.md#desktop-acceptance-record-q3-and-q4). All disposable test and E2E keys revoked. |

Security Baseline (`SECURITY-01–15`) controls for encryption, private networking, least-privilege IAM, temporary bootstrap revocation, authentication, rate limiting, redacted 90-day logging, and SNS alerting are verified live. Partial PBT (`PBT-02/03/07/08/09`) remains N/A to the `demo.sh` IAM simulation parser fix; workspace Hypothesis suites run in CI. Resiliency Baseline is disabled.

## Step 18 live stack inventory and teardown plan

Ran the non-destructive inventory preview (`infra/demo.sh teardown`, without `--delete-*`) against the live `us-east-1` stacks on 2026-12-17. The preview returned `Preview only. No resources removed.` and matched the exact 73 resources across the three `Project=coursefit-demo` stacks with zero unrelated account resources included:

| Stack | Resource count | Verified resource inventory |
|---|---|---|
| `coursefit-demo-app` | 38 | 4 Lambdas (`Mcp`, `Roster`, `Cleanup`, `Admin`), 16 CloudWatch alarms, 4 log groups, 6 IAM roles, 1 IAM managed policy (`Operator`), 2 EventBridge schedules (`RosterDaily`, `CleanupDaily`), 2 event invoke configs, 1 Function URL (`PublicUrl`), 2 URL invoke permissions |
| `coursefit-demo-migration` | 3 | `Migrate` Lambda, `MigrateLogs`, `MigrateRole` |
| `coursefit-demo-foundation` | 32 | VPC (`Network`), IGW (`Gateway`/`Attach`), NAT Gateway (`Nat`), Elastic IP (`Address`), 5 subnets (`Public`, `App`, `Internal`, `DbA`, `DbB`), route tables/routes/associations, 7 security groups, Secrets Manager VPC endpoint (`SecretEndpoint`), RDS PostgreSQL 17.9 (`Database`/`DbParameters`/`DbSubnets`), `AppSecret`/`MigratorSecret`, ECR (`Images`), KMS (`AlertKey`), SNS (`Alerts`/`AlertPolicy`), USD 25 monthly `Budget` |

The live evaluation environment remains completely intact and running.

### Post-evaluation manual deletion checklist

1. **Quiesce & revoke**: Run `infra/demo.sh pause` to remove the public Function URL and disable `RosterDaily`/`CleanupDaily`, revoke any remaining demo API keys via `coursefit-admin keys revoke`, and confirm no active Lambda executions remain.
2. **Ordered stack deletion**: After explicit deletion authorization, run `COURSEFIT_ACCOUNT=<account-id> infra/demo.sh teardown --delete-<account-id>`. The script deletes stacks in strict dependency order: `coursefit-demo-app` → `coursefit-demo-migration` → empties only the verified `Images` ECR repository → `coursefit-demo-foundation`.
3. **Backup & log expiry**: The demo RDS instance deletes without a final snapshot; confirm existing automated backups expire after their remaining 7-day retention window. Confirm retained CloudWatch log groups expire log events after 90 days (or delete empty log groups manually after evaluation).
4. **Network, KMS & secret cleanup**: Verify removal of hourly resources—NAT Gateway (`Nat`), Elastic IP (`Address`), VPC ENIs, and Secrets Manager VPC Endpoint (`SecretEndpoint`)—plus ECR repository, SNS topic, and demo budget. Verify KMS key (`AlertKey`) enters pending deletion. Remove the separately managed `coursefit-demo/openrouter-api-key` secret only with explicit authorization. Never remove shared or unrelated account resources.
5. **Residual billing review**: Check AWS Billing / Cost Explorer 24–48 hours after deletion to confirm zero residual hourly charges.

### Final extension compliance summary

- **Security Baseline (`SECURITY-01–15`)**: Compliant across static checks (cfn-lint, SAM validate, Trivy config & image 0 HIGH/CRITICAL, ShellCheck, pip-audit) and live AWS verification (encryption, private RDS/Secrets Manager VPC endpoint, least-privilege IAM, temporary bootstrap revocation verified via `simulate-principal-policy`, MFA-gated `OperatorPolicy`, 401/400/429 & `authz_denied` enforcement, 90-day redacted logs, and confirmed SNS alarm delivery). Two narrowly scoped `AWS-0104` exceptions remain documented for MCP and Roster TCP 443 egress.
- **Property-Based Testing (Partial: `PBT-02/03/07/08/09` blocking)**: Workspace Hypothesis suites pass in CI; N/A to infrastructure templates and `demo.sh` orchestration scripts (no new pure domain logic or serialization).
- **Resiliency Baseline**: Disabled (skipped per `aidlc-state.md`).

All 18 U6 infrastructure Code Generation steps are complete. Awaiting explicit Code Generation approval before whole-team Build and Test.

## Temporary demo amendment

The default retains reservations. The explicit AWS demo mode omits all five. The new private capacity probe passed on disposable PostgreSQL 17 with a simulated RDS setting. Mode checks, staged recovery and partial restoration passed against fake AWS responses. Revalidated SAM, CloudFormation, ShellCheck, Trivy, Ruff, bootstrap typing, the independent image and 13 relevant U1 and C5 tests. No AWS acceptance, whole-team results or live database measurement are implied.

## Submission evidence and outstanding dependencies

- [x] Reran the [U5 service scenarios](../../../../packages/coursefit-planning/tests/test_planning_scenarios.py) on December 16. All ten passed using test inputs. This covers the planning layer only.
- [x] Verified SHA-256 hashes for the SP27 roster, rules and three scenarios in the [two-model benchmark](../../../../benchmark/results/2026-12-15T06-15-04Z/report.md). It covers S1, S2 and S7. The selected Gemini model completed all three within 60 seconds with no recorded hard-constraint violations. It hit zero of seven expected courses. Review relevance and interpretation separately from feasibility and speed.
- [x] Handler integration. Verified the release image and all ten MCP scenarios locally. The local real-key smoke and replay are development evidence. Use `COURSEFIT_PRIMARY_MODEL` for the U8 demo model and configure a fallback only if selected.
- [x] AWS deployment. Captured sanitized live evidence of reserved mode (`10/1/1/1/1`), measured RDS headroom (`59` free sessions), endpoint readiness, IAM and cross-user isolation, confirmed SNS alarm delivery (`coursefit-demo-Auth`), job completion (`SP27` 4,608 courses; cleanup `0`), and a full PASS on **Antigravity Desktop 2.41.1**. All disposable E2E keys revoked; live stacks remain running for evaluation.
- [ ] Evaluation. Preserve before/after shortlists, follow-up counts, information learned, effects on options and evidence supporting explanations. Check all hard constraints and the end-to-end 60-second target. Keep the narrow benchmark scope explicit.
- [ ] After U6 Code Generation approval and team readiness, complete whole-team Build and Test, retain results with the release revision, and confirm remaining course submission instructions with the team. No external submission, push or PR has been made.
