"""Run with mock JSON (no API) or an actual model (opt-in, paid API call)."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .audit import audit_paper

ROOT = Path(__file__).resolve().parents[2]  # repository root


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("mock", "live"), default="mock")
    args = parser.parse_args()

    sections = json.loads((ROOT / "examples" / "methods_001.json").read_text(encoding="utf-8"))
    paper_id = "SYNTHETIC-VALIDATION-001"

    if args.mode == "mock":
        gold_json = (ROOT / "examples" / "validation_001.json").read_text(encoding="utf-8")
        # Pretend the LLM produced the known good JSON. No model call occurs.
        def generate_json(prompt: str) -> str:
            return gold_json
    else:
        # We deliberately do not access any production or patient data.
        if not os.environ.get("OPENAI_API_KEY") or not os.environ.get("OPENAI_MODEL"):
            raise SystemExit("Set OPENAI_API_KEY and OPENAI_MODEL for --mode live")
        from openai import OpenAI
        client = OpenAI()

        def generate_json(prompt: str) -> str:
            response = client.responses.create(
                model=os.environ["OPENAI_MODEL"],
                instructions="Return a JSON object only, following the given study audit rubric.",
                input=prompt,
                text={"format": {"type": "json_object"}},
                store=False,
            )
            if not response.output_text:
                raise RuntimeError("Model returned no output text")
            return response.output_text

    audit = audit_paper(paper_id, sections, generate_json, max_attempts=2)
    print(audit.model_dump_json(indent=2))
    print("\nSchema + literal quote checks PASSED (NOT a scientific truth check).")


if __name__ == "__main__":
    main()
