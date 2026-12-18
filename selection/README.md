# Paper selection for the post-freeze evaluation

Rubric v0.4 is frozen (tag `rubric-v0.4-frozen`, `docs/pilot/adjudication_log.md`). This folder builds the two paper sets used after the freeze:

| Set | Size | Purpose | May drive rule changes? |
|---|---|---|---|
| **discovery** | 10 + 10 (batch 2, below) | Find new failure modes, cheaply and without gold first (run-to-run consistency, uncovered analysis types) | Yes, toward v0.5 |
| **holdout** | 20 | Score frozen v0.4 **once**; report the result whatever it is | No. After v0.5 exists, it counts as used |

## Why strata

The five pilot papers leave whole categories untested. Most importantly, **all five have `leakage_concern = no_concern_identified`**, so a system that always says "no concern" scores perfectly. The strata in `strata.json` target these gaps:

| Stratum | Covers | Discovery | Holdout |
|---|---|---|---|
| `external_only` | External validation of an existing model | 1 | 2 |
| `temporal` | Later-period validation | 1 | 2 |
| `cv_only` | Cross-validation only, no separate test set | 1 | 2 |
| `multiclass_argmax` | Top-1 decisions without a selected threshold (Esteva gap) | 1 | 2 |
| `threshold_rules` | Youden index, guideline cut-offs, fixed sensitivity | 1 | 2 |
| `survival` | Time-to-event models (C-index) | 1 | 2 |
| `segmentation` | Dice; thresholds on pixel probabilities | 1 | 2 |
| `nlp_omics` | Clinical-notes NLP or omics classifiers | 1 | 3 |
| `leakage_positive` | Leakage documented by a published critique (hand-sourced) | 2 | 3 |
| **Total** | | **10** | **20** |

## Protocol

1. **Search (reproducible).** `study-audit-candidates search` queries Europe PMC per stratum with a common filter: open access, CC BY, in PMC, 2018–2024, not a review, correction, protocol or meta-analysis, pilot papers excluded. It draws a **seeded random sample** from the top `--pool` hits rather than taking the top results, so the set is not biased toward famous papers the model may have memorized. Each row records the query, hit count, pool rank, seed and retrieval time.
2. **Leakage positives (hand-sourced).** Take candidates from published critiques, e.g. Kapoor & Narayanan (2023, *Patterns*) and Roberts et al. (2021, *Nature Machine Intelligence*), and add each with `study-audit-candidates add --stratum leakage_positive --pmid … --source "…"`. Check the licence: non-CC-BY papers may be used, but gold quotes must then be paraphrases with section locators (as for Gulshan). Then check that the flaw, or at least its risk, is **visible in the Methods**: the audit only reads Methods, so a leak that only the critique (or a supplement) reveals tests the critique, not the Skill. Record in `screen_notes` how visible it is (explicit, implied, ambiguous, dataset-level).
3. **Screen (human).** In `candidates.csv`, set `eligible` to `yes` or `no` and give a reason in `screen_notes`. A paper is eligible only if **all** hold:
   - primary research that develops and/or evaluates a predictive ML model on **human biomedical** data (not engineering, security, veterinary-only or simulation-only);
   - the full text in PMC has a Methods section;
   - it actually fits its stratum (keyword hits are only candidates);
   - it is not a review, commentary, protocol, or methods comparison without a target model.
   **Do not run the audit on a candidate before the split.**

   Screening has two stages:

   | Stage | Reads | Who | Decides |
   |---|---|---|---|
   | **Pre-screen** | title + abstract | two different models, blind to each other (`prescreen`, then `import-screen`; `agreement` reports kappa and disagreements) | `no` only: rows both models reject are dropped |
   | **Final check** | Methods section | the reviewer (human, or a third model with a human signing off) | every row that is still `yes` or `unsure`, **including rows both models accepted** |

   The final decision goes in `eligible`, with the Methods evidence in `screen_notes` (prefix `Methods:` or `Claude(Methods):`, naming who read it). The `ai_*` and `gemini_*` columns stay as the models wrote them, so the pre-screen can be scored against the final decision later.

   *Why the abstract is not enough.* In the first batch, reading Methods changed or settled 14 of 48 rows. The abstract hides exactly the design details the strata depend on: c038 looked like ML in the abstract but is a conventional thresholding algorithm; c017 and c018 looked like CV-only but have held-out test sets; c016, c029 and c033 select features, thresholds or models on the evaluation data, which no abstract mentions. Abstract screening is cheap and good at removing off-topic papers; it is not reliable for accepting them.
