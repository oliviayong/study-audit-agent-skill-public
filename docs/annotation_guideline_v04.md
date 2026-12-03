# Gold annotation guideline — rubric v0.4 (post-freeze sets)

This guideline is for writing gold records for the **discovery** (10) and **holdout** (20) papers in `selection/assignment.csv`. The rules being annotated are the frozen rubric `references/audit-rubric-v04.md` (tag `rubric-v0.4-frozen`). This document only says **how to annotate**; it adds no rules. If a paper needs a rule the rubric does not have, record it as a **rubric gap** (see §6) and annotate with the closest existing rule. Do not invent a new one.

## 1. What a gold record is

A gold record states the **facts** (`AuditFactsV4`) that a careful reader of **this one paper** would extract: its Methods first, then its main text and supplement where Methods are silent. Labels are not annotated: `schema_v4.derive_audit` derives them from the facts, the same way it does for the model. This is the pilot convention (`gold/pilot_v04/`: Esteva cites the main text, Weng's threshold evidence is in the supplement).

> **The gold answers: "What does this paper support?"** It does not answer "What is true about this study?", and it uses nothing outside the paper.

- For every label field, `label_evidence_location` records where the **decisive** evidence is: `methods`, `main_text` or `supplement`. Scoring reports overall accuracy and, separately, accuracy on the fields answerable from Methods. A Skill that reads only Methods is not penalized in the second number for evidence it was never given.
- **Outside knowledge never enters the facts.** That includes the published critique of a `leakage_positive` paper, other papers by the same authors, and what you know about a public dataset. If the critique shows a leak that the paper itself does not show, the gold does not claim it. Record the critique's point in `annotation.notes`.
- Quotes from sections other than Methods carry that section in `section` (e.g. `Main text > Introduction`, `Supplement > Table S3`). `check` verifies only Methods quotes; it lists the others for the reviewer to verify by hand.

## 2. Order of work

| Set | When to write gold | Who | Provenance field |
|---|---|---|---|
| **holdout** | **Before any model output for the paper exists.** `study-audit-pilot run --set holdout --mode live` refuses to start until every holdout record passes `study-audit-gold check --set holdout --require-final` | draft: annotator A; review: annotator B (human), who signs off as `final` | `written_before_model_output: true` (required) |
| **discovery** | After the first run is allowed (the set exists to find failure modes) | same | `written_before_model_output: false`. Discovery scores are for rule work only, never reported as generalization |

Status lifecycle: `draft` (A has filled the facts) → `reviewed` (B has checked every fact against the text and resolved disagreements) → `final` (frozen; changes after this need an entry in §6's log).

**Annotator independence.** When the draft is written by a model (e.g. Claude) and reviewed by a human, the human is anchored to the draft. To limit this, the reviewer reads the Methods **before** opening the draft. They write down three answers first: the final-evaluation cohorts and their separation, the primary threshold (if any), and the leakage judgment. Only then do they compare. Record disagreements in `annotation.notes` even when the draft wins.

## 3. Per-paper procedure

1. `study-audit-gold template --set holdout` creates `gold/holdout_v04/<paper_key>.json` with metadata and `"facts": null`. It never overwrites a file.
2. Read the Methods file `inputs/<paper_key>_methods.txt` in full, once, without annotating.
3. Fill `facts` in this order. Every quote must be **copied exactly** from the Methods file (`check` verifies it):
   1. **Cohorts** (rubric §2.1). List the primary-task model only. Classify each set by **use**: a "validation" set used for early stopping or for picking a threshold is `development_tuning`. For `separation_level`, take the strongest separation the text **states**: image-level non-overlap is not patient-level, and `temporal` requires explicit dates.
   2. **Tuning and external statements** (§2.2). Use `development_tuning_quote` only for CV or tuning inside training without a separate tuning cohort.
   3. **Thresholds** (§2.3). Add one entry per thresholded analysis of the evaluated model. Keep three things apart:
      - *how* the threshold was chosen (`criterion_quote`);
      - *which data* it was set on (`selection_data`);
      - *what it is for* (`stated_purpose`). A reason for choosing a **metric** is not a threshold purpose (A7).
      
      Youden on the test set is `final_test_data`, Youden on training is `development_data`, and Youden with no data named is `unstated`. A multiclass top-1 decision (argmax) with no chosen threshold is **not** a threshold analysis, and it does not make the evaluation threshold-free either. Record it as a known gap (§6, "argmax").
   4. **Leakage** (§2.4). This is the one judgment field. Use `potential_concern` only for a **described procedure or explicit ordering**, quoted. Examples: "SMOTE … then divided into …", "features selected on the whole dataset", "per-image split of volumetric scans". If the fitting data of a step is simply not said, write it in `leakage_reporting_gaps`, not as a concern. Section order alone is not processing order (A3).
4. Set `label_evidence_location` for all 10 label fields. It is `methods` unless the decisive evidence is elsewhere.
5. Run `study-audit-gold check --set holdout`. Fix every error. Read the derived labels it prints. If a derived label surprises you, the facts are usually wrong; re-read the text before suspecting the rules.
6. Write `annotation.notes`. Cover the hard decisions, the alternatives you rejected and why, any external knowledge kept out of the facts, and any rubric gap.

## 4. Quotes

- **Verbatim, from the Methods file.** `check` normalizes whitespace and hyphen variants only. Do not fix typos, drop citations or join two sentences.
- Quote the **shortest full sentence** that establishes the fact. Several facts may share a sentence.
- All 30 post-freeze papers are CC BY, so quotes may be stored verbatim (`quotes_redistributable: true`). If a licence turns out not to be CC BY, set it to `false`, and write paraphrases with section locators, as for Gulshan.
- A fact that only a table, figure or number implies is `null` / `unstated` (rubric §1).
- Methods files for the 30 papers are in `inputs/`. For main text or supplement, read the article at the `source.url` in the gold record.

## 5. Hard cases seen during screening

These are notes for the annotator, not rules. Where a case needs a decision the rubric does not make, follow §6.

| Paper | Watch for |
|---|---|
| c076 (pituitary OCT) | "70% of the image data" for training vs "15% (3 patients)" for testing. Annotate the separation the text supports for the **test** set, and note the conflict |
| c073 (hypertension EHR) | From Methods: prior-year prescriptions are features, and patients with an earlier hypertension *diagnosis* are excluded. The paper's own multimedia appendix ranks antihypertensive drugs among the top features. If that appendix is what makes the concern, the gold may use it (same paper) with `leakage_concern: supplement`. The critique itself may not be used |
| c074 / c075 (TPEHG) | Whether ADASYN/SMOTE runs before partitioning is explicit in c074 and only implied in c075 |
| c013 (GEO) | DEG/LASSO gene selection and ROC on the same samples. Check whether any separate evaluation set exists before calling it a concern |
| c047 (20-class tumour origin) | Classifier comparison with 5-fold CV. PCA / site selection may use all data. Multiclass, no threshold |
| c027, c029, c030 | Youden, "optimal yield" and other data-driven cut-offs. Find which data each cut-off was set on |

Candidate ids (`c0xx`) map to paper keys through `selection/candidates.csv` (PMID) and `selection/assignment.csv`.

## 6. Rubric gaps and changes after `final`

The rubric is frozen. When a paper cannot be annotated faithfully with the existing rules:

1. Annotate with the closest rule and set the affected field's evidence location honestly.
2. Add a line to `annotation.notes` starting with `RUBRIC GAP:`, saying what the rule should cover.
3. Known gaps at freeze (from `docs/pilot/adjudication_log.md`) are: multiclass argmax decisions, comparator thresholds, composite-claim gate strictness, and model-judged leakage.

A holdout record may change after `final` only to fix a **clerical** error (wrong quote boundary, typo in a name). Record the change and its reason in `annotation.notes` with a date. A change that would alter a derived label after the holdout run has been seen invalidates that paper's holdout score. Report it as such.

## 7. Two-AI review (discovery, from 2026-12-03)

The project owner is not a domain expert, so discovery gold is reviewed by **two independent AI annotators from different model families**, and the owner decides only where they disagree. Neither annotator is the audited model.

| Step | Who | What |
|---|---|---|
| 1. Draft | Claude | Gold facts in `gold/discovery_v05/` (the v0.4 gold is the same facts without argmax analyses, `schema_v5._as_v4`). Batch 2 is drafted before any model run on those papers |
| 2. Blind annotation | Gemini | `study-audit-review packet --set discovery --out <dir outside the repo>` writes one self-contained file per paper: rules (rubric v0.4 + the D1 `kind` field), output format, full text. **No gold, notes or model output** (test). One new chat per paper |
| 3. Compare | code | `study-audit-review compare --set discovery --other-dir <dir>/gemini_output`. Both annotations pass the same `check_record` (verbatim Methods quotes) and the same derivation. A reply with errors is sent back to Gemini to fix, not compared |
| 4. Adjudicate | owner | Only the disagreeing labels, each shown with both sides' facts, quotes and notes. The decision and its reason go into `annotation.notes` |
| 5. Record | Claude | Update the facts to the decision; `status: reviewed`; `annotators` lists all three roles |

**What this gold is.** Two-AI agreement plus owner adjudication. It is not expert gold. Scores against it are reported as such. Where both AIs agree, a shared blind spot is possible and goes unchecked; the owner may sample agreeing papers to estimate this.

**Threshold-free definition.** The packet uses the v0.4 wording. The D4 wording is still under review (`docs/changelog_v05.md`, c042).
