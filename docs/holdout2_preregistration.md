# Holdout 2 evaluation: preregistration

**Status: DRAFT, not registered.** It is registered when the owner approves it and commits it, **before** any holdout2 gold is written and before any model run on a holdout2 paper. After that commit it is not edited; any later change is an amendment, dated, with its reason, and reported with the results.

## 1. Question

1. How accurate is the frozen v0.6 audit on 100 papers that played no part in building it?
2. Is v0.6 at least as good as v0.5, the launched version?

v0.6 does not exist yet. It will be developed on the development papers only (§2) and frozen before any holdout2 gold is written (§9). Holdout 1 (20 papers, `docs/holdout_results.md`) gave v0.5 a ±8 point interval and could not separate versions. This evaluation is sized to do both (§8). It is run **once**.

## 2. Papers

**Holdout2:** the 100 papers in `selection/assignment_r2.csv` with `set = holdout2`. They were split on 2026-12-15 with seed `20261215` from the 165 eligible round-4 papers (`selection/README.md`, "Round-2 split"). File sha256 prefix `150dd8044067ef99`. No holdout2 paper has been run through any version of the audit.

| Stratum | Papers |
|---|---:|
| survival | 16 |
| segmentation | 16 |
| nlp_omics | 13 |
| temporal | 13 |
| multiclass_argmax | 11 |
| leakage_positive | 10 |
| threshold_rules | 9 |
| external_only | 6 |
| cv_only | 6 |

**Development papers (105):** round 1 (`selection/assignment.csv`, 40 papers, including the scored holdout 1) and `discovery2` (65 papers). v0.6 may be shaped by these papers only.

No holdout2 paper is added, removed or replaced after registration. A paper whose Methods cannot be fetched is reported as missing, not replaced.

## 3. Arms

| | Primary | Comparison |
|---|---|---|
| Rubric | v0.6, tag `rubric-v0.6-frozen` (commit recorded by amendment at freeze, before any holdout2 gold) | v0.5, tag `rubric-v0.5-frozen` (commit `193bde0`) |
| Input | Methods only (B1); fallback off | same |
| Runs | 3 per paper | 3 per paper |
| Judge and gate | on | same |
| Model and run controls | as in holdout 1 (`gpt-6.1-terra`; timeout 120 s; 2 output-validation attempts; no strict output) | same |

A freeze test (like `tests/test_freeze_v05.py`) pins both rubrics, prompts and schemas; it must pass at the commit used for the run.

**If no v0.6 is frozen**, v0.5 is run alone. §5's primary metric is then v0.5's accuracy, and §6 does not apply.

## 4. Gold

- **Written after v0.6 is frozen.** Whoever adjudicates gold sees the right answers. Writing the holdout2 gold only after the freeze means the gold cannot leak into v0.6.
- **Protocol:** Claude drafts. Three AI annotators annotate blind, one paper per call, with no audit output and no other annotator's labels: `gemini-3.1-pro-preview`, `grok-4.7` and `kimi-k3.1-pro`. No OpenAI model is used, because the audited model is an OpenAI model. The owner adjudicates every field on which the annotators and the draft disagree. The record goes in `docs/gold_review_holdout2.md`.
- **Two gold sets:** `gold/holdout2_v06/` (primary ruler) and `gold/holdout2_v05/`. They may differ only where the frozen rubrics define a label differently. Each difference is listed with the rubric clause that causes it.
- Each gold field records its evidence location (`methods` or `main_text`).
- The gold is AI consensus plus owner adjudication, **not expert gold**. This is a stated limitation.
- **The code refuses** to run any version on a holdout2 paper until all 100 gold records are final.

## 5. Metrics

**Scored fields:** the 10 labels in `pilot_run.LABEL_FIELDS`, Methods-answerable only (gold evidence location `methods`). Denominator: every Methods-answerable field slot of every run (papers × 3 runs × fields). A failed run counts every slot as wrong. **Ruler:** both arms are scored against `gold/holdout2_v06/`. v0.5 against its own gold is reported alongside.

### Primary metric (one)

**v0.6 accuracy on Methods-answerable fields**, with a 95% confidence interval from a paper-level bootstrap (100 papers resampled with replacement, 10,000 resamples, seed 0, percentile interval).

### Secondary metrics

