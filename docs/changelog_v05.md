# Rubric v0.5 changelog (development)

v0.5 is built on the discovery set only. **v0.4 stays frozen** (tag `rubric-v0.4-frozen`; `tests/test_schema_v5.py` pins the sha256 of `schema_v4.py` and `audit-rubric-v04.md`). The holdout set is scored once with v0.4. `study-audit-pilot run --set holdout` and `study-audit-gold --set holdout` refuse any other version.

## D1 — multiclass argmax decisions

**Evidence.** Discovery run 1 (`docs/discovery_v04_run1.md`). 15 of 29 Methods-answerable errors came from multiclass models: c078 (4 classes, 3/3 runs) and c072 (7 classes, 2/3 runs). The model recorded their accuracy, sensitivity and F1 as a threshold analysis with `selection_data: unstated`, so code derived `insufficient_evidence / unclear / comparison_operating_point`. This is the same gap that was known for Esteva at the v0.4 freeze.

**Cause.** v0.4 gives an evaluation two homes. It is either a *thresholded analysis* (someone chose a cut-off) or *threshold-free* (curves and AUC only). A model that outputs the most probable of more than two classes fits neither. With no honest option, the model picked the closest one.

**Change.**

| Where | What |
|---|---|
| Facts (`schema_v5.ThresholdFactsV5`) | New `kind`: `selected_threshold` or `argmax`. An `argmax` analysis may not carry a criterion, selection data or threshold purpose (validator) |
| Derivation (`schema_v5.derive_audit`) | The v0.4 rules (`schema_v4.derive_audit`) run on the `selected_threshold` analyses only. If there are none and at least one `argmax` analysis exists, the three threshold labels are `not_applicable`. Mixed papers (c022) keep the selected threshold as primary |
| New derived label | `threshold_decision_basis`: `selected_threshold` · `argmax` · `threshold_free` · `not_reported` · `not_accessible`. It is scored as an 11th field for v0.5 gold |
| Rubric (`audit-rubric-v05.md` §2.3, §3) and prompt | Definition, plus the operational rule: *more than two classes, accuracy/sensitivity/F1 or a confusion matrix, and no cut-off stated anywhere* means `argmax`. A binary task is never `argmax` |

**Design choice.** v0.5 reuses `not_applicable` for the three threshold labels and adds a separate basis label. It does not add new values to the threshold enums. Those enums are shared with the frozen v0.3/v0.4 code, and a new value there would touch it.

**Gold.**

| Gold set | Change |
|---|---|
| `gold/pilot_v05/` | Copy of `pilot_v04` with `kind` added. Esteva gets an argmax analysis (paraphrased quote), replacing the v0.4 threshold-free workaround. All 10 v0.4 labels are identical for all five pilot papers (test) |
| `gold/discovery_v05/` | Copy of `discovery_v04` with `kind` added. c078 and c072 get argmax analyses, and their threshold labels change from `not_reported` to `not_applicable`. c022 gets an argmax analysis next to its >99%-specificity threshold, and its labels are unchanged (test) |

**Check.** Discovery set rerun with v0.5: `study-audit-pilot run --set discovery --schema-version 0.5 --mode live --runs 3` (label `discovery_v05_D1_x3`). 30/30 runs completed, 0 failures, $0.67. Scored against `gold/discovery_v05/`.

| | v0.4 (run 1) | v0.5 (D1) |
|---|---|---|
| Methods-answerable fields, the 10 v0.4 labels | 256 / 285 (29 errors) | **268 / 285 (17 errors)** |
| … plus `threshold_decision_basis` (v0.5 only) | — | 295 / 315 |
| Multiclass argmax errors (c078, c072) | 15 | **0**: every run records an `argmax` analysis, 3/3 on both papers |
| c022 (selected threshold + multiclass) | correct | correct: selected threshold stays primary, argmax recorded beside it |
| Run-to-run stable fields | 93 / 100 | 108 / 110 |

Remaining errors in the v0.5 run:

| Paper | Errors | What | Status |
|---|---|---|---|
| c027 | 9 (3 runs × 3 fields) | Phantom cohort from "test set" / "validation set (n = 60)" naming | Unchanged; candidate D2 |
| **c034** | 6 + 1 | **Regression**: no run sets `evaluation_is_threshold_free` (v0.4: 2 of 3 did). A C-index/Brier-only survival evaluation becomes `not_reported`. One run also flags leakage | C-index is not named in the threshold-free definition (candidate D4). The reworded item 4 seems to make the model more conservative here; with 3 runs per version this may also be noise |
| c081 | 3 | `leakage_concern: not_assessable` in all runs (v0.4: 2 of 3) | Unchanged spec gap (candidate D3) |
| c042 | 1 | Reference-standard issue flagged as leakage in one run | Unchanged spec gap (D3) |

**Decision.** D1 does what it was meant to do. The c034 regression is assigned to D4 (name concordance and Brier/IBS as threshold-free), which comes next, rather than to D1's wording.

## D4 — all-threshold metrics named in the threshold-free definition

**Evidence.** Discovery v0.5 D1 run: c034 (C-index, time-dependent AUC and Brier/IBS only) was never recorded as threshold-free (0/3 runs).

