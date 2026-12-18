"""The user-facing answer: one plain paragraph, written by code from the per-label release (owner decision 2026-12-17).

Users see only this paragraph. Labels, quotes, every run's answer and the judge's notes stay in `details`
for developers. The paragraph is filled from fixed sentence templates, never written freely by a model, so
it cannot upgrade a verdict or drop a caution: what users read is exactly what was scored.

How a label's release status becomes words:
- released (all runs agree): stated plainly;
- needs review with a majority label: stated, followed by a "worth checking" sentence;
- no majority: "the audit could not reach a consistent answer about ...";
- leakage is always reviewed, so its sentence always says how sure the audit can be.
Only free text the audit model wrote about the paper's own Methods is quoted in (the leakage summary);
it is taken from a run whose leakage label equals the label shown.
"""
from __future__ import annotations

from typing import Any, Sequence

from .release import AUTO, LabelRelease

CHECK = "This point is uncertain and worth checking by a person."

_VALIDATION = {
    "apparent_only": "the model was evaluated only on the same data it was trained on, so the reported "
                     "performance is likely optimistic",
    "internal_validation": "the model was tested only on data from the same source it was developed on",
    "external_validation": "the model was tested on data from a different source",
    "internal_and_external": "the model was tested both on held-out data from its own source and on data from a "
                             "different source",
    "independent_benchmark": "the model was tested on an independent benchmark dataset",
}
_SCOPE = {
    "site_or_source_level": "a different site or source",
    "patient_level": "different patients",
    "temporal": "a later time period",
    "image_or_record_level": "different images or records, possibly from the same patients",
}
_THRESHOLD_SOURCE = {
    "development_data": "The decision threshold was chosen on the development data, which is appropriate.",
    "final_validation_data": "The decision threshold was chosen on the same data used to report performance, "
                             "which can make the results look better than they would be on new patients.",
    "predefined_external_standard": "The decision threshold is a predefined standard, not tuned on this study's data.",
    "unclear": "A decision threshold is used, but the paper does not say which data it was chosen on.",
}
_THRESHOLD_BASIS = {
    "argmax": "Predictions take the most likely class, so no separate decision threshold had to be chosen.",
    "threshold_free": "The reported results do not depend on a chosen decision threshold.",
    "not_reported": "The Methods do not make clear how the decision threshold was chosen.",
}
_LEAKAGE = {
    "confirmed_procedural_issue": "There is a data-leakage problem in the described procedure",
    "potential_concern": "There may be a data-leakage risk",
    "no_concern_identified": "No data-leakage problem was found in the steps the Methods describe, though this "
                             "does not prove there is none.",
    "not_assessable": "The Methods do not describe enough to judge whether test data leaked into model development.",
}


def _get(decisions: dict[str, LabelRelease], field: str) -> tuple[Any, bool]:
    """(label, released). A field the version does not have gives (None, False)."""
    d = decisions.get(field)
    return (d.label, d.status == AUTO) if d else (None, False)


def _sentence(text: str) -> str:
    text = text.strip()
    return text[0].upper() + text[1:] + ("" if text.endswith(".") else ".")


Part = tuple[str, list[str]]          # a sentence and the verbatim quotes that back it (may be empty)


def _facts(audit: dict | None) -> dict:
    return (audit or {}).get("facts") or {}


def _run_with(audits: Sequence[dict | None], field: str, label: Any) -> dict | None:
    """The first run whose label for `field` equals the label shown, so sentence and quotes agree."""
    return next((a for a in audits if a and a.get(field) == label), None)


def _q(obj: Any) -> str | None:
    return obj.get("quote") if isinstance(obj, dict) else None