4. **Split (seeded, once).** `study-audit-candidates assign` shuffles eligible rows per stratum with a fixed seed, fills holdout first and then discovery, and writes `assignment.csv`. It refuses to overwrite an existing split. If a stratum is short, screen more candidates (`search --stratum … --n …`) before splitting.
5. **Fetch Methods.** `study-audit-candidates fetch --set holdout` (and `discovery`) writes `inputs/<paper_key>_methods.txt` from the NCBI PMC JATS full text. `inputs/` is git-ignored: paper text is never committed. Papers whose Methods cannot be located automatically are reported for manual extraction.
6. **Holdout: label first, then run.** Gold facts are written **before** anyone sees model output for that paper, to avoid anchoring. Discovery papers can be run before labelling.

## Screening record

| Round | Rows | Search | Pre-screen | Final check |
|---|---|---|---|---|
| 1 | c001–c048 | all 8 keyword strata, seed 20261201 | gpt-6-luna + Gemini, blind (kappa 0.67; yes-vs-rest 0.83) | Methods for every disagreement and every yes |
| leakage | c073–c079 | hand-sourced from Filho 2021, Vandewiele 2021, Tampu 2022 | none | Methods, with how visible the flaw is |
| 2 | c049–c072 | 4 short strata, seed 20261202 | gpt-6-luna (prompt now asks for `unsure` when a design detail is missing) + Gemini, blind | Methods for every row not rejected by both |
| 3 | c080–c085 | `external_only` with a new query (old one kept in `query_history`), seed 20261203 | gpt-6-luna only | Methods for all six, so no second abstract screen was needed |
| 4 (scale-up) | c086–c405 | all 8 keyword strata, 40 per stratum, seed 20261215, **pool 500** (top 500 hits instead of 100, because far more papers are needed; `external_only` and `temporal` have fewer hits than that, so their whole filtered result set was the pool) | gpt-6-luna + Gemini, Grok, Kimi by API, all blind; drop only if all four say `no` (48 dropped, 272 left) | Methods: in progress |

Result: 85 candidates, 40 eligible, every stratum at or above its target. In all rounds, reading Methods also surfaced leakage-like designs that no abstract mentions (c016, c029, c033, c045, c056, c060, c072).

## Discovery batch 2 (2026-12-03)

**Decision.** The 10 eligible candidates that the seeded split left unassigned join the **discovery** set, which grows from 10 to 20 papers:

| Rows | Strata |
|---|---|
| c009, c016, c032, c040, c045, c052, c055, c060, c061, c067 | temporal, cv_only ×3, survival, segmentation, nlp_omics ×2, external_only, multiclass_argmax |

**Why.**
- Ten papers were too few for the same-paper fallback (B2) experiment.
- These ten were screened with the same protocol as the rest and have never been run or annotated.
- Taking all of them, rather than choosing, leaves no room for hand-picking.

**When.** Recorded **before** any B2 result exists and before any model run on these papers.

**Holdout.** Unchanged: the same 20 papers, the same frozen v0.4.

**Gold.** Gold for batch 2 is written before any model output (`written_before_model_output: true`) and is reviewed by the two-AI protocol in `docs/annotation_guideline_v04.md` §7.

`assignment.csv` marks these rows with `split_seed = batch2-20261203` (appended, not re-split).

## What is committed

`strata.json`, `candidates.csv` and `assignment.csv` (bibliographic metadata, queries, seeds, screening decisions). Not committed: any paper text.

## Known limitations

- Keyword strata are noisy: the first search returned non-biomedical papers (welding defects, rotating machinery, intrusion detection) and one discussion paper. Screening removes them.
- Europe PMC's default relevance order favours recent papers; the first sample is mostly 2024. Note any year imbalance in the holdout report.
- Licence metadata comes from Europe PMC and should be confirmed on the article page for any paper whose quotes will be stored verbatim.

## Scale-up (round 4, started 2026-12-15)

**Decision (owner, 2026-12-15).** Grow development to 100 papers and add a new holdout of 100 papers.
- The 40 papers already used (20 discovery + 20 old holdout) become development data; 60 new papers join them.
- The new holdout is 100 papers that no version of the audit has seen. A new preregistration is written before any of its gold.
- `leakage_positive` keeps roughly its old share (about 10-15%) and stays hand-sourced from published critiques, each row naming its source.
- Second and further annotators (screening and gold) run by API, each paper in its own independent call, blind to the others.

