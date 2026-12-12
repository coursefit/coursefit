# U3 Schedule: Tech Stack Decisions

| Area | Choice | Why | Decision |
|---|---|---|---|
| Language and tooling | Python 3.12, uv workspace member `packages/coursefit-schedule`, ruff | Inherited from U0 | U0 NFR |
| Runtime dependencies | `coursefit-contracts` (workspace) and the standard library: `bisect` (sorted interval search), `zoneinfo` (America/New_York and daylight saving), `itertools` (combination products), `dataclasses` (frozen, slotted internal types), `decimal` (credits) | Small supply chain. All the interval logic needed is a few dozen lines. | Q3 |
| Internal value types | `@dataclass(frozen=True, slots=True)` | Fast and immutable. They're never serialized, so Pydantic validation isn't needed. | FD domain entities |
| Caching | Local to each call (dicts inside the function) | No shared state (NFR-U3-R2) | Q2 |
| Property testing | Hypothesis through `coursefit-contracts[testing]` in the root dev group; shared profiles | PBT-07 to PBT-09 | Q4 |
| Type checking | mypy strict, with the CI step extended to U3 | Catches contract misuse between units | Q5 |

## Rejected alternatives
- **Weekly-pattern comparison without expansion** (FD Q1 B): a second code path, and harder to test.
- **Module-level LRU caches** (Q2 B): shared state across requests.
- **`portion` or `intervaltree`** (Q3 B): more dependencies for little gain.
- **1,000 examples in CI** (Q4 B): slower CI without a clear benefit, given the oracle test.
