# U2 Cornell, C4 Catalog Rules: NFR Requirements

Decisions: Q1–Q7 in `aidlc-docs/construction/plans/u2-cornell-c4-catalog-nfr-requirements-plan.md`, CQ1 in its clarification file. Functional rules (BR-C4-…) are in `../functional-design/business-rules.md`.

C4 at runtime is an in-memory catalog loaded once at startup, with no network, database, or secrets. The offline scraper reads local files only. Availability, scalability, and data protection therefore come from its callers (U6 hosting, U1 logging). The requirements below are what C4 itself must meet.

## 1. Performance (Q3)
Measured on a developer laptop with U3's convention: best of 3 runs, the limit multiplied by `COURSEFIT_PERF_FACTOR` (default 1, CI sets 2).

| ID | Requirement | Source |
|---|---|---|
| C4-NFR-P1 | Loading the real `rules/2026-27.yaml` and building the catalog (`FileRuleCatalog.from_file`) takes **at most 100 ms** | Q3, U6 cold start |
| C4-NFR-P2 | Loading a generated file at the 1 MiB cap takes **at most 1 second** | Q3 |
| C4-NFR-P3 | `match` over **500 candidate courses** against one rule takes **at most 5 ms** in total | Q3, NFR-1.1 |
| C4-NFR-P4 | `list_supported` and `get` are lookups in precomputed structures (no per-call parsing or sorting) | FD logic model |

## 2. Size limits (Q3)
Exceeding any limit is a `RuleFileError` (fail closed, BR-C4-LD-8). The limits bound the cost of a bad or malicious file.

| ID | Limit |
|---|---|
| C4-NFR-L1 | Rule file at most **1 MiB** (checked before parsing) |
| C4-NFR-L2 | At most **200 rules** in the file |
| C4-NFR-L3 | At most **300 course entries** per rule |
| C4-NFR-L4 | At most **20 category-wide conditions** per rule (scraped plus review), at most 20 conditions on one course entry, and at most 300 review entry conditions per rule. Condition kinds are unique per list, so each list holds at most 5 in practice. *(Made precise in Code Generation Step 2.)* |
| C4-NFR-L5 | Saved HTML passed to the scraper at most **5 MiB** (U7 checks before reading) |

## 3. Reliability and deploy safety (FD Q9; Q5, Q6)
| ID | Requirement | Source |
|---|---|---|
| C4-NFR-R1 | A rule file that fails validation stops the service from starting (BR-C4-LD-8). Students never see a partly loaded catalog. | FD Q9, SECURITY-15 |
| C4-NFR-R2 | **CI guard**: a pytest test loads the real `rules/2026-27.yaml` with the same validation function and checks BR-C4-LD-9 (2–3 verified rules per program). It runs in the existing CI on every PR, so a bad file can't merge. U7's `catalog check` later calls the same function. | Q6 |
| C4-NFR-R3 | **Location**: the file stays at `rules/2026-27.yaml` in the repository root. The service reads the path in `COURSEFIT_RULES_PATH`, defaulting to `rules/2026-27.yaml`. | Q5 |
| C4-NFR-R4 | **Image smoke test (handoff to Aditya, U6)**: the U6 image copies the `rules/` folder, sets `COURSEFIT_RULES_PATH`, and its smoke test fails if the catalog doesn't load. | Q5 |
| C4-NFR-R5 | The file is read only at startup. A change needs a redeploy. | Plan |

## 4. Security
| ID | Requirement | Source |
|---|---|---|
| C4-NFR-S1 | YAML is parsed with `yaml.safe_load` only: no `yaml.load`, no custom tags, no object construction. A test asserts that a file with a Python object tag is rejected. | Q1, BR-C4-LD-1, SECURITY-13 |
| C4-NFR-S2 | The scraper makes **no network requests** and has no code path that fetches a URL or gets past the catalog site's bot challenge. Beautiful Soup only parses a saved file. | FD BR-C4-SC-1 |
| C4-NFR-S3 | Saved HTML is untrusted input. It is parsed, never executed or rendered. Extracted text is validated (BR-C4-LD-5) and only reaches students as reviewed `category` names. Assumption text uses fixed templates. | NFR-2.6, SECURITY-05 |
| C4-NFR-S4 | New dependencies (PyYAML, Beautiful Soup) are pinned in `uv.lock` and covered by the existing pip-audit CI step. | SECURITY-10 |

