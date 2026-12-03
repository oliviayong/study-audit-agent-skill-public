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
