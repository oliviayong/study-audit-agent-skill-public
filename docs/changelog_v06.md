# Rubric v0.6 changelog (development, candidates)

v0.6 is built on the development papers only: the round-1 discovery set (20), the round-1 holdout (20, already scored) and discovery2 (65). Nothing from holdout2 is read before the v0.6 freeze (`docs/holdout2_preregistration.md`). Entries below are **candidates**: written into the rubric and prompt only after they are tested on the development papers.

## L — leakage severity levels (owner approved, 2026-12-16)

**Evidence.** discovery2 gold (Claude draft + Gemini, Grok, Kimi blind): `leakage_concern` was the most disputed field (33 of 65 papers). In 14 papers the four annotators split 2–2 or three ways. In 7 more, the three AIs agreed on a different severity from Claude. On the round-1 holdout, leakage was v0.5's most frequent error (28 wrong slots of 60 runs).

**Cause.** v0.5 §2.4 says *potential* = "a described procedure or explicit ordering implies risk" and *confirmed* = "the text explicitly documents test/validation data used in development". Annotators disagreed about three things: whether selecting a model on the reported set is "used in development"; whether an explicit ordering (augmentation or feature selection before the split) is confirmed or potential; and when thin Methods are `not_assessable` rather than `no_concern_identified`.

**Rule.**

| Level | Use when | Examples |
|---|---|---|
| L1 `confirmed_procedural_issue` | The text shows evaluation data entered fitting: (a) derived copies of evaluation items are in the training data (augmentation, then split); (b) the authors state that the same patients are in training and evaluation sets; (c) no held-out data at all: label-using selection and the reported evaluation are on the same data (precedent `d_nlp_omics_39512836`) | d2_multiclass_argmax_38660182, d2_multiclass_argmax_36147663, d2_temporal_32031645 |
| L2 `potential_concern` | A described procedure or explicit ordering creates risk without showing that evaluation data were fitted: (a) the model, features or threshold were chosen by performance on the set whose results are reported (owner principle, holdout batch 1 decision 6, now extended to test sets); (b) unsupervised preprocessing (normalisation, ComBat, PCA) stated as run on the whole data before the split; (c) the split is by image, slice or region and the text shows several per patient; (d) label-using feature selection on the whole development set, followed by the cross-validation that reports performance | d2_survival_38638851, d2_nlp_omics_38899748, d2_multiclass_argmax_36699527, d2_nlp_omics_38680421 |
| L3 `no_concern_identified` | Described steps raise no concern. Unstated fitting data is a reporting gap (R3a). Minor unsupervised settings (target voxel spacing from the dataset median, image size) are not a concern | d2_segmentation_38347017, d2_nlp_omics_38397935 (borderline: batch correction across batches including the test batch is not stated) |
| L4 `not_assessable` | How the evaluation data were separated is not described at all | d2_leakage_positive_40394252 (precedent `h_multiclass_argmax_39658259`) |

**Line between L1 and L2.** L1 means evaluation data were (or certainly were partly) used for fitting. Choosing among a few candidates on the reported set inflates the estimate, but is a selection effect, not training on the evaluation data: L2.

**Not yet done.** Wording in `audit-rubric-v06.md` §2.4 and the prompt; then a development run to check that the model applies it.

## G — per-label release gate (owner approved, 2026-12-16)

**Evidence.** Offline re-scoring of saved v0.5 runs (no new API calls). Round-1 holdout, 20 papers × 3 runs: only 19 of 60 runs have all Methods-answerable labels right (9 of 60 counting all labels). The current whole-audit gate released 26 runs, 3 fully correct (12%). Releasing only when all 3 runs agree on every label: 39 released, 15 fully correct (38%), barely above the 32% base rate. Per label: labels identical in all 3 runs were 85% correct (390/459), labels that differ between runs 46% (33/72). `leakage_concern` was 54% correct even when stable (21/39); the other labels were 73–94% correct when stable. Discovery round 1 (D1, D4, D5): stable 89%, unstable 67%, leakage stable 69%.

**Cause.** A whole-audit gate needs all 11 labels right. With each label about 90% right, all 11 are right far less often, so whole-audit precision stays low whatever the gate checks.

