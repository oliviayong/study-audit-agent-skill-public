# Methodology-Aware Study Audit — Validation Rubric

**Version:** v0.1 (offline design draft)  
**Status:** offline design draft; NOT validated on a real-paper benchmark  
**Module:** Validation Strategy & Data Independence  
**Primary language for model instructions:** English  
**Product scope:** Original biomedical ML/computational studies. For now, prioritize clinical prediction studies; apply adapted terminology to gene-network inference studies, which may not be clinical prediction models.

## 1. Product goal and boundary

Determine **how** an individual study evaluated a computational model, whether the evaluation data were genuinely independent of model development, and what the accessible article text supports. Output traceable findings rather than a single quality score.

This module is **not** an article-search tool, citation-impact ranker, general paper summarizer, full PROBAST+AI assessment, or a validated clinical risk-of-bias instrument. Do not claim that a paper lacking external validation is necessarily low-quality.

## 2. Standards: source versus our adaptation

- **TRIPOD+AI** (Collins et al., BMJ 2024): a *reporting* guideline for clinical prediction model development/evaluation, not a quality scoring instrument. DOI: https://doi.org/10.1136/bmj-2023-078378
- **PROBAST+AI** (Moons et al., BMJ 2025): a methodology/risk-of-bias/applicability appraisal tool for clinical prediction models, distinguishing model development quality from bias in performance evaluation. DOI: https://doi.org/10.1136/bmj-2024-082505
- **This rubric is a custom MVP derived from general principles**, **not** the official checklist, a certification, or a substitute for expert appraisal.
- Gene-network reconstruction, causal discovery, and simulation-only algorithm studies require their own task-specific validity standards; do not uncritically apply clinical prediction-model labels to them.

## 3. Terminology / classification

| Label | Operational meaning | Important caveat |
|---|---|---|
| `apparent_only` | Performance evaluated on data used to fit the model | Usually optimistic; training metrics do not establish generalization |
| `internal_validation` | Holdout, cross-validation, bootstrap, or analogous evaluation using data from the development source | A randomly held-out 20% from the same original cohort is **not automatically external** |
| `external_validation` | Performance evaluation on a genuinely separate data source/population/time period not used in model fitting, feature selection, tuning, or selecting the reported model | An independent cohort/site/time period is evidence of external evaluation, not proof of universal generalization |
| `internal_and_external` | Both internal validation and credible external performance evaluation were reported | Record evidence for each separately |
| `independent_benchmark` | Evaluation on a separately generated/collected benchmark for non-clinical computational algorithms | Do not automatically equate with clinical external validation |
| `unclear` | Accessible text does not establish validation category | Prefer over an unsupported yes/no |
| `not_applicable` | Study does not evaluate predictive/model performance in a way the rubric addresses | Explain why |

**Temporal validation rule:** A later independent cohort can qualify, but a random or chronological split of one development dataset is not automatically an external validation. Examine source, collection design, and model-development separation.

## 4. Source evidence requirements

For each finding, capture:

- `pmid` if available; otherwise an explicitly marked article identifier.
- `source_scope`: `full_text_methods`, `full_text_other`, `abstract_only`, or `unavailable`.
- `section`: exact available section heading when identifiable.
- `evidence_quote`: a short, exact passage copied from accessible text; otherwise `null`.
- `evidence_location`: the section/paragraph or a reproducible locator; do not invent page numbers.
- `finding`: a concise, non-speculative interpretation of the evidence.
- `evidence_status`: one of the statuses in section 5.

A reported negative finding ("we did not perform external validation") requires explicit textual support. Absence of a reported external cohort is not evidence it was definitely not done.

When access is limited to an abstract, scope every assertion accordingly. Do not fabricate quotes, links, metrics, sample sizes, or supporting methods details.

## 5. Evidence status (independent of validation type)

| `evidence_status` | Use when | Example wording |
|---|---|---|
| `reported` | Relevant procedure is documented in accessible text | "Independent hospital cohort described in Methods" |
| `explicitly_not_performed` | Authors explicitly state a procedure was not performed | "Authors state that external validation was not undertaken" |
| `not_reported_in_accessible_text` | Relevant procedure was not found in the available sections | "No external cohort was identified in the text available for review" |
| `insufficient_evidence` | Something is mentioned, but independence/meaning cannot be resolved | "A 'validation dataset' is mentioned without identifying its source" |
| `not_accessible` | Relevant article content is not available | "Only a citation record was accessible" |
| `not_applicable` | Dimension genuinely irrelevant for study design | "No predictive model was developed or evaluated" |

**Priority:** `not_accessible` ≠ `not_reported_in_accessible_text`; `not_reported` ≠ `explicitly_not_performed`; `insufficient_evidence` ≠ confirmed methodological flaw.