**Search.** Run one stratum at a time (`--stratum`), because a single search over all strata at pool 1000 failed with Europe PMC 503 errors and wrote nothing. Two strata needed one retry (503, incomplete read); seeds are per stratum (`seed:stratum`), so a retry draws the same sample.

**Abstract screen (round 4), rule fixed by the owner on 2026-12-15 before any round-4 screen result was seen.**
- Four screeners, each blind and one paper per call, all with the same criteria and prompt: gpt-6-luna (`prescreen`), gemini-3.8-flash, grok-4.20-0309-non-reasoning, kimi-k3 (`study-audit-api-screen`). None is the audited model (gpt-6.1-terra); the code refuses that.
- A candidate is **dropped only if all four screeners say `no`**. Every other candidate goes to the Methods check, where the final decision is made and signed off by the owner. One screener alone can never remove a paper.
- The OpenAI screener is kept: it only decides which papers are considered, not any gold answer, and under this rule it cannot exclude a paper on its own. Gold annotation uses no OpenAI model.

**Abstract screen (round 4), result (2026-12-15).** All four screeners labelled all 320 candidates, 0 failures (raw answers: `selection/screens/*_round4.csv`; columns `ai_*`, `gemini_*`, `grok_*`, `kimi_*` in `candidates.csv`).

| screener | yes | unsure | no |
|---|---|---|---|
| gpt-6-luna | 72 | 140 | 108 |
| gemini-3.8-flash | 89 | 132 | 99 |
| grok-4.20-0309-non-reasoning | 115 | 144 | 61 |
| kimi-k3 | 129 | 106 | 85 |

Pairwise agreement (same answer, of 320): luna–gemini 257, gemini–kimi 250, luna–kimi 222, grok–kimi 210, luna–grok 192, gemini–grok 192. All four `yes`: 45.
**Dropped (all four `no`): 48.** Going to the Methods check: 272. Per stratum, candidates / dropped / remaining: external_only 40/9/31, temporal 40/5/35, cv_only 40/2/38, multiclass_argmax 40/14/26, threshold_rules 40/5/35, survival 40/4/36, segmentation 40/5/35, nlp_omics 40/4/36. The OpenAI screener changed no outcome: every paper the other three all called `no` was also `no` from gpt-6-luna, so the same 48 would be dropped without it.

**Methods check (round 4), reading order and stop rule, fixed 2026-12-15 before any round-4 Methods text was read.**
- Need: 160 new papers (60 development + 100 holdout). `leakage_positive` (hand-sourced) about 16 (10%); the 8 keyword strata **18 eligible each** (144).
- Candidate ids follow Europe PMC relevance rank, so reading in id order would favour top-ranked papers. Instead each stratum's remaining candidates are read in a seeded random order: `random.Random("20261215:methods:<stratum>").shuffle(ids)`.
- Reading stops in a stratum once it has 18 `eligible = yes`. `eligible` starts as the gpt-6-luna pre-screen answer (`prescreen` writes it there; the model answers stay in the `*_eligible` columns); every row read gets the final Methods decision, and at the end every unread row is set to empty `eligible` with the note `not read (stop rule)`, so `assign` can never pick it. A stratum that runs out before 18 is reported as short; more candidates are then searched for it, not taken from other strata.
- Methods text comes from PMC JATS (`inputs/methods_screen_r4/`, git-ignored). Claude reads each Methods section and writes `Claude(Methods): …` in `screen_notes`; the owner signs off on `eligible` before the split. A row with no Methods section in PMC is `no` (criterion 2).
- **Change (owner, 2026-12-15, after external_only, temporal and cv_only were read):** every remaining candidate in every stratum is read, with no stop at 18, and every eligible paper is kept; the seeded split later decides which are used. This removes the stop rule's only purpose (saving reading time) without letting anyone choose papers. temporal, which had stopped at 18, is read to the end as well.

**Methods check (round 4), result (2026-12-15).** All 272 candidates left after the abstract screen were read (Methods text from PMC; each decision and reason in `screen_notes`, prefix `Claude(Methods):`; owner sign-off pending).

| stratum | read | eligible | target | vs target |
|---|---|---|---|---|
| external_only | 31 | 9 | 18 | -9 |
| temporal | 35 | 21 | 18 | +3 |
| cv_only | 38 | 10 | 18 | -8 |
| multiclass_argmax | 26 | 17 | 18 | -1 |
| threshold_rules | 35 | 14 | 18 | -4 |
| survival | 36 | 26 | 18 | +8 |
| segmentation | 35 | 27 | 18 | +9 |
| nlp_omics | 36 | 22 | 18 | +4 |
| **total** | **272** | **146** | **144** | |

