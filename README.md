# CourseFit

Personalized Cornell course recommendations through the Model Context Protocol (MCP). An INFO 5940 AI Innovation Lab team project, final submission (December 16, 2026).

## Team

| Name | NetID |
| --- | --- |
| Saksham Diwan | sd966 |
| Uday Tyagi | ut25 |
| Aditya Mahesh Chandak | ac3354 |
| Sai Vamsi Allada | sa2492 |
| Aryan Patel | ap2568 |

**Development tools**: Claude Code and Codex with AI-DLC v1.0.1.

## Overview

### Problem and why LLMs

A Cornell student looking for a three-credit elective might know it needs to count toward their minor, fit around work, and cover something related to AI. Do they want to build models, study how people use them, or explore how institutions regulate them? Searching the Class Roster assumes the student already knows which terms and departments to try. CourseFit uses a **short, adaptive interview** to connect a student's interests, goals and constraints to courses they might otherwise miss.

An LLM can interpret an answer like *"I want to understand how a city decides whether to use facial recognition"*, turn plain-language constraints such as *"I work Fridays after noon"* into structured rules, find relevant courses across departments when titles use different words, and explain its ranking. Deterministic code still does what must be exactly right: schedule conflicts, credits and requirement rules.

### How the LLM is integrated (as built)

CourseFit is an **MCP server** that the student's own AI assistant connects to. The assistant passes along the student's messages and, optionally, busy times from their calendar. CourseFit owns the interview and the recommendations, through 12 tools: `start_plan`, `list_plans`, `get_plan`, `end_plan`, `update_goal`, `set_busy_blocks`, `list_requirements`, `say`, `get_recommendations`, `list_section_options`, `select_course` and `remove_course`.

- **Model access.** All inference goes through **OpenRouter**. The demo model is **`google/gemini-3.1-flash-lite`**, chosen from our own benchmark. A failed call is retried once, then a fallback model is used if one is configured. The fallback is off by default and in the live deploy.
- **Interview (`say`).** The model interprets each student message into binding constraints, preferences and interests. It decides whether one more follow-up could change the shortlist, and it offers results after about four questions. Every reply is validated against a typed schema.
- **Retrieval and ranking.** The model expands interests into search terms. A BM25 search runs over the Spring 2027 roster, and the model reranks the top candidates and explains each one using the course description as evidence.
- **Guardrails.** Deterministic code (U3 Schedule, U2 Catalog Rules) checks every lecture, discussion and lab combination against busy blocks, constraints, credits and verified requirement rules. The model can only return verified course and section IDs. Busy blocks and client identity are never sent to the model.

### Final scope

- **Term and data:** Spring 2027 (`SP27`) from the Cornell Class Roster API, about 4,600 courses, refreshed daily. **Requirements:** 2026–27 catalog, with three team-verified categories each for the Information Science BA and the Business minor (`rules/2026-27.yaml`).
- **Results:** a five-course shortlist, each with a recommended feasible section set, the number of alternatives, any matched requirement, and the reasons behind its rank. Selecting a course updates remaining credits and refreshes the list. Prerequisites are shown but not enforced. Plans are saved per API key, and plans idle for 30 days are deleted.
- **Deployment:** hosted on **AWS Lambda** behind a Function URL, with private **PostgreSQL 17 on RDS**, plus a **local mode** for development. There is no web or React UI; students use their own MCP-capable assistant.
- **Verified:** a full end-to-end pass against the deployed AWS service on **Antigravity Desktop 2.41.1**. That covered native Bearer auth, 12-tool discovery, the full SP27 planning flow through selection and resume, two-user isolation and rejected keys. A live `say` turn took 2.82 s, against a 60 s target.
- **Benchmark (U8):** two models (`google/gemini-3.1-flash-lite`, `anthropic/claude-sonnet-4.6`) on scenarios S1, S2 and S7, with zero hard-constraint violations.
- **Build and Test:** 1,130 automated tests pass (unit, Hypothesis property, Postgres, performance, infrastructure). Strict mypy, Ruff and pip-audit are clean.
- **Outside scope:** degree audits from transcripts, full-semester optimization, multi-semester plans, semantic search, NetID sign-in and enrollment alerts.

### How we worked together

We ran one shared **AI-DLC** Inception workflow (requirements, user stories, application design, units of work) and approved each stage together. We then split construction into nine units, each with an owner who ran its own design and code stages:

