"""Reproducible batch Study Audit evaluation (synthetic papers only).

The model sees only paper_id + Methods sections via build_prompt(); gold labels
remain in Python for evaluation afterward. Never use this demo with patient data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv

from .evaluate import evaluate, index_unique, read_jsonl
from .audit import AuditFailed, ROOT, audit_paper


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_jsonl(handle: Any, row: dict[str, Any]) -> None:
    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    handle.flush()  # preserve completed cases even if interrupted


def make_openai_generator(model_id: str) -> Callable[[str], str]:
    """Create a real LLM callback; this function is never called by unit tests."""
    from openai import OpenAI

    client = OpenAI()

    def generate(prompt: str) -> str:
        response = client.responses.create(
            model=model_id,
            instructions="Return exactly one JSON object following the study audit rubric.",
            input=prompt,
            text={"format": {"type": "json_object"}},
            store=False,
        )
        if not response.output_text:
            raise RuntimeError("Model returned no output text")
        return response.output_text

    return generate


def run_batch(
    cases: list[dict[str, Any]],
    generate_json: Callable[[str], str],
    *,
    out_dir: Path,
    model_id: str,
    max_attempts: int = 2,
    limit: int | None = None,
    gold_path: Path | None = None,
) -> dict[str, Any]:
    """Run each case independently; preserve raw generations, errors, and scores.

    Failed cases are omitted from the valid predictions file but counted as
    missing/incorrect by the existing evaluate() function.
    """
    if not cases:
        raise ValueError("Gold dataset must contain at least one case")
    if limit is not None and limit < 1:
        raise ValueError("--limit must be >= 1")
    if max_attempts < 1:
        raise ValueError("--max-attempts must be >= 1")
    index_unique(cases, "paper_id")
    chosen = cases[:limit] if limit is not None else cases

    # An existing directory may contain precious unedited baseline results.
    # Never overwrite it on rerun.
    out_dir.mkdir(parents=True, exist_ok=False)
    config = {
        "experiment": "synthetic_study_audit_baseline",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "model_id": model_id,
        "input_cases": len(chosen),
        "max_attempts": max_attempts,
        "gold_sha256": sha256_file(gold_path) if gold_path else None,
        "rubric_sha256": sha256_file(ROOT / "references" / "audit-rubric.md"),
        "prompt_code_sha256": sha256_file(ROOT / "src" / "study_audit" / "audit.py"),
        "note": "Synthetic Methods only; gold labels were not given to the model.",
    }
    (out_dir / "run_config.json").write_text(
        json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    predictions: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    with (
        (out_dir / "predictions_live.jsonl").open("w", encoding="utf-8") as pred_file,
        (out_dir / "raw_responses.jsonl").open("w", encoding="utf-8") as raw_file,
        (out_dir / "failures.jsonl").open("w", encoding="utf-8") as fail_file,
    ):
        for ix, case in enumerate(chosen, start=1):
            paper_id = case["paper_id"]
            sections = case["sections"]  # Deliberately NOT case["gold"]!
            attempts = 0
            print(f"[{ix}/{len(chosen)}] Auditing {paper_id} ...", flush=True)

            def recorded_generate(prompt: str) -> str:
                nonlocal attempts
                attempts += 1
                response_text = generate_json(prompt)
                write_jsonl(raw_file, {
                    "paper_id": paper_id,
                    "attempt": attempts,
                    "raw_output": response_text,
                })
                return response_text

            try:
                audit = audit_paper(
                    paper_id, sections, recorded_generate, max_attempts=max_attempts
                )
            except AuditFailed as exc:
                error = {
                    "paper_id": paper_id,
                    "stage": "schema_or_literal_quote_validation",
                    "attempts": attempts,
                    "error": str(exc),
                }
                failures.append(error)
                write_jsonl(fail_file, error)
                print("  Output validation FAILED", flush=True)
            except Exception as exc:
                # Transport, authentication, rate limit, and unexpected errors
                # are NOT retried by audit_paper's validation retry mechanism.
                error = {
                    "paper_id": paper_id,
                    "stage": "api_or_runtime_error",
                    "attempts": attempts,
                    "error": f"{type(exc).__name__}: {exc}",
                }
                failures.append(error)
                write_jsonl(fail_file, error)
                print(f"  API/runtime FAILED: {type(exc).__name__}", flush=True)
            else:
                row = audit.model_dump(mode="json")
                predictions.append(row)
                write_jsonl(pred_file, row)
                print(f"  OK, attempts={attempts}", flush=True)

    # Use only the chosen test cases for a smoke test; never count 1/8 as 1/1.
    scores = evaluate(chosen, predictions)
    scores["generation_failures"] = failures
    scores["experiment"] = {
        "model_id": model_id,
        "input_cases": len(chosen),
        "valid_predictions_saved": len(predictions),
        "failed_cases": len(failures),
        "total_model_responses": sum(
            1 for _ in (out_dir / "raw_responses.jsonl").open(encoding="utf-8")
        ),
    }
    (out_dir / "metrics.json").write_text(
        json.dumps(scores, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return scores


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--gold", type=Path, default=ROOT / "gold" / "gold_cases.jsonl"
    )
    parser.add_argument(
        "--out", type=Path, required=True,
        help="New experiment directory; refuses to overwrite existing results",
    )
    parser.add_argument("--limit", type=int, default=None,
                        help="Optional first N cases (use --limit 1 for smoke test)")
    parser.add_argument("--max-attempts", type=int, default=2)
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")  # local development only; secrets are never written to output
    model_id = os.environ.get("OPENAI_MODEL")
    if not os.environ.get("OPENAI_API_KEY") or not model_id:
        parser.error("Set OPENAI_API_KEY and OPENAI_MODEL in .env or your environment")

    cases = read_jsonl(args.gold)
    generator = make_openai_generator(model_id)
    metrics = run_batch(
        cases, generator, out_dir=args.out, model_id=model_id,
        max_attempts=args.max_attempts, limit=args.limit, gold_path=args.gold,
    )
    print("\n--- Evaluation summary ---")
    print(json.dumps({
        "n_cases": metrics["n_cases"],
        "valid_predictions": metrics["valid_predictions"],
        "schema_and_literal_quote_pass_rate": metrics["schema_and_literal_quote_pass_rate"],
        "field_scores": metrics["field_scores"],
        "label_mismatches": metrics["label_mismatches"],
        "generation_failures": metrics["generation_failures"],
    }, indent=2, ensure_ascii=False))
    print(f"\nFull results in: {args.out}")


if __name__ == "__main__":
    main()
