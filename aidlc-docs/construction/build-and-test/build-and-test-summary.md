# Build and Test Summary

**Scope**: whole team, U0–U8 on master `4bd921e` (all unit PRs merged, through #22). **Run**: 2026-12-16 (2026-12-17T03:30Z) on a macOS laptop with Python 3.12.5, uv 0.10.0 (CI pins 0.11.32) and Docker 28.3.3. AWS resources were not touched.

## Build status: Success
| Check | Result |
|---|---|
| `uv sync --locked --all-packages` | OK |
| Ruff lint / format | Pass / 253 files formatted |
| Strict mypy (9 packages and apps + bootstrap) | 0 issues, 243 + 1 files |
| `coursefit-admin catalog check rules/2026-27.yaml` | `ok` |
| `pip-audit --skip-editable` | No known vulnerabilities |

## Test execution (PR #22 parallel layout)
| Suite | Command | Result | Time |
|---|---|---|---|
| Unit + property (Hypothesis `ci`) | `pytest -n auto -m "not db" -k "not performance"` | **986 passed**, 0 failed | 79.5 s |
| Postgres 17 (testcontainers) | `pytest -m db` | **89 passed**, 0 failed | 35.9 s |
| Performance (serial, factor 1) | `pytest -m "not db" -k performance` | **11 passed**, 0 failed | 37.2 s |
| Infrastructure (offline, credentials blanked) | `pytest -q infra/tests` | **44 passed**, 0 failed | 36.3 s |
| **Total** | | **1,130 passed, 0 failed, 0 skipped** | |

The 1,086 pytest-collected workspace tests are all accounted for (986 + 89 + 11).

## Live evidence carried forward (U6 Step 17, 2026-12-17 UTC; not rerun)
- **Deploy**: `us-east-1`, reserved mode `10/1/1/1/1`, three stacks live and intact (73 resources, Step 18 preview only).
- **E2E**: **PASS on Antigravity Desktop 2.41.1**: 12-tool discovery, full SP27 flow, saved-plan resume, two-identity isolation, negative auth, recording hygiene.
- **Performance**: `start_plan` 1.33 s; `say` 2.82 s end to end (target < 60 s); SP27 swap of 4,608 courses in 175.5 s; 59 free RDS sessions vs 14 reserved slots.
- **Security**: 401/400/429 enforced; `authz_denied` on cross-user access; MFA operator policy; zero keys in logs; SNS alarm delivered.
- **U7 AWS mode**: `keys issue/list/revoke` succeeded on the live deploy.
- **U8 benchmark** (PR #19): zero violations, two models.

## Caveats (honest)
1. CI's IaC scanners (cfn-lint, SAM validate, ShellCheck, Trivy) were **not rerun locally** because they aren't installed here. They passed in CI on PR #20.
2. Live E2E and the benchmark were **not rerun** in this pass. The evidence is from U6 Step 17 and U8. Master differs from the deployed image only in docs and the `demo.sh` parser fix, which was exercised live.
3. U7 AWS-mode P3/P5 **latency was not timed** (function verified only). This is non-blocking.
4. There is no coverage measurement, and `tests/integration/` is empty. Integration runs through the MCP server's scenario and db tests.
5. Local uv is 0.10.0 vs 0.11.32 in CI; the locked sync was unaffected.

## Extension compliance
- **Security Baseline**: compliant (pip-audit clean, auth/isolation/logging tests pass, live checks from Step 17). Two documented `AWS-0104` egress exceptions.
- **PBT (partial, PBT-02/03/07/08/09 blocking)**: compliant. All Hypothesis suites pass under the `ci` profile.
- **Resiliency Baseline**: disabled, N/A.

## Overall
- **Build**: Success. **All tests**: Pass. **Ready for Operations**: Yes, pending team approval.

## Instruction files
`build-instructions.md`, `unit-test-instructions.md`, `integration-test-instructions.md`, `performance-test-instructions.md`, `security-test-instructions.md`, `e2e-test-instructions.md`.
