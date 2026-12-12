# Inception Carry-Back Plan

**Purpose**: Construction decisions in U0 Contracts and U3 Schedule changed things that the Inception documents still describe the old way. This plan carries those changes back so that the code matches the design documents (assignment Step 4).

**When**: after U3 Code Generation is complete, so every U3 interface change is included. Run it with **the carry-back prompt from the assignment** (paste it below before starting). Each change below is checked against `requirements.md` and `stories.md` first, per Team Standing Rule 1.

**Assignment carry-back prompt**: _(to be pasted here)_

## Decisions to carry back

| # | Decision (where made) | Inception documents to update | Requirements or stories impact |
|---|---|---|---|
| 1 | **`CourseId` is one per roster listing.** Cross-listed listings have different IDs and are linked through `cross_listings` (U0 FD Q1, revised after the Dec 12 roster check) | `component-methods.md` (C5 `resolve_cross_listing`, C10, tool I/O); `components.md` (C5) | FR-5.2 (joining cross-listings): check the wording. No story change expected. |
| 2 | **Credits are `Decimal` in quarter steps**, serialized as JSON numbers; `per_course_credit_limit` ≥ 0.25 (U0 FD Q6 and Q9, roster check) | `component-methods.md` (`start_plan`, `update_goal`, `select_course` take `int` credits today) | FR-2.5, FR-5.5, FR-5.6: check. US-5.3 uses whole numbers (no change needed). |
| 3 | **Async sections can still list meetings**, which are ignored (U0 BR-CO-7, U3 BR-EX-4) | `components.md` (C5 mapping, C6) | FR-5.4: consistent; possibly add a clarifying note |
| 4 | **SP27 break dates**: Feb 13–16 and Mar 27 – Apr 4, 2027; class meetings skip them, busy blocks don't (U3 FD Q2) | `components.md` (C6 responsibilities) | **FR-5.3** ("meetings apply only on the dates they occur"): add the break rule |
| 5 | **`blocked_time(plan, calendar)` has no course lookup** (U3 FD Q9) | `component-methods.md` (C6) | None |
| 6 | **`credit_fit` takes a `SectionGroup`**, because credits differ per enroll group (U3 domain entities) | `component-methods.md` (C6) | None |
| 7 | **Selections store a snapshot of their combination.** U5 must detect roster changes to selected courses (U0 domain entities, U3 FD Q9) | `component-methods.md` (C3 `Plan`, C6); `services.md` (S4 selection flow) | **FR-6.4**: add a note on snapshots and roster changes. Possibly a new acceptance criterion on US-5.1. |
| 8 | **`list_section_options` returns at most 50 combinations plus the full count** (U3 FD Q8) | `component-methods.md` (C1 tool 7, C10) | **FR-6.2 and US-4.3 say "every feasible combination" / "lists all of them": conflict.** Needs a decision before carry-back (see below). |
| 9 | **TBA combinations are not feasible**; they are shown as TBA in section options (U3 FD Q3) | `components.md` (C6) | FR-5.2: consistent; FR-6.2 note |
| 10 | **U3 adds functions**: `feasible_options`, `allowed_credits`, `selection_conflicts`, and the exceptions `InfeasibleSelection`, `InvalidSelection`, `SelectionNotFound` (U3 domain entities) | `component-methods.md` (C6) | US-5.4 ("removing a selection that doesn't exist returns a clear message"): consistent |
| 12 | **Made during U3 Code Generation**: `FitResult.excluded_by`; `SelectionConflict` carries a `FitResult`; `feasible_options` ignores a course's own selection (meetings and credits), so section options work for switching (FD Q6); New York wall-clock comparison (BR-CAL-3); an explanation when nothing is blocked (BR-IF-7); `coursefit_schedule.testing` helpers | `component-methods.md` (C6) | None. Checked against requirements and stories under Rule 1: FR-6.2 and US-4.3 are helped by the switching behavior, and nothing else changes. |
| 11 | **`UpdateGoalInput` semantics**: a field left out is unchanged, null clears, and serialization omits fields that weren't sent (U0 code generation) | `component-methods.md` (C1 tool 3) | None |

## Open decision before carry-back
- **#8, FR-6.2 and US-4.3.** Either (A) amend FR-6.2 and US-4.3 to "up to 50, with the total count", or (B) remove the cap and return every feasible combination. The team decides with a letter plus a reason.

## Steps (run after U3 Code Generation)
- [ ] 1. Paste the assignment's carry-back prompt above
- [ ] 2. Decide the open item (#8)
- [ ] 3. For each row, propose the edit to the Inception document and show the requirements and stories impact (Team Standing Rule 1)
- [ ] 4. Apply the approved edits to `component-methods.md`, `components.md`, `services.md`, `requirements.md`, and `stories.md`
- [ ] 5. Check that every function name and signature in `component-methods.md` matches the code
- [ ] 6. Log the carry-back in `audit.md`
