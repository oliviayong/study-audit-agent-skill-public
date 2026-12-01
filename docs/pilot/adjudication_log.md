# Pilot Adjudication Log

Decisions made while revising the rubric on the five-paper pilot (`pilot5_label_review_v0.1.md`). Each entry keeps the **previous provisional label**, the **decision**, the **evidence** (target paper only), and any **rule** adopted for rubric v0.3. Earlier labels are never overwritten.

Pilot papers are **development data only**. They must not enter the locked holdout set.

| ID | Paper | Question | Decision | Date |
|---|---|---|---|---|
| A1 | Gulshan 2016 (PMID 27898976) | Is EyePACS-1 internal performance validation? | Yes. `validation_type` → `internal_and_external` | 2026-11-24 |
| A2 | Weng 2017 (PMID 28376093) | How to label the thresholds (7.5% guideline vs ML "corresponding thresholds")? | `insufficient_evidence` / `unclear`; inferred test-set alert-count matching logged; add `threshold_role` | 2026-11-24 |
| A3 | Weng 2017 (PMID 28376093) | Is median imputation with an unspecified fitting cohort a leakage concern? | No: `no_concern_identified` plus a reporting gap | 2026-11-24 |
| B1 | Esteva, Zech, Rajkomar | One-pass labeling under rubric v0.3 | All three summary `validation_type` labels match the first pass | 2026-11-24 |
| C1 | Zech 2018 | Is a test-label reporting operating point leakage? | No; note optimistic threshold-dependent metrics | 2026-11-24 |
| C2 | Esteva 2017 | Status for threshold-free evaluation? | `not_applicable` (three-way rule) | 2026-11-24 |
| A4 | Rajkomar 2018 | Which threshold analysis do the summary fields describe? | The one behind the primary results; per-analysis records for the rest | 2026-11-24 |
| A5 | Gulshan 2016 | Role of two development-set operating points with different stated purposes; which is primary? | Role follows stated purpose; co-primary tie-break prefers `deployable_rule` | 2026-11-26 |
| C3 | Rajkomar 2018 | Does a stated selection criterion with unstated data count as `reported`? | Yes: `reported` / `unclear`; Rajkomar gold corrected | 2026-11-26 |
| C4 | Zech 2018 | Can a threshold set on the test data be a `deployable_rule` if its stated purpose is use? | No: always `comparison_operating_point` (A5 wording fixed) | 2026-11-26 |
| C5 | Zech 2018 | Which models' cohorts and thresholds are recorded? | Primary-task model only; auxiliary models and simulations out of scope | 2026-11-26 |
| C6 | Rajkomar 2018 | Threshold status when the data is stated but the criterion is not | `reported` if criterion OR selection data is stated (refines C3) | 2026-11-26 |
| A6 | Rajkomar 2018 | Which co-primary threshold analysis is the summary? | A5 tie-break applies: the deployable F1 threshold (`reported` / `development_data` / `deployable_rule`) | 2026-11-26 |
| D1 | All | Should the model apply rubric rules itself? | No: v0.4, model extracts facts, code derives labels | 2026-11-26 |

**Process change (2026-11-24).** After A1–A3, the remaining pilot papers (Esteva, Zech, Rajkomar) are labeled in **one pass under rubric v0.3**. A paper is escalated to a separate adjudication entry only if a rule cannot decide a field, two rules conflict, or a new case appears.

---

## A1 — Gulshan 2016: classification of EyePACS-1

**Status:** decided (human-confirmed, 2026-11-24)
**Source:** primary paper Methods only (local copy, not redistributed)

### Evidence (verbatim, Methods > Data Sets / Development of the Algorithm)

- Development sources: "For algorithm development, macula-centered retinal fundus images were retrospectively obtained from EyePACS in the United States and 3 eye hospitals in India (Aravind Eye Hospital, Sankara Nethralaya, and Narayana Nethralaya)…"
- EyePACS-1: "The first deidentified data set consisted of a random sample of macula-centered images taken at EyePACS screening sites between May 2015 and October 2015." / "This data set did not overlap with the EyePACS data used in development."
- Messidor-2: "The images were obtained between January 2005 and December 2010 at 3 hospitals in France…"
- Tuning: "The development set was divided into 2 parts: (1) training: 80% of the data was used to optimize the network weights and (2) tuning: 20% of the data was used to optimize hyperparameters (such as early stopping for training, image preprocessing options)."
- Threshold: "…2 operating points for the algorithm were selected from the development set."

