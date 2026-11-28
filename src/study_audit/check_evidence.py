"""Turn a ValidationAudit's evidence into claim–quote pairs and optionally judge them."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from .evidence import (
    audit_claim_pairs, extract_quote_context, judge_pair, judge_pair_with_context,
)
from .entailment_eval import openai_generator
from .audit import ROOT, parse_and_check


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, default=ROOT / "examples" / "audit_with_unsupported_quote.json")
    parser.add_argument("--source", type=Path, default=ROOT / "examples" / "methods_001.json")
    parser.add_argument("--mode", choices=["preview", "live"], default="preview")
    parser.add_argument("--scope", choices=["quote", "methods"], default="quote",
                        help="quote = original check; methods = dual quote/context verdicts")
    parser.add_argument("--window-chars", type=int, default=600,
                        help="Context characters around exact quote (default: 600)")
    parser.add_argument("--max-context-chars", type=int, default=2400,
                        help="Maximum context size to send to judge (default: 2400)")
    parser.add_argument("--out", type=Path, help="Optional NEW JSON file to save live verdicts")
    args = parser.parse_args()

    audit_json = args.audit.read_text(encoding="utf-8")
    data = json.loads(audit_json)
    sections = json.loads(args.source.read_text(encoding="utf-8"))
    audit = parse_and_check(audit_json, data["paper_id"], sections)
    pairs = audit_claim_pairs(audit)
    if args.scope == "methods":
        # Context is drawn ONLY from the supplied original source, never from LLM output.
        pairs = [
            {**pair, "methods_context": extract_quote_context(
                pair["quote"], sections, section=pair["section"],
                window_chars=args.window_chars, max_chars=args.max_context_chars)}
            for pair in pairs
        ]
    if args.mode == "preview":
        print(json.dumps(pairs, indent=2, ensure_ascii=False))
        print("\nPreview only — no LLM evaluation has occurred.")
        return

    load_dotenv(ROOT / ".env")
    model_id = os.environ.get("OPENAI_MODEL")
    if not os.environ.get("OPENAI_API_KEY") or not model_id:
        parser.error("Set OPENAI_API_KEY and OPENAI_MODEL before live mode")
    generate = openai_generator(
        model_id, instructions=(
            "Return a structured JSON judgment of both the exact quote and its "
            "provided Methods context, separately. Do not use external information."
            if args.scope == "methods" else
            "Judge a single quoted passage against one claim. Return JSON only."
        ),
    )
    results = []
    for pair in pairs:
        if args.scope == "methods":
            verdict = judge_pair_with_context(
                pair["quote"], pair["claim"], pair["methods_context"], generate)
            results.append({**pair, "verdict": verdict.model_dump(mode="json")})
        else:
            verdict = judge_pair(pair["quote"], pair["claim"], generate)
            results.append({**pair, "verdict": verdict.model_dump(mode="json")})
    print(json.dumps(results, indent=2, ensure_ascii=False))
    print("\nNOTE: A second LLM verdict is not expert verification.")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as output:
            json.dump({"model_id": model_id, "scope": args.scope,
                       "context_window_chars": args.window_chars if args.scope == "methods" else None,
                       "results": results}, output,
                      indent=2, ensure_ascii=False)
            output.write("\n")
        print("Saved to", args.out)


if __name__ == "__main__":
    main()
