# Study Audit Rubric v0.6 — facts in, labels by code

**Status:** **frozen 2026-12-17** (draft 2, unchanged). Draft 1 and draft 2 were run on discovery2 (`docs/changelog_v06.md`); draft 2 sharpens L2c and L2d. Built on development papers only (round-1 discovery 20, round-1 holdout 20, discovery2 65). Nothing from holdout2 was read for v0.6. Output contract unchanged from v0.5 (`AuditFactsV5`, `schema_v5.py`): every change below is wording the model reads, so no derived-label code changes. Any further change belongs in v0.7.

**Changes from v0.5** (evidence: `docs/gold_review_discovery2.md`, `docs/changelog_v06.md`):

| ID | Change | Why |
|---|---|---|
| L | Leakage severity levels L1–L4 with examples; `not_assessable` only when the separation of evaluation data is not described at all. Draft 2: L2c covers data with several items per patient and no patient-level split even when the split unit is not named (a concern, not a reporting gap); L2d is decided by the stated scope of a label-using step, not its place in the text | Most disputed gold field (33/65 papers); v0.5 leakage 44% correct on discovery2. Most frequent errors: `no_concern` → `not_assessable` (28 runs, 10 papers), `potential` → `no_concern` (24 runs), `confirmed` → `potential` (14 runs). Owner approved 2026-12-16 |
| V | A same-source set whose results are reported is a final-evaluation cohort even if it was also used to choose the model; the choice is recorded under leakage (L2a) | Gold adjudication rule V (3 papers). Owner approved |
| T | A cut-off computed on the evaluated set itself (Youden point of each test ROC, median of test predictions) has `selection_data: final_test_data` | Gold adjudication rule T (3 papers) and decision A. Owner approved |
| E | `external_not_performed_quote` covers an explicit statement that evaluation used only the same dataset or facility; "needs validation in future" does not count | Gold adjudication rule E (3 papers); v0.5 missed `explicitly_not_performed` in 18 runs (6 papers). Owner approved |
| C | A dataset with simulated or synthetic outcome labels is not a cohort | Gold decision C. Owner approved |
| S | Downstream analyses on model-derived variables (a survival cut-off, a univariate biomarker ROC cut-off) are not threshold analyses of the evaluated model | Gold decision D and `39102514`. Owner approved |
| N1 | Any single-operating-point metric of the evaluated model (sensitivity, specificity, accuracy, PPV, NPV, F1, confusion matrix) makes the evaluation not threshold-free, even when AUC is the headline metric | discovery2: gold `selected_threshold` recorded as `threshold_free` in 24 runs (8 papers). Owner approved 2026-12-16 |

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

List the datasets of the **primary-task model only** (C5). Exclude auxiliary models (report-labeling NLP, image/view filters, site classifiers), simulation or sensitivity experiments, and **datasets whose outcome labels are simulated or synthetic** (these are not validation of any kind, even if from another source) [C]; mention them in `assessment_note` if relevant. If several primary-task models exist (e.g. one per site), list each one's final-evaluation cohorts.

For each cohort:

| Fact | Values | How to decide |
|---|---|---|
| `role` | `training` · `development_tuning` · `final_performance_evaluation` | By **use**, not by the authors' name. A "validation" set used only for hyperparameters or thresholds, whose results are not reported as model performance, is `development_tuning` [P6]. **A set whose results are reported as the model's performance is `final_performance_evaluation`, even if it was also used to choose the model, features or threshold; record that choice under leakage (L2a)** [V] |
| `source_relation` | `same_source_as_development` · `different_source` · `unclear` | Is this cohort's source among the development sources the paper lists? A separately sampled, non-overlapping set from the same source is **same source**, even if called "independent" [R1] |
| `separation_level` | `site_or_source_level` · `temporal` · `patient_level` · `image_or_record_level` · `not_established` | The strongest separation the text states. Image non-overlap ≠ patient non-overlap. `temporal` only if time separation from development data is explicit. A different-source cohort is at least `site_or_source_level` |
| `evidence` | verbatim quotes | Sentences that establish the cohort, its use and its source |

