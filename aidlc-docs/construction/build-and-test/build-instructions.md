# Build Instructions

## Prerequisites
- **Build tool**: uv (CI pins 0.11.32; this run used local uv 0.10.0) and Python 3.12.
- **Dependencies**: all pinned in `uv.lock` (uv workspace: 6 packages, 3 apps).
- **Docker**: needed only for the `db` tests (testcontainers `postgres:17`).
- **Environment variables**: none for build. Tests use `HYPOTHESIS_PROFILE=ci`. `COURSEFIT_PERF_FACTOR` scales the speed targets: 1 on a laptop, 3 on CI runners.
- **No AWS credentials** are needed or used. No test calls AWS or `catalog.cornell.edu`.

## Build steps (same as the CI `lint-and-typecheck` and `security` jobs)
```bash
uv sync --locked --all-packages
uv run ruff check .
uv run ruff format --check .
uv run mypy packages/coursefit-contracts packages/coursefit-platform packages/coursefit-cornell \
  packages/coursefit-schedule packages/coursefit-recommend packages/coursefit-planning \
  apps/admin-cli apps/benchmark apps/mcp-server
uv run coursefit-admin catalog check rules/2026-27.yaml
uv run pip-audit --skip-editable
```

## Results on master `4bd921e` (2026-12-16)
| Step | Result |
|---|---|
| `uv sync --locked --all-packages` | OK (lock is current), 3.6 s |
| Ruff lint | All checks passed |
| Ruff format | 253 files already formatted |
| Strict mypy | No issues in 243 source files (+ `infra/coursefit_bootstrap.py`: no issues) |
| `catalog check rules/2026-27.yaml` | `ok` (business-minor 3 verified / 3 unverified; is-ba 3 verified / 26 unverified) |
| `pip-audit --skip-editable` | No known vulnerabilities |

**Artifacts**: the workspace virtualenv (`.venv`) and the `coursefit-admin` console script. The deployable container image was built and deployed in U6 (release digest `sha256:6bd8937a…8ce3d`). It was not rebuilt here.

## Troubleshooting
- **`--locked` fails**: `uv.lock` is out of date with a `pyproject.toml`. Run `uv lock`, review the diff, and commit it.
- **mypy errors after a dependency bump**: rerun with `--no-incremental` to rule out a stale cache.