### Per-cohort classification

| Cohort | Role | Relation to development data | Supported separation | Class |
|---|---|---|---|---|
| 20% tuning split | Hyperparameters, early stopping, preprocessing | Part of development data | — | Development tuning |
| EyePACS-1 | Final performance evaluation; operating points fixed beforehand | Same source (EyePACS) | Image level (explicit). Patient level not stated. Development collection dates not reported, so no temporal separation is established | **Internal validation** (same-source held-out) |
| Messidor-2 | Final performance evaluation | Different source (3 hospitals in France), not among the listed development sources | Site/source level; different period (2005–2010) | **External validation** |

### Label changes

| Field | v0.1 provisional | A1 decision |
|---|---|---|
| `validation_type` | `external_validation` | **`internal_and_external`** |
| `development_tuning_status` | `reported` | `reported` |
| `internal_validation_status` | `not_reported_in_accessible_text` | **`reported`** |
| `external_validation_status` | `reported` | `reported` |
| `external_data_independence` | — | `independent` |
| `external_independence_scope` | — | `site_or_source_level` (principal external cohort: Messidor-2) |
| `threshold_selection_status` | `reported` | `reported` |
| `threshold_selection_data_source` | `development_data` | `development_data` |
| `leakage_concern` | — | `no_concern_identified` (reported steps only) |

### Reporting gaps (not leakage labels; see rule R3)

- Patient-level overlap between EyePACS development data and EyePACS-1 is not addressed. EyePACS is routine screening, so repeat visits are possible. Only image-level non-overlap is stated.
- Messidor-2's exclusion from development is inferred from the exhaustive list of development sources, not stated explicitly. Record this in `external_independence_limitations`.

### Rule adopted for rubric v0.3 (R1, same-source held-out)

> A final performance evaluation on a separately sampled, non-overlapping cohort from the **same data source** as development is **internal validation**. External validation requires (a) a source not among the development sources, or (b) explicitly documented temporal separation from the development data. Image-level non-overlap alone supports only `image_or_record_level` separation. Classify cohorts by **role**, not by the authors' label (e.g. "clinical validation").

Checked against the other pilot papers: Esteva (held-out test, internal), Zech (NIH/MSH test internal, IU external), Rajkomar (10% test, internal), Weng (CPRD 25%, internal). There are no conflicts with the first-pass assessments.

### Consequences

- **Narrative correction.** The v0.1 live output's `internal_and_external` matched this decision, but its cited evidence was the 80/20 tuning split, so the label was right and the reasoning wrong. The v0.2 tuning rule then produced `external_validation` by treating EyePACS-1 as external. The error-analysis story in `README.md` and `docs/case_study_gulshan_2016.md` must be updated: label accuracy alone is insufficient, and evidence must be checked.
- **Schema.** A single `external_independence_scope` loses EyePACS-1's image-level information. This supports per-cohort evaluation records (rule R5) in schema v0.3.

---

## A2 — Weng 2017: threshold selection

**Status:** decided (human-confirmed, 2026-11-24)
**Source:** PMC5380334 (PLOS ONE, CC BY): Methods, Results, S1 Text, S2 Table

### Evidence

- Methods > Statistical analysis: "Additionally, using thresholds corresponding to the 10-year CVD risk of > 7.5% as recommended by the ACC/AHA guidelines for initiating lipid lowering therapy, binary classification analysis was used to compare observed and expected prediction of cases and non-cases in the validation cohort."
- S2 Table, "Corresponding Thresholds": ACC/AHA 7.5%; random forest 71%; logistic regression 10%; gradient boosting 70%; neural networks 32%.
- Predicted positives (TP + FP) in the validation cohort: ACC/AHA 27,122; RF 27,122; LR 27,122; GBM 27,124; NN 27,122.

### Finding beyond the first pass

The pilot's first pass recorded the threshold as the 7.5% ACC/AHA guideline cutoff. That holds only for the **ACC/AHA comparator**. The four **evaluated ML models** used different "corresponding" thresholds. Their almost identical predicted-positive counts indicate that each ML threshold was set on the **validation cohort** to flag the same number of patients as the comparator (an equal alert budget). This is an **inference from S2 Table arithmetic**; the paper never states how the correspondence was defined.

