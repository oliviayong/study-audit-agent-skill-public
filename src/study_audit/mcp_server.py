"""MCP server for the Study Audit Skill: lets an MCP client (Claude Code, Claude Desktop, ...) call the audit.

Two tools:
- `audit_methods`: audit ONE paper from the Methods text the caller supplies. Paid (OpenAI), budget-capped.
- `get_rubric`: the rubric of the served version, so a client can explain a label. Free.

The server applies the skill's own rules:
- Single paper, Methods only. It never searches or fetches anything; it audits only the text it is given.
- No Methods, no verdict. Methods shorter than MIN_METHODS_CHARS returns `no_verdict` without a model call.
- Three runs, per-label release (release.py, v0.6 gate). A label all runs agree on is stated plainly; any
  other label is stated with a caution, and leakage always carries one. Fewer than MIN_RUNS finished runs
  is `error`, never an answer.
- One paragraph for the user (answer.py, owner decision 2026-12-17), written by code from fixed templates,
  so it cannot be more certain than the audit. Labels, quotes, every run and the judge's notes are returned
  in `details` for developers. Nothing in it means the paper, or the audit, is scientifically correct.
- Nothing is written to disk: no Methods text, no result files, no logs of the input.

Served version: SERVED_VERSION (frozen). Change it only to another frozen version.
Run: `study-audit-mcp` (stdio). Needs OPENAI_API_KEY and OPENAI_MODEL in this project's .env.
"""
from __future__ import annotations

import hashlib
import os
from collections.abc import Callable
from typing import Any

from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from .audit import ROOT, AuditFailed, audit_paper, rubric_path
from .budget import BudgetExceeded, CallTracker
from .entailment_eval import openai_generator
from .evidence import claim_units, judge_unit
from .answer import build_answer
from .gate import assess_evidence_quality
from .pilot_run import LABEL_FIELDS
from .release import RELEASE_FIELDS, release_labels
from .release import summary as release_summary

SERVED_VERSION = "0.6"           # frozen 2026-12-17; if holdout2 (prereg §6) keeps v0.5, set "0.5"
MIN_METHODS_CHARS = 100          # same minimum as the study-audit-paper CLI
MAX_METHODS_CHARS = 60_000       # longer input is refused, not truncated: a cut Methods could hide a fact
DEFAULT_MAX_USD = 0.30           # per call (all runs); override with STUDY_AUDIT_MCP_MAX_USD
RUNS = 3                         # independent audit runs per call; labels are released per label (release.py)
MIN_RUNS = 2                     # fewer finished runs than this is an error, not an answer
NOTICE = ("Show the user `answer` as written, with its [n] markers and Sources list (the quotes stay verbatim, in the paper's language); you may translate the paragraph it faithfully, but do not shorten it, drop a "
          "caution, or make it more certain. It was written by code from the audit of the supplied Methods only. "
          "`details` (labels, quotes, every run, the judge's notes) is for developers: do not show it unless the "
          "user asks for the labels or the evidence. This is not expert validation and does not mean the paper "
          "is scientifically sound.")

AUDIT_INSTRUCTIONS = ("Audit ONLY the named paper Methods supplied. Return one JSON object only. "
                      "Do not search, import facts about other papers, or invent Methods quotations.")
JUDGE_INSTRUCTIONS = ("Judge each quoted passage and its Methods context separately. "
                      "Use only the provided quote and SAME-PAPER source section. Never use other publications. "
                      "Return JSON.")


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _base(paper_id: str, methods_text: str, source_url: str, schema_version: str) -> dict[str, Any]:
    return {
        "status": None,
        "reason": None,
        "paper_id": paper_id,
        "source_url": source_url or None,
        "schema_version": schema_version,
        "rubric_sha256": _sha256(rubric_path(schema_version).read_text(encoding="utf-8")),
        "methods_sha256": _sha256(methods_text) if methods_text else None,
        "answer": None,
        "details": None,
        "cost_usd": None,
        "external_paper_search": False,
        "notice": NOTICE,
    }


def _one_run(paper_id: str, sections: dict[str, str], generate, judge, schema_version: str,
             max_attempts: int) -> dict[str, Any]:
    """One audit run plus the judge's check of each claim. Raises on failure (caller decides)."""
    audit = audit_paper(paper_id, sections, generate, max_attempts=max_attempts, schema_version=schema_version)
    checked = []
    for unit in claim_units(audit):
        row = {**unit, "verdict": None}
        try:
            _, verdict = judge_unit(unit, sections, judge)
            row["verdict"] = verdict.model_dump(mode="json")
        except Exception as exc:  # a failed judge call leaves no verdict, which the gate counts as an issue
            row["judge_error"] = f"{type(exc).__name__}: {exc}"
        checked.append(row)
    gate = assess_evidence_quality(audit, [r for r in checked if r["verdict"] is not None])
    return {
        "audit": audit.model_dump(mode="json"),
        "claims": [{"field": r["supports_field"], "claim": r["claim"], "quotes": r["quotes"],
                    "verdict": r["verdict"], **({"judge_error": r["judge_error"]} if "judge_error" in r else {})}
                   for r in checked],
        "gate": {"status": gate.status, "checked_claims": gate.checked_pairs, "total_claims": gate.total_pairs,
                 "issues": gate.issues},
    }