`source_relation` and `separation_level` are required for tuning and final-evaluation cohorts.

### 2.2 Tuning and external-validation statements

- `development_tuning_quote`: only for tuning done **without** a separate tuning cohort (e.g. cross-validation inside the training cohort).
- `development_tuning_method`: a short description whenever any tuning is reported (tuning cohort or tuning quote); otherwise `null`.
- `external_not_performed_quote`: only for an **explicit** author statement that external validation was not performed. This includes an explicit statement that the evaluation used only the same dataset, institution or facility ("our model was only validated on data from a single centre"). A statement that the model **still needs** external validation ("future multicentre validation is required") is **not** enough: leave `null` [E].

### 2.3 Thresholds (`threshold_analyses`, `evaluation_is_threshold_free`)

One entry per **decision-making analysis** of the **evaluated model** (not a comparator) [R4c]: every result reported at a single operating point or as hard class decisions.

**Not the evaluated model [S]:** downstream statistical analyses of variables derived from the model (e.g. Kaplan–Meier groups split on a model-derived feature in a separate survival analysis, a univariate ROC cut-off for a single biomarker) and repeated train/test splits used only to report performance. They are not threshold analyses and not tuning. Exception: when the model's **own output score** is cut into risk groups and those groups are reported as the model's result, that is a `selected_threshold` analysis (D4 below).

| Fact | Values | How to decide |
|---|---|---|
| `kind` | `selected_threshold` · `argmax` | `selected_threshold`: a cut-off on a score or probability was chosen, whether or not the paper says how (Youden, 0.5, fixed sensitivity, guideline cut-off). `argmax`: the predicted class is the most probable of **more than two** classes, or the top-k; no cut-off is chosen. **A task with more than two classes, reported with accuracy, sensitivity, F1 or a confusion matrix, with no cut-off stated anywhere, is `argmax`.** A binary task is never `argmax` [D1] |
| `criterion_quote` | quote or `null` | Sentence stating **how** the threshold was chosen ("set to 80% sensitivity", "selected to match clinician specificity") |
| `selection_data` | `development_data` · `final_test_data` · `external_standard` · `unstated` | Which data the threshold was set on, as stated. **A cut-off computed on the evaluated set itself is `final_test_data`**: the Youden point of each test-set ROC curve, the median of the test-set predictions, a threshold optimised on a cohort whose results are reported [T] |
| `selection_data_quote` | quote or `null` | Required unless `unstated` |
| `stated_purpose` | `comparison` · `intended_use` · `unstated` | The purpose the authors give **for this threshold or operating point itself** ("operating point chosen to allow comparison with graders" vs "high sensitivity is a prerequisite for screening"). A reason for choosing a **metric** is not a threshold purpose: "we evaluated using AUROC and F1 to compare with the literature" → `unstated` [A7] |
| `stated_purpose_quote` | quote or `null` | Required unless `unstated`; the sentence must be about the threshold/operating point [A7] |
| `supports_primary_results` | true/false | Is this analysis part of the paper's primary results? |
| `evidence` | quotes | Sentence(s) showing the analysis exists; for `argmax`, a sentence showing the multiclass task or the argmax/top-k decision |

For `argmax` analyses, `criterion_quote`, `selection_data_quote` and `stated_purpose_quote` are `null`, `selection_data` and `stated_purpose` are `unstated` (there is no selection to describe) [D1]. A paper can have both kinds, e.g. a binary screening model with a fixed specificity and a separate multiclass tissue-of-origin model: record each.

Set `evaluation_is_threshold_free = true` and leave `threshold_analyses` empty when **every reported performance result of the evaluated model is threshold-free**: ROC or sensitivity–specificity curves, AUC, time-dependent AUC, the concordance index (C-index), Brier score or integrated Brier score, calibration curves or slopes, decision curves, or other metrics computed over all thresholds, with **no single operating point or class decision of the evaluated model** reported [D4].

