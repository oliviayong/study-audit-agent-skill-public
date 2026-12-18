"""Evaluate semantic claim–evidence support on seven synthetic examples.

Mock mode = deterministic test fixture, not an LLM. Live mode uses a fallible
separate LLM judge. No production services or private patient data are accessed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from .evaluate import index_unique, per_field_scores, read_jsonl
from .evidence import JudgeFailed, judge_pair, verify_quote_in_methods

ROOT = Path(__file__).resolve().parents[2]  # repository root

# Sampling (checked 2026-12-16 on gpt-6.1-terra): temperature 1.0 and top_p 0.98 are fixed by the provider and
# cannot be set (a temperature parameter is rejected). The one setting we control is reasoning effort, so it is
# sent explicitly instead of relying on the provider's default, and every call records what the API reports.
DEFAULT_REASONING_EFFORT = "medium"


def reasoning_effort() -> str | None:
    """Configured effort: OPENAI_REASONING_EFFORT, else medium. 'none' sends no reasoning setting
    (for models that do not accept one)."""
    value = (os.getenv("OPENAI_REASONING_EFFORT") or DEFAULT_REASONING_EFFORT).strip().lower()
    return None if value in ("", "none") else value


def response_settings(response: Any) -> dict[str, Any]:
    """The sampling settings the API reports for one response (None where it reports nothing)."""
    reasoning = getattr(response, "reasoning", None)
    return {"model": getattr(response, "model", None), "temperature": getattr(response, "temperature", None),
            "top_p": getattr(response, "top_p", None),
            "reasoning_effort": getattr(reasoning, "effort", None) if reasoning is not None else None}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_line(handle: Any, row: dict[str, Any]) -> None:
    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    handle.flush()


def openai_generator(
    model_id: str,
    *,
    instructions: str = "Judge a single quoted passage against one claim. Return JSON only.",
    timeout: float = 120.0,
    json_schema: dict | None = None,
    schema_name: str = "study_audit_output",
    effort: str | None = "default",
):
    """Return generate(prompt) -> JSON text.

    - timeout: per-request timeout in seconds; the client also retries transient network errors twice.
    - json_schema: if given (already strict-compatible, see structured_output.strict_json_schema),
      the API enforces it with Structured Outputs (types, enums, required keys). Cross-field rules
      are still checked by Pydantic after the call.
    - generate.last_usage holds {'input_tokens', 'output_tokens'} of the latest call (for budgets).
    - effort: reasoning effort sent with every call; "default" = reasoning_effort(), None = send none.
    - generate.last_settings holds the model, temperature, top_p and reasoning effort the API reported.
    """
    from openai import OpenAI
    client = OpenAI(timeout=timeout, max_retries=2)
    text_format = ({"type": "json_schema", "name": schema_name, "schema": json_schema, "strict": True}
                   if json_schema is not None else {"type": "json_object"})
    effort = reasoning_effort() if effort == "default" else effort
    extra = {"reasoning": {"effort": effort}} if effort else {}

    def generate(prompt: str) -> str:
        response = client.responses.create(
            model=model_id,
            instructions=instructions,
            input=prompt,
            text={"format": text_format},
            store=False,
            **extra,
        )
        generate.last_settings = response_settings(response)
        usage = getattr(response, "usage", None)
        generate.last_usage = ({"input_tokens": getattr(usage, "input_tokens", None),
                                "output_tokens": getattr(usage, "output_tokens", None)} if usage else None)
        if not response.output_text:
            raise RuntimeError("Model returned no output_text")
        return response.output_text
    generate.last_usage = None
    generate.last_settings = None
    generate.effort = effort
    return generate


def evaluate_pairs(pairs: list[dict], predictions: list[dict]) -> dict[str, Any]:
    by_id = index_unique(predictions, "case_id")
    gold_by_id = index_unique(pairs, "case_id")
    unknown = set(by_id) - set(gold_by_id)
    if unknown:
        raise ValueError(f"Unexpected prediction IDs: {sorted(unknown)}")
    gold_labels = [p["gold_support"] for p in pairs]
    pred_labels = [by_id[p["case_id"]]["predicted_support"]
                   if p["case_id"] in by_id else None for p in pairs]
    scores = per_field_scores(gold_labels, pred_labels)
    mismatches = [
        {"case_id": case["case_id"], "expected": case["gold_support"],
         "predicted": by_id[case["case_id"]]["predicted_support"]
         if case["case_id"] in by_id else None}
        for case in pairs
        if (by_id[case["case_id"]]["predicted_support"]
            if case["case_id"] in by_id else None) != case["gold_support"]
    ]
    return {"n_pairs": len(pairs), "n_valid_predictions": len(by_id),
            "output_pass_rate": round(len(by_id) / len(pairs), 4),
            "support_accuracy": scores["accuracy"], "support_macro_f1": scores["macro_f1"],
            "mismatches": mismatches,
            "note": "Claim–evidence gold labels are synthetic and not expert validated."}


def run_batch(
    pairs: list[dict],
    sources: list[dict],
    out_dir: Path,
    *,
    mode: str,
    model_id: str = "mock",
    generate_json=None,
    mock_verdicts: list[dict] | None = None,
    max_attempts: int = 2,
) -> dict[str, Any]:
    """Separate source verification, judge inference, and scoring; never overwrite results."""
    if mode not in {"mock", "live"}:
        raise ValueError("mode must be mock or live")
    index_unique(pairs, "case_id")
    paper_sources = index_unique(sources, "paper_id")
    # Validate original data before making paid API calls or creating output.
    for pair in pairs:
        verify_quote_in_methods(pair["quote"], pair["paper_id"], paper_sources)
    if not pairs:
        raise ValueError("No cases")
    if mode == "mock":
        mock_by_id = index_unique(mock_verdicts or [], "case_id")
        if set(mock_by_id) != {p["case_id"] for p in pairs}:
            raise ValueError("Mock predictions must have exactly the same case IDs")
    else:
        if generate_json is None:
            raise ValueError("Live mode requires a generator")

    out_dir.mkdir(parents=True, exist_ok=False)
    config = {"created_at_utc": datetime.now(timezone.utc).isoformat(),
              "mode": mode, "model_id": model_id, "max_attempts": max_attempts,
              "pair_dataset_sha256": sha256_file(ROOT / "gold" / "claim_quote_pairs.jsonl"),
              "checker_sha256": sha256_file(ROOT / "src" / "study_audit" / "evidence.py"),
              "no_gold_sent_to_judge": True}
    (out_dir / "run_config.json").write_text(
        json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    predictions: list[dict] = []
    failures: list[dict] = []
    with ((out_dir / "predictions.jsonl").open("w", encoding="utf-8") as pred_file,
          (out_dir / "raw_responses.jsonl").open("w", encoding="utf-8") as raw_file,
          (out_dir / "failures.jsonl").open("w", encoding="utf-8") as fail_file):
        for ix, pair in enumerate(pairs, 1):
            case_id = pair["case_id"]
            print(f"[{ix}/{len(pairs)}] Judging {case_id}...", flush=True)
            try:
                if mode == "mock":
                    mock = mock_by_id[case_id]
                    result = {"case_id": case_id,
                              "predicted_support": mock["predicted_support"],
                              "reason": mock["reason"], "attempts": 0}
                else:
                    calls = 0

                    def recorded_generate(prompt: str) -> str:
                        nonlocal calls
                        calls += 1
                        raw = generate_json(prompt)
                        save_line(raw_file, {"case_id": case_id, "attempt": calls,
                                             "raw_output": raw})
                        return raw

                    verdict = judge_pair(pair["quote"], pair["claim"],
                                         recorded_generate, max_attempts=max_attempts)
                    result = {"case_id": case_id,
                              "predicted_support": verdict.label.value,
                              "reason": verdict.reason, "attempts": calls}
                predictions.append(result)
                save_line(pred_file, result)
            except Exception as exc:
                failure = {"case_id": case_id, "error_type": type(exc).__name__,
                           "error": str(exc)}
                failures.append(failure)
                save_line(fail_file, failure)

    metrics = evaluate_pairs(pairs, predictions)
    metrics["failures"] = failures
    (out_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["mock", "live"], default="mock")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-attempts", type=int, default=2)
    args = parser.parse_args()
    pairs = read_jsonl(ROOT / "gold" / "claim_quote_pairs.jsonl")
    sources = read_jsonl(ROOT / "gold" / "gold_cases.jsonl")
    load_dotenv(ROOT / ".env")
    if args.mode == "live":
        model_id = os.environ.get("OPENAI_MODEL")
        if not os.environ.get("OPENAI_API_KEY") or not model_id:
            parser.error("Set OPENAI_API_KEY and OPENAI_MODEL for live mode")
        generate_json = openai_generator(model_id)
        mock = None
    else:
        model_id = "mock_fixture"
        generate_json = None
        mock = read_jsonl(ROOT / "gold" / "entailment_predictions_mock.jsonl")
    results = run_batch(pairs, sources, args.out, mode=args.mode,
                        model_id=model_id, generate_json=generate_json,
                        mock_verdicts=mock, max_attempts=args.max_attempts)
    print("\n--- Claim–Evidence Evaluation ---")
    print(json.dumps(results, indent=2, ensure_ascii=False))
    print("\nSaved to:", args.out)


if __name__ == "__main__":
    main()
