# U8 Benchmark: Code Summary

U8 is the `coursefit-bench` command-line app. It runs fixed scenarios against several models, through the U5 planning services with the fallback model turned off. It checks every recommendation against the plan's hard constraints and writes a report that compares the models (US-7.6; FR-9.1, FR-9.2; NFR-1.1). The plan is [u8-benchmark-code-generation-plan.md](../../plans/u8-benchmark-code-generation-plan.md).

## Files

| Path | What it holds |
|---|---|
| `apps/benchmark/pyproject.toml`, `README.md` | Workspace member `coursefit-bench`, script `coursefit-bench`. No new third-party dependency (NFR-U8-S5). |
| `src/coursefit_bench/errors.py` | `ScenarioError` and `SnapshotError`. Both exit with 2 before any model call. |
| `src/coursefit_bench/snapshot.py` | `load_snapshot` (validation and SHA-256) and `build_snapshot`, which uses C5's `RosterClient` and `map_class` (CG Q1). |
| `src/coursefit_bench/scenarios.py` | Scenario, profile and expectation models. `goal` and `busy` are validated through U0's tool inputs (BR-SCN-1, 2, 5). |
| `src/coursefit_bench/responder.py` | `ScriptedResponder`: whole-word keywords, first match wins, default answer (BR-RESP). |
| `src/coursefit_bench/records.py`, `usage.py` | Run, turn and report records. `UsageCollector` and cost totals that keep a missing cost distinct from zero (BR-MET-3). |
| `src/coursefit_bench/checks.py` | Hard-constraint re-check with U3; not-in-roster and fallback checks; expected hits; interpretation check; BR-SCN-3. |
| `src/coursefit_bench/runner.py` | `run_scenario` and `run_benchmark`: fallback off, 60 s per message, 10-call cap, spending cap, repeats, and Ctrl-C handling. |
| `src/coursefit_bench/report.py`, `cli.py`, `output.py` | Provenance, the summary, `report.json` and `report.md`, the `run` and `snapshot` commands, and exit codes 0, 1, 2 and 130. |
| `apps/benchmark/tests/` | 103 tests in 12 modules, including properties P-U8-1 to 7 and the speed tests. |
| `benchmark/data/roster-SP27.json` | Fetched once: INFO, CS, STSCI, COMM and ORIE. 304 courses, SHA-256 `436f3ba7…0b46`. |
| `benchmark/scenarios/S1.yaml`, `S2.yaml`, `S7.yaml` | Synthetic scenarios and profiles. The expected courses were picked from the snapshot (see the plan, Step 7). |
| `benchmark/results/2026-12-15T06-15-04Z/` | **The committed report for choosing the demo model** (NFR-U8-D1). All other results stay git-ignored. |
| Root `pyproject.toml`, `.github/workflows/ci.yml`, `.gitignore` | Workspace member, mypy path, CI mypy step, and the ignored `benchmark/results/`. |

**Change in another owner's package (I-U4-2, its own commit `ec06c95`, for Sai Vamsi Allada to review):**
- `OpenRouterGateway` now sends providers `provider_schema(schema)`: the same structure with every field required, and without titles, defaults, or length, count, pattern, format and range keywords.
- Replies are still validated against the full model, so no limit is relaxed.
- Before this change, every provider rejected the full `Interpretation` schema with HTTP 400 ("Schema is too complex"), so no live model call could succeed.
- The commit includes 6 new U4 tests and updates to the U4 README, `logical-components.md` and the U4 code summary.

## Verification (2026-12-15, after merging `origin/master`)

| Check | Result |
|---|---|
| `uv lock --check`, `uv sync --locked --all-packages` | OK. Local uv 0.10.0; CI pins 0.11.32. |
| Ruff lint and format | Pass, 223 files |
| Strict mypy (CI list plus `apps/benchmark`) | No issues, 219 source files |
| pip-audit | No known vulnerabilities |
| Workspace pytest (`CI=1`, `ci` Hypothesis profile, Docker Postgres) | **1029 passed** |
| U8 speed | Loading and validation about 0.05 s (limit 5 s). One fake-model run about 0.05 s (limit 1 s). |