Rules applied the same way in every stratum (following earlier precedents):
- Classical regression on a few clinical variables (logistic/Cox nomograms, clinical scores) is not an ML model (c085). Regularised or other models on high-dimensional features (radiomics, physiological signals, omics) count.
- A paper must fit its stratum from its Methods text, because the audit reads Methods only: if the Methods do not state the design the stratum needs (for example cross-validation only), it is `no`.
- Not patient-level human data (animals, cell lines, molecules, sequences, country-level statistics) is `no`. A PMC full text with no Methods section is `no` (criterion 2).
- Papers whose design fits another stratum are `no` in their own stratum and flagged for the owner: c158 (external validation of an NLP model; found under temporal), c269 (three-class keratoconus; threshold_rules), c281 (survival cut-point; threshold_rules). They are not moved without the owner's decision.

**Owner decisions after the Methods check (2026-12-15).**
- **No round 5.** Strata stay unequal: the split draws at random within each stratum from what is eligible, and the holdout report must state the small strata (external_only, cv_only) and their sizes.
- **Three reassignments** (design fits another stratum; each row keeps a note naming the search stratum it came from): c158 temporal -> external_only, c269 threshold_rules -> multiclass_argmax, c281 threshold_rules -> survival. All three are `yes`.
- Eligible per stratum after this: external_only 10, temporal 21, cv_only 10, multiclass_argmax 18, threshold_rules 14, survival 27, segmentation 27, nlp_omics 22; total 149.

**leakage_positive (round 4), hand-sourced 2026-12-15.** 16 new rows (c406-c421), each naming its critique in `source` and how visible the leakage is in Methods in `screen_notes`. Sources: Brookshire et al. 2024 (EEG, segment-level splits; 6), Yagis et al. 2021 (brain MRI; slice-level split or feature selection on all data; 3), Vandewiele et al. 2021 (over-sampling before partitioning; 1), and published letters or comments naming one paper each (5: feature selection before CV, resampling before the split, no patient-level split, two target-leakage cases) plus one transductive pretraining case. Mechanisms covered: segment-level split 6, slice/patient-level split 3, feature selection before the split 2, resampling before the split 2, target leakage 2, test data used in pretraining 1. Several are not visible in Methods; they test whether the audit says `not_assessable` instead of `no_concern`.
- **Licence (owner decision 2026-12-15):** four of them are CC BY-NC-ND, not CC BY (c418-c421). Accepted because they add mechanisms the set lacked (target leakage, transductive pretraining) and the papers are only read and annotated in the private repository, never redistributed. All other rows stay CC BY.
- With the 5 earlier leakage rows (now development), leakage_positive has 21 eligible papers.

### Round-2 split (2026-12-15)

Owner decision: allocate the 100-paper holdout to strata **in proportion to each stratum's eligible count**.

- Pool: every eligible candidate not already in `assignment.csv` (the round-4 search plus round-4 `leakage_positive`), 165 papers. No round-1 candidate was left unassigned.
- Command: `study-audit-candidates assign --round 2`, seed 20261215 (recorded in `strata.json` → `round2`), output `selection/assignment_r2.csv`. Like round 1, it refuses to overwrite.
- Allocation: largest remainder (Hamilton), ties broken by stratum name. Within a stratum, a seeded shuffle; the first *k* go to `holdout2`, the rest to `discovery2`.
- Round 1 (`assignment.csv`, both its discovery and holdout sets, 40 papers) becomes development: the old holdout has already been scored, so it no longer counts as unseen.

| Stratum | Eligible | holdout2 | discovery2 |
|---|---:|---:|---:|
| survival | 27 | 16 | 11 |
| segmentation | 27 | 16 | 11 |
| nlp_omics | 22 | 13 | 9 |
| temporal | 21 | 13 | 8 |
| multiclass_argmax | 18 | 11 | 7 |
| leakage_positive | 16 | 10 | 6 |
| threshold_rules | 14 | 9 | 5 |
| external_only | 10 | 6 | 4 |
| cv_only | 10 | 6 | 4 |
| **Total** | **165** | **100** | **65** |

Development is therefore 40 (round 1) + 65 (`discovery2`) = 105 papers. The plan said 60 new; all 65 remaining papers are kept rather than dropping 5 by an arbitrary tie-break. Two of the four CC BY-NC-ND papers fall in `holdout2` (PMIDs 39143066, 43000443) and two in `discovery2`.
