"""Re-run ONLY the evidence judge and quality gate on saved audit results (labels untouched).

    study-audit-rejudge results/discovery_v04/discovery_B1_x3 --label gate_v2 --max-usd 0.50

Used to evaluate a gate/judge change without re-running the audits: the saved audit records are
re-validated, the CURRENT claim construction (`evidence.claim_units`) and judge are applied, and a
copy of each result with the new verdicts and gate is written to a new sibling directory. When gold
exists for the papers, the report also cross-tabulates gate status against label correctness, i.e.
whether the gate passes correct audits and holds back wrong ones.
"""
from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from .audit import ROOT
from .budget import BudgetExceeded, CallTracker
from .entailment_eval import openai_generator
from .evidence import claim_units, judge_unit
from .gate import assess_evidence_quality
from .schema_v4 import ValidationAuditV4
from .schema_v5 import ValidationAuditV5
from .schema_v6 import ValidationAuditV6

AUDIT_MODELS = {"0.4": ValidationAuditV4, "0.5": ValidationAuditV5, "0.6": ValidationAuditV6}
JUDGE_INSTRUCTIONS = ("Judge each quoted passage and its Methods context separately. "
                      "Use only the provided quote and SAME-PAPER source section. Never use other publications. Return JSON.")


def load_audit(result: dict[str, Any]):
    version = result["audit"]["audit_schema_version"]
    if version not in AUDIT_MODELS:
        raise ValueError(f"rejudge supports fact-based audits (0.4, 0.5), not {version!r}")
    return AUDIT_MODELS[version].model_validate(result["audit"])


def rejudge_result(result: dict[str, Any], sections: dict[str, str], judge) -> dict[str, Any]:
    audit = load_audit(result)
    rows, failures = [], []
    for unit in claim_units(audit):
        try:
            context, verdict = judge_unit(unit, sections, judge)
            rows.append({**unit, "methods_context": context, "verdict": verdict.model_dump(mode="json")})
        except BudgetExceeded:
            raise
        except Exception as exc:  # keep going; a failed judgment is a review issue
            failure = {"case_id": unit["case_id"], "error_type": type(exc).__name__, "error": str(exc)}
            failures.append(failure)
            rows.append({**unit, "methods_context": None, "verdict": None, "judge_error": failure})
    gate = assess_evidence_quality(audit, rows).model_dump(mode="json")
    return {**result, "evidence_verdicts": rows, "judge_failures": failures, "evidence_quality_gate": gate}


def main(argv=None) -> None:
    from . import pilot_run

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("results_dir", type=Path)
    parser.add_argument("--label", required=True, help="name of the new sibling results directory")
    parser.add_argument("--max-usd", type=float, default=0.50)
    parser.add_argument("--inputs", type=Path, default=ROOT / "inputs")
    args = parser.parse_args(argv)

    src = args.results_dir
    out = src.parent / args.label
    if out.exists():
        raise SystemExit(f"Refusing to reuse existing directory: {out}")
    load_dotenv(ROOT / ".env")
    model = os.getenv("OPENAI_MODEL")
    if not model or not os.getenv("OPENAI_API_KEY"):
        raise SystemExit("Set OPENAI_MODEL and OPENAI_API_KEY in this project .env")
    out.mkdir(parents=True)
    tracker = CallTracker(model, max_usd=args.max_usd, trace_path=out / "rejudge.trace.jsonl")
    judge = tracker.wrap(openai_generator(model, instructions=JUDGE_INSTRUCTIONS), "judge")

    gold_dir = pilot_run._gold_dir_for(src)
    gold = pilot_run.load_gold(gold_dir) if gold_dir.exists() else {}
    rows, skipped = [], []
    for path in sorted(src.glob("*_run*.json")):
        if path.name.endswith(".trace.jsonl"):
            continue
        key = path.stem.rsplit("_run", 1)[0]
        old = json.loads(path.read_text(encoding="utf-8"))
        if (old.get("evidence_scope") or {}).get("fallback_invoked"):
            skipped.append({"file": path.name, "reason": "same-paper fallback used; companion sections not reloaded"})
            continue
        methods = args.inputs / f"{key}_methods.txt"
        try:
            new = rejudge_result(old, {"Methods": methods.read_text(encoding="utf-8").strip()}, judge)
        except BudgetExceeded as exc:
            skipped.append({"file": path.name, "reason": f"budget: {exc}"})
            break
        new["rejudge"] = {"from": str(path), "created_at_utc": datetime.now(timezone.utc).isoformat(), "model": model}
        (out / path.name).write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        cmp = pilot_run.compare_one(gold[key], new) if key in gold else None
        rows.append({"file": path.name, "paper": key,
                     "old_gate": (old.get("evidence_quality_gate") or {}).get("status"),
                     "new_gate": new["evidence_quality_gate"]["status"],
                     "new_issues": [i.get("issue") for i in new["evidence_quality_gate"]["issues"]],
                     "units": new["evidence_quality_gate"]["total_pairs"],
                     "methods_correct": None if cmp is None else cmp["methods_fields_correct"] == cmp["methods_fields_total"]})

    summary = {"source": str(src), "label": args.label, "model": model, "cost_usd": tracker.spent_usd,
               "calls": len(tracker.calls), "old_gate": dict(Counter(r["old_gate"] for r in rows)),
               "new_gate": dict(Counter(r["new_gate"] for r in rows)),
               "gate_vs_gold": dict(Counter(f"{r['new_gate']} / {'correct' if r['methods_correct'] else 'has_errors'}"
                                            for r in rows if r["methods_correct"] is not None)),
               "issues": dict(Counter(i for r in rows for i in r["new_issues"])),
               "rows": rows, "skipped": skipped}
    (out / "rejudge_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("rows",)}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