## Live benchmark (Step 13)

Two models × S1, S2 and S7, one repeat each, with a $5 cap and the key loaded from `.env` into the environment only. The key was found in no results file.

| Model | Completed | Violations | Median shortlist | Cost | Notes |
|---|---|---|---|---|---|
| `google/gemini-3.1-flash-lite` | 3/3 | 0 | 5.4 s (range 4.2-5.5) | $0.0207 | Expected hits 0/7. Interpretation OK was false for S1 and S7. |
| `anthropic/claude-sonnet-4.6` | 1/3 | 0 | 42.5 s (S2 only) | at least $0.09 | S1 failed when `rank` hit U4's 20 s attempt limit twice. S7 reached the 10-call cap. |

**"Done when" is met:** two models ran, and there were zero constraint violations.

Findings for the team:
- **Sonnet is too slow for U4's ranking budget.**
- **Neither model's shortlists included the expected courses.** U4's prompt tuning (Sai) is a place to look.
- **Both models repeated questions** that the scripted profiles answered off-topic, such as degree-requirement questions in S7 and Gemini's Friday lunch-window question. That is a gap in profile coverage (BR-RESP-3), not a model fault. Adding "requirement" and "program" answers to the profiles would make reruns fairer.

An earlier attempt (05:51 UTC) failed all six runs because of the I-U4-2 schema problem. That report is not committed.

## Design decisions made during Code Generation (Rule 2, all logged in audit.md)

- **Snapshot source (CG Q1, Q2).** The snapshot is fetched once for five subjects with C5's client, because U2's fixtures hold only 11 classes. A `coursefit-bench snapshot` command was added.
- **`check_hard_constraints` signature.** It takes the shortlist and the courses by ID instead of the `RunRecord` (component-methods.md).
- **BR-RUN-4 clarified.** A question on the 10th call isn't answered, and an `AckTurn` ends the run as `no_shortlist`.
- **I-U4-2 (CG Q5).** U4 sends providers a simplified schema, as described above.

## Extension compliance

**Security Baseline (enabled)**

| Rule | Status |
|---|---|
| SECURITY-03 Logging | Compliant. Logs go through U1's allow-listed logger. A test checks that logs hold no message text or key. |
| SECURITY-05 Input validation | Compliant. Scenarios and the snapshot are validated with models that reject unknown fields, before any model call. |
| SECURITY-10 Supply chain | Compliant. No new dependency, a locked install, and pip-audit is clean. |
| SECURITY-11 Secure design | Compliant. Git is called through `subprocess` with fixed arguments and no shell, which is tested. |
| SECURITY-12 Credentials | Compliant. The key is read from the environment only. P-U8-7 drives the real gateway with a fake key and finds the key nowhere. The live results were checked too. |
| SECURITY-15 Fail-safe | Compliant. Setup errors stop the run before any spending. A failed run is recorded without a stack trace. |
| SECURITY-01, 02, 04, 06, 07, 08, 09, 13, 14 | N/A. This is a local command with no server, storage, network policy, identity or deployment. |

**Property-Based Testing (partial)**

| Rule | Status |
|---|---|
| PBT-02 | P-U8-6, the report JSON round trip. |
| PBT-03 | P-U8-1, responder determinism and first-match-wins. |
| PBT-07 | Generators are kept in the test module. |
| PBT-08 and PBT-09 | The tests use the shared `dev` and `ci` profiles, which print a replay blob on failure. |

**Resiliency Baseline:** disabled, so skipped.

## Open items

- Sai should review the I-U4-2 commit (`ec06c95`).
- **Demo model chosen (2026-12-15): `google/gemini-3.1-flash-lite`**, based on the committed report. It is the only model that completed every scenario within the 60 s target. U6 should set `COURSEFIT_MODEL` to it.
- Optional: add requirement and program answers to the profiles, then rerun with `--repeat 3` for steadier numbers.
