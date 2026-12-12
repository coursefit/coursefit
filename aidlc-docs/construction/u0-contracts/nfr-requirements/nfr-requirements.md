# U0 Contracts: NFR Requirements

U0 is a pure model library with no I/O, network, storage, or process of its own. Most system NFRs, such as the 60-second shortlist, availability, and the rate limits, belong to the units that do I/O. This document records the requirements that apply to U0 itself.

Decisions are in `aidlc-docs/construction/plans/u0-contracts-nfr-requirements-plan.md` (all questions answered A on 2026-12-12).

## Performance
- **NFR-U0-P1**: Validating and serializing one `Plan` at the Functional Design limits stays well below the request budget. The limits are 100 weekly and 300 dated blocks, 20 constraints, and 10 selections, and the target is under 50 ms on a developer laptop. That leaves the 60-second shortlist target (NFR-1.1) to the model calls. A simple timing test with the largest valid plan checks it; no load testing is needed.
- **NFR-U0-P2**: Validators never do I/O, network calls, or expensive work such as regex backtracking on unbounded input. Every string is length-capped before pattern checks (BR-GEN-3).

## Scalability and availability
- **N/A.** U0 has no runtime component. It scales and fails with whatever process imports it.

## Security
- **NFR-U0-S1 (SECURITY-05)**: The validation limits, format allowlists, and control-character rejection set in Functional Design (business-rules.md, Security mapping) are mandatory. Every tool input model rejects unknown fields.
- **NFR-U0-S2 (NFR-2.1, FR-3.3)**: Busy-time models have no text fields. A test proves that a busy block carrying `title`, `location`, `attendees`, or `description` is rejected.
- **NFR-U0-S3 (SECURITY-10)**: Supply chain controls:
  - All dependencies are locked in the root `uv.lock`, which is committed. CI runs `uv sync --locked`, so it fails if the lock is out of date.
  - U0's only runtime dependency is Pydantic. Hypothesis is an optional `testing` extra, never installed in production (Q2).
  - CI runs `pip-audit` against the locked dependencies (Q5).
  - Packages come from PyPI only.
  - CI actions and tools are pinned to versions, never `latest`.
  - SBOM generation for the deployed bundle belongs to U6, as part of the Lambda build.
- **NFR-U0-S4 (NFR-2.9)**: A `ValidationError` message from U0 can echo the rejected input. U0 doesn't return errors to users; U6 maps every `ValidationError` to a generic `ToolError(invalid_input)` and must not forward Pydantic's message. This is recorded here so U6 handles it.

## Reliability
- **NFR-U0-R1**: All U0 code is deterministic and side-effect free. Models are frozen (Q11 of Functional Design), so no caller can corrupt shared fixtures or another unit's data.
- **NFR-U0-R2**: Fixtures are validated when imported. A model change that breaks a fixture fails right away, at import time.

## Maintainability
- **NFR-U0-M1**: Ruff lint (rule sets `E`, `F`, `I`, `B`, `UP`, `S`) and `ruff format` pass. They are configured once in the root `pyproject.toml` for the whole workspace (Q4).
- **NFR-U0-M2**: `mypy --strict` with the Pydantic plugin passes on `packages/coursefit-contracts`. Other units opt in later (Q4).
- **NFR-U0-M3**: Every public model and helper has a short docstring that names the requirement or business rule it implements.
- **NFR-U0-M4**: Changes after merge follow the U0 change rule: a pull request reviewed by every affected owner (unit-of-work-dependency.md).

## Testability
- **NFR-U0-T1 (PBT-09)**: The property-based testing framework is Hypothesis, run by pytest.
- **NFR-U0-T2 (PBT-07)**: Domain-aware Hypothesis strategies for every public model ship in `coursefit_contracts.testing`. They generate valid models only, respecting every business rule. U3 and U5 reuse them by depending on `coursefit-contracts[testing]` (Q2).
- **NFR-U0-T3 (PBT-02, PBT-03)**: The round-trip and invariant properties listed in business-logic-model.md, section 4, are implemented as Hypothesis tests.
- **NFR-U0-T4 (PBT-08)**: Hypothesis has two profiles, selected by `HYPOTHESIS_PROFILE` in the shared root `conftest.py`. `dev` is the default, with 100 examples. `ci` has 300 examples and `print_blob=True`. Shrinking is never disabled. A failure prints the seed and the minimal failing case, and the case can be replayed with `--hypothesis-seed` or the printed blob. CI runs with `HYPOTHESIS_PROFILE=ci` (Q3).
- **NFR-U0-T5**: Example-based tests cover each rejection case listed in business-logic-model.md, section 4.
- **NFR-U0-T6 (PBT-08 CI integration)**: A GitHub Actions workflow on pull requests runs lint, format check, mypy, all workspace tests, and `pip-audit` (Q5).

## Usability
- **N/A** for end users. For developers: the models are importable from the package root (`from coursefit_contracts import Plan, Course, ...`), and the fixtures from `coursefit_contracts.fixtures`.
