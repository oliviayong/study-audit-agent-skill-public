# Study Audit Rubric v0.5 — facts in, labels by code

**Status:** **frozen 2026-12-11** (D1, D4, D5; tag `rubric-v0.5-frozen`). Planned as the primary version on the holdout set, with frozen v0.4 as the comparison arm; until the holdout preregistration is updated, the code still refuses v0.5 on holdout papers. Known gaps carried to the holdout are listed in `docs/changelog_v05.md`, section "Freeze".

**Changes from v0.4** (each from `docs/discovery_v04_run1.md`; output contract `AuditFactsV5`, code `schema_v5.py`):

| ID | Change | Why |
|---|---|---|
| D5 | When no cut-off on the probability map is stated anywhere, a pixel/voxel segmentation network's default output involves no chosen threshold, so its overlap metrics (Dice, IoU/Jaccard, Hausdorff and surface distances) are recorded as threshold-free. A stated or tuned cut-off, or a case-level decision derived from the mask, is a selected threshold. Classifiers are unchanged | Discovery gold review 2026-12-03, decision 3 (c040, c042): no cut-off was chosen, so there is no selection to audit. Before D5 the rubric was silent on this, and D4's "no class decision" wording pushed c042 to `selected_threshold` (0/3 runs) |
| D4 | The threshold-free definition names the all-threshold metrics: concordance (C-index), time-dependent AUC, Brier score / IBS, calibration and decision curves. Survival risk groups split at a cut-off are a selected threshold | Discovery v0.5 run: a C-index/Brier-only survival paper (c034) was never recorded as threshold-free (0/3 runs) |
| D1 | Each threshold analysis has a `kind`: `selected_threshold` or `argmax`. Multiclass top-1/top-k decisions are `argmax` analyses, not threshold analyses and not threshold-free. New derived label `threshold_decision_basis` | Discovery run 1: argmax metrics recorded as thresholds with an unstated selection caused 15 of 29 Methods-answerable errors (c078, c072); the pilot gap for Esteva |

**Background (v0.4):** in v0.3 the model read the paper **and** applied the rubric's rules to produce labels. Live pilot runs showed that this is where most errors came from: rules were misapplied, interacted badly, or gave different answers on different runs (see `docs/pilot/adjudication_log.md`, B1/B2 reviews). In v0.4:

- **The model extracts facts** about what the paper states, each backed by a verbatim quote (output contract: `AuditFactsV5`).
- **Code derives every summary label** from those facts (`schema_v5.derive_audit`, which applies `schema_v4.derive_audit` to the selected-threshold analyses). The rules below are implemented and unit-tested there; the model never applies them.

---

## 1. Evidence scope (unchanged from v0.3)

- **One target paper only.** Never use other papers, references cited inside the text, or prior knowledge of the study.
- **Methods first.** Other sections of the same paper (Data, Supplement, Appendix, main-text Results) are supplied only after a Methods evidence gap.
- **Results** may confirm which evaluation was performed; they cannot establish an unreported safeguard. **Discussion** counts only as the authors' stated limitations.
- **Every quote** is an exact substring of its named section. A fact the paper does not state is `null` / `unstated`, never a guess. Do not infer facts from tables or numbers.

## 2. Facts to extract

### 2.1 Cohorts (`cohorts`)

List the datasets of the **primary-task model only** (C5). Exclude auxiliary models (report-labeling NLP, image/view filters, site classifiers) and simulation or sensitivity experiments; mention them in `assessment_note` if relevant. If several primary-task models exist (e.g. one per site), list each one's final-evaluation cohorts.

For each cohort:

| Fact | Values | How to decide |
|---|---|---|
| `role` | `training` · `development_tuning` · `final_performance_evaluation` | By **use**, not by the authors' name (a "validation" set used for hyperparameters or thresholds is `development_tuning`) [P6] |
| `source_relation` | `same_source_as_development` · `different_source` · `unclear` | Is this cohort's source among the development sources the paper lists? A separately sampled, non-overlapping set from the same source is **same source**, even if called "independent" [R1] |
| `separation_level` | `site_or_source_level` · `temporal` · `patient_level` · `image_or_record_level` · `not_established` | The strongest separation the text states. Image non-overlap ≠ patient non-overlap. `temporal` only if time separation from development data is explicit. A different-source cohort is at least `site_or_source_level` |
| `evidence` | verbatim quotes | Sentences that establish the cohort, its use and its source |

