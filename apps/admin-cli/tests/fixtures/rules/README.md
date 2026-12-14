# U7 fixture rule files (Code Generation Step 6; FD Q7 A)

Small rule files for `catalog check` and `catalog scrape` tests, so the tests don't change
when `rules/2026-27.yaml` does. CI checks the real file separately with
`coursefit-admin catalog check rules/2026-27.yaml`.

They were built on 2026-12-14 from `rules/2026-27.yaml` (the six rules verified in PR #13)
with C4's own writer, so the valid ones are canonical. The invalid ones are one-line text
edits of `pass.yaml`.

| File | What it is | Expected |
|---|---|---|
| `pass.yaml` | 3 verified and 1 unverified rule per program | loads; check passes |
| `too-few.yaml` | IS BA with 1 verified rule (the other two set back to unverified) | `too_few_verified`, exit 1 |
| `too-many.yaml` | IS BA with 4 verified rules (one verifiable rule promoted) | `too_many_verified`, exit 1 |
| `url-outside.yaml` | A verified IS BA rule whose `source_url` is the Business minor page | load error `url_outside_program`, exit 1 |
| `missing-source-url.yaml` | The same rule with its `source_url` line removed | load error `missing`, exit 1 |
| `schema-error.yaml` | An unknown top-level key | load error `extra_forbidden`, exit 1 |

The data is public catalog content. The verifier handle is the one recorded in the real file.