1. v0.6 − v0.5 accuracy on the same ruler: paired paper-level bootstrap 95% CI, and a two-sided sign test on per-paper differences.
2. **Per-label accuracy**, both arms, each with a paper-bootstrap 95% CI.
3. **Crossed mixed model** (logistic GLMM, R `lme4`): `correct ~ version + (1|paper) + (1|label) + (1|paper:label)`, both arms, Methods-answerable slots. Report the version odds ratio with its 95% Wald CI and the likelihood-ratio test against the model without `version`. If the model does not converge, report that; do not change the formula.
4. **Leakage on the 10 leakage_positive papers:** share of runs that record a leakage concern, both arms (sensitivity on known leakage). On papers whose gold leakage evidence is not in Methods, share recorded `not_assessable` vs `no_concern`.
5. Threshold-field errors (status, data source, role), both arms; papers whose gold is `selected_threshold` but which are recorded `threshold_free`, `argmax` or `not_reported` in 2 or more of 3 runs.
6. Per-stratum accuracy, both arms: descriptive only (6 to 16 papers per stratum; no test).
7. **Quality gate**, both arms: share of runs released; release precision (released runs whose Methods-answerable fields are all correct); share of runs with an error that the gate held back. Holdout 1 showed release precision of 3/26, so this is reported in full whatever it shows.
8. Run-to-run stability: labels identical in all 3 runs.
9. Accuracy on all fields, including main-text fields.
10. Cost, latency, failed runs.

## 6. Decision rule

Set by the owner on 2026-12-15, before registration. The owner also approved the order in §9: v0.6 is frozen before any holdout2 gold is written.

- **Launch v0.6** unless any of these holds:
  1. its accuracy point estimate is more than **2 percentage points below** v0.5's (same ruler);
  2. the number of `selected_threshold` papers recorded `threshold_free` or `argmax` in 2 or more of 3 runs is **at least 2 higher** for v0.6 than for v0.5;
  3. on the 10 leakage_positive papers, v0.6 records a leakage concern in **fewer runs** than v0.5.
- If any holds, keep v0.5 and treat the failure as a v0.7 target.
- **Superiority**, reported but not needed for the launch: v0.6 is called better than v0.5 only if the paired bootstrap 95% CI of the difference excludes 0.

## 7. What is not allowed, and what is

**Not allowed after registration:**
- rerunning a run that completed, for any reason;
- adding, removing or replacing a holdout2 paper;
- changing a rubric, prompt, schema or gold record after any holdout2 output has been seen, except for errata (below);
- changing a metric, the ruler, the GLMM formula or the decision rule;
- reporting only some of the metrics;
- using a holdout2 paper, or a Methods-check note about one, to justify a v0.6 change. Every v0.6 change cites the development paper that motivates it.

**Allowed:**
- **Infrastructure failures:** a run that produced no output may be retried at most twice. Retries are reported.
- **Gold errata** found after outputs are seen are recorded (paper, field, reason). The original score stays primary, and the corrected score is reported next to it.
- **Exploratory analysis**, labelled as such.

## 8. Expected precision and limitations, stated in advance

**Precision.** Estimated by resampling the 20 holdout-1 papers: v0.5 and v0.4 runs scored on `gold/holdout_v05/`, 4,000 simulated holdouts, seed 1. Script: `docs/holdout2_sample_size_sim.py`.

| Holdout papers | 95% interval of accuracy | SD of the version difference | P(rule 1 keeps the old version \| true difference 0) | P(difference significant \| true +4 pp) |
|---|---|---|---|---|
| 20 | ±8.2 pp | 3.2 pp | 27% | 24% |
| 60 | ±4.7 pp | 1.8 pp | 13% | 60% |
| **100** | **±3.6 pp** | **1.4 pp** | **7%** | **80%** |

The simulation uses holdout 1's v0.5 − v0.4 pair as a stand-in for v0.6 − v0.5. The true spread depends on how much v0.6 changes.

**Limitations.**
- **Claude has read the holdout2 Methods.** During the Methods check, Claude read every holdout2 paper's Methods and wrote a short eligibility note for each. The notes are about stratum and eligibility, not audit labels, except the leakage_positive notes, which record whether the leakage is visible in Methods. §7 forbids using these notes in v0.6 development. This exposure cannot be undone and is reported.
- The **leakage_positive** papers were chosen because a published critique documents their leakage. They test whether leakage is detected. They do not estimate how often leakage occurs.
- Strata are unequal (6 to 16 papers), because eligible counts were unequal. The pooled metric weights strata by paper count.
- Four papers are CC BY-NC-ND, two of them in holdout2. They are read in the private repo only.
- Fields within a paper are correlated, so the paper is the unit of resampling. Labels also overlap (the three external-validation fields; the three threshold fields). The GLMM (§5.3) is a second view, not a replacement.
- Gold is AI consensus with owner adjudication. There is one audited model, at one point in time.

## 9. Procedure and budget

