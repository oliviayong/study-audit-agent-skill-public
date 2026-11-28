## Primary-source scope — strict one-paper, Methods-first policy
- **Hard stop: one target paper only.** Never search, open, or use another paper to establish this target study's methodology. Do not expand to follow-up papers, reproductions, reviews, or semantically related studies.
- **Stage 1: Methods only.** Read the target paper's original Methods and decide whether the available text can support each criterion. Do not inspect any other section unless a specific criterion is not adequately resolved.
- **Stage 2: conditional, same-paper fallback.** For missing/unclear criteria only, consult relevant **sections from the same target paper**, e.g. Data/Datasets, Study Population, Experimental Setup, Supplementary Methods or Appendix. Results may support what evaluation was actually reported, but cannot prove unreported methodological safeguards; Discussion only supports authors' own explicitly stated limitations.
- Record exact target `paper_id`, section heading and verbatim quotation for every scientific conclusion. Keep first-pass and fallback provenance separate. A reference to another article inside the target text is not evidence for the target study's procedure.
- The offline runner accepts **user-provided** Methods and optional same-paper section JSON. It **never automatically retrieves other papers**, and metadata equality alone cannot verify the authenticity of pasted text.
- `full_text_methods` means the supplied Methods text only, **not** a claim that the whole supplement was read; `methods_plus_same_paper` means fallback was invoked for specific evidence gaps, **not** comprehensive full-text coverage.
- Do not infer unobserved procedures. A negative finding requires explicit author text. Absent details are `not_reported_in_accessible_text` or `insufficient_evidence`, never proof of nonperformance.

## Validation taxonomy (fixes V01/Gulshan tuning ambiguity)
1. **Development tuning**: training/tuning data used for early stopping, selecting hyperparameters, preprocessing options, operating thresholds or model choice. This is NOT automatically an unbiased performance evaluation.
2. **Internal validation**: holdout test, CV, bootstrap, or similar **performance assessment** within the development source, with a described evaluation procedure. A split used only for tuning does not satisfy this definition.
3. **External validation**: final evaluation on a distinct, appropriately separated source/setting/time cohort not used for model development. Record the precise supported scope of independence (images vs patients vs sites).
4. **Both**: require independent evidence of an internal performance assessment **and** external validation, not just tuning plus external validation.
5. **Independent computational benchmark** may apply to nonclinical algorithms. Do not impose clinical prediction-model rules on all gene network studies.

`validation_type` summarizes actual **performance evaluation**, while the separate `development_tuning_status` and `development_tuning_method` record tuning. If Methods report tuning plus external testing but no independent internal performance test: choose `external_validation`, `development_tuning_status=reported`, and `internal_validation_status=not_reported_in_accessible_text`.

## Threshold selection (fixes real-paper coverage gap)
- Always inspect whether a diagnostic or operating threshold was selected, and if so which data determined it (`development_data`, `final_validation_data`, `unclear`).
- Threshold selection from development/tuning data is not itself validation-set leakage.
- Selecting/adjusting the threshold on the **final reported test labels** is a specific test-reuse risk; require explicit Methods evidence before confirming.
- If threshold selection isn't mentioned, use `not_reported_in_accessible_text`; don't invent a threshold method.
- When `reported`, record `threshold_selection_method` and an exact `threshold_selection` quote.

## Data leakage, uncertainty and scope (fixes V03 ambiguity)
- Use `leakage_assessment_scope=reported_steps_only` for supplied excerpts unless a justified complete pipeline audit is possible.
- `not_assessable`: available methodology doesn't allow a meaningful leakage appraisal for the desired scope.
- `no_concern_identified`: reviewed, specific reported steps did not show a concern; **never** assert that leakage is impossible or absent everywhere. State what was not audited in `leakage_uncertainties`.
- `potential_concern`: a concrete reported step raises a plausible risk, but the exact mechanism or safeguards remain unresolved.
- `confirmed_procedural_issue`: supplied source explicitly documents a problematic use of test/validation data in model development or another clearly specified procedural issue. Describe the exact step and quote it. This does **not** quantify bias.
- Do not treat using a tuning set for early stopping as test-set contamination. Do not equate image-level nonoverlap with confirmed patient-level/longitudinal nonoverlap.

## External validation and applicability (fixes V05)
- If authors **explicitly say external validation was not performed**, use `external_validation_status=explicitly_not_performed`, cite their wording, and set `external_data_independence=not_applicable`.
- If external validation is reported but its development independence is unknown, do NOT confidently label external validation; prefer `unclear` / `insufficient_evidence` under the v0.1-style summary contract.
- If no external validation is found in accessible text, use `not_reported_in_accessible_text`, not `explicitly_not_performed`.

## Quote and context requirements
- Output exact substrings from the named Methods section (no paraphrased quotes). For reported tuning and thresholds, include purpose-specific quotes.
- Do not use a data-collection or annotator-grading quote as sole evidence for independent validation.
- Evidence checks separately judge the **displayed quote alone** and the **quote with surrounding original Methods**; context support does not repair a weak displayed citation.
- A semantic `supports` result is a fallible LLM judgment, not expert proof; if evidence is weak, mark the report for review instead of silently publishing a confident claim.
- Do not generate overall paper-quality scores, clinical recommendations, or patient-specific advice in this MVP.

## Independence reporting precision
Even when a final evaluation is from a distinct source, do not claim every patient or visit was independently checked. Set `external_independence_scope` to the actual evidence-supported level (site/source, image/record, patient, or temporal). Set `external_independence_limitations` to an explicit remaining uncertainty. For multiple evaluation cohorts, describe differences in the assessment note; the single scope field describes the principal externally evaluated cohort, not all cohorts indiscriminately.


## Integration-only instructions (not yet in local CLI)
- For a few explicitly provided papers, run the same one-paper workflow separately. Never aggregate evidence from another supplied paper into a target's claims.
- A natural-language methods credibility question can trigger this rubric without literal audit keywords.
- Methods is primary; use only relevant same-paper companion sections if an audit criterion remains unresolved.
- Evidence checking and Quality Gate are required before claiming a methodologically verified output; unavailable checks must be labeled `not_checked`.