## 6. Validation audit questions (custom MVP)

**V1 — Identify development/evaluation data:** What datasets or cohorts were used for training, model selection, and final evaluation? Record study/site/period identifiers when reported.

**V2 — Identify evaluation design:** Does the paper describe training-only metrics, cross-validation, bootstrap, random holdout, temporal validation, geographic validation, or independent benchmark evaluation?

**V3 — Check independence:** Was the supposed external dataset kept out of training, model selection, feature selection, hyperparameter tuning, and any iterative choice of the reported model? If unclear, record `insufficient_evidence`; do not claim independence.

**V4 — Check data leakage signals:** Does accessible text establish that transformations, normalization, feature selection, or imputation were fitted across the full dataset before splitting, or that the same patient/subject appears across splits? Mark a **potential concern** only when a concrete procedure or ambiguity justifies investigation; mark a **confirmed procedural issue** only with explicit supporting text. Separate the reported procedure from your appraisal.

**V5 — Report metrics and uncertainty:** Which evaluation metrics were used? Were uncertainty estimates or CIs provided? Missing metrics should not be invented.

**V6 — Clinical versus computational task:** If the work concerns gene networks rather than patient-level prediction, distinguish independent datasets/simulation benchmarks from wet-lab/perturbation validation. These are separate validity questions.

## 7. Decision procedure

1. Check whether the paper is within scope; otherwise return `not_applicable` with rationale.
2. Identify accessible input: full text (prefer Methods/Validation), abstract only, or unavailable.
3. Extract **literal evidence passages first** and their section locations.
4. Classify validation type only from sufficient evidence; multiple categories can coexist.
5. Independently classify evidence status for each key question.
6. Check for possible leakage using explicit methodology details; avoid inference from performance scores alone.
7. Produce concise limitations and open questions. Never assign an overall risk-of-bias or quality score in MVP v0.1.

## 8. Structured result contract (design only; Pydantic comes in the next lesson)

```json
{
  "paper_id": "SYNTHETIC-001",
  "source_scope": "full_text_methods",
  "validation_type": "internal_validation",
  "internal_method": "5-fold cross-validation",
  "external_validation_status": "not_reported_in_accessible_text",
  "external_data_independence": "unclear",
  "leakage_concern": "not_assessable",
  "evidence": [
    {
      "section": "Methods / Model evaluation",
      "quote": "We evaluated the algorithm using five-fold cross-validation.",
      "supports": "internal_method"
    }
  ],
  "assessment_note": "Internal validation is described; external evaluation cannot be confirmed from the accessible text."
}
```

The example is **synthetic**, not from a real article. The string values are draft conventions, not implemented enums.

## 9. Offline synthetic test cases and expected labels

All passages are invented for testing classification behavior, **not source citations**.

| ID | Synthetic Methods passage | Expected validation category | Expected external status |
|---|---|---|---|
| T01 | "We used 5-fold cross-validation to estimate performance." | `internal_validation` | `not_reported_in_accessible_text` |
| T02 | "Participants from one cohort were randomly assigned to 80% training and 20% testing sets." | `internal_validation` | `not_reported_in_accessible_text` |
| T03 | "After model selection in Hospital A, the locked model was evaluated in an independently collected Hospital B cohort." | `external_validation` | `reported` |
| T04 | "We evaluated our model on an external test dataset." | `unclear` | `insufficient_evidence` (data source and development independence not described) |
| T05 | "No external validation was performed in this study." | `unclear` (unless internal procedures separately reported) | `explicitly_not_performed` |
| T06 | No full text or abstract accessible | `unclear` | `not_accessible` |
| T07 | "We evaluated a fixed gene-regulatory network algorithm on an independently generated simulated benchmark." | `independent_benchmark` | `not_applicable` to *clinical* external-validation status; separate computational benchmark finding required |
| T08 | "The test set was repeatedly consulted to select the best hyperparameters." | `unclear` (evaluation type depends on broader methods) | `insufficient_evidence`; report test-set reuse as an explicit methodological concern |

## 10. Evaluation acceptance checks (not measured yet)

- **Classification accuracy / macro-F1** on human-labelled validation types, including a mandatory `unclear` class.
- **Missingness / uncertainty F1** over the six evidence-status labels.
- **Quote grounding precision:** any returned quote must be an exact substring of the supplied article text; false quotes are a hard failure.
- **False-positive rate on negative claims:** do not label "external validation absent" unless explicitly stated; evaluate separately.
- **Task-scope accuracy:** ensure gene-network benchmarks are not mislabeled as clinical external validation.
- **Runtime:** separately measure extra model calls, tokens, wall-clock latency, and tool fetch errors.

All target thresholds and dataset splits require stakeholder agreement and a labelled dataset. None of the above metrics is claimed as achieved.