def _validation(decisions: dict[str, LabelRelease], audits: Sequence[dict | None]) -> list[Part]:
    fields = ("validation_type", "external_validation_status", "external_data_independence",
              "external_independence_scope")
    vtype, _ = _get(decisions, "validation_type")
    sure = all(_get(decisions, f)[1] for f in fields if f in decisions)
    if vtype is None:
        return [("The audit could not reach a consistent answer about how the model was tested.", [])]
    if vtype not in _VALIDATION:
        return [("The Methods do not make clear how the model's performance was tested." if vtype == "unclear"
                 else "The Methods describe no performance evaluation of a model.", [])]
    facts = _facts(_run_with(audits, "validation_type", vtype))
    quotes = [_q((c.get("evidence") or [None])[0]) for c in facts.get("cohorts", [])
              if c.get("role") == "final_performance_evaluation"]
    text = "Based on its Methods section, " + _VALIDATION[vtype]
    if vtype in ("external_validation", "internal_and_external"):
        indep, _ = _get(decisions, "external_data_independence")
        scope, _ = _get(decisions, "external_independence_scope")
        if indep == "independent":
            text += f", kept separate from the development data ({_SCOPE[scope]})" if scope in _SCOPE else \
                ", kept separate from the development data"
        elif indep == "not_independent":
            text += ", but those data overlap with the development data"
        else:
            text += ", but the paper does not make clear how separate those data are from the development data"
    elif vtype in ("internal_validation", "apparent_only"):
        ext, _ = _get(decisions, "external_validation_status")
        if ext == "explicitly_not_performed":
            text += "; the authors state that no outside data were used"
            quotes.append(_q(facts.get("external_not_performed_quote")))
        else:
            text += "; no testing on outside data is described"
    out = [(_sentence(text), quotes)]
    if not sure:
        out.append((CHECK, []))
    return out


def _tuning(decisions: dict[str, LabelRelease]) -> list[Part]:
    status, sure = _get(decisions, "development_tuning_status")
    if status in (None, "reported", "not_applicable", "not_accessible"):
        return []                                    # said only when it is a gap; a gap has nothing to quote
    return [("The Methods do not describe how the model's settings were tuned" + ("." if sure else
             ", although the audit was not fully consistent on this."), [])]


def _threshold(decisions: dict[str, LabelRelease], audits: Sequence[dict | None]) -> list[Part]:
    field = "threshold_decision_basis"
    basis, basis_sure = _get(decisions, field)
    source, source_sure = _get(decisions, "threshold_selection_data_source")
    if basis is None and field not in decisions:     # versions before v0.5
        field = "threshold_selection_status"
        status, basis_sure = _get(decisions, field)
        basis = "selected_threshold" if status == "reported" else "not_reported" if status else None
    if basis is None:
        return [("The audit could not reach a consistent answer about how the decision threshold was set.", [])]
    if basis == "not_accessible":
        return []
    if basis == "selected_threshold":
        run = _run_with(audits, field, decisions[field].label)
        chosen = [a for a in _facts(run).get("threshold_analyses", [])
                  if a.get("kind", "selected_threshold") == "selected_threshold"]
        chosen = [a for a in chosen if a.get("supports_primary_results")] or chosen
        quotes = [_q(chosen[0].get("criterion_quote")), _q(chosen[0].get("selection_data_quote"))] if chosen else []
        out = [(_THRESHOLD_SOURCE.get(source, _THRESHOLD_SOURCE["unclear"]), quotes)]
        sure = basis_sure and source_sure
    else:
        out, sure = [(_THRESHOLD_BASIS[basis], [])], basis_sure
    return out + ([] if sure else [(CHECK, [])])


def _leakage(decisions: dict[str, LabelRelease], audits: Sequence[dict | None]) -> list[Part]:
    label, _ = _get(decisions, "leakage_concern")
    if label is None:
        return [("The audit could not reach a consistent answer about data leakage.", []), (CHECK, [])]
    if label in ("no_concern_identified", "not_assessable"):
        return [(_LEAKAGE[label], [])]
    run = next((a for a in audits if a and a.get("leakage_concern") == label
                and a.get("leakage_procedure_summary")), None) or _run_with(audits, "leakage_concern", label)
    summary = (run or {}).get("leakage_procedure_summary")
    quotes = [_q(q) for q in _facts(run).get("leakage_quotes", [])]
    out = [(_LEAKAGE[label] + ".", [] if summary else quotes)] + ([(_sentence(summary), quotes)] if summary else [])
    out.append(("This should be checked by a person." if label == "confirmed_procedural_issue"
                else "This is worth checking by a person.", []))
    return out


