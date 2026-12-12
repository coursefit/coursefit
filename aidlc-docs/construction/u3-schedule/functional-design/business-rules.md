# U3 Schedule: Business Rules

All functions are pure and deterministic. They do no I/O, use no clock, and depend on no randomness or global mutable state. Inputs are frozen U0 models, and outputs are new values.

## Calendar and time
- **BR-CAL-1**: All local times are America/New_York. An occurrence on a local date at a local time becomes an aware datetime with `zoneinfo`, so the March 14, 2027 daylight-saving change is handled per date. A 10:00 meeting is 10:00 local time on both sides of the change.
- **BR-CAL-2**: `SP27_CALENDAR.no_class_dates` holds every date of the two Spring 2027 breaks, weekends included (some sections meet on weekends) (Q2). The dates were **verified on 2026-12-12** against the Cornell Registrar's [Academic Calendar 2026-2027](https://registrar.cornell.edu/calendars-exams/academic-calendar):
  - "Feb 13 – Feb 16 … February Break/No classes": 2027-02-13 to 2027-02-16 (Sat–Tue)
  - "Mar 27 – Apr 4 … Spring Break/No classes": 2027-03-27 to 2027-04-04 (Sat–Sun)

  The other Spring 2027 no-class days fall outside the meeting dates: the Martin Luther King Jr. holiday (Jan 18) is before instruction begins on Jan 25, and Memorial Day (May 31) is after the term ends on May 22. The URL goes in a code comment.
- **BR-CAL-3**: Every U3 interval uses the single America/New_York zone object, so comparisons are on **New York wall-clock time**. That equals comparing instants everywhere in the term except inside the 02:00–03:00 spring-forward gap on 2027-03-14, where wall-clock comparison keeps intervals well-formed (comparing instants there would make a 02:15–03:15 block zero-length). *(Changed during Code Generation, Team Standing Rule 2.)*

## Expansion (Q1)
- **BR-EX-1 (weekly busy blocks)**: A weekly block occurs on every date with its weekday from `from_date` (or the term's first day) through `until_date` (or the term's last day), clipped to the term window. Busy blocks **ignore** `no_class_dates`, because work and other commitments continue through breaks.
- **BR-EX-2 (dated blocks)**: Each dated block is one interval, exactly as given.
- **BR-EX-3 (class meetings)**: A meeting occurs on every date with one of its `days`, from its `start_date` through its `end_date`, **skipping** `no_class_dates`. Meeting dates, not section dates, set the range (the roster check showed meetings end on the last class day, and sections end at the session end).
- **BR-EX-4 (async)**: Sections with `is_async` set produce **no intervals**, even if they list meetings (FR-5.4, U0 BR-CO-7). They never conflict.
- **BR-EX-5 (TBA)**: A `time_tba` meeting produces no intervals. Any combination that contains it is **not feasible** (Q3, FR-5.2). It is still listed by `enumerate_combinations` and can be shown as TBA.
- **BR-EX-6 (selections)**: The meetings of each selected combination, taken from the snapshot stored on the selection, are expanded by BR-EX-3 to BR-EX-5 and block time for every other candidate (FR-5.3). When a course is being reselected, its own current selection is ignored (`ignore_course`). `feasible_options` does this automatically for a course that is already selected, so a student can list other sections to switch to (FD Q6), and it adds that selection's credits back to the remaining credits. *(Added during Code Generation, Team Standing Rule 2.)*
- **BR-EX-7 (`blocked_time` constraints)**: A `blocked_time` constraint expands like a weekly busy block on each of its days across the whole term (BR-EX-1).

## Overlap
- **BR-OV-1**: Two intervals overlap only if `a.start < b.end` and `b.start < a.end`. Ends are exclusive, so a meeting ending at 15:00 and a block starting at 15:00 don't conflict, while a one-minute overlap does (US-4.1, NFR-4.4).
- **BR-OV-2**: Overlap is symmetric, and an interval always overlaps itself.

## Constraints (FR-3.5, FR-3.6)
- **BR-CN-1 (`no_class_before`)**: An occurrence on a constrained day (every day if `days` is empty) whose **local start** is earlier than `time` conflicts.
- **BR-CN-2 (`no_class_after`)**: An occurrence on a constrained day whose **local end** is later than `time` conflicts.
- **BR-CN-3 (`exclude_course`)**: The excluded course has no feasible combination, and explanations name the constraint as the source.
- **BR-CN-4 (existing selections, Q4)**: Constraints and busy blocks filter **new candidates**. A selection that conflicts with the current busy time or constraints is **kept** and reported by `selection_conflicts`. U3 never removes or changes a selection on its own.