- Not label leakage: count matching uses the score distribution, not outcome labels.
- It does limit interpretation. The reported sensitivity, specificity, PPV and NPV come from test-set-derived comparison operating points, not a pre-specified deployable rule (same issue as Zech, P5).

### Labels

| Field | v0.1 first pass | A2 decision |
|---|---|---|
| `threshold_selection_status` | (7.5% guideline) | **`insufficient_evidence`**: thresholds are mentioned, but the selection procedure is not described |
| `threshold_selection_data_source` | — | **`unclear`**. Inferred (not labeled): validation cohort, alert-count matching |
| `threshold_role` (new, v0.3) | — | `comparison_operating_point` |
| Comparator (ACC/AHA) threshold | — | `predefined_external_standard` (recorded in the cohort/comparator notes; not the evaluated model) |

### Rules adopted for rubric v0.3

- **R4a.** Add `predefined_external_standard` to `threshold_selection_data_source`, for thresholds fixed by an external guideline or standard.
- **R4b.** Add `threshold_role` ∈ {`deployable_rule`, `comparison_operating_point`, `not_applicable`}. Two independent pilot cases (Weng, Zech) justify the field.
- **R4c.** Label the threshold of the **evaluated model**, not of a comparator. A procedure inferred from tables or numbers stays `insufficient_evidence` / `unclear`; log the inference in the rationale.

---

## A3 — Weng 2017: median imputation and leakage

**Status:** decided (human-confirmed, 2026-11-24)
**Source:** PMC5380334: Methods and S1 Text

### Evidence

- Methods > Risk factor variables: "In nine of the additional continuous variables, there were some levels of missing data. Median imputation, a common approach to dealing with missing values in machine-learning algorithms was used." / "Dummy variables were created to indicate whether these continuous variable values were missing."
- Methods > Machine-learning algorithms: "The 'training' cohort was derived from random sampling of 75% of the extracted CPRD cohort, and the 'validation' cohort comprised the remaining 25%." / "Each model's hyper parameters were determined by using a grid search and two fold cross-validation on the training cohort…"
- S1 Text (Model Development Process) describes partitioning into training and validation data. It does **not** say whether medians were computed before or after the split, or on which data.

### Reasoning

- The fitting data for the medians are not stated anywhere in the main text or S1 Text.
- **Section order is not procedure order.** Imputation appears in an earlier section than the split. That reflects how the paper is organized and is not evidence that imputation came before splitting.
- Under R3 this is a **reporting gap**, not a described risky operation.
- Other steps reviewed, no concern: tuning only within the training cohort; variables chosen from literature and clinicians (no data-driven feature selection); missing-indicator dummies.

### Labels

| Field | v0.1 first pass | A3 decision |
|---|---|---|
| `leakage_concern` | `potential_concern` (provisional) | **`no_concern_identified`** (reported steps only) |
| `leakage_reporting_gaps` (new, v0.3) | — | "Data used to compute imputation medians (full cohort vs training only) not reported in main text or S1 Text." |
| `leakage_uncertainties` | — | If the medians came from the full cohort, a minor test-set information leak is possible; it cannot be excluded or confirmed. |

### Other Weng fields (P6: role, not name)

| Field | Label | Basis |
|---|---|---|
| `validation_type` | `internal_validation` | The 25% "validation" cohort is a random split of the same CPRD cohort, used as the final test |
| `development_tuning_status` | `reported` | Grid search with two-fold CV within the training cohort |
| `internal_validation_status` | `reported` | 25% validation cohort |
| `external_validation_status` | `not_reported_in_accessible_text` | No other source. The Discussion's "independent dataset" refers to the random split |
| `external_data_independence` / `external_independence_scope` | `not_applicable` / `not_applicable` | No external validation |

### Rule adopted for rubric v0.3

- **R3a.** `potential_concern` requires a **described procedure or explicit ordering** that implies risk (e.g. "imputation was applied to the full dataset before splitting"). An unspecified fitting cohort is a **reporting gap** (`leakage_reporting_gaps`). The order of sections in the paper is not evidence of processing order.

---

## B1 — One-pass labeling under rubric v0.3 draft: Esteva, Zech, Rajkomar

**Status:** decided 2026-11-24 (human-confirmed, including C1, C2 and A4).
**Sources:** Zech, PMC6219764 (PLOS Med, CC BY); Rajkomar, PMC6550175 (npj Digit Med, CC BY) plus supplementary PDF; Esteva, PMC8382232 (author manuscript; read locally, not redistributed).

