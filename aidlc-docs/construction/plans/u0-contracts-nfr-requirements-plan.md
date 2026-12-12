# U0 Contracts: NFR Requirements Plan

**Unit**: U0 Contracts (`packages/coursefit-contracts`)
**Owner**: Aryan Patel
**Depth**: Light, per `unit-of-work.md`: validation limits and the PBT-09 framework. U0 has no I/O, network, storage, or runtime service, so scalability, availability, and latency requirements don't apply to it beyond validation cost.

## Inputs
- `aidlc-docs/construction/u0-contracts/functional-design/` (approved 2026-12-12)
- `aidlc-docs/inception/requirements/requirements.md`: NFR-2.5 (input validation), NFR-2.10 (supply chain), NFR-4.1 (stack), NFR-4.2 (tests and linting), NFR-4.3 (property-based testing)
- Extensions: SECURITY-05 and SECURITY-10. PBT-02, PBT-03, PBT-07, PBT-08, and PBT-09 are blocking.

## Plan Steps
- [x] 1. Analyze the functional design for NFR impact
- [x] 2. Collect answers to the questions below
- [x] 3. Resolve any ambiguous answers
- [x] 4. Write `nfr-requirements.md`: performance (validation cost), security (SECURITY-05 limits already set in Functional Design, SECURITY-10 supply chain), maintainability (tests, lint, coverage), reliability (no I/O, deterministic), and testability (PBT-07 and PBT-08)
- [x] 5. Write `tech-stack-decisions.md`: Python, Pydantic, Hypothesis (PBT-09), pytest, ruff, the type checker, uv, and CI, each with a short rationale
- [x] 6. Check against SECURITY-10 and PBT-08/PBT-09, then present the completion message

## Already decided (no question needed)
- **uv workspace**, with one `uv.lock` committed at the root (unit-of-work.md; SECURITY-10 pinning)
- **Pydantic v2** (unit-of-work.md)
- **pytest** as the test runner and **ruff** for linting (NFR-4.2)
- **Hypothesis** as the property-based testing framework (NFR-4.3; the PBT-09 recommendation for Python)
- U0's only runtime dependency is Pydantic. Hypothesis is for tests only.

---

# Questions

## Question 1
Which Python and Pydantic versions should the workspace target?

A) `requires-python = ">=3.12,<3.13"`, with `.python-version` set to 3.12, matching the AWS Lambda `python3.12` runtime U6 deploys to, and `pydantic>=2.9,<3`, with the exact version pinned by `uv.lock` (Recommended)

B) `requires-python = ">=3.12"` (3.13 allowed), with the same Pydantic range

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
Where should the shared Hypothesis generators (PBT-07) for U0's models live? U3 and U5 will want to reuse them in their own property tests.

A) In a `coursefit_contracts.testing` subpackage shipped with U0, with Hypothesis as an optional `testing` extra. Other units add `coursefit-contracts[testing]` to their dev dependencies, and production installs never pull in Hypothesis. (Recommended)

B) Only in U0's own `tests/` folder. Other units write their own generators.

C) In a separate workspace package, `coursefit-testkit`

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
How should Hypothesis runs be configured for reproducibility (PBT-08)?

A) Two profiles in a shared `conftest.py`, selected by the `HYPOTHESIS_PROFILE` environment variable. `dev` runs 100 examples and is the default. `ci` runs 300 examples, has `print_blob=True` so every failure prints a replay blob, and leaves shrinking on. The seed is printed on failure, and a failing case can be rerun with `--hypothesis-seed`. (Recommended)

B) Hypothesis defaults only (100 examples, random seed)

C) A fixed seed everywhere (`derandomize=True`): fully deterministic, but each run explores less

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
Which lint, format, and type checks should the workspace use?

A) Ruff for linting and formatting, configured once in the root `pyproject.toml` with the rule sets `E`, `F`, `I`, `B`, `UP`, and `S` (security), plus **mypy** in strict mode with the Pydantic plugin, applied to U0 only at first. Other units opt in when ready. (Recommended)

B) Ruff only, with no type checker, which is quickest for the deadline

C) Ruff plus **pyright** instead of mypy

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5
Should U0, which creates the workspace, also add a CI workflow? The repository has none yet.

A) Yes. Add a minimal GitHub Actions workflow on pull requests that runs `uv sync --locked`, `ruff check`, `ruff format --check`, mypy on U0, `pytest` for every workspace member with `HYPOTHESIS_PROFILE=ci`, and `pip-audit` (SECURITY-10 vulnerability scan). Action versions are pinned. Other units' tests join automatically as they merge. (Recommended)

B) No CI yet. Build and Test on Dec 15 sets it up, and owners run checks locally until then.

C) Other (please describe after [Answer]: tag below)

[Answer]: A