**[N1]** If the evaluated model has **any** result at a single operating point (sensitivity, specificity, accuracy, PPV, NPV, F1, a confusion matrix, "correctly classified" counts), the evaluation is **not** threshold-free, even when AUC is the main metric: record each such result as an analysis (`selected_threshold`, or `argmax` for more than two classes).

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

### 2.4 Leakage (the one judgment the model still makes) [L]

Decide in this order: first, is the separation of evaluation data described at all (else L4)? Then, did evaluation data enter fitting (L1)? Then, does a described step create risk without showing that (L2)? Otherwise L3.

| Level | `leakage_concern` | Use when | Example text |
|---|---|---|---|
| L1 | `confirmed_procedural_issue` | The text shows evaluation data entered fitting: **(a)** derived copies of evaluation items are in the training data (augmentation or oversampling, then the split); **(b)** the authors state that the same patients are in training and evaluation sets; **(c)** there is no held-out data at all: label-using selection and the reported evaluation are on the same data | "Images were augmented ten-fold and then randomly divided 80/20 into training and test sets." |
| L2 | `potential_concern` | A described procedure or explicit ordering creates risk without showing that evaluation data were fitted: **(a)** the model, features or threshold were chosen by performance on the set whose results are reported; **(b)** unsupervised preprocessing (normalisation, ComBat, PCA) stated as run on the whole data before the split; **(c)** the text shows that the data being split hold **several items per patient** (slices or patches from each scan, epochs from each recording, several admissions or visits per patient) and **no patient-level split is stated**, whether or not the split unit is named; this is a concern, **not** a reporting gap; **(d)** a **label-using step** (supervised feature selection such as LASSO, SVM-RFE or univariate tests; oversampling such as SMOTE) is described as applied to the whole dataset or population ("reducing the features to 1000 per sample", "balancing the population"), the reported performance comes from cross-validation or a split of that same data, and nothing says the step was repeated inside each training fold. Decide (d) by the stated scope of the step, not by where it appears in the text | "The best of three models on the test set was retained." · "Each MRI volume was converted to 2D slices; the dataset was split 70/15/15." · "SVM-RFE reduced the features from 6670 to 1000 per sample; we used stratified 5-fold cross-validation." |
| L3 | `no_concern_identified` | The separation is described and no described step raises a concern. Never means "leakage impossible". **Unstated fitting data for a transformation is a reporting gap, not a concern** (`leakage_reporting_gaps`) [R3a]. Minor unsupervised settings (target voxel spacing from the dataset median, image size) are not a concern | "Patients were split 70/30 at the patient level; normalisation parameters were computed on the training set." · "Features were selected on the training set and tuned by 5-fold cross-validation; performance is reported on the held-out test set." (cross-validation only tunes; the reported test set took no part in selection) |
| L4 | `not_assessable` | **How the evaluation data were separated from the training data is not described at all.** Thin Methods that do describe the split are L3 or L2, not L4 | "A CNN was trained and achieved 94% accuracy." (no split described) |

**Line between L1 and L2.** L1 means evaluation data were (or certainly were partly) used for fitting. Choosing among a few candidates on the reported set inflates the estimate, but is a selection effect, not training on the evaluation data: L2.

Quote the step behind an L1 or L2 in `leakage_quotes` and summarise it in `leakage_procedure_summary`.

- Section order is not processing order [A3]: an ordering counts only if the text states it ("then", "after", "before splitting").
- Not leakage [R6]: confounding/shortcut learning, selection bias, reference-standard problems, operating points used only for reporting [C1].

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

Section 3 is unchanged from v0.5. Every rule cites the pilot decision it came from. Changing a rule means changing code and its tests; gold labels are re-derived from gold facts with the same functions.