### Esteva 2017 (PMID 28117445)

Per-cohort records:

| Cohort | Role | Source relation | Separation | Evidence |
|---|---|---|---|---|
| 127,463-image dataset, ninefold CV | Final performance evaluation (three-way / nine-way classification) | Same source | Lesion groups (connected components) kept within one fold | "We validate the effectiveness of the algorithm in two ways, using nine-fold cross-validation." / "Connected components of this graph were not allowed to straddle the train/validation split…" |
| Biopsy-proven test sets (Stanford, Dermofit, ISIC) | Final performance evaluation (vs dermatologists) | **Same source**: the development dataset also comes from ISIC, Dermofit and Stanford | Lesion level ("same lesion, multiple viewpoints") | "The test sets all came from independent, high-quality repositories of biopsy-proven images—the Stanford Hospital, the University of Edinburgh Dermofit Image Library and the ISIC Dermoscopic Archive. No overlap (that is, same lesion, multiple viewpoints) exists between the test sets and the training/validation data." |

The authors call the test repositories "independent", but those repositories are also development sources. Under R1 and P6 the test sets are **internal** (same-source held-out).

| Field | Label |
|---|---|
| `validation_type` | `internal_validation` |
| `development_tuning_status` | `not_reported_in_accessible_text` (hyperparameters given as fixed values; no selection procedure described) |
| `internal_validation_status` | `reported` |
| `external_validation_status` | `not_reported_in_accessible_text` |
| `external_data_independence` / scope | `not_applicable` / `not_applicable` |
| `threshold_selection_status` | `not_applicable` (C2: threshold swept 0–1; no operating point selected) |
| `threshold_selection_data_source` / `threshold_role` | `not_applicable` / `not_applicable` |
| `leakage_concern` | `no_concern_identified` |
| `leakage_reporting_gaps` | Patient-level separation of the test sets not stated (only same-lesion non-overlap) |
| Not leakage (R6) | Blurry and far-away images removed from test/validation but kept in training (selection, not leakage) |

### Zech 2018 (PMID 30399157)

| Cohort | Role | Source relation | Separation | Evidence |
|---|---|---|---|---|
| NIH/MSH train 70% | Training | — | — | "all NIH and MSH patients were separated into fixed train (70%), tune (10%), and test (20%) groups" |
| NIH/MSH tune 10% | Development tuning (early stopping / LR decay on "validation loss": role, not name) | Same source | Patient level | "training was stopped after three epochs with no improvement in validation loss" |
| NIH/MSH test 20% | Final performance evaluation | Same source | Patient level | "Test data were not available to CNNs during model training…" |
| IU | Final performance evaluation (pneumonia) | Different source | Site/source level | "In the case of pneumonia detection, 100% of IU data was reserved for use as an external test set." |

| Field | Label |
|---|---|
| `validation_type` | `internal_and_external` |
| `development_tuning_status` | `reported` |
| `internal_validation_status` | `reported` |
| `external_validation_status` | `reported` |
| `external_data_independence` / scope | `independent` / `site_or_source_level` (principal external cohort: IU) |
| `threshold_selection_status` | `reported`: "The classification threshold was set to ensure 95% sensitivity on each test set to simulate model use for a theoretical screening task." |
| `threshold_selection_data_source` | `final_validation_data` (explicit) |
| `threshold_role` | `comparison_operating_point` |
| Limitation (C1) | Sensitivity/specificity/accuracy at a test-label 95%-sensitivity point are optimistic for a deployed rule; AUC unaffected |
| `leakage_concern` | `no_concern_identified` |
| Not leakage (R6) | Hospital-system confounding / shortcut learning, which is the paper's own finding; test-set operating points used for reporting |
| Reviewed, no concern | Frontal-view filter CNN trained partly on IU images, using view labels only, not pneumonia labels |

### Rajkomar 2018 (PMID 31304302)

| Cohort (per hospital) | Role | Source relation | Separation | Evidence |
|---|---|---|---|---|
| Development 80% | Training | — | — | "Patients were randomly split into development (80%), validation (10%), and test (10%) sets." |
| Validation 10% | Development tuning (role, not name) | Same source | Patient level | Suppl.: "The hyperparameters were found via a Gaussian-process based hyperparameter search on each dataset's validation performance." |
| Test 10% | Final performance evaluation | Same source | Patient level | "To prevent overfitting, the test set remained unused (and hidden) until final evaluation." |