1. Register this document (commit). **← the "before" timestamp**
2. Write gold for the 65 `discovery2` papers, with the same protocol as §4. Develop v0.6 on the 105 development papers only.
3. Freeze v0.6: tag it and add its freeze test. **Amendment** records the tag and commit. If no v0.6, record that instead.
4. Write the gold for all 100 holdout2 papers (§4), and commit it with its review record. Gold API cost is estimated before starting and needs the owner's go-ahead.
5. Code: `--set holdout2` for the runner, gold tools and scoring. A guard refuses any unfrozen version, and refuses to run before the gold is final. A scoring script is committed before any holdout2 output exists. Tests.
6. Run both arms once: `--set holdout2 --runs 3`, v0.6 then v0.5. Expected cost about $15, from holdout 1 ($1.47 per 20 papers per arm). Cap: $10 per arm, $20 in total. **Paid run only with the owner's explicit go-ahead.**
7. Score with every metric in §5. Write `docs/holdout2_results.md` whatever the outcome.
8. Holdout2 gold and results stay private until the results are written; then the owner decides about the public mirror.

## Amendment 1 (2026-12-17): v0.6 frozen

Written before any holdout2 gold and before any model run on a holdout2 paper.

1. **v0.6 frozen** (§9 step 3). The v0.6 arm is rubric `references/audit-rubric-v06.md` draft 2, unchanged, with the v0.6 prompt and `schema_v6.py`. It is pinned by `tests/test_freeze_v06.py`, and the commit that adds that test is tagged `rubric-v0.6-frozen`. Development record: `docs/changelog_v06.md`. On discovery2 (1 run), draft 2 scored 83.9% on Methods-answerable fields vs 81.6% for v0.5 (3 runs). These are development numbers on the papers v0.6 was tuned on. The planned 3-run confirmation on discovery2 was not run: the owner chose to go straight to holdout2.
2. **Model and sampling** (§3). Both arms use `gpt-6.1-terra` with reasoning effort `medium`, now sent explicitly (the provider default, so it is the same setting as in holdout 1). Temperature 1.0 and top_p 0.98 are fixed by the provider and cannot be set. Each traced call records the settings the API reports. The model name has no dated snapshot. The results hold only for this configuration.
3. **New secondary metric: per-label release** (§5, added as 7b; §5.7 is kept). This is the per-label gate approved on 2026-12-16 (`docs/changelog_v06.md` §G; `src/study_audit/release.py`). A label is released when all 3 runs give the same label. `leakage_concern` is never released. Judge findings are attached as notes. For each arm, report release **precision** (released labels equal to gold / released labels) and **coverage** (released labels / label slots) on Methods-answerable fields. Each has a paper-bootstrap 95% CI, as in §5. Each arm is scored with its own release rule on the same ruler (`gold/holdout2_v06/`). This metric does not enter the decision rule (§6).
4. Nothing else in §1–§8 changes.

## Amendment 2 (2026-12-17): gold written; guard and scoring committed

Written after the holdout2 gold was final and before any model run on a holdout2 paper.

1. **Gold.** `gold/holdout2_v06/` is final: 100 records, protocol of §4, record in `docs/gold_review_holdout2.md`. Two deviations from §4:
   - (a) Gemini returned 5 replies that were still invalid after the one repair turn. Each of those papers got one fresh call, and all 5 were then valid. The invalid first replies are kept.
   - (b) **`gold/holdout2_v05/` is not written.** It would need a second adjudication, paper by paper, of where the frozen v0.5 wording gives a different label. The primary metric, the same-ruler comparison and the decision rule (§5, §6) all use `gold/holdout2_v06/` and are unchanged. Only the side report "v0.5 against its own gold" (§5) is dropped. The scoring script reports it as "not available".
2. **Guard** (§9 step 5, `pilot_run.holdout_guard`). A holdout2 run is refused unless all of these hold:
   - the version is 0.5 or 0.6;
   - it covers all 100 papers;
   - every gold record passes `--require-final`;
   - the v0.5 and v0.6 freeze tests pass;
   - the settings are those of §3 (3 runs, no fallback, judge on, no strict output, 120 s timeout);
   - the model is `gpt-6.1-terra`;
   - the working tree is committed;
   - the arm has not been run before.

   Infrastructure retries follow §7 (at most two, failed runs without output only). Both arms' run reports use `gold/holdout2_v06/`.
3. **Scoring** (§9 step 5). The scoring script is `study-audit-holdout2-score` (`src/study_audit/holdout2_score.py`). It implements §5 metrics 1–10, 7b (Amendment 1) and the §6 decision rule. The GLMM is fitted with R `lme4` from the slot table, with the formula of §5.3. Tests: `tests/test_holdout2_guard.py`. It was dry-run on discovery2 only.
4. **Freeze commit.** The v0.6 freeze (rubric status, `tests/test_freeze_v06.py`, Amendment 1) and the Claude gold drafts were committed together in `ac13a8f`, not in two commits. The freeze was written first in the session, before any draft. The tag `rubric-v0.6-frozen` points to `ac13a8f`. The freeze test shows that the frozen files have not changed since.
5. **Run order and budget** (§9 step 6): v0.6, then v0.5, each `--runs 3 --mode live`, with a cap of $10 per arm. Paid runs need the owner's explicit go-ahead.
