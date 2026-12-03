# Quality gate v2: grouped evidence (label-neutral, 2026-12-03)

Allowed after the v0.4 freeze: it changes how claims are built for the evidence judge, not any derived label (`docs/pilot/adjudication_log.md`, Freeze, last paragraph). Code: `evidence.fact_claim_groups`, `evidence.judge_unit`, `rejudge.py`. Audits of v0.1–v0.3 still use the original quote pairs.

## Problem

With gate v1, **0 of 30** discovery runs and **0 of 15** pilot runs could be auto-released. No verdict was `contradicts`; every issue was "insufficient". There were two causes:
1. **One quote per claim.** Most claims rest on several sentences (e.g. SMOTE + "262/262" + the CV split). The judge saw one of them.
2. **The wrong sentence.** The cited quote was picked by a "first sentence distinctive to this cohort" rule, which often picked an irrelevant one.

## Change and iterations

Each version was evaluated by re-judging the **same saved audits** (`study-audit-rejudge`): no audit was re-run and no label changed. "Correct" means every Methods-answerable label matches gold.

| Version | Change | Discovery (30 runs): passed (correct / with errors) | Error runs held back |
|---|---|---|---|
| v1 (original) | one quote per claim | 0 | 12 / 12 |
| v2 | claim judged against **all** of its quotes | 5 (0 / 5) | 7 / 12 |
| v3 | claims state exactly what the label asserts (no model free text); checkable claims for unclear-source cohorts and unstated threshold selection | 6 (5 / 1) | 11 / 12 |
| v4 | the unstated-threshold claim judges only its checkable half ("metrics come from yes/no decisions on a two-class outcome") | **7 (6 / 1)** | **11 / 12** |

Lessons from v2 to v3:
- **Claims overstated their labels.** For example, "held out from all model development" was a stronger claim than "same-source final-evaluation cohort". On leaky papers (c072, c075) the judge correctly called that a contradiction.
- **A gate that only checks positive claims cannot see wrong negative labels.** c078's argmax-as-threshold and c027's phantom unclear-source cohort produced no claim at all, so they passed.

Lesson from v3 to v4: a claim that something is *absent* ("the paper does not state how the cut-off was chosen") cannot be supported by quotes. Only the checkable part is judged; the absence is a coverage statement, like `not_reported`.

## Check on outputs not used for tuning

Gate v4 was applied unchanged to the 15 pilot runs (`B1_v04_A7C7_x3`, pilot gold v0.4):

| | Passed | Passed and correct | Error runs held back | Cost |
|---|---|---|---|---|
| Discovery (tuned on) | 7 / 30 | 6 / 7 | 11 / 12 | $0.19 |
| **Pilot (not tuned on)** | 3 / 15 | **3 / 3** | **4 / 4** | $0.17 |
| Both | 10 / 45 (22%) | 9 / 10 (90%) | 15 / 16 (94%) | ≈ $0.006 per audit |

The one passed run with an error is c034 run 1: `not_reported` instead of threshold-free. It is a coverage label, so no claim is made for it.

## What this means for launch

- **The gate is now safe** (90% of passed audits are fully correct, and 94% of audits with errors are held back) but **strict**: only about 1 in 5 audits passes as a whole.
- **Claim-level results are more useful to a reader than one pass/fail per audit.** 78/110 discovery claims and 41/89 pilot claims are individually supported. Recommended presentation: show each dimension with ✓ (quotes support the claim) or ⚠ (needs review), rather than holding back the whole audit.
- Many pilot holds are `citation_needs_revision` on Zech and Gulshan: the context supports the claim but the cited quotes alone do not. These are candidates for a richer citation, not wrong labels.
- Gate v4 was tuned on the discovery outputs. The pilot check is small (15 runs, 5 papers), so the holdout run should report gate precision and recall again.
