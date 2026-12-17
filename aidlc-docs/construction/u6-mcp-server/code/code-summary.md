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

## Pending AWS and closeout

1. Step 17. The existing quota request for 1,000 is CASE_OPENED. The observed unreserved value was 50. Require 114 unreserved for the first reserved release. The approved temporary mode permits private staging at 50, pending actual RDS headroom before public activation. Recheck credits and operator details. Verify alert delivery, admin permissions, jobs, latency, security and one full pass on the selected desktop client. Live acceptance remains pending.
2. Step 18. Preview against real stack inventory after deployment. Append sanitized live evidence and obtain Code Generation approval. Leave teardown until after evaluation. Whole-team Build and Test has not begun.

## Temporary demo amendment

The default retains reservations. The explicit AWS demo mode omits all five. The new private capacity probe passed on disposable PostgreSQL 17 with a simulated RDS setting. Mode checks, staged recovery and partial restoration passed against fake AWS responses. Revalidated SAM, CloudFormation, ShellCheck, Trivy, Ruff, bootstrap typing, the independent image and 13 relevant U1 and C5 tests. No AWS acceptance, whole-team results or live database measurement are implied.

## Submission evidence and outstanding dependencies

- [x] Reran the [U5 service scenarios](../../../../packages/coursefit-planning/tests/test_planning_scenarios.py) on December 16. All ten passed using test inputs. This covers the planning layer only.
- [x] Verified SHA-256 hashes for the SP27 roster, rules and three scenarios in the [two-model benchmark](../../../../benchmark/results/2026-12-15T06-15-04Z/report.md). It covers S1, S2 and S7. The selected Gemini model completed all three within 60 seconds with no recorded hard-constraint violations. It hit zero of seven expected courses. Review relevance and interpretation separately from feasibility and speed.
- [x] Handler integration. Verified the release image and all ten MCP scenarios locally. The local real-key smoke and replay are development evidence. Use `COURSEFIT_PRIMARY_MODEL` for the U8 demo model and configure a fallback only if selected.
- [ ] AWS deployment. Capture sanitized evidence of measured capacity, selected mode, endpoint readiness, isolation, alarm delivery and job completion. Record the complete student flow against the AWS endpoint using one of ChatGPT Desktop (Codex), Claude Desktop, or Antigravity Desktop. Record the client, version and results. Claude Code is optional for development.
- [ ] Evaluation. Preserve before/after shortlists, follow-up counts, information learned, effects on options and evidence supporting explanations. Check all hard constraints and the end-to-end 60-second target. Keep the narrow benchmark scope explicit.
- [ ] After U6 Code Generation approval and team readiness, complete whole-team Build and Test, retain results with the release revision, and confirm remaining course submission instructions with the team. No external submission, push or PR has been made.
