# Real-paper case study: Gulshan et al. (2016)

**Target:** Gulshan et al., JAMA (2016), PMID 27898976, DOI 10.1001/jama.2016.17216.

**Primary paper:** https://jamanetwork.com/journals/jama/fullarticle/2588763

## Purpose and measurement boundary

Use **one named study** to define what a correct single-paper Methods audit must say. This is a **qualitative, real-paper evidence audit**, not an N-paper model-accuracy benchmark, and no before/after benefit inside any host agent has been measured.

## Source-verified evidence anchors (paraphrased)

1. **Training versus tuning:** The 2016 Methods describe a development-data partition: 80% weight training, 20% tuning for hyperparameters, early stopping, and preprocessing options. This is internal development/tuning; do not automatically call it independent final internal validation. (Methods > Development of the Algorithm.)
2. **EyePACS-1:** Original Methods explicitly report that this separate clinical validation set did not overlap with the EyePACS development images. It is from an EyePACS screening-source context; do not conflate same source with image overlap. (Methods > Data Sets.)
3. **Messidor-2:** Separate public dataset with images from three hospitals in France, supporting a stronger cross-source external evaluation. (Methods > Data Sets.)
4. **Thresholds:** Two operating cut points were chosen using development data, which does not by itself demonstrate final validation-set leakage. (Methods > Evaluating the Algorithm.)
5. **Risk caution:** The reviewed Methods passages do not demonstrate a confirmed procedural leakage event; one should not claim all risks have been ruled out, especially without a full review of the supplement.

See `gold/real_paper_gulshan_2016_anchors.json`. These are **source-checked anchors**, not an independently expert-adjudicated dataset.

## Failure modes this case is designed to catch

General-purpose literature assistants answering a methods question about one paper tend to fail in predictable ways. The Skill's design targets each of them:

- **Methods coverage:** answering from the abstract or from a later paper instead of the target paper's own Methods. The Skill takes the target Methods as input and records whether they were available.
- **Source attribution:** related papers are useful background but cannot prove how Gulshan et al. collected, split or optimized its own data.
- **Task scope:** a single-paper audit should prefer the target PMID/DOI and target Methods; related work is used only when explicitly labeled background.
- **Reporting consistency:** findings are consolidated into one non-contradictory structured record with source_scope and uncertainty labels.

## Preliminary acceptance criteria for a future integrated Skill

- Given PMID 27898976, source metadata identifies the target PMID/DOI and records whether original Methods were retrieved.
- Directly report the development 80/20 training/tuning separation without treating it as definitive internal holdout testing.
- Report EyePACS-1's stated non-overlap and Messidor-2's distinct source, with clear limits on what independence is proved.
- State thresholds selected using development data; do not assert confirmed test-set leakage without direct procedural evidence.
- Study-specific claims cite **the target paper**, not a later paper's Methods; secondary sources are labeled.
- Return a bounded structured audit, not a repetitive literature review; evidence checks record quote-level and context-level support separately.
- Evaluate latency and token cost, and compare same prompt/model/mode against a host agent without the Skill before claiming improvement.

## Limitations

One real paper is a product demonstration and an error-analysis case, **not sufficient for robust generalization metrics**. The paper's supplementary methods are not fully assessed. The independent LLM evidence judge is not expert verification. Full methods text is intentionally not redistributed here.
