# U2 Cornell, C4 Catalog Rules: Tech Stack Decisions

| Area | Choice | Why | Decision |
|---|---|---|---|
| Language and tooling | Python 3.12, uv workspace member `packages/coursefit-cornell` (shared with C5), ruff, strict mypy | Inherited from U0 | U0 NFR |
| Models | Pydantic v2 (frozen, `extra="forbid"`), through `coursefit-contracts` | Same as U0. Validation errors give the field path the CI test reports. | FD |
| YAML | **PyYAML**: strict safe loading (libyaml when present, pure-Python fallback; Code Generation Step 15) to read; a small custom `SafeDumper` subclass to write (fixed key order, quoting, line width, LF) | Small and widely used. A dumper we control gives the byte-stable output BR-C4-SC-6 needs. Review comments go in the PR, since rescrapes rewrite the file. | Q1 |
| Type stubs | `types-PyYAML` in the dev group | Strict mypy | Q1 |
| HTML parsing (offline only) | **Beautiful Soup 4** with the standard library's **`html.parser`** backend | **Beautiful Soup replaces httpx for catalog HTML** (user, 2026-12-13): the scraper only parses browser-saved pages and makes no HTTP requests. `html.parser` adds no compiled dependency and parses the same way on every machine. | Q2, FD BR-C4-SC-1 |
| HTTP | **None in C4.** httpx stays in U2 for C5's roster client only. | The catalog site blocks automated requests | FD CQ1 |
| Hashing and text normalization | Standard library `hashlib` (SHA-256) and `unicodedata` (NFC) | No dependency needed | FD BR-C4-SC-3 |
| Logging | U1's `get_logger("coursefit.catalog")`, plus 4 new allow-listed fields added in a reviewed U1 change | U2 already depends on U1 for logging. The fields trace a deploy to a rule file version. | Q7, CQ1 |
| Property testing | Hypothesis through `coursefit-contracts[testing]`, shared profiles | PBT-07 to PBT-09 | U0 NFR |
| Test fixtures | Full browser-saved catalog pages, committed before Code Generation | Tests the real page structure | Q4 |
| Rule file at runtime | `rules/2026-27.yaml` at the repository root, path from `COURSEFIT_RULES_PATH`; the U6 image copies `rules/` | Keeps the documented location | Q5 |

Exact versions are pinned in `uv.lock` during Code Generation and checked by pip-audit.

## Rejected alternatives
- **ruamel.yaml** (Q1 B): preserves comments, but it is larger and slower, and its output is harder to keep byte-stable across versions.
- **lxml backend** (Q2 B): a compiled dependency in the workspace and the Lambda image, for an offline tool.
- **httpx or browser automation to fetch catalog pages** (FD CQ1): the site answers automated requests with a bot challenge, and the design doesn't try to get past it. Browser automation is also prohibited (NFR-4.1).
- **Rule file as package data** (Q5 B): would change the documented `rules/` location.
- **Trimmed fixtures** (Q4 B): wouldn't test the scraper on the real page around the lists.
- **No speed targets** (Q3 B) and **waiting for U7 to guard CI** (Q6 B).
- **Logging rule IDs and field names in production** (CQ1 B): little value, since CI and `catalog check` stop a bad file before deploy.