| Unit | Owner |
|---|---|
| U0 Contracts, U3 Schedule, U2 Roster Data | Aryan Patel |
| U1 Platform, U2 Catalog Rules, U7 Admin CLI | Saksham Diwan |
| U4 Recommend | Sai Vamsi Allada |
| U5 Planning, U6 MCP tools and handler, U8 Benchmark | Uday Tyagi |
| U6 AWS infrastructure and deployment | Aditya Mahesh Chandak |

Each owner worked on a branch and merged through a reviewed GitHub pull request with CI (lint, types, tests, security scan, infrastructure checks). We met weekly and used WhatsApp in between. Every decision, with the reason for it, is logged in [`aidlc-docs/audit.md`](aidlc-docs/audit.md), and stage progress is in [`aidlc-docs/aidlc-state.md`](aidlc-docs/aidlc-state.md).

## How to run it

### Prerequisites

- [uv](https://docs.astral.sh/uv/) (CI uses 0.11.32) and **Python 3.12+**.
- **Docker**, for local Postgres and the database tests.
- An **OpenRouter API key**, for the model calls.

```sh
uv sync --locked --all-packages
```

### Get an OpenRouter key

1. Sign up at <https://openrouter.ai>, add a few dollars of credit, and create a key under **Keys**.
2. Put it in a `.env` file at the repo root. `.env` is already git-ignored, so **never commit it**:

   ```sh
   OPENROUTER_API_KEY=<your OpenRouter key>
   ```

3. CourseFit reads environment variables, not the file itself. Load the file into each shell you use:

   ```sh
   set -a; source .env; set +a
   ```

### Local mode

Local mode runs the same server on your laptop, bound to `127.0.0.1` only. Replace each `<…>` with your own value; local passwords can also go in `.env`.

```sh
# 1. Local Postgres 17 (loopback only)
docker run -d --name coursefit-db -e POSTGRES_PASSWORD=<admin-password> -e POSTGRES_DB=coursefit \
  -p 127.0.0.1:5432:5432 postgres:17

# 2. Roles and migrations (once)
export COURSEFIT_LOCAL_ADMIN_URL=postgresql://postgres:<admin-password>@127.0.0.1:5432/coursefit
export COURSEFIT_LOCAL_APP_PASSWORD=<app-password>
uv run coursefit-server init-local

# 3. Load the real Spring 2027 roster (about 3 minutes, 1 request per second to Cornell)
export COURSEFIT_DB_HOST=127.0.0.1 COURSEFIT_DB_USER=coursefit_app COURSEFIT_DB_PASSWORD=<app-password>
uv run coursefit-admin roster snapshot --term SP27

# 4. Issue a CourseFit API key for your assistant (printed once; store it safely)
uv run coursefit-admin keys issue --label my-laptop
# Also available: coursefit-admin keys list, coursefit-admin keys revoke --client <client-id>

# 5. Start the server
export COURSEFIT_LOCAL_DATABASE_URL=postgresql://coursefit_app:<app-password>@127.0.0.1:5432/coursefit
set -a; source .env; set +a                                  # OPENROUTER_API_KEY
uv run coursefit-server local --port 8000                    # serves http://127.0.0.1:8000/mcp
```

The model defaults to `google/gemini-3.1-flash-lite`. To change it, set `COURSEFIT_PRIMARY_MODEL`; to enable a fallback, set `COURSEFIT_FALLBACK_MODEL`. To check the catalog rule file, run `uv run coursefit-admin catalog check rules/2026-27.yaml`.

### Connect Claude Code or Claude Desktop

Both connect over HTTP, sending the CourseFit key from step 4 as a Bearer header.

**Claude Code:**

```sh
claude mcp add --transport http coursefit http://127.0.0.1:8000/mcp \
  --header "Authorization: Bearer <CourseFit API key>"
```

**Claude Desktop:** add a remote MCP server with URL `http://127.0.0.1:8000/mcp` and the header `Authorization: Bearer <CourseFit API key>`. The exact settings screen depends on your Desktop version.

For the deployed service, use the AWS Function URL followed by `/mcp`, with a key the operator issued. We verified the deployed service on Antigravity Desktop 2.41.1.

Then try: *"Use CourseFit to plan 9 credits for Spring 2027. I work Fridays after noon and I'm interested in data analysis."*

### AWS deploy (high level)

`infra/` holds two CloudFormation/SAM templates and one script, `infra/demo.sh`, which deploys three stacks in `us-east-1`:

- **`coursefit-demo-foundation`:** VPC with private subnets and one NAT gateway, encrypted RDS PostgreSQL 17, Secrets Manager, ECR, SNS alerts and a USD 25 budget.
- **`coursefit-demo-migration`:** the database migration Lambda.
- **`coursefit-demo-app`:** the MCP Lambda (Function URL), roster refresh and cleanup Lambdas on EventBridge schedules, the admin Lambda, 16 CloudWatch alarms, and an MFA-gated operator policy.

The operator flow, with AWS credentials for the target account and `COURSEFIT_ACCOUNT` set:

```sh
infra/demo.sh check            # cfn-lint, SAM validate, Trivy, infra tests
infra/demo.sh build release    # build the container image
infra/demo.sh controls         # cost and alert controls first (needs COURSEFIT_EMAIL; confirm the SNS email)
infra/demo.sh deploy           # provision network and RDS, migrate, deploy the app in staged mode
# load the SP27 roster and run private checks, then set COURSEFIT_SEED_VERIFIED=yes
infra/demo.sh activate         # open the Function URL and enable schedules
infra/demo.sh verify           # confirm the stacks and print the endpoint
infra/demo.sh pause            # close the URL and disable schedules
infra/demo.sh teardown         # preview only; deletion needs an explicit --delete-<account-id>
```

The OpenRouter key lives only in Secrets Manager. In AWS mode, operators issue keys with `coursefit-admin keys …` after setting `COURSEFIT_ADMIN_FUNCTION`. Details: [U6 infrastructure design](aidlc-docs/construction/u6-mcp-server/infrastructure-design/infrastructure-design.md) and [code summary](aidlc-docs/construction/u6-mcp-server/code/code-summary.md).

### Run the checks and tests

These are the same commands CI runs:

```sh
uv run ruff check . && uv run ruff format --check .
uv run mypy packages/coursefit-contracts packages/coursefit-platform packages/coursefit-cornell \
  packages/coursefit-schedule packages/coursefit-recommend packages/coursefit-planning \
  apps/admin-cli apps/benchmark apps/mcp-server
uv run pip-audit --skip-editable

HYPOTHESIS_PROFILE=ci uv run pytest -n auto -m "not db" -k "not performance"   # unit + property, parallel
HYPOTHESIS_PROFILE=ci uv run pytest -m db                                      # Postgres 17 via Docker
uv run pytest -m "not db" -k performance                                       # speed tests, serial
uv run pytest -q infra/tests                                                   # infrastructure, offline
```

No test calls AWS, OpenRouter or Cornell. Results are in the [Build and Test summary](aidlc-docs/construction/build-and-test/build-and-test-summary.md).

### Run the benchmark

The benchmark needs only `OPENROUTER_API_KEY`, with no database or AWS. It makes real model calls, so it costs a little money.

```sh
set -a; source .env; set +a
uv run coursefit-bench run                                          # defaults: two MVP models; S1, S2, S7
uv run coursefit-bench run --models google/gemini-3.1-flash-lite --scenarios S1 --max-cost 1.00
```

Reports go to `benchmark/results/` (git-ignored). The committed report used to choose the demo model is in `benchmark/results/2026-12-15T06-15-04Z/`.

## Repository guide

| Path | What it holds |
|---|---|
| `packages/` | U0 contracts, U1 platform, U2 Cornell data, U3 schedule, U4 recommend, U5 planning |
| `apps/mcp-server`, `apps/admin-cli`, `apps/benchmark` | U6 MCP server, U7 `coursefit-admin`, U8 `coursefit-bench` |
| `infra/` | AWS templates, Dockerfile, `demo.sh` |
| `rules/2026-27.yaml` | Verified catalog requirement rules |
| `benchmark/` | Roster snapshot, scenarios S1/S2/S7, committed benchmark report |
| `docs/` | [Vision](docs/vision.md) and [technical environment](docs/technical-environment.md), the AI-DLC input documents |
| `aidlc-docs/` | Every AI-DLC artifact: requirements, stories, designs, code summaries, Build and Test, audit log |
| `AGENTS.md`, `CLAUDE.md`, `.aidlc-rule-details/` | AI-DLC workflow configuration for Codex and Claude Code |
