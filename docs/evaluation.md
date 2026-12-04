# Evaluation evidence and reproducible demo

## What was actually observed

**Offline v0.2.1:** 93 mocked/offline tests (86 pipeline + 7 Skill-policy checks); they test behavior, not scientific generalization.

**Historical v0.1 synthetic evaluation (8 cases):** Schema/quote valid outputs 8/8, validation_type accuracy 1.0, external_validation_status accuracy 1.0, external_data_independence accuracy 0.875, leakage_concern accuracy 0.875. Synthetic, not adjudicated real-study benchmark; original labels have noted ambiguities.

**Historical quote-entailment synthetic eval (7 pairs):** support accuracy 1.0, n=7, synthetic, not a clinical/scientific validity estimate.

**One REAL article, Gulshan et al. 2016 (PMID 27898976):** v0.1 live call used 9,740 Methods characters; Pydantic and exact quotes passed, but reviewer found tuning vs internal validation confusion, omitted threshold details, and claim/citation gaps. Quote/context Judge: 5 claim–evidence pairs, 2 both supported, 2 context-only support, 1 unsupported under both. A six-point source-checked fact checklist exists at `gold/real_paper_gulshan_2016_anchors.json`, single reviewer, not expert adjudicated, incomplete supplement.

**Same-paper fallback, discovery test (2026-12-03, frozen v0.4, 20 papers × 3 runs):** Methods only 474/600 fields correct; with fallback 461/600. The fallback recovered 2 of 75 main-text fields and lost 15 Methods-answerable ones. **The launch default is Methods only; the fallback stays off.** Details: `docs/discovery_B2_fallback_2026-12-03.md`. Development data, not a generalization estimate.

**Not yet tested:** no host-agent integration or baseline comparison, no staging E2E, no multi-paper integration, no expert-adjudicated 20–50 paper set. Do not report quality uplift or source-mixing elimination as measured production performance.

## Reproduce offline tests (no API)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
study-audit-smoke
```

## Optional live demo (local paper text & your own API key)

Place the original paper's Methods locally at `inputs/gulshan_methods.txt` (not distributed because of copyright), and an `.env` at the repository root containing `OPENAI_API_KEY` and `OPENAI_MODEL`. **Do not commit or upload either.**

```bash
study-audit-paper --methods-file inputs/gulshan_methods.txt --mode preview
study-audit-paper \
  --methods-file inputs/gulshan_methods.txt \
  --mode live --judge --schema-version 0.2 \
  --out results/gulshan_v021.json
```

For conditional same-paper fallback, also supply a JSON file with the **same** `paper_id` and `primary_source_url` and permitted `sections`, following `examples/same_paper_sections_example.json`. The text must be from the **same original paper**; no other studies. The runner uses it only when Methods is insufficient. Retrieving full text is the host agent's job; the local CLI requires Methods text.

## Suggested future engineering acceptance metrics

| Metric | Denominator and success condition |
| --- | --- |
| Correct trigger / nontrigger | Manually labeled user intents; report precision & recall for routing |
| Primary-source isolation | All assessed claims trace to target paper; count source-mixing incidents |
| Validation taxonomy accuracy | Per-paper expert label: training/tuning vs held-out internal evaluation vs external |
| Threshold coverage | Fraction of eligible papers where status and data source correctly represented |
| Evidence support | Independently adjudicated claim–quote support; report quote-only and quote+context separately |
| Evidence Gate handling | On inadequate evidence or Judge failure: `needs_review` / `not_checked`, never verified |
| Access and operational cost | Methods availability, latency p50/p95 and LLM/tool usage per paper |

No numeric deployment pass threshold is asserted before stakeholder agreement.
