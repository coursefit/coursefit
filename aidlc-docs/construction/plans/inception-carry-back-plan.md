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
| 7 | **Selections store a snapshot of their combination.** U5 must detect roster changes to selected courses (U0 domain entities, U3 FD Q9) | `component-methods.md` (C3 `Plan`, C6); `services.md` (S4 selection flow) | **FR-6.4**: add a note on snapshots and roster changes. Possibly a new acceptance criterion on US-5.1. **Requirements and story part done 2026-12-14 in U5 FD (Q7)**: FR-6.4 note and US-5.1 criterion applied; `services.md` S4 updated. |
| 8 | **`list_section_options` returns at most 50 combinations plus the full count** (U3 FD Q8) | `component-methods.md` (C1 tool 7, C10) | **FR-6.2 and US-4.3 say "every feasible combination" / "lists all of them": conflict.** Needs a decision before carry-back (see below). |
| 9 | **TBA combinations are not feasible**; they are shown as TBA in section options (U3 FD Q3) | `components.md` (C6) | FR-5.2: consistent; FR-6.2 note |
| 10 | **U3 adds functions**: `feasible_options`, `allowed_credits`, `selection_conflicts`, and the exceptions `InfeasibleSelection`, `InvalidSelection`, `SelectionNotFound` (U3 domain entities) | `component-methods.md` (C6) | US-5.4 ("removing a selection that doesn't exist returns a clear message"): consistent |
| 11 | **`UpdateGoalInput` semantics**: a field left out is unchanged, null clears, and serialization omits fields that weren't sent (U0 code generation) | `component-methods.md` (C1 tool 3) | None |
| 12 | **At most 20 plans per client** (U1 FD Q12, BR-PL-2) | None (`component-methods.md` C3 already updated in U1 FD) | **FR-1.2**: add "A client can have at most 20 plans." **US-1.1**: add "Given a client with 20 plans, when the assistant starts another, then CourseFit asks the student to end one first and creates nothing." |
| 13 | **Failed logins are throttled per source address**: 20 in 5 minutes blocks the address for the rest of the window; the stored hash is kept only for that window (U1 FD Q7 and C1, BR-AF-1 to BR-AF-4) | None (`component-methods.md` C2 already updated in U1 FD) | **NFR-2.8**: add "Repeated failed authentications from one source address (20 in 5 minutes) are refused for the rest of that window. The stored address hash is kept only for that window." US-6.1: consistent, no change. |
| 14 | **Reads count as activity** (U1 FD Q11, BR-ACT-2) | None (`component-methods.md` C2 already updated in U1 FD) | **US-6.5**: change "Any activity resets the 30-day timer" to "Any tool call that names the plan, including reads, resets the 30-day timer." |
| 15 | **Deleted plans can remain in automated backups for up to 7 days** (U1 NFR Q15, U1-NFR-A2) | None | **FR-1.4**: add "Deleted sessions are no longer reachable at once, but can remain in encrypted automated backups for up to 7 days." **US-6.4**: add the same note under the criterion. |
| 16 | **Log lines carry a fixed event name, never a free-text message** (U1 FD BR-LOG-1 and BR-LOG-3; raised under Team Standing Rule 1 in U1 Code Generation; user decision B, 2026-12-12) | None | **NFR-2.7**: change "timestamp, request ID, level, and message" to "timestamp, request ID, level, and event name (a fixed identifier; no free-text message)". Stricter than the current wording; nothing depends on the old wording. No story change. |
| 17 | **Made during U3 Code Generation**: `FitResult.excluded_by`; `SelectionConflict` carries a `FitResult`; `feasible_options` ignores a course's own selection (meetings and credits), so section options work for switching (FD Q6); New York wall-clock comparison (BR-CAL-3); an explanation when nothing is blocked (BR-IF-7); `coursefit_schedule.testing` helpers | `component-methods.md` (C6) | None. Checked against requirements and stories under Rule 1: FR-6.2 and US-4.3 are helped by the switching behavior, and nothing else changes. |
| 18 | **U2 C5 (Aryan)**: no live lookups on the request path; failed subjects are carried forward and retried (FD Q6). `get_course` has no live fallback. New `linked_listings` and `snapshot_info`. `replace_snapshot(..., carry_forward_subjects)`. `refresh(term, *, deadline)`. Advisory-locked refresh. | `component-methods.md` (C5); `unit-of-work.md` (U2: "Live lookups on cache misses"); `docs/technical-environment.md` ("Live lookups") | **FR-7.3 changed 2026-12-13** (approved in C5 FD Q6). **US-7.4** criterion changed 2026-12-13 (approved) to match. |
| 19 | **U2 C5 NFR Design (Aryan)**: new U1 method `Database.copy_rows(table, columns, rows)` for the snapshot COPY (pending Saksham's confirmation; fallback: batched inserts); refresh schedule twice daily with Lambda retries off; per-instance roster cache | `component-methods.md` (C3/U1 `Database` interface, if accepted) | None |
| 20 | **U2 C5 Code Generation (Aryan)**: `search_classes` returns raw objects plus `parse_raw_class`; `replace_snapshot` keyword arguments (`skipped_classes`, `subject_count`, `deadline`); pluggable refresh lock; U1 `Database.copy_rows`, migration `0005`, and C5 log fields and metrics added to U1 | `component-methods.md` (C5; U1 `Database`) | None |
| 21 | **Subject codes are 2–8 letters** (was 2–6): the real SP27 list includes `UNILWYL` (7). Changed in U0 `Subject`, U0 strategies, the U1 `subject` log field, and C4's two patterns (decision A, 2026-12-14) | None in Inception docs (no length is stated there); U0 business-rules BR-CO-6 updated | None |

| 22 | **U4 Recommend**: C10 owns retrieval and ranking, while U5 shares the turn budget and saves after success. Shortlists exclude earlier selections, and section options still support switching. C10 uses the merged C4 and C5 interfaces. | C7–C10 in `component-methods.md` and S2/S3 in `services.md` were updated during U4 design and generation. | Approved **FR-5.9 / US-4.1** up-to-five wording is already applied. The existing #8 decision on **FR-6.2 / US-4.3** also applies to C10's 50-option view. |

## Open decision before carry-back
- **#8, FR-6.2 and US-4.3.** Either (A) amend FR-6.2 and US-4.3 to "up to 50, with the total count", or (B) remove the cap and return every feasible combination. The team decides with a letter plus a reason.

## Steps (run after U3 Code Generation)
- [ ] 1. Paste the assignment's carry-back prompt above
- [ ] 2. Decide the open item (#8)
- [ ] 3. For each row, propose the edit to the Inception document and show the requirements and stories impact (Team Standing Rule 1)
- [ ] 4. Apply the approved edits to `component-methods.md`, `components.md`, `services.md`, `requirements.md`, and `stories.md`
- [ ] 5. Check that every function name and signature in `component-methods.md` matches the code
- [ ] 6. Log the carry-back in `audit.md`
