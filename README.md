# Study Audit Agent Skill

A methodology-aware **Agent Skill** that audits a single biomedical machine-learning paper's **Methods**: how the model was validated, whether evaluation data were independent of development, whether data leakage is plausible, and how decision thresholds were chosen. Every claim must be backed by a **verbatim quote** from the target paper, checked by an **LLM-as-judge**, and released only through a conservative **quality gate**.

This repository is the **standalone** core: it runs on its own and does not depend on any host agent or literature platform.

![tests](https://img.shields.io/badge/tests-200%20passing-brightgreen) ![python](https://img.shields.io/badge/python-3.10%2B-blue)

---

## Why

General literature agents can discuss validation and leakage, but when asked about **one specific paper** they tend to answer from abstracts or from related and follow-up studies instead of the target paper's own Methods. For a methods-credibility question, that is the wrong evidence. This Skill adds:

- **Scope isolation**: one paper at a time, with no evidence borrowed from other publications.
- **Methods-first grounding**: every finding cites a section name and an exact quote.
- **Transparent uncertainty**: "not reported" and "insufficient evidence" are first-class answers.
- **Fail-safe verification**: unchecked or unsupported claims are never presented as verified.

## How it works

**Design principle (v0.4): the model proposes, code decides.** The LLM only extracts *facts* about what the paper states, each with a verbatim quote. Deterministic code checks those facts and derives every label by the rubric's rules. Live pilot runs showed that letting the model apply the rules itself led to misapplied and run-to-run inconsistent labels ([decision D1](docs/pilot/adjudication_log.md)).

```mermaid
flowchart TD
    IN[Target paper: PMID/DOI + Methods text] --> A1[Pass 1: LLM extracts facts from Methods only]
    A1 --> V1{Schema + fact coherence + verbatim quote check}
    V1 -->|invalid| R[Bounded retry with validation feedback]
    R --> A1
    V1 -->|valid| D[Code derives all labels from facts]
    D --> G{Criteria unresolved?}
    G -->|yes, and same-paper sections supplied| A2[Pass 2: re-audit with targeted same-paper sections]
    G -->|no| J
    A2 --> J[LLM-as-judge: quote-only vs quote + same-section context]
    J --> Q[Evidence quality gate]
    Q --> OUT[passed_checks / needs_review / not_checked + provenance]
```

| Stage | Module | What it guarantees |
|---|---|---|
| Fact extraction | `audit.py`, `schema_v4.py` | The model reports cohorts (role, source, separation), threshold facts (criterion, data, purpose) and leakage observations, each backed by a quote. With `--strict-output` the API enforces the JSON schema |
| Label derivation | `schema_v4.derive_audit` | Every rubric rule (e.g. a same-source held-out set is internal validation; a threshold set on test data is never a deployable rule) is code with unit tests, so labels are consistent and reproducible |
| Bounded retry | `audit.py` | Invalid JSON or schema violations are fed back to the model, up to a fixed number of attempts, then fail loudly |
| Paper scoping | `scope.py` | Companion sections must match the declared `paper_id` and `primary_source_url`; References, Related Work and Abstract are rejected |
| Two-pass fallback | `real_paper.py` | Pass 2 runs **only** when pass 1 leaves specific criteria unresolved |
| Evidence judge | `evidence.py` | Each claim–quote pair is judged twice: on the quote alone and with its same-section context |
| Quality gate | `gate.py` | A claim that only the wider context supports is flagged for citation revision. A Judge failure gives `not_checked` or `needs_review`, never a silent pass |
| Stop conditions & observability | `budget.py`, `real_paper.py` | Per-request timeout, per-paper and per-batch cost caps checked **before** each call, token/cost accounting, and a per-call trace log (`*.trace.jsonl`, incl. every validation attempt) |
| Evaluation | `pilot_run.py`, `evaluate.py`, `entailment_eval.py` | Field-by-field scoring against gold derived from gold facts; "answerable from Methods" accuracy separated from overall; cost per run |

The agent-facing instructions live in [`skills/study_quality_audit/SKILL.md`](skills/study_quality_audit/SKILL.md), with the rubric in [`references/`](references/).

## Quickstart (no API key needed)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q              # 200 tests, all LLM calls mocked
study-audit-smoke      # end-to-end v0.2 run on a synthetic paper, mocked model
```

## Run on a real paper (your own API key)

1. Copy `.env.example` to `.env` and set `OPENAI_API_KEY` and `OPENAI_MODEL`.
2. Save the paper's Methods section locally as `inputs/<paper>_methods.txt`. Paper text is copyrighted and is git-ignored, so never commit it. See [`inputs/README.txt`](inputs/README.txt).

```bash
study-audit-paper --methods-file inputs/gulshan_methods.txt --mode preview
study-audit-paper --methods-file inputs/gulshan_methods.txt \
  --mode live --judge --schema-version 0.2 --out results/gulshan_v021.json
```

Use `--schema-version 0.4` for the facts-based contract, and add `--strict-output --max-usd 0.5 --timeout 120` for API-enforced output, a cost cap and a timeout. For another paper, pass `--paper-id` and `--primary-source-url`. To enable the same-paper fallback, add `--same-paper-sections-file` (format: [`examples/same_paper_sections_example.json`](examples/same_paper_sections_example.json)).

## Use from an MCP client (Claude Code, Claude Desktop)

The audit is also an MCP server, so an AI assistant can call it as a tool. It does not fetch papers: the client passes the paper's own Methods text.

```bash
pip install -e ".[mcp]"          # adds the MCP SDK and the study-audit-mcp command
claude mcp add study-audit -- /absolute/path/to/.venv/bin/study-audit-mcp
```

| Tool | What it does | Cost |
|---|---|---|
| `audit_methods(paper_id, methods_text, source_url?)` | Audits one paper from its Methods, 3 runs. Returns `answer`, one plain paragraph for the user with [n] markers and a Sources list (verbatim Methods quotes, located by subheading and paragraph), and `details` for developers (per-label release, every run's labels, quotes and judge verdicts) | OpenAI calls, about $0.10, capped at $0.30 (`STUDY_AUDIT_MCP_MAX_USD`) |
| `get_rubric()` | The rubric of the served version, to explain a label | Free |

`status` is `answered`, `no_verdict` (Methods missing or too short; no model call) or `error` (fewer than 2 of 3 runs finished). The paragraph is written by code from fixed templates (`src/study_audit/answer.py`), so it cannot be more certain than the audit: a label the 3 runs agree on is stated plainly, any other label carries a caution, and leakage always does (`src/study_audit/release.py`). The served rubric is the frozen v0.6 (`SERVED_VERSION` in `src/study_audit/mcp_server.py`; it goes back to v0.5 if holdout2 keeps v0.5). Nothing is written to disk.

## Evaluation so far

| Evaluation | Scope | Result |
|---|---|---|
| Offline test suite | Pipeline, schema v0.2–v0.4, derivation rules, budget, gold consistency | 200 / 200 passing |
| Five-paper pilot (development data) | Gulshan, Weng, Esteva, Zech, Rajkomar; gpt-6.1-terra | v0.3 runs: 43/50 and 44/50 fields; every mismatch traced to a cause (rubric gap, gold error, or evidence outside Methods). See [`docs/pilot/`](docs/pilot/adjudication_log.md) |
| Synthetic gold audit (v0.1) | 8 labeled cases | 8/8 schema-valid; validation-type accuracy 1.0; leakage-concern accuracy 0.875 |
| Synthetic claim–evidence support | 7 pairs | support accuracy 1.0 |
| Real-paper error analysis | Gulshan et al., JAMA 2016 | Schema-valid output still misclassified a training/tuning split as internal validation and omitted threshold selection, which drove the v0.2 schema rules |

These are small, synthetic or single-paper results. They show the pipeline's behavior; they do not estimate real-world accuracy. Details: [`docs/evaluation.md`](docs/evaluation.md), [`docs/case_study_gulshan_2016.md`](docs/case_study_gulshan_2016.md).

## Repository layout

```
src/study_audit/   core package (schema, audit, scope, evidence judge, gate, evaluation, CLIs)
skills/            Agent Skill definition (SKILL.md + rubric)
references/        audit rubrics v0.1–v0.4
gold/              synthetic gold, real-paper anchors, pilot gold (v0.3 labels, v0.4 facts)
examples/          fixtures for demos and tests
tests/             200 offline tests
docs/              workflow, evaluation, case study, change logs, pilot adjudication log
```

## Limitations

- **The model can be confidently wrong.** If the first pass wrongly marks a criterion as resolved, the fallback will not trigger.
- **Literal quotes prove provenance, not correctness.** Pydantic checks consistency, not whether an evaluation actually happened.
- **The LLM judge is fallible** and does not repair unsupported citations. `needs_review` items require human review.
- **`passed_checks` means only that the programmed checks passed.** It is not expert verification.
- **Paper identity is user-declared.** Matching `paper_id`/URL prevents accidental mixing but does not authenticate the text.
- **Small evaluation.** No expert-adjudicated, multi-paper real benchmark yet.

## Roadmap

- [ ] Real-paper benchmark: about 30 open-access biomedical ML papers, human-labeled, with inter-annotator agreement
- [ ] Baseline comparison: single-prompt LLM vs. this pipeline (Methods-only and with fallback)
- [ ] Extend `evaluate.py` scoring to all v0.2 fields
- [x] Latency and token-cost reporting per paper (v0.4)
- [ ] Re-run the pilot under v0.4 (B1/B2, 3 repeats) and freeze the rubric before the holdout benchmark
