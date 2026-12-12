# U3 Schedule: Functional Design Plan

**Unit**: U3 Schedule (`packages/coursefit-schedule`, import name `coursefit_schedule`), component C6 Scheduling Engine
**Owner**: Aryan Patel
**Depends on**: U0 only (PR #4, in review). This branch is stacked on `u0-contracts`.
**Consumers**: U4 Recommend (feasibility, `credit_fit`), U5 Planning (`apply_selection`, `remove_selection`, `explain_infeasibility`), U2 C5 Roster Data (none at runtime).
**Depth**: Standard. U3 is pure logic with no I/O, and it is the main target of the property-based tests (PBT-03, PBT-07, PBT-08).

## Inputs
- `aidlc-docs/inception/application-design/unit-of-work.md` (U3) and `component-methods.md` (C6 signatures)
- Stories where U3 is primary: US-2.2, US-4.1, US-4.3, US-4.6, US-5.2, US-5.3, US-5.4 (`unit-of-work-story-map.md`)
- `requirements.md`: FR-3.1 to FR-3.6, FR-5.2 to FR-5.6, FR-6.2 to FR-6.4, NFR-4.3, NFR-4.4
- U0 design and code: `aidlc-docs/construction/u0-contracts/`, `packages/coursefit-contracts/`
- Demo scenarios S1, S2, S3, S5, S6, S9

## Plan Steps
- [x] 1. Analyze the unit context (definition, stories, C6 signatures, U0 models, roster check findings)
- [x] 2. Collect answers to the questions below
- [x] 3. Resolve any ambiguous answers
- [x] 4. Write `domain-entities.md`: `Interval`, `BlockedTime`, `FitResult`, `Conflict`, `CreditFit`, `DateRange`, and the U3 exceptions
- [x] 5. Write `business-rules.md`: expansion, overlap, time zone and daylight-saving handling, async and TBA handling, constraint semantics, combination rules, credit arithmetic, selection rules
- [x] 6. Write `business-logic-model.md`: each C6 function's algorithm, the infeasibility explanation, the testable properties (PBT-01 analysis; PBT-03 invariants), and the required example cases (NFR-4.4)
- [x] 7. Check against PBT-01 and PBT-03, then present the completion message

Frontend components: N/A.

---

# Questions

## Question 1
How should conflicts be checked? Busy blocks and class meetings are weekly patterns with date ranges, plus one-off dated blocks.

A) Expand everything into real dated intervals over the term, in America/New_York, and compare instants with exclusive ends. This is exact across partial-term dates and the March daylight-saving change, and it matches the `expand_busy` and `expand_meetings` signatures. The busy side is expanded once per plan into a sorted index, and each section's meetings once per check. (Recommended)

B) Compare weekly patterns directly (same weekday, overlapping times, overlapping date ranges) and expand only dated blocks. This is faster, but it adds a second code path for dated blocks and is harder to test.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
Should class meetings skip academic breaks? The roster gives a meeting's first and last date but not the break days, such as February break and spring break. Without break dates, a one-off busy block during spring break, such as a trip, would wrongly conflict with every weekly class.

A) Yes. U3 holds a small SP27 table of no-class dates, verified against Cornell's published 2026–27 academic calendar before coding. Class meetings are not generated on those dates. Weekly busy blocks still apply, because work doesn't stop for break. (Recommended)

B) No. Expand meetings on every matching weekday between the first and last dates, and accept false conflicts during breaks.

C) Other (please describe after [Answer]: tag below)

[Answer]: A (break dates verified 2026-12-12 against https://registrar.cornell.edu/calendars-exams/academic-calendar: February break Feb 13-16, spring break Mar 27-Apr 4, 2027)

## Question 3
How should a combination with a TBA meeting (`time_tba`) be treated? The real roster has 212 such meetings in five subjects, mostly independent study, research, and project sections.

A) It can't be verified, so it is **not feasible**. It never appears in a shortlist, and `explain_infeasibility` can say "time not yet scheduled". It still appears in `list_section_options`, marked as TBA. (Recommended; this matches FR-5.2's caution.)

B) It counts as fitting, with an assumption on the result such as "time to be arranged; not checked"

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
What happens when a new constraint conflicts with a course the student already selected?

A) Constraints filter **new candidates** only. A selected course that now conflicts is kept and reported in the result as a conflict with that selection. It is never dropped silently, and the student decides whether to remove it. (Recommended)

B) Reject the constraint until the conflicting selection is removed

C) Remove the conflicting selection automatically

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5
Which credit values does a variable-credit course allow? The roster gives only a minimum and a maximum, for example 1–4.

A) Whole numbers from the minimum to the maximum, plus the minimum and maximum themselves if they are fractional. A 1–4 course allows 1, 2, 3, or 4. A 0.5–1 course allows 0.5 or 1. (Recommended)

B) Any 0.25 step between the minimum and maximum

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
What should `apply_selection` do when the course is already selected with a **different** combination or credit value?

A) Treat it as a change. Replace the old selection, rechecking fit without the old selection's own meetings. Exactly the same combination and credits is a no-op (US-5.2). (Recommended)

B) Reject it. The student must remove the course first.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 7
How detailed should `explain_infeasibility` be when nothing fits (US-4.6)?

A) For each binding source, count how many candidate courses would fit if **only that source** were relaxed. The sources are each weekly busy block (with blocks at the same time on different days grouped, for example "Tue/Thu 13:00–17:00"), the dated blocks as a group, each constraint, existing selections, and the credit limits. Report the sources that unblock the most courses, at least one, with their counts. Never relax anything automatically. (Recommended)

B) Just count how many courses each source conflicts with, without trying single relaxations

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 8
How should combinations be enumerated, given that some courses are large? The roster has up to 23 sections per group, so lecture × discussion × lab can reach thousands of combinations.

A) First drop any section that conflicts on its own with the plan. Then take the product of the surviving sections per required component, and drop combinations whose own sections overlap each other. Feasible lists are returned in a deterministic order (earliest first meeting, then class numbers), with the **full count** always reported. `list_section_options` returns at most 50, and the count shows how many exist. (Recommended)

B) Enumerate every combination before filtering, with no cap

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 9
Should `blocked_time` take a course lookup, as `component-methods.md` shows (`blocked_time(plan, courses_by_id, term_window)`)?

A) No. Selections store a snapshot of their sections (a U0 decision), so `blocked_time(plan, term_window)` needs no lookup. A roster change then can't silently move a selected course's meetings, and U5 can compare the snapshot with the current roster separately. (Recommended; the signature change is recorded for U4 and U5.)

B) Keep the lookup, so selections always use the current roster times

C) Other (please describe after [Answer]: tag below)

[Answer]: A (trade-off recorded: if the roster changes a selected course's meeting times, U5 must detect the difference between the snapshot and the current roster and tell the student)
