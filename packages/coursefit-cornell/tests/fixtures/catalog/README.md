# Catalog page fixtures (C4 scraper)

Saved copies of the Cornell University Catalog program pages that the C4 scraper reads (BR-C4-SC-1, C4-NFR-T3). catalog.cornell.edu answers automated requests with a bot challenge, so these pages were saved from a browser, not fetched by a script.

| File | Page | URL | Catalog year | Saved on | Saved by | How |
|---|---|---|---|---|---|---|
| `is-ba-2026-27.html` | Information Science (BA) | https://catalog.cornell.edu/programs/information-science-ba/ | 2026-2027 | 2026-12-13 | Saksham Diwan | Browser "Save Page As", HTML only |
| `business-minor-2026-27.html` | Business (Minor) | https://catalog.cornell.edu/programs/business-minor/ | 2026-2027 | 2026-12-13 | Saksham Diwan | Browser "Save Page As", HTML only |
| `challenge-page.html` | none (handwritten) | none | none | 2026-12-13 | written for the tests | A page with no requirement-list tables, standing in for the bot-challenge response. The scraper must raise `NotACatalogPageError` (FD business-logic-model §3). |

The URLs were checked against each file's "Download Page (PDF)" link (`/programs/information-science-ba/information-science-ba.pdf` and `/programs/business-minor/business-minor.pdf`). Each file is the "2026-2027 Edition" and contains the `sc_courselist` requirement tables.

## Rules for these files
- Don't edit the saved pages by hand. The HTML selectors and the scraper tests depend on the real page structure.
- When a published page changes, save it again and replace the file **in the same PR** as the rescraped `rules/2026-27.yaml`, and update the date and name above (C4-NFR-T4).
- Treat the content as untrusted input: it is parsed, never executed or rendered (C4-NFR-S3).
- Ruff and other format checks skip this folder.