## Combinations (Q8, U0 BR-CO-10)
- **BR-CB-1**: A combination is one section for each required component of a single group. Sections of optional components are not part of it.
- **BR-CB-2 (pruning)**: Before forming combinations, a section that conflicts on its own (busy time, time-window rules, selections) or is TBA is dropped. This is safe: a section that conflicts alone conflicts in every combination it is part of.
- **BR-CB-3 (internal overlap)**: A combination whose own sections overlap each other, for example a lab at the same time as its lecture, is not feasible.
- **BR-CB-4 (order)**: Feasible combinations are sorted by the earliest weekly start of their first meeting (weekday, then local start time), then by class numbers. Async-only combinations go last. The same input always gives the same order.
- **BR-CB-5 (cap)**: `feasible_combinations(limit=...)` returns at most `limit` combinations, and `total` is always the full count. U4 uses `total - 1` for "N other feasible combinations". `list_section_options` uses a limit of 50.

## Credits (FR-5.5, FR-5.6; Q5)
- **BR-CR-1 (allowed values)**: The allowed values are the whole numbers from `ceil(credits_min)` to `floor(credits_max)`, plus `credits_min` and `credits_max` themselves. For example, 1–4 allows 1, 2, 3, and 4; 0.5–1 allows 0.5 and 1; 1.5 allows only 1.5.
- **BR-CR-2 (remaining)**: `remaining = max(0, target_credits − sum of selected credits)`.
- **BR-CR-3 (fit)**: `cap = min(remaining, per_course_credit_limit)`, ignoring a null limit. A group fits if some allowed value is ≤ `cap`. `assumed_credits` is the largest such value, and the result states it (FR-5.6, US-5.3).
- **BR-CR-4**: Feasibility combines time and credits. A combination counts only if its group fits by BR-CR-3.

## Selections (FR-6.4; US-5.2, US-5.3, US-5.4; Q6)
- **BR-SL-1 (validation)**: The combination ID must name a valid combination of the course (U0 `Course.check_combination`). Otherwise `InvalidSelection`.
- **BR-SL-2 (credits)**: If the credits are null and the group's credits are fixed, the fixed value is used. If they are null and the credits vary, that is `InvalidSelection`. Given credits must be an allowed value (BR-CR-1), at most the per-course limit, and at most `remaining` plus the credits of the course's current selection, if any. Otherwise `InvalidSelection`.
- **BR-SL-3 (fit)**: The combination must pass `check_combination` against `blocked_time(plan, ignore_course=course.id)`, with no conflicts, no TBA, no internal overlap, and the course not excluded. Otherwise `InfeasibleSelection` with the conflicts.
- **BR-SL-4 (idempotent)**: If the course is already selected with the same combination ID and the same credits, the plan is returned unchanged and equal to the input (US-5.2).
- **BR-SL-5 (replace)**: If the course is already selected with a different combination or credit value, the selection is replaced **in place**, keeping its position, after BR-SL-1 to BR-SL-3 (Q6).
- **BR-SL-6 (limit)**: A new course beyond 10 selections is `InvalidSelection` (U0 limit).
- **BR-SL-7 (remove)**: `remove_selection` returns the plan without that course's selection, freeing its credits and meetings (US-5.4). A course that isn't selected raises `SelectionNotFound`, and nothing changes.
- **BR-SL-8**: U3 never changes `version`, `last_activity`, or any field other than `selections`. U1 and U5 own those.
- **BR-SL-9 (snapshots, Q9)**: The selection stores the combination as it was when selected. If the roster later changes that course's times, U3 keeps using the snapshot. **U5 must compare the snapshot with the current roster and tell the student** (recorded for U5).

## Infeasibility explanation (FR-6.3, US-4.6; Q7)
- **BR-IF-1**: The candidates are the courses U4 retrieved after the requirement filter. The sources considered are each weekly-block group (blocks with the same start, end, and date range on different days are grouped), all dated blocks as one group, each constraint, all existing selections as one group, and the credit limits.
- **BR-IF-2**: For each source, count the candidates that are blocked now and would have at least one feasible option if **only that source** were removed. Candidates that already fit are not counted. *(Clarified during Code Generation.)* Report the sources with a count above zero, highest count first, ties in source order, at most 5.
- **BR-IF-3**: If no single relaxation opens any course, report the sources that block the most candidates, with `affected_course_count`, and a description saying that no single change is enough.
- **BR-IF-4**: If there are no candidates at all, report one `requirement` source: "no SP27 course matches the requirement and search".
- **BR-IF-5**: Never relax anything automatically. The result always has at least one `BlockingConstraint` (U0 `ConflictTurn` needs at least 1).
- **BR-IF-7**: If none of the candidates is actually blocked (the caller asked anyway), return one `requirement` item saying some matching courses already fit, with a count of 0. *(Added during Code Generation after a property test found the gap, Team Standing Rule 2.)*
- **BR-IF-6**: Descriptions use times and days only, for example "Every matching course meets during your Tue/Thu 13:00–17:00 block". Busy blocks carry no event details (U0).