## 5. Logging (Q7, CQ1)
C4 logs through U1's `get_logger("coursefit.catalog")` (U2 already depends on U1 for logging). Nothing is logged per request.

| Event | Level | Fields |
|---|---|---|
| `catalog_rules_loaded` | info | `verified_count`, `unverified_count`, `removed_count`, `rules_sha256` (`sha256:` plus 64 hex characters, the hash of the file bytes) |
| `catalog_rule_file_invalid` | error | `exception_type`, `exception_frames` only. The exception message is never logged (U1 BR-LOG-4). The rule and field of a bad file are reported by the CI test and `catalog check`. |

| ID | Requirement | Source |
|---|---|---|
| C4-NFR-O1 | **U1 allow-list change**: `verified_count`, `unverified_count`, and `removed_count` (U1's existing count check) and `rules_sha256` (`^sha256:[0-9a-f]{64}$`) are added to U1's `FIELD_VALIDATORS` and to the LogEvent table in U1's `functional-design/domain-entities.md`. This is a reviewed change, named in the U2 C4 PR, with a U1 test that the four fields pass with valid values and are dropped with invalid ones. **These items must appear in the C4 Code Generation plan.** | CQ1, U1 BR-LOG-1 |
| C4-NFR-O2 | Until that change lands, C4 code that logs these fields still works. The filter drops them and records them in `dropped_fields`. | U1 BR-LOG-1 |

## 6. Testability
| ID | Requirement | Source |
|---|---|---|
| C4-NFR-T1 | Hypothesis property tests for the properties in FD business-logic-model.md §4. The blocking ones are PBT-02 (rule file round-trip) and PBT-03 (verified only, merge safety, override monotonicity, key format, hash stability). Shared `dev` and `ci` profiles (PBT-08, PBT-09). Generators as described there (PBT-07). | NFR-4.3 |
| C4-NFR-T2 | All 21 example cases in FD business-logic-model.md §3 are tests. | NFR-4.4 |
| C4-NFR-T3 | **Fixtures before Code Generation** (user, 2026-12-13): the full pages, exactly as saved from a browser ("HTML only"), are committed in `packages/coursefit-cornell/tests/fixtures/catalog/` as `is-ba-2026-27.html` and `business-minor-2026-27.html`. A `README.md` there records each page's URL, the save date, and who saved it. One small handwritten `challenge-page.html` covers the bot-challenge case. Ruff and other format checks skip the folder. Code Generation can't fix the HTML selectors (BR-C4-SC-2) until these files are in the repository. | Q4 |
| C4-NFR-T4 | When a published page changes, its fixture is replaced in the same PR as the rescraped rule file. | Q4 |
| C4-NFR-T5 | The speed tests for P1 to P3 follow U3's best-of-3 and `COURSEFIT_PERF_FACTOR` convention. | Q3 |

## 7. Maintainability
| ID | Requirement | Source |
|---|---|---|
| C4-NFR-M1 | Strict mypy and ruff, with the CI steps extended to `packages/coursefit-cornell` | U0 NFR |
| C4-NFR-M2 | The canonical YAML writer (BR-C4-SC-6) is a single function, and its byte-stable output is covered by the round-trip and rescrape-unchanged tests. Upgrading PyYAML must keep those tests green. | Q1 |

## 8. Extension compliance
| Rule | Status |
|---|---|
| SECURITY-03 (logging) | Compliant: §5, counts and a hash only, through U1's allow-list |
| SECURITY-05 (input validation) | Compliant: BR-C4-LD-2 to LD-5, §2 limits, S3 |
| SECURITY-10 (supply chain) | Compliant: S4 |
| SECURITY-13 (integrity) | Compliant: S1, R2, FD source hash |
| SECURITY-15 (fail-safe) | Compliant: R1 |
| SECURITY-01, 02, 04, 06, 07, 08, 09, 11, 12, 14 | N/A: C4 has no storage, network endpoint, HTTP headers, IAM, network config, access control, credentials, or alarms of its own. These belong to U1 and U6. |
| PBT-02, 03, 07, 08, 09 (blocking) | Compliant: T1 |