# --- where a quote is in the Methods ---------------------------------------------------------------

def _is_heading(line: str) -> bool:
    s = line.strip()
    return 0 < len(s) <= 90 and not s.endswith((".", ":", ";", ",")) and len(s.split()) <= 12


def locate(quote: str, methods_text: str | None) -> dict[str, Any]:
    """Subheading, paragraph number under it, and character offset of a verbatim quote in the Methods text.
    Published papers have no stable line numbers, so the reader is pointed to a subheading and paragraph."""
    if not methods_text:
        return {"where": "Methods", "start": None}
    start = methods_text.find(quote)
    if start < 0:                                     # whitespace may differ; match on the first words
        start = methods_text.find(" ".join(quote.split()[:8]))
    if start < 0:
        return {"where": "Methods", "start": None}
    heading, para, total = None, 0, 0
    pos = 0
    for line in methods_text.split("\n"):
        end = pos + len(line)
        if line.strip():
            if _is_heading(line):                     # the section title itself ("Materials and Methods") is no subheading
                heading = None if "method" in line.lower() and len(line.split()) <= 4 else line.strip()
                para = 0
            else:
                para += 1
                total += 1
        if pos <= start <= end:
            break
        pos = end + 1
    where = f"Methods › {heading}, paragraph {para}" if heading else f"Methods, paragraph {total}"
    return {"where": where, "start": start}


def _short(quote: str, words: int = 25) -> str:
    w = quote.split()
    return quote if len(w) <= words else " ".join(w[:words]) + "…"


def build_answer(decisions: dict[str, LabelRelease], audits: Sequence[dict | None],
                 methods_text: str | None = None, supported: set[str] | None = None) -> dict[str, Any]:
    """The paragraph with a [n] after each sentence that has evidence, the sources list under it, and the
    citations in full for developers. `supported`: quotes the judge marked as supporting their claim; they
    are preferred when a sentence has more than two."""
    parts = (_validation(decisions, audits) + _tuning(decisions) + _threshold(decisions, audits)
             + _leakage(decisions, audits))
    sentences, citations = [], []
    for text, quotes in parts:
        quotes = list(dict.fromkeys(q for q in quotes if q))          # drop empties and repeats, keep order
        if supported:
            quotes.sort(key=lambda q: q not in supported)
        quotes = quotes[:2]
        if not quotes:
            sentences.append(text)
            continue
        n = len(citations) + 1
        sentences.append(f"{text} [{n}]")
        citations.append({"n": n, "quotes": [{"quote": q, **locate(q, methods_text)} for q in quotes]})
    paragraph = " ".join(sentences)
    if not citations:
        return {"text": paragraph, "paragraph": paragraph, "citations": []}
    lines = []
    for c in citations:
        where = c["quotes"][0]["where"]
        same = all(q["where"] == where for q in c["quotes"])
        body = " / ".join(f"\"{_short(q['quote'])}\"" if same else f"{q['where']}: \"{_short(q['quote'])}\""
                          for q in c["quotes"])
        lines.append(f"[{c['n']}] {where}: {body}" if same else f"[{c['n']}] {body}")
    return {"text": paragraph + "\n\nSources\n" + "\n".join(lines), "paragraph": paragraph, "citations": citations}


def compose_answer(decisions: dict[str, LabelRelease], audits: Sequence[dict | None],
                   methods_text: str | None = None) -> str:
    """One paragraph for the user (with its sources list), from the per-label release of one paper."""
    return build_answer(decisions, audits, methods_text)["text"]
