# U0 Contracts: Tech Stack Decisions

Exact versions come from `uv.lock`, which is generated during Code Generation and committed. The ranges below are what `pyproject.toml` allows.

| Area | Choice | Version range | Why | Decision |
|---|---|---|---|---|
| Language | Python | `>=3.12,<3.13`; `.python-version` set to 3.12 | Matches the AWS Lambda `python3.12` runtime that U6 deploys to, so local code can't depend on 3.13-only features | NFR Q1 |
| Models and validation | Pydantic v2 | `>=2.9,<3` | Required by unit-of-work.md. It provides strict types, frozen models, `extra="forbid"`, discriminated unions, and fast JSON round-trips. | NFR Q1 |
| Workspace and locking | uv workspace | uv version pinned in CI | One `uv.lock` for all members (SECURITY-10). `uv run --package` for each unit. | unit-of-work.md |
| Test runner | pytest | `>=8` (dev group) | NFR-4.2 | requirements |
| Property-based testing | Hypothesis | `>=6.100` (U0 `testing` extra and dev group) | PBT-09: custom strategies, automatic shrinking, seed replay, pytest integration | NFR Q2, Q3 |
| Lint and format | Ruff | Pinned in the dev group | NFR-4.2. Rule sets `E`, `F`, `I`, `B`, `UP`, `S`. One config in the root `pyproject.toml`. | NFR Q4 |
| Type checking | mypy, strict, with `pydantic.mypy` | `>=1.11` (dev group) | Catches cross-unit contract mistakes before runtime. Applies to U0 first. | NFR Q4 |
| Vulnerability scan | pip-audit | Pinned in the dev group | SECURITY-10 | NFR Q5 |
| CI | GitHub Actions on pull requests: `actions/checkout` and `astral-sh/setup-uv`, pinned to release tags | | Runs lint, format, mypy, pytest (`HYPOTHESIS_PROFILE=ci`), and pip-audit. Other units' tests join as they merge. | NFR Q5 |

## Dependency layout
- **`coursefit-contracts` runtime dependencies**: `pydantic` only.
- **`coursefit-contracts[testing]` extra**: `hypothesis`, which brings in the `coursefit_contracts.testing` strategies.
- **Root dev dependency group** (`[dependency-groups] dev`): pytest, hypothesis, ruff, mypy, pip-audit. These are never part of the Lambda bundle.

## Rejected alternatives
- **Python 3.13 allowed** (NFR Q1 B): risks code that runs locally and fails on the Lambda 3.12 runtime.
- **Generators only in U0's tests** (Q2 B): U3 and U5 would each rewrite generators for course and plan models, and those copies would drift.
- **A fixed seed everywhere** (Q3 C): reproducible, but every run explores the same cases. The seed printing and replay blob from Q3 A give reproducibility without that cost.
- **No type checker** (Q4 B): faster to start, but cross-unit model misuse would only show up at runtime.
- **No CI until Dec 15** (Q5 B): five people merging in parallel for three days with no automatic checks.
