# U0 Contracts: Business Rules

These are validation rules enforced inside the models. A violation raises a Pydantic `ValidationError`, and the tool layer (U6) maps it to `ToolError(code="invalid_input")` with a generic message (NFR-2.9). U0 has no I/O, so every rule is a pure check on the data.

## General rules (every model)
- **BR-GEN-1**: Every model is frozen. Collections are tuples. An update creates a new object (`model_copy(update=...)`) (Q11).
- **BR-GEN-2**: Every model uses `extra="forbid"`, so unknown fields are rejected everywhere (Q12).
- **BR-GEN-3**: Every string field has an explicit maximum length, and every collection field has an explicit maximum size (SECURITY-05; limits below).
- **BR-GEN-4**: Strings are rejected if they contain control characters other than newline and tab.
- **BR-GEN-5**: Every model round-trips through JSON unchanged: `Model.model_validate_json(m.model_dump_json()) == m` (PBT-02).

## Identifiers
- **BR-ID-1**: `ClientId`, `PlanId`, and `ConstraintId` must be valid UUIDs. New ones are generated as UUID4 (Q2).
- **BR-ID-2**: `CourseId` matches `^[0-9]{1,10}-[0-9]{1,3}$`, for example `364037-1` (Q1). It is unique per roster listing (confirmed for all 361 sampled classes) and is **not** shared across cross-listings.
- **BR-ID-3**: `ClassNumber` is an integer from 1 to 999999.
- **BR-ID-4**: `CombinationId` is the combination's class numbers in ascending order, without duplicates, joined by `+`. A `SectionCombination` is rejected if its `id` differs from `combination_id(its class numbers)` (Q3).
- **BR-ID-5**: `RequirementId` matches `^[a-z0-9][a-z0-9._-]{0,63}$`.
- **BR-ID-6**: Every ID string is at most 64 characters (Q9).

## Credits (Q6, Q9)
- **BR-CR-1**: `Credits` is a `Decimal` that is a multiple of 0.25 (`value * 4` is an integer), from 0 to 30. The roster check found 0.25, 0.5, and 1.5 credit courses. It serializes as a JSON number, so `4` stays `4` and `1.5` stays `1.5`, never a string.
- **BR-CR-2**: `Goal.target_credits` is from 1 to 30. `Goal.per_course_credit_limit` is from 0.25 to 12, or null.
- **BR-CR-3**: `SectionGroup.credits_min` ≤ `credits_max`.
- **BR-CR-4**: `Recommendation.credits_min` ≤ `assumed_credits` ≤ `credits_max`.
- **BR-CR-5**: The sum of selected credits can't be checked against the target in U0, because only U3 knows the rules. U0 checks only that each `Selection.credits` is a valid `Credits` value.

## Course structure (Q4, Q5)
- **BR-CO-1**: A `Course` has at least one group, and each group has at least one section. At most 100 groups per course (the roster check found up to 50) and 100 sections per group.
- **BR-CO-2**: Within a group, `required_components` is non-empty and unique, and every required component has at least one section.
- **BR-CO-3**: A section's `component` is one of the group's required or optional components.
- **BR-CO-4**: Class numbers are unique across the whole course.
- **BR-CO-5**: For a section, `start_date` ≤ `end_date`. For a meeting, `start_date` ≤ `end_date`, and both lie within the section's dates (true for every sampled meeting).
- **BR-CO-6**: `Component` matches `^[A-Z]{3}$`. `subject` matches `^[A-Z]{2,8}$` *(widened from 2–6 on 2026-12-14: the real SP27 subject list includes the 7-letter code `UNILWYL`; decision A in U2 C5 Code Generation)*. `catalog_number` matches `^[0-9]{4}[A-Z]?$`.
- **BR-CO-7 (async)**: If `is_async` is true, the section may have any number of meetings, including none, and U3 ignores them. If `is_async` is false, the section has at least one meeting. A section with a TBA time has a meeting with `time_tba` set to true.
- **BR-CO-8 (TBA)**: When `time_tba` is true, `start_time` and `end_time` are null. When it is false, both are set, `start_time` < `end_time`, and `days` is non-empty.
- **BR-CO-9**: `Meeting.days` and other weekday tuples are sorted Monday to Sunday and unique. Input in any order is sorted and duplicates are removed during validation, so the stored form is canonical.
- **BR-CO-10**: A `SectionCombination` has exactly one section for each required component of its group, all from that group. Its `sections` are sorted by class number.
- **BR-CO-11**: Text limits: title 300 characters, description 5,000, prerequisite and restriction text 2,000 each, at most 10 cross-listings, `session_code` 8 characters. The longest sampled title is 78 characters and the longest description 1,496.

