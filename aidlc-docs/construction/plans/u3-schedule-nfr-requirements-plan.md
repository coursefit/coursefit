# U3 Schedule: NFR Requirements Plan

**Unit**: U3 Schedule (`packages/coursefit-schedule`)
**Owner**: Aryan Patel
**Depth**: Light, per `unit-of-work.md` (PBT-09). U3 is a pure library with no I/O, network, storage, or secrets, so availability, scalability, and security requirements apply only through its callers. Speed matters, because U3 runs inside the 60-second shortlist target (NFR-1.1).

## Inputs
- `aidlc-docs/construction/u3-schedule/functional-design/` (approved 2026-12-12)
- U0 NFR decisions (`aidlc-docs/construction/u0-contracts/nfr-requirements/`): Python 3.12, Hypothesis profiles, ruff, strict mypy, CI
- `requirements.md`: NFR-1.1, NFR-4.2, NFR-4.3, NFR-4.4

## Plan Steps
- [x] 1. Analyze the functional design for NFR impact
- [x] 2. Collect answers to the questions below
- [x] 3. Resolve any ambiguous answers
- [x] 4. Write `nfr-requirements.md`: performance targets, determinism, testability (PBT-03, 07, 08), maintainability
- [x] 5. Write `tech-stack-decisions.md`
- [x] 6. Check against PBT-08 and PBT-09, then present the completion message

## Already decided (inherited from U0, no question needed)
- Python `>=3.12,<3.13`; the uv workspace; one lock file
- Hypothesis is the property-testing framework, with the shared `dev` and `ci` profiles in the root `conftest.py` (PBT-08, PBT-09)
- Ruff with the workspace rules, and the existing CI workflow

---

# Questions

## Question 1
What speed targets should U3 meet? These are measured on a developer laptop, with a plan at the maximum allowed size (100 weekly blocks, 300 dated blocks, 20 constraints, 10 selections).

A) Checking feasibility and credits for **500 candidate courses** takes ≤ 1 second. `explain_infeasibility` over 500 candidates takes ≤ 5 seconds. One `apply_selection` takes ≤ 50 ms. Benchmark tests enforce these with generated courses shaped like the real roster, and leave most of the 60 seconds for model calls. (Recommended)

B) Looser limits: 3 seconds and 15 seconds

C) Other (please describe after [Answer]: tag below)

[Answer]: A: U3 runs inside every recommendation, so it must take a small, fixed share of the 60-second target and leave most of it for model calls; benchmark tests make the limits enforceable

## Question 2
How should U3 avoid repeating work, such as expanding the same section's meetings many times in one request?

A) Only within a call. `blocked_time` builds its index once, and `feasible_combinations` and `explain_infeasibility` keep local caches that disappear when the call returns. No module-level caches, so the "no global mutable state" rule holds and nothing leaks between students. (Recommended)

B) Module-level LRU caches keyed by the frozen section models, which are faster across calls but are shared state

C) Other (please describe after [Answer]: tag below)

[Answer]: A: per-call caches give the speed where it matters (one request) without shared state that could leak between students or go stale

## Question 3
What should U3 depend on?

A) Only `coursefit-contracts` and the Python standard library (`bisect`, `zoneinfo`, `itertools`, `dataclasses`). No third-party interval or scheduling libraries. Hypothesis comes from `coursefit-contracts[testing]` in the dev group. (Recommended; this keeps the supply chain small for SECURITY-10.)

B) Use an interval library such as `portion` or `intervaltree`

C) Other (please describe after [Answer]: tag below)

[Answer]: A: the interval logic is a few dozen lines of standard library code, so a third-party library would add supply-chain risk (SECURITY-10) for little gain

## Question 4
How should U3's property tests be budgeted?

A) Use the shared profiles (100 examples in `dev`, 300 in `ci`). The brute-force oracle test uses a "small course" generator (at most 3 sections per component), so it stays fast at full example counts. No per-test example reductions. (Recommended)

B) Raise U3's examples to 1,000 in `ci`, because it's the core logic, at the cost of a slower CI

C) Other (please describe after [Answer]: tag below)

[Answer]: A: the shared profiles already give reproducible runs, and a small-course generator keeps the brute-force oracle fast without cutting example counts

## Question 5
Should strict mypy cover U3 as well?

A) Yes. Extend the CI mypy step to `packages/coursefit-schedule` too, with the same strict settings as U0. (Recommended)

B) No. Run only ruff on U3.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: U4 and U5 call U3 with U0 types, so strict typing catches contract misuse before runtime, as it does for U0