`source_relation` and `separation_level` are required for tuning and final-evaluation cohorts.

### 2.2 Tuning and external-validation statements

- `development_tuning_quote`: only for tuning done **without** a separate tuning cohort (e.g. cross-validation inside the training cohort).
- `development_tuning_method`: a short description whenever any tuning is reported (tuning cohort or tuning quote); otherwise `null`.
- `external_not_performed_quote`: only for an **explicit** author statement that external validation was not performed.

### 2.3 Thresholds (`threshold_analyses`, `evaluation_is_threshold_free`)

One entry per **decision-making analysis** of the **evaluated model** (not a comparator) [R4c]: every result reported at a single operating point or as hard class decisions.

| Fact | Values | How to decide |
|---|---|---|
| `kind` | `selected_threshold` · `argmax` | `selected_threshold`: a cut-off on a score or probability was chosen, whether or not the paper says how (Youden, 0.5, fixed sensitivity, guideline cut-off). `argmax`: the predicted class is the most probable of **more than two** classes, or the top-k; no cut-off is chosen. **A task with more than two classes, reported with accuracy, sensitivity, F1 or a confusion matrix, with no cut-off stated anywhere, is `argmax`.** A binary task is never `argmax` [D1] |
| `criterion_quote` | quote or `null` | Sentence stating **how** the threshold was chosen ("set to 80% sensitivity", "selected to match clinician specificity") |
| `selection_data` | `development_data` · `final_test_data` · `external_standard` · `unstated` | Which data the threshold was set on, as stated |
| `selection_data_quote` | quote or `null` | Required unless `unstated` |
| `stated_purpose` | `comparison` · `intended_use` · `unstated` | The purpose the authors give **for this threshold or operating point itself** ("operating point chosen to allow comparison with graders" vs "high sensitivity is a prerequisite for screening"). A reason for choosing a **metric** is not a threshold purpose: "we evaluated using AUROC and F1 to compare with the literature" → `unstated` [A7] |
| `stated_purpose_quote` | quote or `null` | Required unless `unstated`; the sentence must be about the threshold/operating point [A7] |
| `supports_primary_results` | true/false | Is this analysis part of the paper's primary results? |
| `evidence` | quotes | Sentence(s) showing the analysis exists; for `argmax`, a sentence showing the multiclass task or the argmax/top-k decision |

For `argmax` analyses, `criterion_quote`, `selection_data_quote` and `stated_purpose_quote` are `null`, `selection_data` and `stated_purpose` are `unstated` (there is no selection to describe) [D1]. A paper can have both kinds, e.g. a binary screening model with a fixed specificity and a separate multiclass tissue-of-origin model: record each.

Set `evaluation_is_threshold_free = true` and leave `threshold_analyses` empty when **every reported performance result of the evaluated model is threshold-free**: ROC or sensitivity–specificity curves, AUC, time-dependent AUC, the concordance index (C-index), Brier score or integrated Brier score, calibration curves or slopes, decision curves, or other metrics computed over all thresholds, with **no single operating point or class decision of the evaluated model** reported [D4].

**Segmentation default output [D5].** **When no cut-off on the probability map is stated anywhere in the accessible text**, a pixel- or voxel-level segmentation network's default output involves no chosen threshold: each pixel simply takes its more probable class. Its overlap metrics (Dice, IoU/Jaccard, Hausdorff or surface distances) are then recorded as threshold-free. **The reason is that no cut-off was chosen, not that the metric is threshold-free: Dice itself depends on how the mask was made.** The exception does **not** apply when:
- **the paper states or tunes a cut-off on the probability map** (e.g. "binarized at 0.5", "threshold tuned on the validation set") → a `selected_threshold` analysis, recording `selection_data` as stated;
- **the mask is turned into a case-level decision** (e.g. "lesion present if volume > 1 mL", per-patient detection sensitivity) → record that decision as a `selected_threshold` analysis;
- **the model is a classifier, not a segmentation network.** A binary classifier reported with accuracy, sensitivity or specificity and no stated cut-off is still a `selected_threshold` analysis with `selection_data: unstated`. Flagging this is a core purpose of the audit. A multiclass classifier follows D1 (`argmax`).