The two hospitals were modelled and reported separately; no cross-site transfer test was found.

| Field | Label |
|---|---|
| `validation_type` | `internal_validation` |
| `development_tuning_status` | `reported` (stage-2 evidence: supplement) |
| `internal_validation_status` | `reported` |
| `external_validation_status` | `not_reported_in_accessible_text` |
| `external_data_independence` / scope | `not_applicable` / `not_applicable` |
| `threshold_selection_status` (summary, A4) | `insufficient_evidence`: primary tasks report a work-up-to-detection ratio at 80% sensitivity without stating where the threshold was set |
| `threshold_selection_data_source` (summary) | `unclear` |
| `threshold_role` (summary) | `comparison_operating_point` |
| Per-analysis record: diagnosis F1 | `reported` / `development_data` / `deployable_rule` (fixed on tuning data before the test): "we used a single threshold picked on the validation set for all classes" (validation = tuning role) |
| `leakage_concern` | `no_concern_identified` |
| Safeguards stated | Test hidden until final evaluation; billing codes from the index stay excluded; token vocabulary from the training set; baseline standardization "based on values for each hospital's data on the development set" (suppl.) |
| `leakage_reporting_gaps` | Data used for the main model's value-quantile tokens not stated in that passage (the baseline section says training set) |

### Decided items (2026-11-24)

- **C1 (rubric wording; Zech).** §5 says a test-set comparison point set *without labels* is not leakage. Zech's 95%-sensitivity point **uses test labels**. Proposed clarification: an operating point set on test data **with or without labels** is not leakage when used only to report metrics (R6), but threshold-dependent metrics (sensitivity, specificity, accuracy) at that point are optimistic and must be noted as a limitation. Tuning a *deployable rule* on test labels remains a test-reuse issue.
- **C2 (rubric wording; Esteva).** v0.3 has no status for an explicitly **threshold-free** evaluation (curves swept over all thresholds, AUC only). Proposed: `threshold_selection_status = not_applicable` when evaluation is explicitly threshold-free; `insufficient_evidence` when thresholded metrics are reported without a selection procedure; `not_reported_in_accessible_text` when thresholds are not mentioned.
- **A4 (rule gap; Rajkomar).** The summary threshold fields hold **one** threshold, but Rajkomar has two threshold analyses:
  1. Alert at 80% sensitivity (work-up-to-detection ratio, primary tasks): selection data not stated → `insufficient_evidence` / `unclear` / `comparison_operating_point`.
  2. Diagnosis F1: "we used a single threshold picked on the validation set for all classes" → `reported` / `development_data` (validation = tuning role).
  **Decision:** the summary fields describe the analysis behind the paper's **primary** results (analysis 1); every threshold analysis keeps its own per-analysis record. Added to rubric v0.3 §5.

---

## A5 — Gulshan 2016: threshold role and co-primary operating points

**Status:** decided (human-confirmed, 2026-11-26)
**Trigger:** live smoke test (`results/pilot_v03/smoke`, gpt-6.1-terra). The model's only mismatch with gold was `threshold_role`, the one Gulshan field marked `derived_not_adjudicated`.

### Evidence (paraphrased; publisher copyright)

Methods > Development of the Algorithm: both operating points were selected from the development set. The first approximated the ophthalmologists' specificity (about 98%) "and allowed for better comparison" with the graders. The second corresponded to 97% sensitivity because high sensitivity is a prerequisite for a potential screening tool. Both points are reported as primary results.

### Finding

- The gold record merged the two points into one `deployable_rule` analysis, mixing up *where* a point was set (development data) with *what it is for*. The model's reading was right: the two points have different stated purposes.
- Rubric gap: A4 did not say which analysis the summary describes when several equally support the primary results.

### Decision

- **Role follows the stated purpose**, not the data the point was set on. Points with different purposes are separate threshold analyses.
- **Co-primary tie-break:** mark the `deployable_rule` analysis as `is_primary` when one exists; otherwise the first reported.

### Gold change (`gold/pilot_v03/gulshan2016.json`)

