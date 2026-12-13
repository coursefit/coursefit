# U3 Schedule: NFR Requirements

U3 is a pure scheduling library with no I/O. It runs inside every recommendation and selection, so its main NFRs are speed, determinism, and testability. Decisions are in `aidlc-docs/construction/plans/u3-schedule-nfr-requirements-plan.md` (all A, 2026-12-12).

## Performance (NFR-1.1)
These are measured on a developer laptop with a plan at the U0 maximum size (100 weekly blocks, 300 dated blocks, 20 constraints, 10 selections) and generated courses shaped like the real SP27 roster (up to 3 groups, up to 23 sections per component).

| ID | Operation | Target |
|---|---|---|
| NFR-U3-P1 | `blocked_time` plus `feasible_options` for **500 candidate courses** | ≤ 1 second in total |
| NFR-U3-P2 | `explain_infeasibility` over 500 candidates | ≤ 5 seconds |
| NFR-U3-P3 | One `apply_selection` | ≤ 50 ms |
| NFR-U3-P4 | `feasible_options` for one course with 1 × 20 × 20 sections (400 combinations before pruning) | ≤ 50 ms |

Benchmark tests enforce these targets (`tests/test_schedule_performance.py`). Each timing is the **best of 3 runs**. The targets apply on a developer laptop. **CI runs them with `COURSEFIT_PERF_FACTOR=2`**, because shared GitHub runners measured about 1.7× slower and noisy (P1 hit 1.01–1.06 s there against 0.60 s locally). That keeps a regression check without flaking at the threshold. *(Changed 2026-12-13 after master CI failed; decision A with reason "keeps the regression check"; Team Standing Rule 2.)* They leave more than 50 seconds of the 60-second budget for retrieval and model calls.

## Determinism and reliability
- **NFR-U3-R1**: The same inputs always give the same outputs, including the order of combinations, conflicts, and explanations (BR-CB-4). U3 reads no clock, uses no randomness, and reads no environment.
- **NFR-U3-R2 (Q2)**: There are no module-level caches or other global mutable state. Indexes and memo tables live only for the duration of a single call, so nothing is shared between students or requests.
- **NFR-U3-R3**: Inputs are never mutated (U0 models are frozen). A failed `apply_selection` raises an exception and returns nothing, so the caller's plan is unchanged (NFR-3.2).

## Security
- **N/A as a boundary.** U3 has no inputs of its own (U0 validates them), no I/O, no secrets, and no logging. Its explanation text contains only days and times, never event details (BR-IF-6).
- **NFR-U3-S1 (SECURITY-10)**: The runtime dependencies are `coursefit-contracts` and the standard library only (Q3). Nothing new is added to the lock file.

## Maintainability
- **NFR-U3-M1**: Ruff and `ruff format` pass under the workspace rules.
- **NFR-U3-M2 (Q5)**: `mypy --strict` passes on `packages/coursefit-schedule`, and the CI mypy step covers it.
- **NFR-U3-M3**: Every public function has a docstring that names the business rules it implements, for example BR-EX-3.

## Testability
- **NFR-U3-T1 (PBT-09)**: Hypothesis, inherited from U0.
- **NFR-U3-T2 (PBT-07)**: Strategies reuse `coursefit_contracts.testing.strategies`. U3 adds generators for intervals, calendars, and "small courses" (at most 3 sections per component) for the brute-force oracle (Q4).
- **NFR-U3-T3 (PBT-03, plus PBT-02, 04, 05)**: Every property listed in business-logic-model.md, section 4, is implemented.
- **NFR-U3-T4 (PBT-08)**: Tests use the shared `dev` and `ci` profiles with no per-test example cuts (Q4). Failures print the seed and a replay blob, and shrinking stays on.
- **NFR-U3-T5 (NFR-4.4)**: All 15 example cases in business-logic-model.md, section 3, are tests.