**Rule (owner approved 2026-12-16).**
1. Each label gets its own release decision: `auto_released` or `needs_review`.
2. A label is auto-released only if all 3 runs produced it and gave the same value.
3. `leakage_concern` is always `needs_review`.
4. The judge's quote checks do not decide release. They are kept and shown under the label they concern. On discovery2, also requiring a clean judge result left precision unchanged (87.7% both ways) and cut coverage from 84% to 48%; on the round-1 holdout it lowered precision (87.9% → 85.3%).

**Display.** A label needing review is still shown, never hidden: with a ⚠ mark, the reasons, and every run's answer. If 2 of 3 runs agree, their value is shown as the tentative label; if all 3 differ, no label is chosen.

**Check on discovery2 (not used to design the rule).** v0.5 baseline, 65 papers × 3 runs, $5.24: label accuracy 72.0% (1545/2145), all labels right in 39/195 runs, v0.5 gate precision 19/90 (21%). Per-label release, Methods-answerable labels: released 440/525 (coverage 83.8%), correct 386/440 (precision 87.7%); round-1 holdout 123/140 (87.9%, coverage 79.1%); round-1 discovery 141/155 (91.0%, coverage 88.6%). `study-audit-release-score` reproduces these.

**Known limit.** Labels whose gold evidence is outside Methods: of those released, 71 of 112 were wrong on discovery2 (holdout 19 of 22). The Methods-only audit stably says "not reported" when the fact is in Results or Discussion. This is the Methods-only scope, not the gate; registered scoring counts Methods-answerable labels only.

**Cost.** 3 runs per audit (about 3× the per-paper cost).

**Protocol.** The holdout2 preregistration scores the gate as "released audit fully correct". Before the v0.6 freeze, an amendment adds the per-label precision metric (released labels correct / released labels) and coverage (released labels / all labels); the old metric is still reported. The design came from round-1 holdout data, now development data, so it must be confirmed on the discovery2 baseline runs and, finally, on holdout2.

**Done.** `src/study_audit/release.py` (`release_labels`, `score_release`, CLI `study-audit-release-score`), `tests/test_release.py`. `gate.py` is unchanged, so frozen v0.4/v0.5 results keep their registered gate.

**Not yet done.** Serve it: the MCP server and `study-audit-paper` run 3 audits and return per-label decisions (with the v0.6 freeze); prereg amendment.

## Draft 1 run (2026-12-16)

`references/audit-rubric-v06.md` draft 1 (L, V, T, E, C, S, N1) on discovery2, 65 papers × 1 run, $1.82, 0 failures (`results/discovery2_v06/discovery2_v06_draft1`). Scored against the discovery2 gold (v0.5 facts; same label code). Compared with the v0.5 baseline on the same papers (3 runs; run 1 alone in brackets):

| | v0.5 | v0.6 draft 1 |
|---|---|---|
| Methods-answerable fields | 81.6% (run 1: 81.2%) | **82.9%** (475/573) |
| All fields | 72.0% (71.7%) | 72.0% (515/715) |
| Runs with every label right | 20% (14/65) | 26% (17/65) |
| `leakage_concern` | 44% (45%) | **58%** |
| `threshold_decision_basis` | 68% | 63% |
| other labels | within ±3 points | |

- **Leakage improved (L):** over-flagging `no_concern` → `potential` fell from 6.7 to 1 per run, `no_concern` → `not_assessable` from 9.3 to 6. Missing a real concern (`potential` → `no_concern`) rose from 8 to 10: the main remaining leakage error.
- **Threshold labels did not improve; N1 had no visible effect.** `selected_threshold` → `threshold_free` stayed at 8–9 per run, but 10 of the 15 papers v0.6 missed have their threshold evidence only outside Methods (gold location `main_text`), which a Methods-only audit cannot see. The changes of 1–5 points on threshold fields are 1–3 papers, within run-to-run noise for one run.

## Draft 2 run (2026-12-17)