## Busy time (Q9, Q10; FR-3.1, FR-3.3)
- **BR-BT-1**: For a `WeeklyBlock`, `start` < `end` (same day; exclusive end). If both `from_date` and `until_date` are set, `from_date` ≤ `until_date`.
- **BR-BT-2**: A `DatedBlock` with no offset is read as America/New_York. One with an offset is converted to America/New_York. The stored value is always aware, and `start` < `end`.
- **BR-BT-3**: Each `DatedBlock` lies within `SP27_WINDOW`, with 7 days of slack on each side.
- **BR-BT-4**: A `BusySet` has at most 100 weekly blocks and 300 dated blocks. An empty set is valid.
- **BR-BT-5**: Busy-time models have no text fields at all (NFR-2.1, FR-3.3).
- **BR-BT-6**: Validation does not merge, expand, or remove duplicate blocks. U3 does expansion, including across the March daylight-saving change.

## Planning state
- **BR-PL-1**: A `Plan` has at most 20 constraints and 10 selections. Selection `course_id`s are unique, and constraint IDs are unique.
- **BR-PL-2**: For a `blocked_time` constraint, `start` < `end` and `days` is non-empty. For `no_class_before` and `no_class_after`, an empty `days` tuple means every day.
- **BR-PL-3**: A constraint's `source_text` and `interpretation` are each 1–500 characters.
- **BR-PL-4**: `Plan.version` and `InterviewState.questions_asked` are at least 0. `created_at` and `last_activity` are timezone-aware (UTC), and `created_at` ≤ `last_activity`.
- **BR-PL-5**: `assumption_overrides` keys are unique. An assumption `key` matches `^[a-z][a-z0-9_]{0,63}$`.
- **BR-PL-6**: Interview text limits: question 500 characters, answer 2,000, at most 30 answers stored.

## Text cleanup (Q8)
- **BR-TX-1**: The free-text preference lists (`interests`, `learning_objectives`, `career_goals`) and `PreferenceItem.text` are cleaned as follows:
  1. Trim leading and trailing whitespace, and collapse runs of whitespace to one space.
  2. Reject an empty result.
  3. Remove duplicates by case-insensitive comparison (`casefold`), keeping the first occurrence and its original wording.

  Each item is at most 200 characters, and each list holds at most 20 items. Cleaning is idempotent: cleaning twice gives the same result as cleaning once.
- **BR-TX-2**: U0 does not map vocabulary (for example, "ML" to "machine learning"). That is U4's job.

## Tool inputs and outputs
- **BR-IN-1**: `SayInput.message` is 1–2,000 characters after trimming (Q9).
- **BR-IN-2**: `StartPlanInput.term` must be `"SP27"`, and `catalog_year` must be `"2026-27"` (FR-2.1).
- **BR-IN-3**: In `UpdateGoalInput`, a field that is left out is not changed, and a field sent as `null` is cleared. At least one goal field must be provided, and `target_credits` can't be cleared. U5 reads which fields were provided from `model_fields_set`.
- **BR-IN-4**: In `SelectCourseInput`, `credits` may be null. U3 then uses the group's credits if they are fixed. For a variable-credit course, null is an `invalid_input` error raised by U3, not by U0.
- **BR-OUT-1**: `ResultsTurn.recommendations` holds at most 5 items (FR-5.9). `ConflictTurn.blocking_constraints` holds at least 1.
- **BR-OUT-2**: `Recommendation` text limits: explanation 1,000 characters, at most 5 evidence quotes of up to 300 characters each, and at most 5 trade-offs of up to 300 characters each.
- **BR-OUT-3**: `ToolError.message` is at most 300 characters. It never contains stack traces or internal details (NFR-2.9). `ErrorCode` accepts only the 7 listed values.
- **BR-OUT-4**: `RequirementSummary.source_url` must be an `https` URL.

## Security mapping
| Rule | Enforced by |
|---|---|
| SECURITY-05: type checking | Pydantic strict types on every field |
| SECURITY-05: length and size bounds | BR-GEN-3, BR-ID-6, BR-CO-11, BR-BT-4, BR-PL-1, BR-PL-6, BR-TX-1, BR-IN-1, BR-OUT-2 |
| SECURITY-05: format allowlists | BR-ID-2 to BR-ID-5, BR-CO-6, BR-PL-5, BR-OUT-4 |
| SECURITY-05: sanitization | BR-GEN-4. Output escaping is the host's job, since MCP returns JSON, not HTML. |
| SECURITY-05: parameterized queries | N/A to U0 (no I/O). Owned by U1 and U2. |
| NFR-2.1 / FR-3.3: no event details | BR-BT-5 plus BR-GEN-2 |
