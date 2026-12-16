# U6 infrastructure — local implementation checkpoint

Branch u6-infrastructure, December 16, 2026. [Plan](../../plans/u6-mcp-server-code-generation-plan.md) · [Operator runbook](runbook.md) · [Desktop test matrix](../nfr-design/logical-components.md)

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

## Security and extension status

SECURITY-01, 06, 07, 12 are mapped to encryption, private networking, restricted IAM and temporary bootstrap grants. SECURITY-02, 03 and 14 require live logging and notification evidence. SECURITY-04, 05, 08, 09, 11 and 15 require actual handler validation. SECURITY-10 and 13 passed the independent build checks and require the same checks on the final digest. Two narrowly scoped AWS-0104 exceptions allow TCP 443 for MCP and roster against dynamic external endpoints. No new application serialization or pure domain logic in this slice. PBT-02, 03, 07, 08 and 09 remain applicable to the handler suite. Resiliency disabled.

## Remaining gates

1. Step 13. Remote U6 revision b91bac8 contains design documents only. Merge shared document paths carefully. Confirm the exact five commands, 55-second planning allowance inside the 60-second target, 75-second MCP timeout and 600-second C5 timeout with the actual handlers. Verify counts-only roster results and the applied migration list. Do not overwrite either owner's NFR artifacts.
2. Step 17. The existing quota request for 1,000 is CASE_OPENED. The observed unreserved value was 50. Require at least 114 before first deployment. Recheck credits and operator details. Verify alert delivery, admin permissions, jobs, latency, security and both required desktop clients. No live acceptance criteria have been marked complete.
3. Step 18. Preview against real stack inventory after deployment. Append sanitized live evidence and obtain Code Generation approval. Leave teardown until after evaluation. Whole-team Build and Test has not begun.

## Temporary demo amendment

The default retains reservations. The explicit AWS demo mode omits all five. The new private capacity probe passed on disposable PostgreSQL 17 with a simulated RDS setting. Mode checks, staged recovery and partial restoration passed against fake AWS responses. Revalidated SAM, CloudFormation, ShellCheck, Trivy, Ruff, bootstrap typing, the independent image and 13 relevant U1 and C5 tests. No AWS acceptance, whole-team results or live database measurement are implied.
