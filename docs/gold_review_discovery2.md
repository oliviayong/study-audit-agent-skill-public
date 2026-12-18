# Gold review: discovery2 (65 papers, rubric v0.5)

Development data only. These records are used to build v0.6. holdout2 (100 papers) is not annotated until v0.6 is frozen (`docs/holdout2_preregistration.md`).

Records: `gold/discovery2_v05/` (status `reviewed`). Working files (git-ignored): `inputs/gold_r2/discovery2/` (packets, replies, `disagreements.md`, `decisions_round1.json`). Code: `src/study_audit/gold_annotate.py`.

## Protocol

1. **Claude draft first.** Claude (claude-opus-5-5) wrote all 65 records before reading any annotator reply (session record: 2026-12-16 03:33–03:59 UTC; the API runs started after). Every draft passed `study-audit-gold check`.
2. **Three blind annotators**, through their APIs, one paper per call, each seeing only its own packet (v0.5 rubric, facts schema, the paper): Gemini `gemini-3.1-pro-preview`, Grok `grok-4.7`, Kimi `kimi-k3.1-pro`. No OpenAI model. A reply failing `check_record` got one repair turn; none was left invalid.
3. **Comparison** label by label (`study-audit-gold-annotate compare`), then **owner adjudication** with the rules below.

## Run log

| Time (UTC, 2026-12-16) | Event |
|---|---|
| ~04:00 | Runs started (gemini, grok, kimi in parallel) |
| 04:16–12:16 | Grok and Kimi made no calls; most likely the computer slept and connections hung. Gemini finished 65/65 |
| 12:16 | Restarted with `caffeinate` and 5 workers each |
| 12:16–16:10 | Kimi: HTTP 429 (organisation concurrency limit) for most calls at 5 and later 3 workers; 2 workers is stable |
| ~14:00 | Grok: HTTP 402 (account out of credit). Owner topped up; the 37 missing papers were re-run that afternoon (0 failures) |
| ~18:40 | Kimi: account suspended for insufficient balance at 44/65. Owner topped up; the remaining 21 ran to 21:05 |
| 21:05 | All three 65/65, 0 invalid |

Restarts only re-ran papers with no saved reply; no paper has two saved replies from one annotator.

| | Gemini | Grok | Kimi |
|---|---|---|---|
| Median time per paper | 50 s | 306 s | 418 s |
| Recorded tokens per paper, in / out | 19.6k / 1.6k | 18.6k / 2.3k | 15.2k / 13.8k |
| Papers needing a repair turn | 12 | 3 | 1 |

Recorded output tokens probably exclude hidden reasoning for Grok (and possibly Gemini), so they understate cost; console spend is the reliable figure.

## Blind agreement (before adjudication)

- 65 papers × 11 labels = 715 fields. **All four agree on 580/715 (81%)**; 49 papers have at least one disagreement (135 fields).
- Agreement with Claude's draft: Gemini 615/715 (86%), Grok 625 (87%), Kimi 631 (88%).
- Most disputed: `leakage_concern` (33 papers), `external_validation_status` (16), `internal_validation_status` (15), `validation_type` (14).

| Pattern of the 135 disputed fields | Fields |
|---|---|
| Three AIs agree, Claude differs | 47 |
| Claude + two AIs agree, one AI differs | 47 (lone AI: Gemini 23, Grok 17, Kimi 7) |
| 2–2 split | 30 |
| Three or more different values | 11 |

## Adjudication (owner, 2026-12-16)

1. **Three AIs agree → their label**, unless Claude flags the field. 37 of 47 adopted. Claude flagged 4 issues (10 fields); the owner kept Claude's label on all four:
   - A `d2_temporal_35308550` (2 threshold fields): the threshold was optimised on "training and validation cohorts", and that validation cohort is also the internal test cohort → `final_validation_data`, comparison operating point.
   - B `d2_multiclass_argmax_38660182` (leakage): augmentation, then the 80/20 split → `confirmed_procedural_issue` (copies of test images in training).
   - C `d2_survival_37952175` (4 validation fields): a dataset with simulated outcome labels is not external validation.
   - D `d2_multiclass_argmax_38370413` (3 threshold fields): a downstream survival cut-off on model-derived variables is not the classifier's operating point; the 7-class task stays `argmax`.
2. **Three-to-one with Claude in the majority → majority** (47 fields; no change to the draft).
3. **Leakage severity rule L1–L4** written first (`docs/changelog_v06.md` §L), then applied to the 14 split leakage fields. One result matches no annotator: `d2_survival_38638851` → `potential_concern` (best of three models chosen on the reported test set, L2a). `d2_nlp_omics_38397935` is borderline (batch correction across batches including the test batch is not stated) and stays `no_concern_identified`.
4. **Rules for the other 27 split fields:**
   - **V:** a same-source set whose results are reported counts as internal validation even if it was also used to choose the model; the choice is recorded under leakage (L2a). Applied to `38792511`, `31187216`, `38899748`. This corrects Claude's earlier summary, which misstated the holdout principle (batch 1 decision 6) as "a set used for selection is tuning".
   - **T:** a cut-off computed on the evaluated set itself (Youden point of each ROC, median of the test-set predictions) → `final_validation_data`. Applied to `35747803`, `34444425`, `36292654`.
   - **E:** an explicit author statement that evaluation used only the same dataset or facility → `explicitly_not_performed`; a statement that validation is still needed → `not_reported_in_accessible_text`. Applied to `35372195`, `37600061` (not performed) and `37882922` (not reported). The four `explicitly_not_performed` labels adopted under rule 1 were checked: all four quote explicit statements.
   - Paper by paper: `39102514` tuning `not_reported` (repeated train/test splits are evaluation; Claude's draft was wrong); `39062997` keeps a secondary `selected_threshold` (the SVM was chosen for its "accuracy, sensitivity, and specificity"); `38248029` internal only (both sets from Careggi Hospital, the authors' "external" notwithstanding); `39377750` Grok's labels (GSE28750 compares expression levels only, no diagnostic performance).

**How the records were changed.** Labels are derived from facts, so each changed label group (validation, threshold, leakage) took the facts block, and its evidence locations, from an annotator whose labels for that group equal the decision; `d2_survival_38638851`'s leakage block was edited by hand. A script checked that all 11 derived labels of every record equal the decisions, and every record passes `study-audit-gold check` (65/65). Each record's notes end with an `ADJUDICATION 2026-12-16` line naming the source of every change. The drafts are backed up outside the repo.

## Result

50 of 715 fields differ from Claude's draft (leakage 14, external validation status 8, threshold data source 6, tuning 4, threshold status 4, other 14). Agreement with the final gold: Claude 665/715 (93.0%), Gemini 653 (91.3%), Grok 666 (93.1%), Kimi 674 (94.3%). These figures are **not independent accuracy**: the gold was built from these same annotations, so every annotator scores high by construction.

This is multi-AI consensus gold with owner adjudication, **not expert gold**.

## v0.6 candidates from this review

- Leakage severity L1–L4 (owner approved; `docs/changelog_v06.md`).
- Rules V, T, E (written above; to be moved into the v0.6 rubric with examples).
- Scope: downstream analyses (survival cut-offs on derived variables, univariate biomarker ROC cut-offs) are not the evaluated model (decision D; also `39102514`).
- Simulated-outcome datasets are not external validation (decision C).

## Known issues

- `gold_tools.template_record` sets `quotes_redistributable = license.startswith("cc by")`, which is true for "cc by-nc-nd". Two discovery2 records carry CC BY-NC-ND quotes; they stay in the private repo (the sync script excludes them). The template bug is not fixed yet.
