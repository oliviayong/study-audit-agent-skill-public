> Historical change log. File names refer to the pre-package prototype layout (e.g. `same_paper_scope.py` is now `src/study_audit/scope.py`).

# v0.2 code changes and acceptance notes

## Why this revision exists
The previous real-paper Gulshan 2016 run had a valid JSON output yet (1) classified training/tuning as internal validation, (2) omitted operating-threshold selection, (3) allowed insufficient individual quotations to remain unflagged, and (4) gave a broad no-leakage summary despite incomplete Methods. The synthetic evaluation exposed v0.1 rubric disagreement V03/V05.

## Implemented

| Issue | Specific engineering change | Test |
|---|---|---|
| Development tuning incorrectly counted as internal validation | `ValidationAuditV2` has independent `development_tuning_status`, `internal_validation_status` and validation consistency rule | `test_wrong_both_classification_rejected_even_if_fake_internal_quote_exists` |
| Missed threshold selection | `threshold_selection_status`, method, data source and matching quote target | `test_threshold_selection_cannot_be_reported_without_quote` |
| Broad leakage certainty | Mandatory scope, uncertainties, and step summary for concerns | v0.2 schema validation |
| Confused non-applicable vs unclear | Explicit no-external-validation implies `external_data_independence=not_applicable` | `test_external_nonperformance_makes_independence_not_applicable` |
| Unclear independence granularity | Required independent source-level scope and limitations | `test_precise_independence_scope_required` |
| Context rescued an inadequate citation silently | `evidence_quality_gate.py` checks both levels, blocks verified release for insufficient quote | `test_gate_requires_quote_not_merely_context_support` |
| Optional Judge failures lost usable audit | Per-pair failures saved; gate marks `needs_review` | `test_judge_network_failure_still_saves_audit_and_blocks_release` |
| Search drift / unrelated paper attribution | One-paper Methods input prompt + source origin/URL & SHA-256 | `test_retry_and_reject_wrong_source_id`; provenance CLI rule |
| Baseline reproducibility | v0.1 files retained, v0.2 as new schema and rubric, adjudication notes only | legacy suite continues to pass |

## Not automated / not guaranteed

- Literal quoted text cannot establish correct scientific judgment. The second LLM judge can be wrong.
- Full-document/supplement retrieval from a host literature platform is not implemented; the CLI takes user-supplied Methods text.
- New `internal_validation_status` still depends on LLM correctly reading the Methods. Pydantic checks **consistency**, not whether an allegedly independent test actually occurred. The semantic Judge and human review remain important.
- `can_auto_release=true` only means all *programmed* evidence checks passed; a team may require a stricter publication gate and expert validation.
- Source URL/PMID is user supplied; the CLI does not authenticate paper identity.
- This is not a statistically powered improvement claim. Historical v0.1 live results and v0.2 new results must not be compared without consistent evaluation design.

## Next step

Run the same original Methods as the previous Gulshan local trial with v0.2, examine output and quality gate, and prepare a small team-facing diff. Host-agent integration is out of scope for this repository.
