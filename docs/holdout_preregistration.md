# Holdout evaluation: preregistration

**Status: DRAFT, not registered.** It is registered when the owner approves it and commits it, **before** any holdout gold is written and before any model run on a holdout paper. After that commit it is not edited; any later change is an amendment, dated, with its reason, and reported with the results.

> **Amendment 1 (2026-12-12, administrative).** Registered at commit `1d89e6a` (2026-12-12 18:03 −0500), before any holdout gold was written and before any model run on a holdout paper. The status line above still read "DRAFT, not registered" at that commit; no content was changed.

## 1. Question

How accurate is the frozen v0.5 audit on papers that played no part in building it, and is it at least as good as the frozen v0.4?

Every number so far comes from development papers (5 pilot, 20 discovery) that shaped the rules. This evaluation is the first on unseen papers. It is run **once**.

## 2. Papers

The 20 holdout papers in `selection/assignment.csv` (`set = holdout`), split from the 40 eligible papers with seed `20261201` on 2026-12-01. No holdout paper has been run through any version of the audit. Their Methods are in `inputs/h_*_methods.txt` (git-ignored).

| Stratum | Papers |
|---|---|
| cv_only | 2 |
| external_only | 2 |
| temporal | 2 |
| multiclass_argmax | 2 |
| threshold_rules | 2 |
| survival | 2 |
| segmentation | 2 |
| nlp_omics | 3 |
| leakage_positive | 3 |

No paper is added, removed or replaced after registration.

## 3. Arms

| | Primary | Comparison |
|---|---|---|
| Rubric | v0.5, tag `rubric-v0.5-frozen` (commit `193bde0`) | v0.4, tag `rubric-v0.4-frozen` |
| Input | Methods only (B1); fallback off | same |
| Runs | 3 per paper | 3 per paper |
| Judge and gate | on (current grouped judge and gate) | same |
| Model and run controls | `OPENAI_MODEL` as in the discovery runs (`gpt-6.1-terra`); timeout 120 s; 2 output-validation attempts; no strict output | same |

`tests/test_freeze_v05.py` pins both rubrics, both prompts and both output schemas; it must pass at the commit used for the run.

## 4. Gold

- Written with the discovery protocol: Claude drafts, Gemini annotates blind, the owner adjudicates every disagreement. The record goes in `docs/gold_review_holdout.md`.
- **Blind to the model:** annotators see no audit output for any holdout paper. No version is run on a holdout paper until all 20 gold records are final (the code refuses to run before that).
- **Two gold sets, one per rubric:** `gold/holdout_v05/` (primary) and `gold/holdout_v04/`. They may differ only where the frozen rubrics define a label differently (D1: multiclass argmax; D5: segmentation default output). Each difference is listed in the gold review record with the rubric clause that causes it.
- `h_leakage_positive_32308250` already has a draft record, made in November as a tooling example, without any model output. It goes through the same two-AI review as the other 19.
- Each gold field records its evidence location (`methods` or `main_text`), as in discovery.
- The gold is AI-consensus plus owner adjudication, **not expert gold**. This is a stated limitation, not something to fix after seeing results.

## 5. Metrics

**Scored fields:** the 10 v0.4 labels (`pilot_run.LABEL_FIELDS`), Methods-answerable only (gold evidence location `methods`). Denominator: every Methods-answerable field slot of every run (papers × 3 runs × fields). A failed run counts every slot as wrong.

**Ruler:** both arms are scored against `gold/holdout_v05/`, so they are compared on the same definitions: the v0.5 definitions are the ones we now consider correct, and the question is which version gives users the right label. v0.4 against its own gold is reported alongside, for transparency.

### Primary metric (one)

**v0.5 accuracy on Methods-answerable fields**, with a 95% confidence interval from a paper-level bootstrap (resample the 20 papers with replacement, 10,000 resamples, seed 0, percentile interval).

### Secondary metrics

1. v0.5 − v0.4 accuracy, same ruler: paired paper-level bootstrap 95% CI, and a two-sided sign test on per-paper differences.
2. Threshold-field errors (status, data source, role), both arms.
3. Per-paper and per-field tables, both arms.
4. Per-stratum accuracy: descriptive only (2 or 3 papers per stratum; no test).
5. Quality gate, v0.5: share of runs released (`passed_checks`); release precision (released runs whose Methods-answerable fields are all correct); share of runs with any error that the gate held back.
6. Run-to-run stability: fields identical in all 3 runs.
7. Accuracy on all fields, including main-text fields (expected to be lower: the audit reads Methods only).
8. Cost, latency, failed runs.

