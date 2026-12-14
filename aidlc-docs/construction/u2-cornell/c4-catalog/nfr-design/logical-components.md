# U2 Cornell, C4 Catalog Rules: Logical Components

C4 has no infrastructure components of its own: no queue, cache service, circuit breaker, database table, or network client. Everything below is a code component inside `packages/coursefit-cornell`. Patterns are in [nfr-design-patterns.md](nfr-design-patterns.md).

## 1. Overview

```mermaid
flowchart LR
    U6["U6 startup"] --> FRC["FileRuleCatalog"]
    FRC --> LRF["load_rule_file"]
    LRF --> SSL["StrictSafeLoader"]
    FRC --> CR["CompiledRule index"]
    FRC --> LOG["U1 logger"]
    U5["U5 services"] --> FRC
    U4["U4 Recommend"] --> FRC
    U7["U7 catalog scrape / check"] --> SP["scrape_program"]
    U7 --> MC["merge_candidates"]
    U7 --> LRF
    MC --> DRF["dump_rule_file"]
    DRF --> CD["CanonicalDumper"]
```

Text alternative: U6 builds the `FileRuleCatalog` at startup. The catalog loads the file through `load_rule_file`, which uses the `StrictSafeLoader`. It then compiles each verified rule into the `CompiledRule` index and logs through U1's logger. U5 services and U4 call the catalog. Offline, U7 calls `scrape_program` and `merge_candidates`, and the merge result is written by `dump_rule_file` through the `CanonicalDumper`. U7's `catalog check` calls `load_rule_file` directly.

## 2. Components

### FileRuleCatalog (`coursefit_cornell.catalog.catalog`)
| | |
|---|---|
| **Owns** | The verified rules of one file, the summaries, and the compiled index. Immutable after construction. |
| **Interface** | Implements `RuleCatalog`: `list_supported`, `get`, `eligible_course_ids`, `match` (unchanged).<br>`FileRuleCatalog.from_file(path) -> FileRuleCatalog`: loads, validates, keeps verified rules, compiles, logs (§1, §8 of the patterns)<br>`FileRuleCatalog.from_rules(rules: Iterable[RequirementRule]) -> FileRuleCatalog`: for tests; no file, no logging |
| **Used by** | U6 (builds it), U5 (S1 validates `requirement_id`; `list_requirements` tool), U4 (`eligible_course_ids`, `match`) |

### CompiledRule and CompiledEntry (`coursefit_cornell.catalog._compiled`, internal)
| | |
|---|---|
| **Owns** | The per-rule lookup index and precomputed assumption data (patterns §2) |
| **Interface** | `compile_rule(rule) -> CompiledRule`. Internal to C4. |

### load_rule_file and StrictSafeLoader (`coursefit_cornell.catalog.loader`)
| | |
|---|---|
| **Owns** | Reading the file with the size cap, strict UTF-8 decoding, strict YAML parsing (libyaml event scan plus `StrictCSafeLoader`, or the pure-Python `StrictSafeLoader` without libyaml), validation, and building safe error messages (patterns §3, §5) |
| **Interface** | `load_rule_file(path) -> RuleFile` (all rules, any status); raises `RuleFileError(rule_id, field, error)` |
| **Used by** | `FileRuleCatalog.from_file`, the CI guard test, U7 `catalog check`, U7 `catalog scrape` (to read the existing file before merging) |

### dump_rule_file and CanonicalDumper (`coursefit_cornell.catalog.writer`)
| | |
|---|---|
| **Owns** | Byte-stable YAML output (patterns §4) |
| **Interface** | `dump_rule_file(rule_file) -> str` |
| **Used by** | U7 `catalog scrape` |

### scrape_program (`coursefit_cornell.catalog.scraper.extract`)
| | |
|---|---|
| **Owns** | Parsing one saved program page into `CandidateRule`s: blocks, headings, course keys, quantities, footnotes mapped through the fixed phrase table, and the normalized-text hash (BR-C4-SC-2, SC-3; patterns §6) |
| **Interface** | `scrape_program(html: str, source_url: str, program: ProgramId) -> list[CandidateRule]`; raises `NotACatalogPageError` |
| **Used by** | U7 `catalog scrape` |

### merge_candidates (`coursefit_cornell.catalog.scraper.merge`)
| | |
|---|---|
| **Owns** | The rescrape merge by `source_heading` (BR-C4-SC-4, SC-5) |
| **Interface** | `merge_candidates(existing, program, candidates) -> tuple[RuleFile, MergeReport]`; raises `ScrapeConflictError` |
| **Used by** | U7 `catalog scrape` |

## 3. Items for teammates (Q7 C: recorded as they arrive, no gate)
| # | For | Item | Status |
|---|---|---|---|
| T-1 | Uday (U6 handler, U5 services) | Startup order and wiring in patterns §1: `configure_logging()`, `Platform.create`, then `FileRuleCatalog.from_file(COURSEFIT_RULES_PATH)`, passed to U5 services. A load failure fails the Lambda init. | Pending |
| T-2 | Sai (U4) | Resolve `eligible_course_ids` keys through C5, run `match` on every candidate with the plan's overrides, copy `RuleMatch.assumptions` into `Recommendation.assumptions` | Pending |
| T-3 | Aditya (U6 image) | The image copies `rules/`, sets `COURSEFIT_RULES_PATH`, and its smoke test fails if the catalog doesn't load (C4-NFR-R4) | Pending |
