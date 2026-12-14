# Roster fixtures (C5)

Real responses from Cornell's public Class Roster API v2.0, roster `SP27`, used by the C5 tests through respx, so no test touches the network (NFR-C5-T1). This is public course data.

| File | Source | Fetched |
|---|---|---|
| `subjects_SP27.json` | `GET https://classes.cornell.edu/api/2.0/config/subjects.json?roster=SP27` (all 173 subjects) | 2026-12-14 |
| `search_SP27_<SUBJ>.json` | Search envelopes for the subjects below, rebuilt from the classes in this folder | 2026-12-12 |
| `<subject>_<number>_<case>.json` | One class each from `GET .../search/classes.json?roster=SP27&subject=<SUBJ>` | 2026-12-12 |

| Fixture | Example case (business-logic-model.md, section 4) |
|---|---|
| `biog_1500_lec_lab` | A lecture plus required labs (LEC 001 + LAB 401–422) |
| `cs_5152_lec_dis` | A lecture plus required discussions |
| `info_9900_variable` | Variable credit, 1–15 |
| `cs_2043_half_credit` | 1.5 credits |
| `cs_6816_async_7w2` | Async section (`AD`) that still lists a meeting; seven-week session `7W2` |
| `pe_1601_weekend_partial` | Weekend patterns (`W`, `Su`, `SSu`); short partial-term dates |
| `info_1260_crosslisted`, `cs_1340_crosslisted` | Cross-listed pair with different course IDs |
| `info_7090_tba` | TBA meeting (empty pattern and times) |
| `stsci_6970_multi_group` | Two enroll groups |
| `info_4940_groups_differ` | Two enroll groups with different credits (3; 1–4) |

**Trimmed**: the `instructors`, `notes`, and `materials` keys were removed. C5 doesn't use them, and instructor names aren't needed in the repository. Every other key was kept as the roster sends it, so the tests also prove that C5 ignores fields it doesn't use. Don't edit these files by hand. To refresh them, fetch again (one request per second) and update the dates above.
