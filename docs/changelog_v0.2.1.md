> Historical change log. File names refer to the pre-package prototype layout (e.g. `same_paper_scope.py` is now `src/study_audit/scope.py`).

# Change log — v0.2.1 (strict single-paper source scope)

- **New `same_paper_scope.py`**: requires exact declared `paper_id` and `primary_source_url` for manually supplied same-paper companion text; disallows References, Related Work, Literature Review, Abstract and unknown sections.
- **Two-pass audit**: initial LLM call only sees the original Methods. Only if structured audit shows an unresolved methodological criterion will the runner selectively add same-paper sections and run the audit again. Additional sections are never sent speculatively.
- **Schema provenance**: `source_scope=methods_plus_same_paper` is required only when fallback occurs; precise quoted section names are preserved and checked for verbatim presence.
- **Evidence quality**: quote+context judge continues to operate within the exact named section; quality gate remains conservative.
- **Output audit trail**: `methods_only_audit`, evidence gaps, used companion sections, hash of manually supplied companion input, and explicit `external_paper_search=false` are recorded.
- **Fallback resilience**: if the optional second LLM audit fails, preserve the Methods-only audit, record the error, and require human review rather than silently releasing a partial report.
- **Tests**: 14 added no-API tests for paper-ID/URL mismatch, forbidden unrelated chapters, conditional fallback, section-level quote provenance, and no fallback without additional text; total 86.

## Guardrails and limitations

- No web search or other-paper retrieval is performed by the local runner. This is not integrated with any host agent's retrieval tools; production enforcement would need an approved retrieval filter plus provenance tests.
- User-provided metadata can be wrong; equality checks do not independently verify paper identity.
- Initial LLM may miss an evidence gap. A gap-triggered search cannot recover from confident but incorrect initial classifications without reviewer oversight or additional coverage checks.
- Adding conditional sections incurs extra inference cost. Results/Discussion cannot prove methodological safeguards not otherwise reported.
- No new live paid inference or expert adjudication was performed for v0.2.1; only deterministic local tests.