## 6. Decision rule

Set by the owner on 2026-12-12, before registration.

- **Launch v0.5** unless either holds:
  1. its accuracy point estimate is more than **2 percentage points below** v0.4's (same ruler);
  2. on **2 or more papers** whose gold is `selected_threshold`, v0.5 records `threshold_free` or `argmax` in 2 or more of 3 runs. This is the main risk of D1 and D5: hiding a binary classifier's unreported threshold.
- If either holds, keep v0.4 and treat the failure as the first v0.6 target.
- This is a **non-inferiority** rule, not a superiority test: 20 papers cannot show a difference of a few points (see §8). v0.5's changes are targeted definition fixes, so the question is whether they cost anything elsewhere.

## 7. What is not allowed, and what is

**Not allowed after registration:**
- rerunning a run that completed, for any reason;
- removing, adding or replacing a paper;
- changing a rubric, prompt, schema or gold record after any holdout output has been seen (except errata, below);
- changing a metric, the ruler or the decision rule;
- reporting only some of the metrics above.

**Allowed:**
- **Infrastructure failures:** a run that produced no output (API or network error) may be retried, at most twice. The number of retries is reported.
- **Gold errata:** if a gold error is found after outputs are seen, it is recorded as an erratum (paper, field, reason). The **original** score stays the primary result; the corrected score is reported next to it.
- **Exploratory analysis**, labelled as such: for example, why particular papers were hard. It does not change the primary result.

## 8. Expected precision and limitations, stated in advance

- **20 papers is small, and that is a deliberate choice.** Before registration, the expected precision was estimated by resampling the 20 discovery papers (v0.4 and v0.5 runs scored on `gold/discovery_v05/`; 4,000 simulated holdouts of n papers drawn with replacement, seed 1; script `docs/holdout_sample_size_sim.py`):

  | Holdout papers | 95% interval of v0.5 accuracy | SD of v0.5 − v0.4 | P(rule keeps v0.4 \| true difference 0) | P(rule keeps v0.4 \| true difference +4 pp) | P(difference significant \| +4 pp) |
  |---|---|---|---|---|---|
  | **20** | **±8.5 pp** | 2.7 pp | 25% | 0.7% | about 29% |
  | 30 | ±6.9 pp | 2.2 pp | 18% | 0.1% | about 43% |
  | 40 | ±6.1 pp | 1.9 pp | 14% | 0.1% | about 54% |

  +4 pp is the difference observed on discovery, which shaped v0.5, so it is probably optimistic.

  **Why 20 is enough for this evaluation.** The decision rule (§6) rarely rejects a better v0.5 (0.7%), and its main error, keeping v0.4 when the two are equal, is cheap: v0.4 is itself frozen and validated. More papers would narrow the accuracy interval only slowly (double the papers, about 30% narrower) at the cost of another screening round and twice the gold-writing work. Showing that v0.5 is significantly better than v0.4 would need far more papers (about 70 or more for an 80% chance at +4 pp); this evaluation does not try to.

  **What it can and cannot answer.** It can estimate v0.5's accuracy on unseen papers to within about ±8.5 points and support the launch decision. It cannot establish a difference of a few points between versions, and per-stratum results (2 or 3 papers each) are descriptive only. A non-significant difference is an expected outcome, not a failure of the evaluation. The next fresh holdout (needed for any v0.6) can also tighten the v0.5 estimate.

  The sample size is fixed here: papers are not added after any holdout result is seen.
- Fields within a paper are correlated, so the paper, not the field, is the unit of resampling.
- Gold is AI-consensus with owner adjudication, not expert gold.
- Known gaps carried in (`docs/changelog_v05.md`, "Freeze"): D2 (one dataset, two names), D3 (leakage boundary), probability-comparison evaluations (c042 type). D5's boundary (segmentation with a stated cut-off) has not been tested; the two holdout segmentation papers may test it.
- One model, one point in time. Results may not carry over to other models.

## 9. Procedure and budget

1. Register this document (commit). **← the "before" timestamp**
2. Write the gold for all 20 papers (§4); commit with the gold review record.
3. Change the code guard to allow v0.5 on the holdout, alongside v0.4, and still refuse any unfrozen version; tests.
4. Run both arms once: `--set holdout --runs 3`, v0.5 then v0.4. Expected cost about $2.6; total cap $5.
5. Score with the metrics in §5 and write `docs/holdout_results.md`, reporting every metric whatever the outcome.
6. After scoring, the holdout gold and results may go to the public mirror (until then they stay private).
