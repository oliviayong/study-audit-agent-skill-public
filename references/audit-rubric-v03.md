# Study Audit Rubric v0.3 (draft)

**Status:** draft, revised from v0.2.1 after the five-paper pilot (`docs/pilot/`). Not frozen.
**Supersedes for labeling:** `audit-rubric-v02.md`. v0.2 is kept unchanged as the frozen baseline.
**Output contract:** schema v0.3 (pending). New fields are marked **[v0.3]**.

Each rule cites the pilot case it came from (A# = adjudication log entry, P# = pilot review item).

---

## 1. Evidence scope: one paper, Methods first

- **One target paper only.** Never search, open, or use another paper (follow-ups, reproductions, reviews, cited references) to establish this study's methods.
- **Stage 1: Methods only.** Assess every criterion against the target paper's Methods first.
- **Stage 2: conditional same-paper fallback.** Only for criteria still unresolved, consult relevant sections of the **same paper**: Data/Datasets, Study Population, Experimental Setup, Supplementary Methods/Text/Tables, Appendix.
  - **Results** and **result tables** may confirm *which* evaluation was performed and its numbers. They cannot establish an unreported safeguard.
  - **Discussion** counts only as the authors' own stated limitations.
- Record `paper_id`, the section heading and a **verbatim quote** for every conclusion. Keep stage-1 and stage-2 provenance separate.
- Absent details are `not_reported_in_accessible_text` or `insufficient_evidence`, never proof that something was not done. A negative finding requires explicit author text.
- **Inference vs statement [A2].** A procedure you infer from numbers or tables (e.g. matching counts) is **not** `reported`. Label it `insufficient_evidence` / `unclear` and write the inference in the rationale.

## 2. Classify each evaluation cohort first, then aggregate [R1, A1]

Before assigning any summary label, list **every dataset or cohort** in a per-cohort record **[v0.3]**:

| Attribute | Values / content |
|---|---|
| `name` | Name as written by the authors |
| `role` | `training` · `development_tuning` · `final_performance_evaluation` |
| `source_relation` | `same_source_as_development` · `different_source` · `unclear` |
| `separation_level` | `site_or_source_level` · `patient_level` · `image_or_record_level` · `temporal` · `not_established` |
| `evidence` | Section and verbatim quote |

**Scope: the evaluated model only [C5].** Cohort and threshold records describe the model for the paper's **primary prediction task**. Auxiliary models (e.g. report-labeling NLP, view or quality filters, site classifiers) and simulation or sensitivity experiments are out of scope: do not list their datasets or thresholds; mention them in `assessment_note` if relevant. If a paper trains several models for the primary task (e.g. one per site), list each final-evaluation cohort that serves the primary task.

**Role, not name [P6].** Classify each cohort by what it is used for. A set the authors call "validation" may be a tuning set (used for model decisions) or a final test set. A set called "clinical validation" may be internal.

## 3. Validation taxonomy

1. **Development tuning**: data used for early stopping, hyperparameters, preprocessing options, operating thresholds or model choice. Never a performance validation by itself [R2].
2. **Internal validation**: a final performance evaluation (holdout, CV, bootstrap or similar) on data from the **same source** as development.
   - **Same-source held-out rule [A1].** A separately sampled, non-overlapping cohort from the same data source counts as internal validation, even if the authors call it "validation" or "clinical validation".
3. **External validation**: a final performance evaluation on data that meets (a) or (b):
   - (a) its source is **not among the development sources**; or
   - (b) its **temporal separation** from the development data is explicitly documented.
   Image- or record-level non-overlap alone does not make a cohort external.
4. **Internal and external**: at least one internal **and** one external final performance evaluation, each with its own evidence. Tuning plus external validation is not enough.
5. **Independent computational benchmark**: for non-clinical algorithms (e.g. gene-network inference) evaluated on separately generated benchmarks. Do not impose clinical prediction-model rules.

**Aggregation.** Derive `validation_type`, `internal_validation_status` and `external_validation_status` from the per-cohort records. `development_tuning_status` records tuning separately.

## 4. External independence [R5]

- `external_data_independence = independent` requires a cohort with `source_relation = different_source`, supported by text. An exhaustive list of development sources that excludes the cohort is acceptable evidence. Record that inference in `external_independence_limitations`.
- `external_independence_scope` describes the **principal external cohort**. Each cohort's own level lives in its per-cohort record.
- **Source separation ≠ patient separation.** Report only the level the text supports. Image non-overlap does not imply patient non-overlap.
- No external validation: `external_data_independence = not_applicable` and `external_independence_scope = not_applicable`.
- Use `explicitly_not_performed` only when the authors explicitly say external validation was not done. Otherwise use `not_reported_in_accessible_text`.

## 5. Threshold selection [R4, A2]

Label the threshold of the **evaluated model**, not of a comparator model [R4c].

**Several threshold analyses in one paper [A4].** Record each threshold-based analysis of the evaluated model in a per-analysis record **[v0.3]**: analysis/task, status, data source, role, evidence. The **summary** threshold fields describe the analysis that supports the paper's **primary** results (its main tasks or endpoints). Secondary analyses stay in their own records.

`threshold_selection_status` [C2]:
- `reported`: the text states **how** the threshold was chosen, i.e. its selection criterion (e.g. "set to 80% sensitivity", "selected to match clinician specificity") [C3]. The data it was chosen on may still be `unclear`. Stating a threshold value alone is not enough.
- `insufficient_evidence`: threshold-dependent metrics (sensitivity, specificity, PPV, accuracy, F1…) are reported, but the selection procedure is not described (including procedures you can only infer).
- `not_applicable`: the evaluation is explicitly **threshold-free**, e.g. curves swept over all thresholds, or AUC only.
- `not_reported_in_accessible_text`: thresholds are not mentioned and it is not clear whether any threshold-dependent evaluation exists.

`threshold_selection_data_source` (adds `predefined_external_standard`) [R4a]:
- `development_data`: chosen on training, tuning or development data.
- `final_validation_data`: chosen or adjusted on the final test data. Requires explicit text.
- `predefined_external_standard`: fixed by an external guideline or standard (e.g. a clinical risk cutoff).
- `unclear`: selection is reported or used, but the data source is not stated.
- `not_applicable`: no threshold selection.

`threshold_role` **[v0.3, R4b]**:
- `deployable_rule`: a fixed rule intended for use, set before final evaluation.
- `comparison_operating_point`: chosen to compare models or report results at a matched point (e.g. equal sensitivity or an equal number flagged), including points set on the test data.
- `not_applicable`: no threshold.

**Role follows the stated purpose [A5], within the timing limit [C4].** A threshold set or adjusted on the **final test data** is always a `comparison_operating_point` (see C1), whatever purpose the authors state (e.g. "to simulate model use"). For thresholds fixed **before** final evaluation, decide `threshold_role` from the purpose the authors give for each operating point. A point fixed on development data "to allow comparison with clinicians" is a `comparison_operating_point`; a point chosen because it suits intended use (e.g. "high sensitivity is a prerequisite for a screening tool") is a `deployable_rule`. Record operating points with different stated purposes as **separate** threshold analyses.

**Co-primary tie-break [A5].** If several threshold analyses equally support the primary results (e.g. both operating points are reported in the abstract), mark as `is_primary` the one with role `deployable_rule` if any exists; otherwise the first one reported. The summary fields then answer the key question: *was a pre-specified rule intended for use evaluated on held-out data?*

Rules:
- Choosing a threshold on development data is **not** leakage.
- **Reporting operating points on test data [C1].** An operating point set on the test data and used **only to report metrics** is **not** leakage, whether it uses outcome labels (e.g. fixed 95% sensitivity) or not (e.g. matching the number flagged). Record a limitation: threshold-dependent metrics at a label-derived point (sensitivity, specificity, accuracy) are optimistic estimates of a deployed rule. Threshold-free metrics such as AUC are unaffected.
- Tuning a **deployable rule** on test labels is a test-reuse issue. It requires explicit text before any leakage label.

## 6. Data leakage [R3, A3]

Use `leakage_assessment_scope = reported_steps_only` unless a full pipeline audit is justified.

| Label | Use when |
|---|---|
| `not_assessable` | Methods are too thin for a meaningful judgment |
| `no_concern_identified` | The reported steps were reviewed and none raises a concern. Never claims that leakage is impossible |
| `potential_concern` | A **described procedure or explicit ordering** implies a plausible risk, e.g. "features were selected / imputed / normalized on the full dataset before splitting", or patients explicitly allowed to appear across splits |
| `confirmed_procedural_issue` | The text explicitly documents test or validation data used in development |

- **Unknown safeguard ≠ documented failure [R3a].** If the paper does not say on which data a transformation was fitted, record a `leakage_reporting_gaps` entry **[v0.3]** and do not raise `potential_concern` for that reason alone.
- **Section order ≠ processing order [A3].** A transformation described in an earlier section than the split is not evidence that it was applied first.
- Early stopping on a tuning set is not test contamination.
- State what was not audited in `leakage_uncertainties`.

## 7. Concepts kept separate from leakage [R6]

None of these alone justifies a leakage label:
- **Confounding / shortcut learning** (e.g. a model learning site or scanner signals).
- **Selection bias / representativeness** (e.g. cohort exclusions, case mix).
- **Post-hoc operating points** used only for reporting (see `threshold_role`).

Mention them in the assessment notes or limitations if relevant.

## 8. Quotes and evidence checks

- Quotes are exact substrings of the named section. No paraphrases.
- For reported tuning and thresholds, include a purpose-specific quote.
- A data-collection or grading quote alone is not evidence of independent validation.
- Evidence checks judge the **quote alone** and the **quote with its same-section context** separately. Context support does not repair a weak quote.
- An LLM `supports` verdict is a fallible judgment. Weak evidence goes to review and is never silently released.
- No overall quality scores, clinical recommendations or patient-specific advice.

## 9. Consistency checks

- `validation_type ∈ {internal_validation, internal_and_external}` ⇔ `internal_validation_status = reported` ⇔ at least one cohort is a same-source final evaluation.
- `external_validation_status = reported` ⇔ at least one cohort is a different-source (or documented-temporal) final evaluation.
- `external_validation_status = explicitly_not_performed` ⇒ independence and scope are `not_applicable`.
- `external_data_independence = independent` ⇒ scope ∉ {`not_established`, `not_applicable`}.
- `threshold_selection_status ≠ reported` ⇒ `threshold_selection_data_source ∈ {unclear, not_applicable}`.
- `threshold_role = not_applicable` ⇔ no threshold-based evaluation.
- `threshold_selection_status = not_applicable` ⇒ `threshold_selection_data_source = not_applicable` and `threshold_role = not_applicable`.
- Every `reported`, `explicitly_not_performed`, `potential_concern` or `confirmed_procedural_issue` label has at least one verbatim quote.

## 10. Changes from v0.2.1

| Rule | Change | Pilot source |
|---|---|---|
| R1 | Per-cohort records before summary labels; same-source held-out counts as internal | A1 (Gulshan) |
| R2 | Restated: tuning is never performance validation | Pilot rule 2 |
| R3 / R3a | `potential_concern` needs a described procedure or explicit ordering; unknown fitting data becomes `leakage_reporting_gaps`; section order ≠ processing order | A3 (Weng) |
| R4a | New threshold source `predefined_external_standard` | A2 (Weng) |
| R4b | New field `threshold_role` | A2 (Weng), P5 (Zech) |
| R4c | Label the evaluated model's threshold; inferred procedures stay `insufficient_evidence` | A2 (Weng) |
| A4 | Per-analysis threshold records; summary fields describe the analysis behind the primary results | A4 (Rajkomar) |
| A5 | Threshold role follows the stated purpose; separate records per purpose; co-primary tie-break prefers `deployable_rule` | A5 (Gulshan, live smoke test) |
| C3 | `reported` threshold status means the selection criterion is stated; the data source may still be `unclear` | B1 live run (Rajkomar) |
| C4 | A threshold set on final test data is always `comparison_operating_point`, regardless of stated purpose | B1 live run (Zech) |
| C5 | Cohort and threshold records cover only the primary-task model; auxiliary models and simulation experiments are out of scope | B1 live run (Zech) |
| C1 | Test-set operating points used only for reporting are not leakage, with or without labels; note optimistic threshold-dependent metrics | B1 (Zech) |
| C2 | `not_applicable` status for explicitly threshold-free evaluation; three-way distinction from `insufficient_evidence` and `not_reported` | B1 (Esteva) |
| R5 | Scope describes the principal external cohort; per-cohort levels kept in cohort records | P4 (Esteva), A1 |
| R6 | Confounding, selection bias and post-hoc operating points are not leakage | P5 (Zech) |
| P6 | Classify datasets by role, not by name | P6 (Rajkomar), A1, A2 |
