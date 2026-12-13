# U2 Cornell (C4 Catalog Rules): NFR Requirements Clarification Questions

All seven answers in `u2-cornell-c4-catalog-nfr-requirements-plan.md` carry reasons and agree with each other. You asked me to check the Q7 log fields against U1's allow-list (`FIELD_VALIDATORS` in `packages/coursefit-platform/src/coursefit_platform/observability/logs.py`, and the LogEvent table in U1's `domain-entities.md`) and report any that are missing, without changing U1.

## Finding: Q7 fields against U1's allow-list

| Q7 needs | Proposed field | On the allow-list? | Without a change |
|---|---|---|---|
| Logger name | `component` = `coursefit.catalog` | Yes (filter adds it; matches `^[a-z][a-z0-9_.]{0,63}$`) | |
| Event names | `catalog_rules_loaded`, `catalog_rule_file_invalid` | Yes (any snake_case `event`) | |
| Verified count | `verified_count` | **No** | Dropped; name appears in `dropped_fields` |
| Unverified count | `unverified_count` | **No** | Dropped |
| Removed count | `removed_count` | **No** | Dropped |
| File hash | `rules_sha256` | **No** | Dropped |
| Error: rule ID | `requirement_id` | **No** | Dropped |
| Error: field | `rule_field` (schema path such as `rules.3.courses.0.key`) | **No** | Dropped |
| Error: exception | `exception_type`, `exception_frames` | Yes (filter adds them; never the message, BR-LOG-4) | |

So 6 fields are missing. Under BR-LOG-1, a new field needs a reviewed change to U1's allow-list, the LogEvent table, and U1's filter tests.

## Clarification Question 1
How should C4's log fields be handled?

A) Add 4 fields to U1's allow-list in a reviewed change, made with U2 C4 Code Generation and named in its PR: `verified_count`, `unverified_count`, `removed_count` (existing count check) and `rules_sha256` (`^sha256:[0-9a-f]{64}$`). The error event carries only `exception_type` and `exception_frames`. The rule ID and field of a bad file show up in the CI test and in `catalog check` output instead, where Q6 already catches them before deploy. (Recommended: the startup event keeps what Q7 asked for, and the allow-list grows by only fixed-format values.)

B) Add all 6 fields, including `requirement_id` (BR-ID-5 pattern) and `rule_field` (`^[a-z0-9_.]{1,64}$`), so a production load failure names the rule and field in the logs too

C) Add no fields. The startup event uses only existing fields (for example `result_count` for verified rules, no hash), and the error event has only the exception type and frames.

D) Other (please describe after [Answer]: tag below)

[Answer]: A: the three counts and the hash are what trace a deploy to a file version, and they're the smallest change to U1's allow-list. Rule IDs and field names in production add little, because the CI test (Q6) and catalog check stop a bad file before it deploys. List the U1 doc edit and a U1 test for the four new fields in the Code Generation plan.
