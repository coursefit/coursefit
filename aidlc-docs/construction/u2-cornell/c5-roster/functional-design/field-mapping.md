# U2 C5 Roster Data: SP27 Field Mapping (FR-7.5)

This is the recorded mapping from the Cornell Class Roster API v2.0 (roster `SP27`, `strm` 2951) to the U0 models. It was inspected on 2026-12-12 against 361 real SP27 classes from five subjects (INFO, CS, PE, BIOG, STSCI), with 658 enroll groups, 918 sections, and 949 meetings. Every object at a given level had the same keys. Empty values arrive as `null`, `""`, or `[]`, never as missing keys.

**Mapping version**: `SP27-2026-12-12`. It is stored on every snapshot, so a later mapping change shows up in `SnapshotInfo`.

## Endpoints (public, no key; at most 1 request per second, FR-7.4)

| Purpose | Request | Used field |
|---|---|---|
| Subjects in the term | `GET https://classes.cornell.edu/api/2.0/config/subjects.json?roster=SP27` | `data.subjects[].value` |
| Classes of one subject | `GET https://classes.cornell.edu/api/2.0/search/classes.json?roster=SP27&subject=<SUBJ>` | `data.classes[]` |

The envelope is `{status, message, meta, data}`. Anything other than `status == "success"` counts as a failed request.

## Class → `Course`

| U0 field | Roster source | Rule |
|---|---|---|
| `id` | `crseId` (int) and `crseOfferNbr` (int) | `f"{crseId}-{crseOfferNbr}"`, for example `364037-1`. One per listing. Cross-listed listings have different IDs. |
| `term` | the requested roster | `"SP27"` |
| `subject` | `subject` | As given, for example `INFO` |
| `catalog_number` | `catalogNbr` | As given, for example `2950` (all 361 matched `^[0-9]{4}[A-Z]?$`) |
| `cross_listings` | `enrollGroups[].simpleCombinations[]` (`{subject, catalogNbr, type: "B"}`) | Every unique `(subject, catalogNbr)` across all groups, minus the course's own key. This covers true cross-listings and 4xxx/6xxx co-meeting pairs (FD Q8). The catalog fields `catalogCrosslisted` and `catalogCrosslistings` are always null, so they're not used. |
| `title` | `titleLong`, or `titleShort` if `titleLong` is empty | Cleaned (BR-C5-MP-7). Longest seen: 78 characters. |
| `description` | `description` | Cleaned, or `""` if null. Longest seen: 1,496 characters. |
| `prerequisite_text` | `catalogPrereq`, `catalogCoreq` | `"Prerequisite: …"` and `"Corequisite: …"`, joined with a space, or null if both are empty. `catalogPrereqCoreq` exists but was null in all 361 classes. |
| `restriction_text` | `catalogEnrollmentPriority`, `catalogForbiddenOverlaps` | The priority text, plus `"Forbidden overlaps: …"`, or null if both are empty. The roster has no field named "restriction". |
| `groups` | `enrollGroups[]` | In roster order. `index` is the position. Up to 50 seen. |

Ignored class fields: `strm`, `titleShort` (except as a fallback), `crseAttrs`, `crseAttrValueGroups`, `acadCareer` (graduate classes are kept, FD Q2), `acadGroup`, `lastTermsOffered`, `catalogFee`, `catalogOutcomes`, `exploreCriteriaIds`, and every catalog field that was always null.

## Enroll group → `SectionGroup`

| U0 field | Roster source | Rule |
|---|---|---|
| `index` | position in `enrollGroups` | 0-based |
| `credits_min`, `credits_max` | `unitsMinimum`, `unitsMaximum` (floats: 0.25, 0.5, 1.0, 1.5, … 15.0 seen) | `Decimal(str(value))`. U0 requires a multiple of 0.25. |
| `required_components` | `componentsRequired` (for example `["LEC", "LAB"]`) | As given |
| `optional_components` | `componentsOptional` (always `[]` in the sample) | As given |
| `session_code` | `sessionCode` | `1` regular, `7W1` and `7W2` seven-week halves, `PR1` project session |
| `sections` | `classSections[]` | Each mapped below |

Ignored: `gradingBasis*`, `sessionBeginDt`, `sessionEndDt`, `sessionLong` (the section dates carry the same information), `exploreCriteriaIds`.

## Class section → `Section`

| U0 field | Roster source | Rule |
|---|---|---|
| `class_number` | `classNbr` (int) | As given |
| `component` | `ssrComponent` | `LEC`, `DIS`, `LAB`, `IND`, `PRJ`, `RSC`, `SEM`, `FLD`, and `DES` were seen |
| `section_code` | `section` | For example `001` |
| `is_async` | `instructionMode` | **True only for `AD`** (Distance Learning-Asynchronous). Seen: `P` In Person, `IS` Independent Studies, `RE` Directed Research, `SD` Distance Learning-Synchronous, `AD`, and `HY` Hybrid. |
| `instruction_mode` | `instrModeDescr` | For display, for example `In Person` |
| `start_date`, `end_date` | `startDt`, `endDt` (`MM/DD/YYYY`) | Parsed as dates. The section end is the session end (for example 05/22/2027). |
| `meetings` | `meetings[]` | Each mapped below |

Ignored: `ssrComponentLong`, `campus*`, `location*`, `addConsent*`, `isComponentGraded`, `openStatus` (seats are out of scope), `topicDescription`, `notes`, `crseAttrs`, `materials`.

## Meeting → `Meeting`

| U0 field | Roster source | Rule |
|---|---|---|
| `days` | `pattern` | Parsed left to right. `Su` is Sunday, and a lone `S` is Saturday. `M T W R F` are Monday to Friday (`R` is Thursday). Seen: `MWF`, `MW`, `TR`, `TRF`, `WF`, `M`, `T`, `W`, `R`, `F`, `S`, `Su`, `SSu`, `FSSu`, `MTWRFSSu`. |
| `time_tba` | `pattern`, `timeStart`, `timeEnd` | **True when `pattern` is empty or either time is empty.** All 212 TBA meetings in the sample had all three empty. |
| `start_time`, `end_time` | `timeStart`, `timeEnd` (`hh:mmAM`/`PM`, zero-padded, for example `02:55PM`) | 12-hour to 24-hour local time. Null when the meeting is TBA. |
| `start_date`, `end_date` | `startDt`, `endDt` (`MM/DD/YYYY`) | Parsed. All 949 meetings had dates within their section's dates. Missing dates fall back to the section's dates. |

Ignored: `classMtgNbr`, `instructors` (identity data isn't needed and isn't stored, NFR-2.1 spirit), `meetingTopicDescription`. The roster has no room or building fields.

## Sample findings that shaped the rules
- Fractional credits exist (0.25, 0.5, 1.5), so `Decimal` with quarter steps is required (U0 Q6).
- `AD` sections still list a meeting time (for example CS 6816 LEC 030, MW 09:30). That time is ignored for conflicts (U0 BR-CO-7, U3 BR-EX-4).
- Meetings end on the last class day (05/11), and sections end at the session end (05/22).
- `simpleCombinations` links 4xxx/6xxx co-meeting pairs as well as true cross-listings, and 18 linked pairs had different titles.
- No text field contained control characters, and no section's component was missing from its group's lists. The rules still handle both cases.
