# Discovery gold review, 2026-12-03 (two-AI protocol)

Protocol: `docs/annotation_guideline_v04.md` §7. Annotator A: Claude (drafts in `gold/discovery_v05/`). Annotator B: Gemini (web app), blind, one new chat per paper, from `study-audit-review packet`. The project owner decided every disagreement. Neither annotator is the audited model.

## Result

| | Fields (11 per paper) | Agree |
|---|---|---|
| Before adjudication | 220 | 165 (75%) |
| After adjudication (gold vs Gemini) | 220 | 181; the remaining 39 were decided for Claude |

All 20 records are now `status: reviewed`; each record's notes end with a `REVIEW 2026-12-03:` line giving the decision that applied.

**What this gold is:** two-AI agreement plus owner adjudication, not expert gold (guideline §7). Where both AIs agree, a shared blind spot goes unchecked.

## Decisions

| # | Question | Papers | Decision | Fields |
|---|---|---|---|---|
| 1 | Does cross-validation count as internal validation? | c016, c075, c055, c060 | **Yes** (pilot precedent: Esteva ninefold CV). **Rubric gap:** the rubric text does not say so | 8 |
| 2 | Unknown fitting data of a preprocessing step: concern or reporting gap? | c009, c034, c040, c055, c061, c067 | **Reporting gap**, as the frozen rubric states (R3a, A3) | 6 |
| 3 | Segmentation Dice/HD with no stated cut-off | c040, c042 | **Threshold-free / not applicable**, in the **v0.5 gold only**. v0.4 gold keeps the frozen definition (curves/AUC only), so v0.4 scoring is unchanged. Candidate rule D5 | 4 |
| 4 | What counts as reported tuning? | c040, c042, c055 | **Not reported** for all three: comparator-only tuning (c040), nnU-Net self-configuration (c042), "empirically determined parameters" (c055) | 3 |
| 5 | Facts Claude missed (Results, figure legends) | c027, c081 | **Gemini**. c027: Youden cut-off 0.498 set on the training set; the n = 60 validation set is Cohort 3, a separate cohort → external. c081: operating points at fixed sensitivity/specificity 0.7–0.9 → criterion stated | 8 |
| 6 | Facts Gemini missed (Results) | c052, c067 | **Claude** (gold scope is the whole paper) | 10 |
| 7 | c045: primary task, evaluation, leakage | c045 | Validation and thresholds **Claude** (severity cohorts are secondary, C5); leakage lowered to **potential_concern** | 10 |
| 8 | c042: test reference masks made by refining an initial model's predictions | c042 | **potential_concern** (was a reference-standard issue under R6; see D3 in `changelog_v05.md`) | 1 |
| 9 | c056 leakage | c056 | **potential_concern** (Claude) | 1 |
| 10 | c072: is the "2023 cancer dataset" external validation? | c072 | **No**: different features (tumour morphometry vs gene expression), so not the primary model (C5) | 4 |

> **Amendment 2026-12-11 (c042).** c042 reports no Dice or HD: its Methods says
> overlap metrics cannot be used, and it compares face-detection probabilities
> with rank tests. Its `threshold-free` gold stands, on a different reason: no
> cut-off is chosen anywhere. See `docs/changelog_v05.md`, section "c042". c040
> is unchanged and covered by rubric D5.

## Candidate rule changes for v0.5 (discovery evidence only)

- **CV as internal validation (D1 above).** State in rubric §2.1 that the held-out folds of a cross-validation used to report performance are a `final_performance_evaluation` cohort. Two annotators read the same rubric differently, so the audited model may too.
- **Segmentation default decisions (D3 above; changelog D5).** The owner's direction: a model output with no stated cut-off (default per-voxel decision) is not a threshold to audit. Scope it to segmentation default decisions, like `argmax` for multiclass. It should **not** extend to binary classifiers that report accuracy or sensitivity without a stated cut-off; flagging those as `insufficient_evidence` is a core purpose of the audit.
- **Reference-standard generation (D8 above).** Decide whether test labels derived from model predictions count as leakage (changelog D3).

## Notes on the process

- **c072.** Gemini's first reply failed validation (tuning method without a tuning quote). Claude's correction prompt described the error the wrong way round. In the same chat Gemini then lost the paper text and **fabricated quotes**. The verbatim check rejected them. Both replies are kept outside the repo (`gold_review_packet/rejected/`), and the paper was redone in a new chat.
- **c027, c081.** These were among the first ten papers, drafted after model runs and read mainly from Methods. The two-AI review found facts in the Results that the draft had missed.
