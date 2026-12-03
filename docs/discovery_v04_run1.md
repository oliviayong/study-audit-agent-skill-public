# Discovery set, run 1 — frozen v0.4, Methods only, 3 runs per paper

- **Command:** `study-audit-pilot run --set discovery --mode live --runs 3 --max-usd-per-paper 0.30 --max-usd-total 1.50 --label discovery_B1_x3`
- **Papers:** the 10 discovery papers in `selection/assignment.csv`. Rubric `rubric-v0.4-frozen`; no gold yet.
- **Outcome:** 30/30 runs completed, 0 failures, **$0.68**. Results are in `results/discovery_v04/discovery_B1_x3/` (git-ignored); `consistency.md` holds the per-paper table.

## Run-to-run consistency (no gold)

**93/100 derived fields were identical across the three runs.** All six cohort and validation fields were stable on all 10 papers (60/60). Every unstable field is a threshold or leakage field:

| Paper | Unstable field | Runs | What differs | Likely cause |
|---|---|---|---|---|
| d_external_only (c081) | `leakage_concern` | `not_assessable`×2, `no_concern_identified`×1 | Short Methods (3.5k chars): is it "too thin to judge"? | **Spec:** no criterion for `not_assessable` |
| d_threshold_rules (c027) | `leakage_concern` | `no_concern`×2, `potential`×1 | 113 genes "selected for model training" before 5-fold CV, without saying on which data | **Spec:** R3a boundary between a reporting gap (unknown fitting data) and a described ordering |
| d_segmentation (c042) | `leakage_concern` | `no_concern`×2, `potential`×1 | Test-set reference masks were refined from predictions of an earlier model | **Rubric gap:** reference-standard contamination is neither listed as leakage nor excluded by R6 |
| d_nlp_omics (c072) | threshold status / source / role | a threshold analysis in 2 runs, none in 1 | 7-class accuracy/F1 entered as a threshold analysis or not | **Known gap:** multiclass argmax |
| d_survival (c034) | `threshold_selection_status` | `not_applicable`×2, `not_reported`×1 | Is a C-index-only evaluation "threshold-free"? | **Rubric gap:** C7 names curves and AUC, not concordance |

## Stable results worth checking against gold

Consistency is not correctness: these were identical in all three runs, and only gold can say whether they are right.

| Paper | Result ×3 | Note |
|---|---|---|
| d_nlp_omics (c072) | `potential_concern` | Quotes SMOTE-Tomek and chi-square selection before the 85:15 split. This is the explicit case and it was caught |
| d_leakage_positive (c075) | `potential_concern` | SMOTE before CV (implied order). Caught |
| d_cv_only (c056) | `potential_concern` | Hyperparameters tuned on a split of the same data later used in repeated CV. Caught |
| d_leakage_positive (c078) | `no_concern_identified` | Kermany OCT split as provided. The leak is at dataset level and the Methods show only an image-level split. The gold decides whether `image_or_record_level` separation alone should raise a concern |
| d_temporal (c007) | `potential_concern` | MICE imputation "in each original dataset". Whether train and validation were imputed separately decides whether this is a false alarm |
| d_multiclass_argmax (c022) | `potential_concern`; 2–3 threshold analyses | Joint normalization of all samples; multiclass top-1/top-2 metrics entered as threshold analyses (argmax gap again) |

## Quality gate

0/30 auto-released, all `needs_review`. This is the known composite-claim strictness, unchanged since the pilot (it does not affect labels).

## Scored against discovery gold (draft)

Gold: `gold/discovery_v04/` (10 records, Claude draft, **written after seeing this run's output**, not yet human-reviewed; see each record's `annotation.notes`). Re-scored with `study-audit-pilot compare`.

- **All fields: 256 / 300.** The 15 fields whose evidence is only in the main text (c081: where SERP was developed) are all wrong, as expected for a Methods-only run.
- **Methods-answerable fields: 256 / 285 (89.8%).** The 29 errors fall into three groups:

| Group | Errors | Papers | Consistent? | What happens | Type |
|---|---|---|---|---|---|
| **Multiclass argmax entered as a threshold analysis** | 15 | c078 (3/3 runs), c072 (2/3) | yes in c078 | 4- and 7-class accuracy/F1 from argmax decisions are recorded as a threshold analysis with selection `unstated`, so the three threshold labels become `insufficient_evidence / unclear / comparison_operating_point` instead of `not_reported` | **Known rubric gap** (argmax), now the largest error source |
| **Phantom cohort from inconsistent naming** | 9 | c027 (3/3) | **yes** | The authors call the held-out 30% both "test set" and "validation set (n = 60)". Every run lists two final-evaluation cohorts, one with `source_relation: unclear`, which turns the external labels into `insufficient_evidence / unclear / not_established` | **New, model-side**: R1 classifies by use but nothing tells the model to merge one set named twice |
| Leakage judgment boundaries | 5 | c081 (2/3 `not_assessable`), c027, c042, c034 (1/3 each) | no | See the consistency table above | Spec ambiguity (criterion for `not_assessable`; R3a boundary; reference-standard bias) |

The phantom cohort could not be seen without gold: all three runs agreed. This is the case the consistency check is blind to.

**Two gold revisions** were made after comparing with model output. Both are logged in the records:
- c027: the "optimal yield threshold" sentence belongs to the greedy gene search, not to the reported test metrics, so it is no longer the threshold criterion. The model's reading was the better one.
- c081: `internal_validation_status` evidence location changed to `main_text`.

Leakage on the leakage-positive papers: c075 (SMOTE, implied order) was caught 3/3. c078 (Kermany split) is `no_concern_identified` in both gold and output. The leak is not visible in this paper's text, so it tests the reporting gap, not detection.

## Next

1. Human review of the 10 discovery gold records (status `draft` → `reviewed`).
2. Candidate v0.5 changes, in order of errors removed:
   1. Multiclass argmax: a third threshold state ("decision by argmax, no threshold selected"), so these are neither threshold analyses nor threshold-free.
   2. Cohort identity: one held-out set named differently in different sentences is one cohort. Merge by size or description before classifying.
   3. Leakage: a criterion for `not_assessable`; the R3a boundary (an unstated fitting scope stays a gap even when the step is described after the split); reference-standard bias as explicitly "not leakage"; whether label-using steps before the split (c072) are `confirmed`.
   4. Name concordance (C-index) and Brier/IBS as threshold-free metrics (C7 wording).
3. Holdout gold (19 remaining) can proceed in parallel, since v0.5 is not applied to the holdout until its single v0.4 run is done.
