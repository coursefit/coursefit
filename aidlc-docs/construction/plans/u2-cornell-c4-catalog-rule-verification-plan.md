# U2 C4 Catalog Rules: Rule Verification Plan

**Reviewer**: Aryan Patel (GitHub `KilroyHere`). Saksham Diwan wrote the scraper, so he can't verify its output (FR-7.2; C4 Code Generation Question 1 A).
**Branch**: `u2-c4-rule-verification`, from master after PR #10, #11 and #12.
**Scope**: verify the six shortlisted rules in `rules/2026-27.yaml` (C4 `code/code-summary.md`, "Shortlist for the verification PR"). Add the BR-C4-LD-9 check.
**Edits allowed** (BR-C4-SC-8): `review`, `status`, `verification`, an unverified rule's `id`, and `source_heading`. No Interactive Technologies rule may be verified.

## Comparison with the published pages

The agent compared each rule with the browser-saved pages in `packages/coursefit-cornell/tests/fixtures/catalog/` (saved 2026-12-13), because catalog.cornell.edu blocks automated requests. **The reviewer checks each row against the live pages before approval.** *Done 2026-12-14: Aryan checked both live pages; every row and every quoted condition matched.*

| Rule | Courses and count in the file | Page | Match |
|---|---|---|---|
| `business-minor.financial-accounting` | AEM 2210, HADM 2230, NCC 5500; choose 1 | Core Requirements, Financial Accounting, "Select one of the following" (3 credits) | Yes |
| `business-minor.finance` | AEM 2241, AEM 5241, HADM 2250, NCC 5560; choose 1 | Core Requirements, Finance, "Select one of the following" | Yes |
| `business-minor.introduction-to-management` | AEM 1200, HADM 1810, ILRID 1700, NCC 5540; choose 1 | Core Requirements, Introduction to Management, "Select one of the following" | Yes |
| `is-ba.programming-courses` | CS 1110, CS 1112; choose 1 | Programming and Math Requirements, Programming Courses, "Choose one" | Yes |
| `is-ba.statistics-courses` | ENGRD 2700, STSCI 2200, STSCI 3110; choose 1 | Programming and Math Requirements, Statistics Courses, "Choose one" | Yes |
| `is-ba.behavioral-science-social-data-analytics` | CS 3780, CS 4740, INFO 3300, INFO 3720, INFO 3950, INFO 4100, INFO 4300, INFO 4350, INFO 4940; choose 1; INFO 4940 `advisor_approval` | Behavioral Science, "B. Social Data Analytics: Choose One Course"; footnote 1 on INFO 4940: "Specific topics approved by advisor." | Yes |

Footnotes and notes:
- **Business minor:** none in these three tables.
- **Programming Courses:** the AP/IB/CASE note is about exam credit, which CourseFit doesn't track. No condition.
- **Statistics Courses:** "AP credit is not accepted". No condition.
- **Social Data Analytics:** its only footnote is already mapped as `advisor_approval` on INFO 4940.

## Conditions stated only in prose

| Page text (where) | Applies to | Proposed condition |
|---|---|---|
| "A minimum of 12 unique credits (outside of major's core requirements) must be taken to complete any/all minors." (Business minor, Overview, Academic Policies) | The minor's core credits | `unique_credit` (Question 1) |
| "All courses must be taken for a letter grade." (Business minor, Overview, Grade Requirements) | All three Business rules | `letter_grade` (Question 2) |
| "Each course must be completed with a grade of C or better to count toward the minor." (same) | All three Business rules | `minimum_grade: C` (Question 2) |
| "All courses in the major must be taken for a letter grade." (IS BA, Overview, Grading) | All three IS BA rules | `letter_grade` (Question 2) |
| "Complete all courses for the IS major with a grade of C- or higher" (IS BA, Overview, Academic Standing) | All three IS BA rules | `minimum_grade: C-` (Question 2) |
| "A grade of C or higher in each of the completed courses used to declare the major." (IS BA, Overview, Grade & GPA Requirement) | Introductory Programming is always a declaring course; statistics is one only if chosen instead of calculus | `minimum_grade: C` on programming (Question 2) |
| "Counting courses for more than one requirement within the major is not permitted." (IS BA, Requirements) | Within the major only | None. The `unique_credit` statement is about counting toward another major or minor, so it would be misleading here. |
| "9 must be taken at Cornell University" (Business minor, Minor Requirements) | A total across the minor, not each course | None. `taken_at_cornell` is per course. |

## Questions

### Question 1: Where does `unique_credit` go in the Business minor?
The Overview tab's 12-unique-credits rule covers the minor's 12 core credits, which are the four core categories. The shortlist asks for it on Financial Accounting, which the S8 demo uses.

A) On all three verified Business rules (Financial Accounting, Finance, Introduction to Management). The page applies it to all core courses, and S8 still works.
B) On Financial Accounting only, as the shortlist suggests.
X) Other (describe after the [Answer]: tag below)

[Answer]: A: The Overview tab's 12-unique-credits rule applies to every core course in the minor, not just Financial Accounting. (User: "All three Business rules, with the 12-unique-credit qualification"; the basis quotes the 12 unique credits.)

### Question 2: Do grade conditions from the page prose go in too?
A) Yes, add them to all six rules.
   - Business: `letter_grade` and `minimum_grade: C`.
   - IS BA: `letter_grade`, plus `minimum_grade: C` on Programming (a declaring course) and `minimum_grade: C-` on Statistics and Social Data Analytics.
   - Students see these as reminders. They can't be overridden and never stop a course from counting.
B) No. Add only `unique_credit`, as the shortlist asks.
X) Other (describe after the [Answer]: tag below)

[Answer]: A: The page states letter-grade and minimum-grade rules for every course, and students should see them as reminders. (User: "Statistics also requires C if used to declare the major": Statistics gets minimum_grade C, with a basis noting C if used to declare, otherwise C-; Programming C; Social Data Analytics C-; Business C.)

### Question 3: Shorten any IDs before verifying?
IDs can't change once verified, because stored plans refer to them (BR-C4-ID-2).

A) Keep all six IDs as scraped. They're readable, the longest is 45 characters (the limit is 64), and nothing else has to change.
B) Shorten `is-ba.behavioral-science-social-data-analytics` to `is-ba.social-data-analytics`.
X) Other (describe after the [Answer]: tag below)

[Answer]: A: The scraped IDs are readable and under the length limit, and keeping them avoids extra changes.

## Steps
- [x] **Step 1**: Record the answers, each with a reason (Team Standing Rule 3).
- [x] **Step 2**: The reviewer checks the comparison table against the live pages.
- [x] **Step 3**: Edit `rules/2026-27.yaml`:
  - `review.conditions`, each with a `basis` of at most 120 characters;
  - `status: verified`;
  - `verification: {verified_by: KilroyHere, verified_on: <date>}`.
  
  Keep the writer's exact format (`test_file_is_canonical`).
- [x] **Step 4**: Add the BR-C4-LD-9 test to `test_catalog_rule_file.py`: each program has 2–3 verified rules.
- [x] **Step 5**: Verify with ruff, mypy, and the C4 tests plus the full suite. Also check that `FileRuleCatalog.from_file` lists the six rules and that a match on AEM 2210 carries the `unique_credit` assumption (S8).
- [x] **Step 6**: Rule 1 check against the requirements and stories. Update the C4 code summary and log in `audit.md`.
- [x] **Step 7**: Commit, push, and open the PR against master. Tag Saksham (the user approved the tag). CI must pass.