**Change.** Definition only, the derivation is unchanged:
- The v0.5 prompt, the `evaluation_is_threshold_free` field description and rubric §2.3 name the all-threshold metrics: C-index, time-dependent AUC, Brier/IBS, calibration curves and decision curves.
- Survival risk groups split at a cut-off are a selected threshold.
- The v0.4 prompt and field description are unchanged (test).

**Check.** Discovery rerun with D1+D4: `discovery_v05_D1D4_x3`, 30/30 runs, $0.64.

| | v0.4 | v0.5 D1 | v0.5 D1+D4 |
|---|---|---|---|
| Methods-answerable, 10 v0.4 labels | 256 / 285 | **268 / 285** | 261 / 285 |
| incl. `threshold_decision_basis` | — | 295 / 315 | 288 / 315 |
| Run-to-run stable fields | 93 / 100 | 108 / 110 | 105 / 110 |
| c034 threshold-free | 2/3 | 0/3 | **3/3** |
| c042 threshold labels | 3/3 | 3/3 | **0/3** |

**What happened on c042 (segmentation).**
- The D4 wording says threshold-free means no single operating point *or class decision* of the model.
- The CTA defacing nnU-Net outputs a binary face mask, which is a per-voxel class decision. All three runs therefore recorded it as a `selected_threshold` analysis with no stated selection, giving `insufficient_evidence / unclear / comparison_operating_point` where gold has `not_reported`.
- This exposes a real gap rather than a misreading. Neither v0.4 nor v0.5 says how a segmentation network's default per-voxel decision should be recorded.

Other differences between the D1 and D1+D4 runs are single-run leakage flips (c056 2/3, c081, c042, c027 1/3 each). These look like run-to-run variation, not D4.

**Status.** D4 fixes its target (c034, 3/3) but shifts c042, and the net score on these 10 papers is lower than D1 alone. The c042 decision is open (candidate D5): is a segmentation network's default per-voxel decision (softmax argmax over background/foreground, no cut-off chosen) an `argmax` decision, or a threshold whose selection is unreported? Gold for c042 is not changed until this is decided.

**Update 2026-12-11: D4 is kept.** The c042 conflict is resolved by D5 below, which takes segmentation default output out of D4's "no class decision" wording. To be confirmed by the next discovery rerun.

## D5 — segmentation default output is threshold-free

**Evidence.**
- Discovery v0.5 D1+D4 run: c042 (CTA defacing nnU-Net, Dice) was recorded as `selected_threshold` with no stated selection in all 3 runs, where gold has no threshold to audit.
- Discovery gold review 2026-12-03, owner decision 3 (`docs/gold_review_discovery_2026-12-03.md`): segmentation Dice/HD with no stated cut-off (c040, c042) is threshold-free. That decision went into `gold/discovery_v05/` only, while the v0.5 rubric and prompt said nothing about segmentation. **The gold was ahead of the rubric**: v0.5 was scored on a rule the model was never given. In the D1 run this showed up as a 3-field drop on c042 although the model's output was identical to v0.4's.

**Why.** The threshold audit exists to catch cut-offs that someone chose, possibly on test data. A segmentation network's default per-pixel output takes the more probable class; nobody chooses a cut-off, so there is no selection to report or miss. This is the same reasoning as D1's `argmax`, but segmentation is binary per pixel, and D1 says a binary task is never `argmax`. D5 therefore records it as threshold-free, which matches the reviewed gold and needs no derivation change.

**Change.** Definition only; the derivation is unchanged.

| Where | What |
|---|---|
| Rubric `audit-rubric-v05.md` | Change table row; §2.3 paragraph "Segmentation default output [D5]"; examples table (two threshold-free / selected-threshold pairs plus a binary-classifier counterexample) |
| Facts (`schema_v5.py`) | `D5_SEGMENTATION` appended to the `evaluation_is_threshold_free` description |
| Prompt (`audit.py`, v0.5 only) | `D5_SEGMENTATION` + `D5_EXAMPLES` after the complete threshold-free sentence of item 4 |
| Tests (`test_schema_v5.py`) | Same wording in prompt and schema; reason, tuned-cut-off example and classifier boundary present; v0.4 prompt and description contain no D5 text; v0.4 hashes unchanged; only the five known papers change labels between v0.4 and v0.5 gold |

**Scope, stated in the rubric.**
- The reason is that **no cut-off was chosen, not that Dice is threshold-free**: Dice depends on how the mask was made.
- Not covered: a stated or tuned cut-off on the probability map (→ `selected_threshold`); a case-level decision derived from the mask (→ `selected_threshold`); any classifier. A binary classifier with accuracy or sensitivity and no stated cut-off stays `selected_threshold` with `selection_data: unstated`; flagging it is a core purpose of the audit.

**Gold.** No change: `gold/discovery_v05/` already encodes the decision for c040 and c042, and `gold/discovery_v04/` keeps the frozen definition.

**Check (not run yet).** Rerun all 20 discovery papers with v0.5 (D1 + D4 + D5), 3 runs each. Report per paper against v0.4, and specifically:
1. c040, c042 threshold fields correct and stable;
2. c034 stays threshold-free (D4's target);
3. no segmentation paper with a stated cut-off becomes threshold-free;
4. **no binary classifier becomes threshold-free** (the main risk);
5. any other regression.

Batch 2 has never been run with v0.5, so this is also its first v0.5 run.