| Threshold analysis | `is_primary` | status / data source / role |
|---|---|---|
| Operating point matching ophthalmologist specificity | no | `reported` / `development_data` / `comparison_operating_point` |
| 97%-sensitivity operating point (screening use) | **yes** | `reported` / `development_data` / `deployable_rule` |

The summary labels are unchanged (`deployable_rule`). `threshold_role` is no longer listed under `derived_not_adjudicated`.

Rubric v0.3 §5 and the v0.3 prompt rules were updated. The model's smoke-test output (first point marked primary) would still mismatch under the tie-break, which is the intended test of the new rule in the next run.

---

## B1 live run review and C3–C5 (2026-11-26)

**Run:** `results/pilot_v03/B1_run1` (gpt-6.1-terra, Methods only, rubric v0.3 incl. A5). **43/50 fields** against the gold at that time. Each of the 7 mismatches was traced to a cause:

| Paper | Field(s) | Cause | Action |
|---|---|---|---|
| Rajkomar | `threshold_selection_status` | **Gold error**: the rubric already allowed `reported` + `unclear`; A4 conflated "data source not stated" with "procedure not stated" | C3; gold corrected |
| Zech | `threshold_role` | **Rubric wording flaw (A5)**: "role follows purpose, not data" let a test-set threshold "set to simulate model use" become `deployable_rule`, contradicting the definition (set before final evaluation) | C4 |
| Weng | three threshold fields | **Methods-only limitation**: Methods reads as if ML models use the 7.5% guideline cutoff; the per-model thresholds are only visible in S2 Table. The model was confident, so no evidence gap was flagged and fallback could not trigger (documented limitation, now with a real case) | Gold unchanged |
| Esteva | `validation_type`, `internal_validation_status` | **Methods-only limitation**: ninefold CV is described in the main text, not Methods; "Our dataset comes from…" is ambiguous about whether it covers the test sets. Gaps were flagged, so B2 fallback is the test | Gold unchanged |

Also observed: for Zech the model listed 36 cohorts, including auxiliary models (report-labeling NLP, frontal-view filters, site classifier) and the engineered-prevalence simulations. Summary labels were unaffected, but record scope was undefined → C5.

### C3 — `reported` means the selection criterion is stated

`threshold_selection_status = reported` when the text states the selection criterion (e.g. "an alert with 80% sensitivity"), even if the data it was set on is not stated (`threshold_selection_data_source = unclear`). Weng stays `insufficient_evidence`: "corresponding thresholds" states no criterion.

**Gold change (Rajkomar):** summary and primary analysis `insufficient_evidence` → **`reported`** (data source `unclear`, role `comparison_operating_point` unchanged).

### C4 — test-set thresholds are never deployable rules

A threshold set or adjusted on the final test data is always `comparison_operating_point` (C1), whatever purpose is stated. The A5 purpose rule applies only to thresholds fixed before final evaluation. Zech gold unchanged (`comparison_operating_point`).

### C5 — record scope

Cohort and threshold records cover only the model for the paper's primary prediction task. Auxiliary models and simulation or sensitivity experiments are not listed, only mentioned in `assessment_note`. Several primary-task models (e.g. one per site) each keep their final-evaluation cohorts.

**Updated:** rubric v0.3 (§2 scope, §5), v0.3 prompt rules, `gold/pilot_v03/rajkomar2018.json`. The comparison script now matches cohorts by presence of internal/external evaluation rather than counts.

---

## B2 live run review, C6, A6 and design decision D1 (2026-11-26)

**Run:** `results/pilot_v03/B2_run1` (gpt-6.1-terra, Methods + same-paper fallback, rubric v0.3 with C3–C5). **44/50.** This is not comparable with B1, because the rules changed between the runs.

| Paper | Finding | Cause |
|---|---|---|
| Zech | 10/10; cohorts 36 → 11; role fixed | C4 and C5 worked |
| Gulshan | 10/10 (second time) | Stable |
| Esteva | Fallback invoked, but the second audit failed validation twice (`threshold_selection_method` filled while status was not reported). Methods-only result kept, `needs_review` | Model could not keep cross-field rules consistent; safety default worked |
| Weng | Fallback invoked (triggered by the external gap), unchanged | **Input preparation error**: companion input contained S1 Text but not S2 Table, where the decisive evidence is. Now added |
| Rajkomar | Model chose the F1 analysis as primary, then had to write data source `unclear` although "picked on the validation set" is stated | **Rule interaction**: C3 (criterion → status) plus the schema rule (non-reported status ⇒ data source unclear) erased a stated fact. A4 (decided before A5) also conflicted with the A5 tie-break |

