# Study Audit — Five-Paper Pilot Label Review (v0.1)

**Date:** 2026-11-24  
**Project:** Phase 1 / Real-World Evaluation Benchmark  
**Status:** `first_pass_review` — **not adjudicated gold**  
**Evidence boundary:** One paper at a time. Primary Methods first; if a criterion is unresolved, only the same paper's relevant sections/supplement. Other papers must never be used to prove this study's method.

## 1. Five-paper matrix

| Paper (PMID) | Current first-pass assessment | What primary paper supports | Hold for review |
|---|---|---|---|
| **Gulshan 2016** (27898976) | Development tuning `reported`; external validation `reported`; internal validation `not_reported_in_accessible_text` (previous provisional label) | 80/20 training/tuning; EyePACS-1 non-overlap at image/dataset level; Messidor-2 from French hospitals; operating points chosen using development set | **P1:** Is EyePACS-1 a held-out internal performance evaluation under our *same-source* definition? If yes, the summary may be `internal_and_external`, not `external_validation`. Do not silently change earlier gold draft. |
| **Weng 2017** (28376093) | `internal_validation`; external status `not_reported_in_accessible_text`; leakage `potential_concern` (provisional) | 75/25 split from CPRD, tuning within training; 7.5% ACC/AHA guideline-based risk cutoff; median imputation described | **P2:** `predefined_guideline` absent from threshold source enum. **P3:** Missing specification of median-fitting cohort does not prove test leakage; is that enough for `potential_concern`? Consult same-paper supplement if needed. |
| **Esteva 2017** (28117445) | `internal_validation`; leakage `no_concern_identified` in reported operations | Ninefold CV; held-out biopsy-proven clinical test; related-image/lesion partition safeguards | **P4:** Record held-out testing separately from external-source validation. Lesion/image de-duplication does not establish universal patient-level separation; make clear which evaluation cohort the scope describes. |
| **Zech 2018** (30399157) | `internal_and_external`; site confounding alone does not demonstrate leakage | Patient-level NIH/MSH train/tune/test split; IU external pneumonia test; test-set-specific operating thresholds at 95% sensitivity | **P5:** Separate post-hoc ROC operating-point analysis from use of a test-tuned threshold as a deployable fixed rule. Site confounding/shortcut learning is different from data leakage. |
| **Rajkomar 2018** (31304302) | `internal_validation`; external status `not_reported_in_accessible_text` | Same modeling approach fit/evaluated separately at two sites; 80/10/10 patient split; test withheld until final assessment; multi-label classification threshold chosen on validation set | **P6:** The 10% validation subset is used for model decisions, not final test; distinguish `validation` as a dataset name from the *role* it plays. No explicit cross-site fixed-model transfer test found. |

## 2. Proposed adjudication rules (to agree before freezing labels)

1. **Classify each evaluation cohort first, then aggregate:** record cohort, model-development source, use (tuning / final test), source relationship, and level of demonstrated nonoverlap. Assign `internal_and_external` only if at least one independent internal *performance evaluation* and one properly supported external evaluation exist. *Gulshan/EyePACS-1 must be revisited under this rule.*
2. **Development tuning ≠ independent internal performance validation.** A held-out final test, CV or bootstrap used for **performance assessment** may count as internal validation. A split used only for hyperparameters/early stopping does not.
3. **Unknown safeguard ≠ documented failure:** log missing procedural details separately from leakage labels. Mark `potential_concern` only when a concrete described operation supports a specific plausible mechanism, and record why. For Weng, seek primary-study detail on how median statistics were fitted; do not classify as confirmed leakage without explicit evidence.
4. **Threshold purpose matters:** distinguish `development_data`, a predefined/external clinical guideline cutoff, and a test-set-specific operating point used for reporting. The current v0.2.1 enum cannot express every case; keep an `ontology_gap` record rather than forcing incorrect labels.
5. **Source separation ≠ patient separation.** State the exact evidence-supported independence level and residual uncertainties. Note that one scalar `external_independence_scope` cannot summarize multiple differing cohorts reliably.
6. **Separation of concerns:** confounding, representativeness/selection bias, and leakage belong to different analytic concepts. Do not inflate leakage flags because of shortcut learning or evaluation-cohort exclusions alone.

## 3. Review log and priority

| Priority | Paper | Pending question | Evidence/next action | Status |
|---|---|---|---|---|
| High | Gulshan | Does same-source held-out EyePACS-1 qualify as internal performance validation? | Review `Methods > Data Sets`, `Evaluating the Algorithm`; decide policy consistently for all 5 papers | Open |
| High | Weng | `predefined_guideline` needs dedicated threshold-source value | Add to benchmark `ontology_gaps` ledger; postpone changes to frozen skill code | Open |
| High | Weng | Is median imputation without specified training-only fitting a potential concern or an unresolved reporting gap? | Review paper Methods and same-paper S1 Text, then write criterion | Open |
| Medium | Zech | How to classify test-set-specific 95% sensitivity working points? | Examine authors' stated purpose, prevent erroneous confirmed-leakage label | Open |
| Medium | Esteva | Multi-cohort held-out vs external and per-level independence | Record per-evaluation evidence before aggregate category | Open |
| Low | Rajkomar | Distinguish 10% validation for tuning and 10% final test | Cite main-paper Methods; no further expansion needed unless unclear | Ready for independent review |

## 4. Annotation status and safeguards

- **Five** studies discussed in *first-pass* teaching review; **zero** independently adjudicated Gold cases. No benchmark Accuracy/F1 should be reported yet.
- Do not treat user's choices or assistant feedback as an independent second annotator.
- Preserve original predictions and annotator changes; do not overwrite earlier draft labels silently.
- Keep pilot decisions out of the **locked holdout** later used to assess generalization. This five-paper pilot is for rubric development, not final performance claims.

## 5. Primary-source references

- Gulshan 2016: https://jamanetwork.com/journals/jama/fullarticle/2588763
- Weng 2017: https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0174944
- Esteva 2017: https://doi.org/10.1038/nature21056
- Zech 2018: https://journals.plos.org/plosmedicine/article?id=10.1371/journal.pmed.1002683
- Rajkomar 2018: https://www.nature.com/articles/s41746-018-0029-1

## 6. Next action

**Adjudication A1 (one decision only):** Decide, using the existing rubric definition, whether Gulshan's held-out same-source EyePACS-1 evaluation should be counted as *internal performance validation*, independent of the 80/20 tuning subset. Reconcile the corresponding `validation_type` with Messidor-2's external evaluation. Then move to Weng's threshold ontology gap.
