# Unit Test Execution

Unit and property-based (Hypothesis) tests, run in parallel with pytest-xdist as in the CI `tests-unit` job (PR #22).

```bash
HYPOTHESIS_PROFILE=ci uv run pytest -n auto -m "not db" -k "not performance" --hypothesis-show-statistics
```

## Results on master `4bd921e` (2026-12-16, macOS laptop)
- **986 passed, 0 failed, 0 skipped**, 79.5 s wall time.
- These include the Hypothesis suites for PBT-02, 03, 07, 08 and 09 (round-trip, invariants, idempotence and so on) across U0–U8, under the `ci` profile. On failure that profile prints a replay blob.
- **Coverage**: not measured. The project has no coverage gate, and none was set in NFR Requirements.

## If a test fails
1. Rerun the single test with `-p no:xdist -x` to rule out a parallelism issue.
2. For a Hypothesis failure, replay it with the printed `@reproduce_failure` blob.