def run_audit(paper_id: str, methods_text: str, source_url: str = "", *,
              generate: Callable[[str], str] | None, judge: Callable[[str], str] | None,
              schema_version: str = SERVED_VERSION, max_attempts: int = 2, runs: int = RUNS,
              spent: Callable[[], float] | None = None) -> dict[str, Any]:
    """The audit behind the tool, with injectable model calls (tests pass fakes; no network).

    Runs the audit `runs` times, decides each label with the per-label release (release.py) and writes the
    user's answer from it (answer.py). Labels, quotes and every run stay in `details` for developers.
    """
    paper_id = (paper_id or "").strip()
    methods_text = (methods_text or "").strip()
    out = _base(paper_id, methods_text, source_url, schema_version)

    # Input checks first: none of these makes a model call.
    if not paper_id or len(paper_id) > 100:
        return {**out, "status": "error", "reason": "paper_id is required (e.g. 'PMID:27898976'), at most 100 characters"}
    if len(methods_text) < MIN_METHODS_CHARS:
        return {**out, "status": "no_verdict",
                "answer": "This paper's Methods section was not available, so its methods cannot be audited. "
                          "The audit does not guess from a title or abstract.",
                "reason": f"Methods unavailable or shorter than {MIN_METHODS_CHARS} characters: no verdict. "
                          "The audit reads only the paper's own Methods and does not guess from a title or abstract."}
    if len(methods_text) > MAX_METHODS_CHARS:
        return {**out, "status": "error",
                "reason": f"Methods longer than {MAX_METHODS_CHARS} characters; send the Methods section only"}
    if generate is None or judge is None:
        return {**out, "status": "error", "reason": "model not configured (OPENAI_API_KEY / OPENAI_MODEL)"}

    sections = {"Methods": methods_text}
    cost = (lambda: round(spent(), 6)) if spent else (lambda: None)
    results: list[dict | None] = []
    errors: list[str] = []
    for _ in range(runs):
        try:
            results.append(_one_run(paper_id, sections, generate, judge, schema_version, max_attempts))
        except BudgetExceeded as exc:
            errors.append(f"budget reached before the audit finished: {exc}")
            results.extend([None] * (runs - len(results)))
            break
        except AuditFailed as exc:
            errors.append(f"the model's output failed validation: {exc}")
            results.append(None)
        except Exception as exc:  # transport or anything unexpected: never a verdict
            errors.append(f"{type(exc).__name__}: {exc}")
            results.append(None)

    done = [r for r in results if r is not None]
    if len(done) < MIN_RUNS:
        return {**out, "status": "error", "cost_usd": cost(),
                "reason": f"only {len(done)} of {runs} audit runs finished: " + "; ".join(errors)}

    audits = [r["audit"] if r else None for r in results]
    fields = [f for f in RELEASE_FIELDS if f in done[0]["audit"]]     # versions before v0.5 lack some labels
    decisions = release_labels(audits, gate_issues=[r["gate"]["issues"] if r else [] for r in results],
                               fields=fields, runs=runs)
    supported = {q["quote"] for r in done for c in r["claims"] for q in c["quotes"]
                 if (c.get("verdict") or {}).get("quote_label") == "supports"}
    built = build_answer(decisions, audits, methods_text, supported)
    return {
        **out,
        "status": "answered",
        "answer": built["text"],
        "details": {
            "citations": built["citations"],
            "runs": runs,
            "run_errors": errors,
            "release": release_summary(decisions),
            "labels": {f: d.model_dump(mode="json") for f, d in decisions.items()},
            "run_results": results,
        },
        "cost_usd": cost(),
    }


def _live_models() -> tuple[Callable | None, Callable | None, Callable[[], float] | None]:
    """OpenAI generators with a per-call budget, from this project's .env. Never echoes the key."""
    load_dotenv(ROOT / ".env")
    model = os.getenv("OPENAI_MODEL")
    if not model or not os.getenv("OPENAI_API_KEY"):
        return None, None, None
    tracker = CallTracker(model, max_usd=float(os.getenv("STUDY_AUDIT_MCP_MAX_USD", DEFAULT_MAX_USD)))
    generate = tracker.wrap(openai_generator(model, instructions=AUDIT_INSTRUCTIONS), "audit")
    judge = tracker.wrap(openai_generator(model, instructions=JUDGE_INSTRUCTIONS), "judge")
    return generate, judge, lambda: tracker.spent_usd   # spent_usd is a property: read it at report time


server = MCPServer(
    name="study-audit",
    instructions=(
        "Audits how ONE biomedical machine-learning paper validated its model, from that paper's Methods "
        "section only: validation type, tuning, dataset independence, threshold selection and leakage. "
        "Call audit_methods with the paper's own Methods text; the server does not fetch papers. "
        "Show the user its `answer` paragraph as written (a faithful translation is fine); keep `details` "
        "(labels, quotes, runs) for developers unless the user asks for the evidence. "
        "Call get_rubric to explain what a label means."),
)


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=False, openWorldHint=False))
def audit_methods(paper_id: str, methods_text: str, source_url: str = "") -> dict[str, Any]:
    """Audit one paper's validation design from its Methods section (paid call, about $0.10: 3 runs).

    paper_id: the paper's identifier, e.g. "PMID:27898976".
    methods_text: the full Methods section of THAT paper, verbatim. Do not send a title, abstract or
      other papers: without Methods the result is no_verdict.
    source_url: where the Methods came from (recorded for provenance only; never fetched).

    Returns status (answered | no_verdict | error), `answer` (one paragraph to show the user as written),
    `details` (for developers: per-label release, every run's labels, quotes and judge verdicts) and the cost.
    """
    generate, judge, spent = _live_models()
    return run_audit(paper_id, methods_text, source_url, generate=generate, judge=judge, spent=spent)


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False))
def get_rubric() -> dict[str, Any]:
    """The audit rubric of the served version: what each label means and how it is derived (free)."""
    text = rubric_path(SERVED_VERSION).read_text(encoding="utf-8")
    return {"schema_version": SERVED_VERSION, "rubric_sha256": _sha256(text),
            "labels": list(LABEL_FIELDS), "rubric_markdown": text}


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