### C6 — threshold status (refines C3)

`reported` if the selection **criterion or** the **data** it was set on is stated. `insufficient_evidence` only if neither is stated (Weng). Status and data source no longer constrain each other.

### A6 — Rajkomar primary threshold analysis

Both threshold analyses support primary results (four primary tasks). The A5 tie-break selects the deployable one: the diagnosis-F1 threshold fixed on the validation (tuning) set before testing. **Summary:** `reported` / `development_data` / `deployable_rule`. The 80%-sensitivity alert stays as a secondary record (`reported` / `unclear` / `comparison_operating_point`).

### D1 — design decision: facts in, labels by code (rubric and schema v0.4)

Across the smoke test, B1 and B2, 7 of 11 issues were in the threshold dimension, and each patch (A2, A4, A5, C1, C3, C4, C6) interacted with others. Root causes:

1. One status field encoded three independent facts (criterion stated? data stated? set before the test / purpose?).
2. The model was asked to apply policy rules, which it misapplied (Zech) or applied inconsistently across runs (Rajkomar).
3. Gold labels were written by hand, so they drifted when rules changed (Rajkomar A4 vs A5).

**Decision:** in v0.4 the model outputs only facts with verbatim quotes (`AuditFactsV4`). `schema_v4.derive_audit` applies every rule deterministically and builds a full v0.3-compatible record, so the judge, gate and fallback are unchanged and the v0.3 validators become assertions on the derivation. Gold v0.4 stores facts; labels are re-derived with the same code (`tests/test_schema_v4.py` pins all five pilot papers to the adjudicated labels). Each gold field records where its decisive evidence is (`label_evidence_location`), so scoring separates missing-input errors from reasoning errors.

Also added in v0.4: Structured Outputs strict mode (`--strict-output`), per-request timeout, per-paper and per-batch cost caps, and a per-call trace log (`*.trace.jsonl`).

## B1 ×3 live run review (v0.4) and A7 (2026-11-30)

Run `results/pilot_v04/B1_v04_x3` (Methods only, 5 papers × 3 runs, $0.35): 132/150 fields, Gulshan and Zech 30/30. Every Rajkomar error and every Weng error repeated in all three runs, so they are systematic (specification or input), not sampling noise.

### A7 — Rajkomar: a metric's purpose is not a threshold's purpose

**Evidence.** "…we evaluated the accuracy for each class using macro-weighted-AUROC and micro-weighted F1 score to compare with the literature." and "…we used a single threshold picked on the validation set for all classes."

**Finding.** In 3/3 runs the model set the F1 threshold's `stated_purpose = comparison` from the first sentence. That sentence gives the reason for choosing the **metrics** (AUROC is threshold-free, so it cannot describe a threshold). The v0.4 field definition did not say whose purpose counts, and its example ("to allow comparison") worked as a keyword. One wrong fact flipped the role to `comparison_operating_point`, so `pick_primary` fell back to the 80%-sensitivity alert and two summary fields were wrong.

**Decision.** `stated_purpose` is the purpose the authors give for **this threshold or operating point itself**; a reason for choosing a metric does not count. New fact `stated_purpose_quote` is required whenever the purpose is not `unstated`, so the purpose is now quote-checked and judgeable like every other fact. Rubric §2.3, schema, prompt and tests updated.

**Gold impact.** Rajkomar unchanged (purposes already `unstated`). Gulshan, Zech and the synthetic example reuse their criterion sentences as purpose quotes. Weng's analysis purpose ("binary classification analysis was used to compare observed and expected prediction") describes the analysis, not the threshold, so it becomes `unstated`; its derived labels are unchanged (data unstated → `comparison_operating_point`).

### Evidence citation fix (code, no rule change)

All 15 B1 gates were `needs_review`: `derive_audit` cited each cohort's first quote, which was often a sentence shared by several cohorts ("development images came from …"), so the judge saw an internal-validation claim backed by a development-data sentence. The derivation now cites the first quote specific to the cohort, and for thresholds the sentence stating the selection data (the judged claim names it). Labels are unaffected.

### C7 — Esteva: threshold-free is an observable test, not an author statement (refines C2)

