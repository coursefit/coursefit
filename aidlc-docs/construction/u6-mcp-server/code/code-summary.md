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

## Remaining gates

1. Step 13. Aditya reviewed [handler PR #21](https://github.com/coursefit/coursefit/pull/21) and confirmed the four U6 handler entry points, advisory lock and 75/600/60/300-second timeouts. The local real-key `say` smoke passed. Integration awaits his explicit approval. After approval, preserve both workstreams' NFR and audit records, test all five release-image commands, verify the migration sequence and reconcile the handler acceptance docs.
2. Step 17. The existing quota request for 1,000 is CASE_OPENED. The observed unreserved value was 50. Require 114 unreserved for the first reserved release. The approved temporary mode permits private staging at 50, pending actual RDS headroom before public activation. Recheck credits and operator details. Verify alert delivery, admin permissions, jobs, latency, security and both required desktop clients. No live acceptance criteria have been marked complete.
3. Step 18. Preview against real stack inventory after deployment. Append sanitized live evidence and obtain Code Generation approval. Leave teardown until after evaluation. Whole-team Build and Test has not begun.

## Temporary demo amendment

The default retains reservations. The explicit AWS demo mode omits all five. The new private capacity probe passed on disposable PostgreSQL 17 with a simulated RDS setting. Mode checks, staged recovery and partial restoration passed against fake AWS responses. Revalidated SAM, CloudFormation, ShellCheck, Trivy, Ruff, bootstrap typing, the independent image and 13 relevant U1 and C5 tests. No AWS acceptance, whole-team results or live database measurement are implied.

## Submission evidence and outstanding dependencies

- [x] Reran the [U5 service scenarios](../../../../packages/coursefit-planning/tests/test_planning_scenarios.py) on December 16. All ten passed using test inputs. This covers the planning layer only.
- [x] Verified SHA-256 hashes for the SP27 roster, rules and three scenarios in the [two-model benchmark](../../../../benchmark/results/2026-12-15T06-15-04Z/report.md). It covers S1, S2 and S7. The selected Gemini model completed all three within 60 seconds with no recorded hard-constraint violations. It hit zero of seven expected courses. Review relevance and interpretation separately from feasibility and speed.
- [ ] Handler integration. Follow the [integration checklist](../../plans/u6-demo-concurrency-proposal.md). Verify a clean release image and all ten scenarios through MCP. Record local smoke results as development evidence. Use `COURSEFIT_PRIMARY_MODEL` for the U8 demo model and configure a fallback only if selected.
- [ ] AWS deployment. Capture sanitized evidence of measured capacity, selected mode, endpoint readiness, isolation, alarm delivery and job completion. Record the complete student flow against the AWS endpoint on both ChatGPT Desktop (Codex) and Claude Desktop. Claude Code is optional.
- [ ] Evaluation. Preserve before/after shortlists, follow-up counts, information learned, effects on options and evidence supporting explanations. Check all hard constraints and the end-to-end 60-second target. Keep the narrow benchmark scope explicit.
- [ ] After U6 Code Generation approval and team readiness, complete whole-team Build and Test, retain results with the release revision, and confirm remaining course submission instructions with the team. No external submission, push or PR has been made.
