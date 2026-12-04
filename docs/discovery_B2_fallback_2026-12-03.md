# Same-paper fallback (B2) vs Methods only (B1): discovery test, 2026-12-03

**Decision: the launch default is Methods only (B1). The same-paper fallback (B2) stays off.** This test shows why. It is also the basis for the holdout preregistration: B1 is the primary condition there.

Development data only. All 20 papers are in the discovery set, which shaped the rubric. The gold is two-AI agreement plus owner adjudication (`docs/gold_review_discovery_2026-12-03.md`), not expert gold. These numbers are not a generalization estimate.

## Setup

| | B1: Methods only | B2: Methods + same-paper fallback |
|---|---|---|
| Papers | 20 discovery (batch 1 + batch 2) | the same 20 |
| Runs | 3 per paper, judge on | 3 per paper, judge on, `--fallback` |
| Schema / rubric | frozen v0.4 | frozen v0.4 |
| Audit model | `OPENAI_MODEL` (unchanged) | same |
| Extra text | none | `inputs/<key>_same_paper.json` from `study-audit-candidates fetch-companion` |
| Result folders (git-ignored) | `results/discovery_v04/discovery_B1_x3_regold` (batch 1, earlier runs re-scored against the reviewed gold) and `discovery_B1_x3_batch2` | `results/discovery_v04/discovery_B2_x3` |

Only one variable changes: the fallback. It follows the frozen rubric v0.4 §1:
- it triggers only when Methods leaves a gap (`scope.methods_evidence_gaps`);
- Results is read only for validation gaps, and Discussion only for leakage;
- Introduction, Background, Conclusion, Abstract and References are never read.

Caveat: B1 batch 1 comes from earlier runs, re-scored against the reviewed gold, so it was not run on the same day as B2. The prompt and schema were the same frozen v0.4.

Each gold field has an evidence location: `methods` (answerable from Methods) or `main_text` (needs other parts of the paper). Across 20 papers × 3 runs × 10 labels, that gives 525 Methods-answerable field slots and 75 main-text field slots.

## Result

| | B1 | B2 | Change |
|---|---|---|---|
| All fields correct (of 600) | **474** (79.0%) | **461** (76.8%) | −13 |
| Methods-answerable correct (of 525) | **450** (85.7%) | **435** (82.9%) | **−15** |
| Main-text correct (of 75) | 24 | 26 | **+2** |
| Runs passing the quality gate (of 60) | 26 | 25 | −1 |
| Runs where the fallback triggered (of 60) | — | 52 | |
| Cost | $1.32 | $2.37 | +80% |
| Failed runs | 0 | 0 | |

**The fallback recovered 2 main-text fields and lost 15 Methods-answerable ones.** It triggered in 52 of 60 runs, so most of the cost was spent where it did not help.

### Per paper (fields correct of 30)

| Paper | B1 | B2 | Δ | Note |
|---|---|---|---|---|
| d_leakage_positive_26161639 | 30 | 21 | **−9** | After reading Results, all 3 runs changed a correct `threshold: insufficient_evidence` to `not_applicable` |
| d_multiclass_argmax_39590742 | 21 | 12 | **−9** | After reading Results, runs claimed external validation and a threshold analysis that the gold does not have |
| d_external_only_37632077 | 29 | 26 | −3 | One run lost the threshold fields after reading Results and the appendix |
| d_nlp_omics_39512836 | 9 | 6 | −3 | Fallback never triggered; run-to-run variation |
| d_temporal_38971777 | 30 | 28 | −2 | |
| d_cv_only_39625723, d_leakage_positive_34749641, d_nlp_omics_38972881 | | | −1 each | |
| d_cv_only_38983780, d_cv_only_39767666, d_multiclass_argmax_38887841, d_segmentation_38373289, d_temporal_35615151 | | | 0 | |
| d_cv_only_39669009, d_survival_37215773, d_threshold_rules_38858368 | | | +1 each | |
| d_segmentation_39382818, d_survival_39600700 | | | +2 each | |
| d_external_only_36261457 | 10 | 14 | +4 | Results supplied some external-validation facts; most main-text fields still wrong |
| d_nlp_omics_39777114 | 14 | 19 | +5 | |

The two −9 losses repeated in all 3 runs, so they are systematic, not noise.

`d_threshold_rules_38858368` has 21 main-text field slots. The fallback read Results in every run and recovered none of them.

### Per field (wrong answers, all 60 runs)

| Field | Location | B1 wrong | B2 wrong |
|---|---|---|---|
| leakage_concern | methods | 15 | **20** |
| threshold_selection_status | methods | 12 | 15 |
| threshold_selection_data_source / threshold_role | methods | 11 / 11 | 13 / 13 |
| external_validation_status, external_data_independence, external_independence_scope | methods | 3 each | 6 each |
| validation_type | methods | 7 | 5 |
| internal_validation_status | methods | 4 | 1 |
| development_tuning_status | methods | 6 | 5 |
| threshold_selection_status | main_text | 9 | 7 |
| all other main-text fields | main_text | unchanged | unchanged |

## Why the fallback stays off

1. **It breaks answers that Methods already got right.** Results text contains performance numbers, secondary analyses and other datasets. The model treats these as method facts and overrides a correct Methods-based answer (26161639, 39590742). The fallback rule does not stop the supplement from contradicting Methods; it only says when to read it.
2. **It recovers little.** +2 main-text fields of 75. Most main-text gold facts sit in figure legends, tables or the Introduction, which the fallback either cannot see or is not allowed to read.
3. **It makes leakage judgements harsher.** Leakage errors on Methods-answerable fields rose from 15 to 20. More text gives more steps whose fitting data are unstated. The model reads these as concerns, where rule R3a says they are reporting gaps.
4. **It costs about 80% more**, and it does not raise the quality-gate pass rate.

## Consequences

- **Launch / host-agent integration:** Methods only (B1). `--fallback` stays an opt-in flag. A host agent supplies Methods; the skill does not ask it to retrieve the rest of the paper.
- **Holdout preregistration:** B1 is the primary condition. B2 is not run on the holdout under the v0.4 rules. Running it would spend the single holdout run on a condition we already know is worse.
- **For v0.5 (discovery only; needs a fresh holdout):** a fallback is worth retesting only with these rule changes:
  - **fill gaps only:** supplementary text may fill a field that Methods left unanswered, but must not overturn one Methods already answered;
  - **limited Introduction reading:** the Introduction may be read for the study aim and the model's origin only;
  - **primary-task model (C5):** Results text about secondary analyses or other datasets is ignored.

  Each change is tested on its own, one variable at a time.

## Reproduce

```bash
study-audit-candidates fetch-companion --set discovery
study-audit-pilot run --set discovery --schema-version 0.4 --mode live --runs 3 --label discovery_B1_x3_batch2 --papers <batch-2 keys>
study-audit-pilot run --set discovery --schema-version 0.4 --mode live --runs 3 --fallback --label discovery_B2_x3
study-audit-pilot compare results/discovery_v04/discovery_B2_x3
```

Paper full text and run outputs are not distributed (copyright; `inputs/` and `results/` are git-ignored).
