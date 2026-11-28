# Pilot gold labels — rubric v0.3

Reference labels for the five pilot papers used to develop rubric v0.3. One JSON file per paper.

| Paper | File | `validation_type` | Adjudication |
|---|---|---|---|
| Gulshan 2016 (JAMA) | `gulshan2016.json` | `internal_and_external` | A1 |
| Weng 2017 (PLOS ONE) | `weng2017.json` | `internal_validation` | A2, A3 |
| Esteva 2017 (Nature) | `esteva2017.json` | `internal_validation` | B1, C2 |
| Zech 2018 (PLOS Med) | `zech2018.json` | `internal_and_external` | B1, C1 |
| Rajkomar 2018 (npj Digit Med) | `rajkomar2018.json` | `internal_validation` | B1, A4 |

Each decision and its full reasoning is in [`docs/pilot/adjudication_log.md`](../../docs/pilot/adjudication_log.md).

## How these labels may be used

- **Development split only.** These papers shaped the rubric, so scores on them are **not** evidence of generalization. They must never enter the locked holdout set.
- **Status:** adjudicated by a single reviewer during the pilot, not independently double-annotated. Fields derived from the rubric without a separate adjudication are listed in `derived_not_adjudicated`.
- Labels follow rubric v0.3 (draft). If the rubric changes, create a new directory (e.g. `pilot_v04/`) rather than editing these files.

## Evidence and copyright

- `evidence[].verbatim = true`: an exact quote from a CC BY 4.0 article (Weng, Zech, Rajkomar). Each was checked against the PMC full text or the publisher's supplement.
- `evidence[].verbatim = false`: a **paraphrase with a section locator**. Used for Gulshan (publisher copyright) and Esteva (PMC author manuscript). Their full text is never stored in this repository.
- `source.quotes_redistributable` records which case applies.

## Record format

| Key | Content |
|---|---|
| `labels` | The 10 summary labels compared field by field with pipeline output |
| `cohorts` | Per-cohort records (role, source relation, separation level), rubric §2 |
| `threshold_analyses` | Per-analysis threshold records; exactly one `is_primary` when present, rubric §5 / A4 |
| `leakage_reporting_gaps` | Missing safeguards recorded without a leakage label (R3a) |
| `evidence` | Supporting quotes or paraphrases, keyed by the field they support |
| `comparator_notes`, `limitations` | Context that is not itself a label |

`tests/test_pilot_gold_v03.py` checks that every record is consistent with the rubric v0.3 rules as implemented in `schema_v3.py`.
