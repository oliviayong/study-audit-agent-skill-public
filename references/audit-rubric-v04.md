# Study Audit Rubric v0.4 — facts in, labels by code

**Status:** draft. Replaces v0.3 for new runs; v0.3 is kept unchanged as the baseline.
**What changed:** in v0.3 the model read the paper **and** applied the rubric's rules to produce labels. Live pilot runs showed that this is where most errors came from: rules were misapplied, interacted badly, or gave different answers on different runs (see `docs/pilot/adjudication_log.md`, B1/B2 reviews). In v0.4:

- **The model extracts facts** about what the paper states, each backed by a verbatim quote (output contract: `AuditFactsV4`).
- **Code derives every summary label** from those facts (`schema_v4.derive_audit`). The rules below are implemented and unit-tested there; the model never applies them.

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

One entry per thresholded analysis of the **evaluated model** (not a comparator) [R4c]:

| Fact | Values | How to decide |
|---|---|---|
| `criterion_quote` | quote or `null` | Sentence stating **how** the threshold was chosen ("set to 80% sensitivity", "selected to match clinician specificity") |
| `selection_data` | `development_data` · `final_test_data` · `external_standard` · `unstated` | Which data the threshold was set on, as stated |
| `selection_data_quote` | quote or `null` | Required unless `unstated` |
| `stated_purpose` | `comparison` · `intended_use` · `unstated` | The purpose the authors give **for this threshold or operating point itself** ("operating point chosen to allow comparison with graders" vs "high sensitivity is a prerequisite for screening"). A reason for choosing a **metric** is not a threshold purpose: "we evaluated using AUROC and F1 to compare with the literature" → `unstated` [A7] |
| `stated_purpose_quote` | quote or `null` | Required unless `unstated`; the sentence must be about the threshold/operating point [A7] |
| `supports_primary_results` | true/false | Is this analysis part of the paper's primary results? |
| `evidence` | quotes | Sentence(s) showing the thresholded analysis exists |

Set `evaluation_is_threshold_free = true` and leave `threshold_analyses` empty when **every reported performance result of the evaluated model is threshold-free**: ROC or sensitivity–specificity curves, AUC, or other metrics computed over all thresholds, with **no single operating point of the evaluated model** reported. The authors do not need to say "threshold-free". Operating points of comparators (e.g. clinicians plotted against the model's curve) do not count [C2, C7].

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

| Label | Rule (code: `schema_v4.py`) | Source |
|---|---|---|
| `internal_validation_status` | `reported` if any final-evaluation cohort is same-source (and not documented-temporal); else `insufficient_evidence` if a final-evaluation cohort's source is unclear; else `not_reported_in_accessible_text` | R1 |
| `external_validation_status` | `reported` if any final-evaluation cohort is different-source or same-source with documented temporal separation; else `explicitly_not_performed` with the author quote; else as above | R1 |
| `validation_type` | From (internal, external): both → `internal_and_external`; one → that one; neither → `unclear` (`not_applicable` if no model evaluation) | R1, R2 |
| `development_tuning_status` | `reported` if a tuning cohort or tuning quote exists | R2 |
| `external_data_independence` / scope | `independent` with the strongest external separation level; `unclear` / `not_established` if only unclear cohorts; else `not_applicable` | R5 |
| threshold `status` | `reported` if the criterion **or** the selection data is stated; else `insufficient_evidence` | C3, C6 |
| threshold `data_source` | development → `development_data`; final test → `final_validation_data`; external standard → `predefined_external_standard`; unstated → `unclear` | R4a |
| threshold `role` | `deployable_rule` only if set on development data or an external standard **and** the stated purpose is not comparison; otherwise `comparison_operating_point` | A5, C4, C1 |
| primary threshold analysis | Among analyses supporting the primary results, the first `deployable_rule`; otherwise the first reported | A4, A5 |
| summary threshold fields | `not_applicable` if threshold-free; `not_reported_in_accessible_text` if no analyses; else the primary analysis | C2 |

Every rule cites the pilot decision it came from. Changing a rule means changing code and its tests; gold labels are re-derived from gold facts with the same functions.