**Finding.** In 3/3 B1 runs the model left `evaluation_is_threshold_free = false` with no threshold analyses, because the Methods never *explicitly* call the evaluation threshold-free; the derived status became `not_reported_in_accessible_text` instead of gold `not_applicable`. The model followed the word "explicitly" in rubric §2.3; the gold followed the intent.

**Decision.** `evaluation_is_threshold_free = true` when every reported performance result of the evaluated model is a curve or AUC (or another all-threshold metric) and no single operating point **of the model** is reported. No author statement is needed. Comparator operating points (Esteva's dermatologists plotted against the CNN's sensitivity–specificity curve) do not count. Rubric §2.3, schema description and prompt updated. Gold unchanged.

### Still open

- **Weng (3/3).** Known Methods-only limitation (B1 review above); compare B2 with the S2 Table.


## B2 ×3, B1 rerun with A7 + C7, and the v0.4 freeze (2026-11-30)

All runs: gpt-6.1-terra, judge on, 5 pilot papers × 3. Total spend for the three batches: $1.27.

| Run | Rubric | Fields | Methods-answerable | Cost |
|---|---|---|---|---|
| `B1_v04_x3` | v0.4 | 132/150 | 123/135 | $0.35 |
| `B2_v04_x3` (same-paper sections) | v0.4 | 130/150 | 122/135 | $0.55 |
| `B1_v04_A7C7_x3` | v0.4 + A7 + C7 | 130/150 | 126/135 | $0.37 |

Per paper (B1 → B1 with A7/C7): Gulshan 30 → 30, Zech 30 → 29, Rajkomar 24 → **30**, Esteva 24 → 20, Weng 24 → 21. (`B2_v04_x3` ran with the pre-A7 code; it was re-scored with `compare` after a scoring crash caused by editing the gold during the run. Derived gold labels are identical before and after A7.)

### What the rerun shows

- **A7 worked.** Rajkomar 9/9 in all three runs; the F1 threshold's purpose is `unstated` and the summary is the deployable F1 rule.
- **A7 side effect on Weng (3/3).** Now forced to quote a purpose, the model quotes the guideline's purpose ("…as recommended by the ACC/AHA guidelines for initiating lipid lowering therapy") as the purpose of the ML thresholds → `intended_use` → `deployable_rule`. That is the comparator's threshold (R4c), and from Methods alone the per-model thresholds are invisible (S2 Table). B2 with the S2 Table did not fix it either: the model kept reading the Methods sentence. Classified as **input limitation + R4c misapplication**; no further rule change.
- **C7 did not fix Esteva, for a reason the rubric does not cover.** The model now argues that the multiclass confusion matrix reports discrete predictions, so not every result is a curve/AUC. That is a fair reading: an argmax decision is neither a curve nor a selected threshold. This is a **rubric gap** (argmax / top-1 multiclass decisions), recorded as a known gap rather than patched on the development set. One Esteva run also mislabelled its test sets' source as unclear (validation fields 4/10, 1/3 runs: sampling noise). In B2 the main-text sections led all three runs to list Fig. 3 test sets with unclear source, so external fields became `insufficient_evidence`.
- **Zech leakage** `potential_concern` in 1/3 runs: sampling noise in the one judgment the model still makes.
- **Quality gate: 0/15 auto-release in every batch.** The citation fix made the cited sentences relevant, but each judged claim is composite (e.g. cohort + role + separation level, or data source + operating point) and the gate requires a **single** quote to support all of it. This is a gate/claim design issue (code), not a rubric rule; labels are unaffected.

### Freeze

**Rubric v0.4 is frozen** as of this entry: `references/audit-rubric-v04.md` sha256 `f775701f17508849…` (recorded per run as `rubric_sha256`), derivation `src/study_audit/schema_v4.py` sha256 `7ad0db0726ca0a1e…`. From here on:

1. No rule, definition or prompt change is made in response to these five papers. Gold v0.4 is fixed.
2. The holdout set is labelled and scored against this frozen version once; its results are reported whatever they are.
3. Known gaps carried into the holdout evaluation: argmax multiclass decisions (Esteva), comparator-threshold confusion when only Methods are read (Weng), composite-claim gate strictness, model-judged leakage.
4. A later rule change creates v0.5 and needs a fresh holdout.

Changes that do not alter derived labels (gate/judge claim construction, run controls, reporting) remain allowed and are logged separately.
