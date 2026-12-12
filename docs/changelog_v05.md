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

**Update 2026-12-11: D4 is kept.** The c042 conflict is resolved by D5 below, which takes segmentation default output out of D4's "no class decision" wording. Confirmed by the D1 + D4 + D5 rerun: c034 threshold-free in 3/3 runs.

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

**Check.** Discovery rerun with v0.5 (D1 + D4 + D5), all 20 papers × 3 runs:
`discovery_v05_D1D4D5_x3`, 60/60 runs, 0 failures, $1.46, run-to-run stable fields
212/220. First v0.5 run on batch 2. Model and run controls as in the v0.4 runs.

Both versions are scored against `gold/discovery_v05/` (one ruler), Methods-answerable
fields of the 10 v0.4 labels. The v0.4 runs are `discovery_B1_x3_regold` and
`discovery_B1_x3_batch2`.

| | v0.4 | v0.5 (D1 + D4 + D5) |
|---|---|---|
| Methods-answerable fields | 443 / 525 (84.4%) | **464 / 525 (88.4%)** |
| Threshold fields only (status, data source, role) | 41 errors of 150 | **12 errors of 150** |
| Papers better / worse / same | | 6 / 5 / 9 (sign test p = 1.0) |
| Paper-level bootstrap, 95% CI of the gain | | −0.8 to +9.7 pp |

**Targets.** Each fix holds in all 3 runs:

| Paper | Change | v0.4 → v0.5 |
|---|---|---|
| c078, c072 (multiclass) | D1 | 21 → 30 / 30 each |
| nlp_omics_38972881 (multiclass part) | D1 | 23 → 30 / 30 |
| c040 (segmentation, Dice) | D5 | threshold status wrong 3/3 → right 3/3 |
| c034 (survival, C-index) | D4 | wrong 1/3 → right 3/3 |

**Main risk: none observed.** No paper whose gold is `selected_threshold` became
threshold-free; every binary classifier kept `selected_threshold` in all runs.
Not testable here: discovery has no segmentation paper with a stated cut-off.
The holdout has two segmentation papers.

**The five papers that lost fields.** All losses are in fields D1, D4 and D5 do not
touch, and each is one run in three:

| Paper | Δ | Field: wrong runs v0.4 → v0.5 |
|---|---|---|
| cv_only_39625723 | −1 | leakage 0 → 1 |
| external_only_36261457 | −1 | leakage 2 → 3 |
| nlp_omics_39512836 | −1 | leakage 0 → 1 |
| nlp_omics_39777114 | −2 | validation type, internal status 2 → 3 |
| survival_39600700 | −3 | validation type, internal status 2 → 3; leakage 0 → 1 |

Leakage is the least stable field (candidate D3). With 3 runs per version these
look like run-to-run variation, not an effect of the changes; this cannot be ruled
out on 20 papers.

**Reading.** On the threshold fields the changes work. The overall gain is not
established: the bootstrap interval still includes zero. Discovery papers shaped
these rules, so none of this is a generalization estimate.

## c042: threshold-free, on its own grounds (owner decision 2026-12-11)

**What happened.** After D5, c042 was still `not_reported` in all 3 runs, while
c040 was fixed.

**Why D5 does not reach it.** c042's Methods states that Dice cannot be used:
"defacing algorithms cannot be compared with traditional metrics like dice
similarity coefficient (DSC) due to the lack of actual ground truth." The
evaluation compares face-detection probabilities on rendered images across tools
with rank tests (Friedman, Wilcoxon). No overlap metric is reported, so D5's
condition does not apply. Decision 3 of the gold review grouped c040 and c042
under "segmentation Dice/HD"; for c042 that premise was wrong.

**Decision (owner): keep `threshold-free` for c042 in the v0.5 gold.** The
evaluation compares probability distributions, and no cut-off is chosen, so there
is no threshold selection to audit. This rests on the purpose of the threshold
audit, not on D5.

**No rule change.** One paper is the only evidence, so the rubric is not changed
(rule: no rule change from a single paper). It is recorded as an observed case:
*evaluations that compare model probabilities directly, with no cut-off.* If
another paper of this kind appears, a general rule can be considered then. The
model's `not_reported` on c042 is counted as an error, and it is listed here as
a known gap.

**Gold.** No file changes: `gold/discovery_v05/` already has c042 as threshold-free.
`gold/discovery_v04/` keeps the frozen definition.

## Freeze (2026-12-11)

**v0.5 is frozen** with D1, D4 and D5. Planned use: primary version on the holdout set, with frozen v0.4 as the comparison arm. The holdout preregistration has to be updated first; until then `study-audit-pilot run --set holdout` still refuses v0.5.

**Why now.** The three changes in scope are done and checked on all 20 discovery papers (see D5, "Check"): threshold-field errors 41 → 12 of 150, each target fixed in 3/3 runs, no binary classifier turned threshold-free, and the only losses are single-run flips in fields the changes do not touch. More rule changes on the same 20 papers would fit the rules to them.

**What is pinned** (`tests/test_freeze_v05.py`):
- `schema_v5.py` and `audit-rubric-v05.md` (sha256 `dcb7cd50…`, `e78f4aa0…`);
- the exact prompt instructions for v0.4 and v0.5, and both JSON output schemas. The prompt text is built in `audit.py`, which no freeze test covered before: a prompt edit could have changed either holdout arm without touching a pinned file.

A change to any of these is a new version (v0.6).

**Known gaps carried to the holdout** (recorded, not fixed):

| Gap | Evidence | Status |
|---|---|---|
| D2: one dataset under two names becomes two cohorts | c027, 3/3 runs | Not fixed |
| D3: leakage boundary (unstated steps flagged as concerns; `not_assessable` overused) | Least stable field across runs | Not fixed |
| Evaluations that compare model probabilities directly, with no cut-off | c042 only | Observed case; no rule from a single paper |
| Segmentation paper with a stated or tuned cut-off | None in discovery | D5's boundary is untested; two segmentation papers are in the holdout |
| Fallback (B2) | Worse than Methods only on discovery | Off by default; not run on the holdout |