Survival models that split patients into risk groups at a cut-off (median risk score, X-tile, a fixed score) have a **selected threshold**: record it as a `selected_threshold` analysis. The authors do not need to say "threshold-free". Operating points of comparators (e.g. clinicians plotted against the model's curve) do not count [C2, C7].

**Examples [D5].**

| Paper text | Record as | Why |
|---|---|---|
| "Kidneys were segmented with nnU-Net; test-set Dice was 0.91." (no cut-off mentioned anywhere) | `evaluation_is_threshold_free = true` | Default output; nobody chose a cut-off |
| "The probability map threshold was tuned to 0.35 on the validation set, and Dice was computed on the resulting mask." | `selected_threshold`, `selection_data: development_data`, criterion quoted | A cut-off was chosen and its selection is stated |
| "Masks were binarized at 0.5 before computing Dice." | `selected_threshold`, `selection_data: unstated` | A cut-off is stated; how it was chosen is not |
| "A CNN classified radiographs as fracture / no fracture with 91% accuracy and 88% sensitivity." | `selected_threshold`, `selection_data: unstated` | Binary classifier, not segmentation: D5 does not apply |

### 2.4 Leakage (the one judgment the model still makes)

| `leakage_concern` | Use when |
|---|---|
| `not_assessable` | Methods are too thin for a meaningful judgment |
| `no_concern_identified` | Reported steps reviewed; none raises a concern (never "leakage impossible") |
| `potential_concern` | A **described procedure or explicit ordering** implies risk (e.g. "normalized on the full dataset before splitting"). Quote it in `leakage_quotes` and summarize it |
| `confirmed_procedural_issue` | The text explicitly documents test/validation data used in development |

- Unknown fitting data for a transformation → `leakage_reporting_gaps`, not a concern [R3a]. Section order is not processing order [A3].
- Not leakage [R6]: confounding/shortcut learning, selection bias, operating points used only for reporting [C1].

## 3. Derived labels (computed by code; the model does not output them)

| Label | Rule (code: `schema_v4.py`, D1 in `schema_v5.py`) | Source |
|---|---|---|
| `internal_validation_status` | `reported` if any final-evaluation cohort is same-source (and not documented-temporal); else `insufficient_evidence` if a final-evaluation cohort's source is unclear; else `not_reported_in_accessible_text` | R1 |
| `external_validation_status` | `reported` if any final-evaluation cohort is different-source or same-source with documented temporal separation; else `explicitly_not_performed` with the author quote; else as above | R1 |
| `validation_type` | From (internal, external): both → `internal_and_external`; one → that one; neither → `unclear` (`not_applicable` if no model evaluation) | R1, R2 |
| `development_tuning_status` | `reported` if a tuning cohort or tuning quote exists | R2 |
| `external_data_independence` / scope | `independent` with the strongest external separation level; `unclear` / `not_established` if only unclear cohorts; else `not_applicable` | R5 |
| threshold `status` | `reported` if the criterion **or** the selection data is stated; else `insufficient_evidence` | C3, C6 |
| threshold `data_source` | development → `development_data`; final test → `final_validation_data`; external standard → `predefined_external_standard`; unstated → `unclear` | R4a |
| threshold `role` | `deployable_rule` only if set on development data or an external standard **and** the stated purpose is not comparison; otherwise `comparison_operating_point` | A5, C4, C1 |
| primary threshold analysis | Among **`selected_threshold`** analyses supporting the primary results, the first `deployable_rule`; otherwise the first reported. `argmax` analyses are never primary | A4, A5, D1 |
| summary threshold fields | `not_applicable` if threshold-free; else from the primary selected-threshold analysis if there is one; else `not_applicable` if there are `argmax` analyses; else `not_reported_in_accessible_text` | C2, D1 |
| `threshold_decision_basis` | `threshold_free` · `selected_threshold` (any selected-threshold analysis) · `argmax` (argmax analyses only) · `not_reported` (no analyses, not threshold-free) · `not_accessible` | D1 |

Every rule cites the pilot decision it came from. Changing a rule means changing code and its tests; gold labels are re-derived from gold facts with the same functions.
