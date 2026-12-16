# CourseFit Planning (U5)

U5 holds the four planning services that the MCP tools (U6) and the benchmark (U8) call:

| Service | Methods | Model calls |
|---|---|---|
| `PlanService` (S1) | `start_plan`, `update_goal`, `set_busy_blocks`, `list_plans`, `get_plan`, `end_plan` | none |
| `ConversationService` (S2) | `say` | interpret; then follow_up, or expand_terms and rank |
| `RecommendationService` (S3) | `get_recommendations`, `list_section_options` | expand_terms and rank (none for section options) |
| `SelectionService` (S4) | `select_course`, `remove_course` | expand_terms and rank, skipped when the credit target is met |

Every method takes the caller's `client_id` and returns U0 types. U5 has no fit, eligibility or ranking logic of its own. It orders the calls to U1–U4 and decides what is saved and what the student sees. The design is in `aidlc-docs/construction/u5-planning/`.

## Wiring for U6

```python
import time

from coursefit_planning import PlanningInputError, PlanningServices

# Once per Lambda instance, after U1's platform is ready:
services = PlanningServices.build(plans, roster, catalog, gateway)

# In each model-backed tool (say, get_recommendations, select_course, remove_course):
deadline = time.monotonic() + 55  # taken when the tool call starts (U6 NFR-R Q2)
turn = await services.conversation.say(client_id, say_input, deadline=deadline)

# Once, with U1's error registry:
register_error(PlanningInputError, ErrorCode.INVALID_INPUT, lambda e: e.public_message)
```

- **Deadline.** U5 gives U4 a model deadline 3 s earlier than yours (`SAVE_RESERVE`), so the save and the reply always fit. U6 uses 55 s so the reply arrives before a 60 s host cut-off (U6 NFR Requirements Q2). Keep the MCP Lambda's timeout above 60 s (U6 uses 75 s, U6 Code Generation Q1).
- **Errors.**
  - U5 raises only `PlanningInputError` subclasses: `RequirementNotSupported`, `GoalBelowSelections` and `BusyBlocksOutsideTerm`. Their `public_message` is at most 300 characters and never contains student text.
  - These pass through with their existing mappings:
    - U1: `NotFound`, `PlanLimitReached`, `VersionConflict`
    - U3: `InvalidSelection`, `InfeasibleSelection`, `SelectionNotFound`
    - U4: `ModelUnavailable`
- **Ownership.** U5 loads every plan with `plans.get(client_id, plan_id)`, so another client's plan is `NotFound` even if a tool forgets `require_plan_owner`.
- **Saving.**
  - One load and one save per request, with no transaction held during model calls. Nothing is saved on any error.
  - `select_course` and `remove_course` save before the shortlist refresh. A model outage then returns an `ack` and keeps the selection.
  - A `VersionConflict` is never retried.
- **Logging.** U5 writes no logs or metrics. U6's error boundary, U1 and U4 already record what's needed.
- **`list_requirements`** doesn't touch a plan; call `catalog.list_supported` directly.

## Use from U8

```python
services = PlanningServices.build(plans, roster, catalog, fallback_disabled_gateway)
turn = await services.conversation.say(client_id, say_input, deadline=time.monotonic() + 60)
```

U8 controls time only through the deadline it passes.

## Tests

From the repository root:

```bash
uv sync --locked --all-packages
uv run pytest packages/coursefit-planning
HYPOTHESIS_PROFILE=ci CI=1 uv run pytest packages/coursefit-planning
```

- Database tests (marked `db`) start a disposable PostgreSQL 17 with Docker. Without Docker they're skipped locally, and they fail in CI.
- All model calls use `FakeModelGateway`, so no credentials are needed.
- The speed test uses `COURSEFIT_PERF_FACTOR` (2 in CI).
