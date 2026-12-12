"""MCP server for the Study Audit Skill: lets an MCP client (Claude Code, Claude Desktop, ...) call the audit.

Two tools:
- `audit_methods`: audit ONE paper from the Methods text the caller supplies. Paid (OpenAI), budget-capped.
- `get_rubric`: the rubric of the served version, so a client can explain a label. Free.

The server applies the skill's own rules:
- Single paper, Methods only. It never searches or fetches anything; it audits only the text it is given.
- No Methods, no verdict. Methods shorter than MIN_METHODS_CHARS returns `no_verdict` without a model call.
- Fail closed. `passed_checks` only when every programmed evidence check passed; a failed or missing judge
  verdict is `needs_review`; any failure is `error`. Nothing uncertain is reported as passed.
- `passed_checks` means the quotes exist verbatim and a second LLM judged that they support each claim.
  It does not mean the paper, or the audit, is scientifically correct.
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
from .gate import assess_evidence_quality
from .pilot_run import LABEL_FIELDS

SERVED_VERSION = "0.4"           # frozen; v0.5 (also frozen) replaces it after the holdout preregistration update
MIN_METHODS_CHARS = 100          # same minimum as the study-audit-paper CLI
MAX_METHODS_CHARS = 60_000       # longer input is refused, not truncated: a cut Methods could hide a fact
DEFAULT_MAX_USD = 0.30           # per call; override with STUDY_AUDIT_MCP_MAX_USD
NOTICE = ("Labels, claims and quotes come from the study audit of the supplied Methods only. Report them as the "
          "audit's result; do not rewrite or upgrade the verdict. 'passed_checks' means the quotes are verbatim and "
          "an LLM judge found that they support each claim; it is not expert validation and does not mean the "
          "paper is scientifically sound.")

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
        "labels": None,
        "claims": [],
        "gate": None,
        "cost_usd": None,
        "external_paper_search": False,
        "notice": NOTICE,
    }


def run_audit(paper_id: str, methods_text: str, source_url: str = "", *,
              generate: Callable[[str], str] | None, judge: Callable[[str], str] | None,
              schema_version: str = SERVED_VERSION, max_attempts: int = 2,
              spent: Callable[[], float] | None = None) -> dict[str, Any]:
    """The audit behind the tool, with injectable model calls (tests pass fakes; no network)."""
    paper_id = (paper_id or "").strip()
    methods_text = (methods_text or "").strip()
    out = _base(paper_id, methods_text, source_url, schema_version)

    # Input checks first: none of these makes a model call.
    if not paper_id or len(paper_id) > 100:
        return {**out, "status": "error", "reason": "paper_id is required (e.g. 'PMID:27898976'), at most 100 characters"}
    if len(methods_text) < MIN_METHODS_CHARS:
        return {**out, "status": "no_verdict",
                "reason": f"Methods unavailable or shorter than {MIN_METHODS_CHARS} characters: no verdict. "
                          "The audit reads only the paper's own Methods and does not guess from a title or abstract."}
    if len(methods_text) > MAX_METHODS_CHARS:
        return {**out, "status": "error",
                "reason": f"Methods longer than {MAX_METHODS_CHARS} characters; send the Methods section only"}
    if generate is None or judge is None:
        return {**out, "status": "error", "reason": "model not configured (OPENAI_API_KEY / OPENAI_MODEL)"}

    sections = {"Methods": methods_text}
    cost = (lambda: round(spent(), 6)) if spent else (lambda: None)
    try:
        audit = audit_paper(paper_id, sections, generate, max_attempts=max_attempts, schema_version=schema_version)
    except BudgetExceeded as exc:
        return {**out, "status": "error", "reason": f"budget reached before the audit finished: {exc}", "cost_usd": cost()}
    except AuditFailed as exc:
        return {**out, "status": "error", "reason": f"the model's output failed validation: {exc}", "cost_usd": cost()}
    except Exception as exc:  # transport or anything unexpected: never a verdict
        return {**out, "status": "error", "reason": f"{type(exc).__name__}: {exc}", "cost_usd": cost()}

    record = audit.model_dump(mode="json")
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

    passed = gate.status == "passed_checks" and gate.can_auto_release
    return {
        **out,
        "status": "passed_checks" if passed else "needs_review",
        "reason": None if passed else "at least one claim's evidence did not pass the checks; see gate.issues",
        "labels": {f: record.get(f) for f in LABEL_FIELDS},
        "claims": [{"field": r["supports_field"], "claim": r["claim"], "quotes": r["quotes"],
                    "verdict": r["verdict"], **({"judge_error": r["judge_error"]} if "judge_error" in r else {})}
                   for r in checked],
        "gate": {"status": gate.status, "can_auto_release": gate.can_auto_release,
                 "checked_claims": gate.checked_pairs, "total_claims": gate.total_pairs, "issues": gate.issues},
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
        "Report its labels and quotes as given, including needs_review and no_verdict. "
        "Call get_rubric to explain what a label means."),
)


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=False, openWorldHint=False))
def audit_methods(paper_id: str, methods_text: str, source_url: str = "") -> dict[str, Any]:
    """Audit one paper's validation design from its Methods section (paid call, about $0.02-0.05).

    paper_id: the paper's identifier, e.g. "PMID:27898976".
    methods_text: the full Methods section of THAT paper, verbatim. Do not send a title, abstract or
      other papers: without Methods the result is no_verdict.
    source_url: where the Methods came from (recorded for provenance only; never fetched).

    Returns status (passed_checks | needs_review | no_verdict | error), the 10 labels, each claim with its
    verbatim quotes and the judge's verdict, the quality gate, and the cost.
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