Draft 2 changes only leakage rules L2(c) and L2(d) and adds an L3 contrast example (from the 10-case analysis of draft 1's `potential` → `no_concern` errors: 5 had their evidence outside Methods, 3 were several-items-per-patient splits read as a reporting gap, 2 were label-using steps on the whole dataset). 65 papers × 1 run, $1.93, 0 failures (`results/discovery2_v06/discovery2_v06_draft2`).

| | v0.5 | draft 1 | draft 2 |
|---|---|---|---|
| Methods-answerable fields | 81.6% (run 1: 81.2%) | 82.9% | **83.9%** (481/573) |
| All fields | 72.0% | 72.0% | 73.7% (527/715) |
| Runs with every label right | 20% | 17/65 | 18/65 |
| `leakage_concern` | 44% | 58% | 58% |
| `threshold_decision_basis` | 68% | 63% | 63% |

- **All 5 target papers fixed** (36699527, 30618700, 35372195, 41181843, 38248029 now `potential_concern`, matching gold). The two v0.5 over-flag controls (35747803, 39436617) stay `no_concern_identified`.
- **But 4 new over-flags and 1 new miss, so leakage accuracy is unchanged:**
  - 39199768 ("the dataset's mean" for normalisation) and 37600061 (winsorisation described for the dataset): unsupervised steps with no stated order were read as L2(b). The "decide by stated scope" rule of L2(d) appears to have spread to L2(b).
  - 38784239: choosing "the model with the best recommendation effectiveness" for a user interface was read as L2(a), though the reported performance is not affected.
  - 37822805: evidence is in the main text (gold uses Results); not fixable from Methods.
  - 36292654 (gold `potential`): the outcome-using gene selection on all patients was put under reporting gaps, because the fitting data of the integrated model are not stated.
- Other label changes are 1–3 papers per field, within one-run noise.
- `sampling` is now recorded in the traces: `gpt-6.1-terra`, temperature 1.0, top_p 0.98, effort medium.
- **Caution.** Every rubric change is tuned on discovery2, the set it is scored on. These gains are development numbers; holdout2 is the only unbiased test.

## Model and sampling (checked 2026-12-16)

Two minimal API calls (owner approved): `gpt-6.1-terra` reports `temperature` 1.0, `top_p` 0.98 and reasoning effort `medium` (the provider's default). A call with `temperature=0` is rejected ("'temperature' is not supported with this model"), so temperature and top_p are fixed by the provider and cannot be frozen by us. In the v0.5 discovery2 baseline the audit prompt was identical across the 3 runs of every paper (65/65) and the response text differed in every paper (65/65), while 667/715 labels were identical across runs: the sampling is random, and run-to-run agreement is a usable release signal (§G).

**Changes.** `openai_generator` now sends `reasoning: {effort: medium}` explicitly (`OPENAI_REASONING_EFFORT` overrides; `none` sends nothing), the same as the default, so a provider default change cannot alter runs silently. Every traced call records `sampling` (model, temperature, top_p, reasoning effort as the API reports them); `run_config.json` and each result's `run_controls` record the configured effort. Tests: `tests/test_sampling_settings.py`.

**Risk.** The model name carries no dated snapshot, so the provider can change the model behind it. The per-call `sampling.model` record is the only trace of that.

## Freeze checklist (v0.6)

- [x] Rubric and prompt final; hashes pinned in `tests/test_freeze_v06.py` (frozen 2026-12-17, draft 2 unchanged).
- [x] Per-label release (§G) served by the MCP server (3 audits per call). The paper CLI still runs one audit.
- [x] **User output is one paragraph** (owner decision 2026-12-17). `audit_methods` returns `answer`, written by code from fixed sentence templates (`src/study_audit/answer.py`), and `details` (per-label release, every run's labels, quotes, judge notes) for developers only. A released label is stated plainly; any other label carries a caution; leakage always does; a label with no majority becomes "the audit could not reach a consistent answer". A model never writes the paragraph freely, so users read exactly what was scored. No closing disclaimer (owner decision). **Citations** (owner approved 2026-12-17): each sentence with evidence ends in [n]; a Sources list under the paragraph gives up to 2 verbatim quotes per sentence (judge-supported quotes first, shortened to 25 words), located as "Methods › subheading, paragraph N" (papers have no stable line numbers); quotes come from a run whose label equals the label shown; "not described" sentences have no citation. Full quotes and character offsets are in `details.citations`. The server serves v0.6; if holdout2 keeps v0.5 (prereg §6), `SERVED_VERSION` goes back to 0.5.
- [x] Model `gpt-6.1-terra`, reasoning effort `medium`; temperature 1.0 and top_p 0.98 fixed by the provider. Gate results hold only for this configuration; a change of model or effort means re-validating the gate.
- [x] Preregistration amendment (Amendment 1, 2026-12-17): per-label release precision and coverage; each arm with its own gate; the model and sampling configuration above.
- [x] `HOLDOUT2_GOLD_VERSIONS`, the holdout2 guard and the scoring script (`study-audit-holdout2-score`) written; prereg Amendment 2. Holdout2 gold final (`docs/gold_review_holdout2.md`).
