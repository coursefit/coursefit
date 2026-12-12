# coursefit-contracts (U0)

The shared data shapes every CourseFit unit codes against: IDs, the course hierarchy, busy time, planning state, and the inputs and outputs of the 12 MCP tools. These are Pydantic v2 models with no I/O.

The design is in `aidlc-docs/construction/u0-contracts/` (functional design and NFR requirements).

## Using it from another unit

Add the dependency to your unit's `pyproject.toml`:

```toml
[project]
dependencies = ["coursefit-contracts"]

[tool.uv.sources]
coursefit-contracts = { workspace = true }
```

```python
from coursefit_contracts import Course, Plan, SelectCourseInput, ToolError, TURN_RESULT_ADAPTER
from coursefit_contracts.fixtures import COURSES, COURSES_BY_ID, BUSY_PLAN, EMPTY_PLAN
```

For property tests, add `coursefit-contracts[testing]` to your dev dependencies and reuse the strategies:

```python
from hypothesis import given
from coursefit_contracts.testing import strategies as cs

@given(cs.plans(), cs.courses())
def test_something(plan, course): ...
```

## Rules every model follows
- **Frozen.** Collections are tuples. To change something, build a new object with `model.model_copy(update=...)`, then validate it again with `Model.model_validate(new.model_dump())`, because `model_copy` skips validation.
- **Unknown fields are rejected** (`extra="forbid"`), in inputs and in internal models alike.
- **Size and length limits** are on the models (SECURITY-05). For example, `say` messages are limited to 2,000 characters, and a plan to 100 weekly blocks, 300 dated blocks, 20 constraints, and 10 selections.
- **Credits** are `Decimal` multiples of 0.25, serialized as JSON numbers.
- **Times**: weekly and meeting times are naive America/New_York wall-clock times. A `DatedBlock` is stored as an aware datetime in New York time.
- **Busy blocks carry times only.** There is no field for titles, locations, attendees, or notes.

## Things to know
| Item | Detail |
|---|---|
| `CourseId` | `"<crseId>-<crseOfferNbr>"`, one per roster **listing**. Cross-listed listings have different IDs and are linked through `Course.cross_listings`. |
| `CombinationId` | The class numbers in ascending order, joined by `+`, for example `"90101+90103"`. Use `SectionCombination.build(...)` and `Course.check_combination(...)`. |
| Async and TBA sections | `Section.is_async` (async sections may still list meetings, and U3 ignores them) and `Meeting.time_tba` (no days or times; not schedulable). |
| Unions | `Constraint` and `TurnResult` are discriminated on `kind`. Use `CONSTRAINT_ADAPTER` and `TURN_RESULT_ADAPTER` to validate a lone value. |
| `UpdateGoalInput` | A field left out is unchanged, and a field sent as `null` is cleared. Read `provided_fields()`. Serialization keeps fields that were left out out of the output. |
| Errors | U6 maps any `ValidationError` to `ToolError(code="invalid_input")` with a generic message. Never forward Pydantic's message, because it can echo the input. |
| Time zones | `zoneinfo` needs the IANA time zone database. If the Lambda runtime lacks it, U6 adds `tzdata` to the bundle. |

## Fixtures
There are 13 fake SP27 courses, modeled on patterns in the real roster: `LECTURE_WITH_LAB`, `VARIABLE_CREDIT`, `HALF_CREDIT`, `QUARTER_CREDIT`, `ASYNC_ONLY`, `PARTIAL_TERM` (7W1), `CROSS_LISTED_INFO` and `CROSS_LISTED_CS`, `TBA_SECTION`, `BACK_TO_BACK_A` and `BACK_TO_BACK_B`, `ONE_MINUTE_OVERLAP`, and `MULTI_GROUP`. There are also 3 plans: `EMPTY_PLAN`, `BUSY_PLAN`, and `PLAN_WITH_SELECTION`.

## Changing the contracts
After U0 merges, a change needs a pull request reviewed by every owner it affects (`unit-of-work-dependency.md`). Add a test for any new rule and keep the JSON round-trip property passing.

## Commands
```bash
uv run pytest packages/coursefit-contracts            # dev profile: 100 examples per property
HYPOTHESIS_PROFILE=ci uv run pytest packages/coursefit-contracts   # 300 examples, replay blobs
uv run pytest --hypothesis-seed=<seed> ...            # replay a failing seed
uv run ruff check . && uv run ruff format --check . && uv run mypy packages/coursefit-contracts
```
