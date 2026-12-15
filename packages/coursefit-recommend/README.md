# CourseFit Recommend (U4)

U4 retrieves Cornell courses with BM25, interprets planning requests, and ranks courses that pass the catalog, schedule, and credit checks. U5 owns saving the plan. U6 supplies the HTTP client, secrets, and the MCP error boundary.

## Local tests

From the repository root:

```bash
uv sync --locked --all-packages
uv run pytest packages/coursefit-recommend
HYPOTHESIS_PROFILE=ci uv run pytest packages/coursefit-recommend
```

The U4 tests run with synthetic courses, verified catalog data from the repo, and mocked OpenRouter requests. They require no credentials, database, or live roster refresh.

## U5 integration

```python
from time import monotonic

from coursefit_recommend import (
    InterviewEngine, OpenRouterGateway, Recommender, Stop, TurnBudget, record_question,
)

gateway = OpenRouterGateway(
    http_client, api_key=openrouter_key, primary_model=primary_model,
    fallback_model=fallback_model,
)
interview = InterviewEngine(gateway)
recommender = Recommender(roster_repository, verified_catalog, gateway)

budget = TurnBudget(deadline=monotonic() + 60)
shown_keys = await recommender.assumption_keys(plan)  # no model call
turn = await interview.interpret(plan, message, budget=budget, assumption_keys=shown_keys)
updated = interview.apply(plan, turn)
next_step = await interview.decide_next(updated, budget=budget, interpretation=turn)
if isinstance(next_step, Stop):
    result = await recommender.recommend(updated, budget=budget)
    # Add turn.notes to the user-visible response, within the U0 output bounds.
else:
    updated = record_question(updated, next_step)
    # Return the question and its reason using the U0 QuestionTurn contract.
# Save updated after the turn succeeds, using the original plan version.
```

Use the caller's existing request deadline in production. `Recommender.assumption_keys(plan)` returns the overridable assumption keys of the plan's eligible courses (distinct, at most 50) without a model call. Pass them to `interpret` so the student can override an assumption they were shown. A verified rule is supplied by `FileRuleCatalog` and roster courses by U2's repository. `section_options` returns U3's feasible combinations and the full count.

For offline integration, inject `InMemoryRosterRepository` and `FakeModelGateway`. The test gateway accepts ordered `(task, structured_response_or_error)` pairs and exposes the calls made. The live gateway accepts a caller-owned, TLS-verifying `httpx.AsyncClient` and a key obtained from [OpenRouter](https://openrouter.ai/keys). Supply model IDs from `COURSEFIT_MODEL` and `COURSEFIT_FALLBACK_MODEL`. Select models that support [structured outputs](https://openrouter.ai/docs/guides/features/structured-outputs). The gateway sends providers a simplified schema (`provider_schema`): the same structure with every field required and without length, count, pattern, format or range limits, because providers reject the full `Interpretation` schema as too complex. Every reply is still validated against the full Pydantic model, so the limits are enforced locally. For U8 comparisons, disable fallback at construction and use the optional `on_attempt` observer for usage metadata. Keep missing costs distinct from zero.

Map `ModelUnavailable` to U0's `model_unavailable` and do not save proposed plan changes if it is raised. Treat `UnsupportedRequirement` according to U5's unsupported-rule handling. Keep student text, raw responses, and keys out of logs.
