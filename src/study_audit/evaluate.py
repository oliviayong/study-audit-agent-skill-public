"""Evaluate *offline predictions* against a synthetic, manually labeled gold set.

Does NOT judge semantic entailment; gold label agreement is a proxy for the
correctness of selected conclusions. Real literature evaluation requires
human adjudication, and data splits to avoid test-set tuning.
"""
from __future__ import annotations
import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from .schema import ValidationAudit
from .audit import parse_and_check

ROOT = Path(__file__).resolve().parents[2]  # repository root
FIELDS = (
    "validation_type", "external_validation_status",
    "external_data_independence", "leakage_concern",
)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{lineno}: invalid JSON") from e
    return rows


def index_unique(rows: list[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    out = {}
    for row in rows:
        value = row[key]
        if value in out:
            raise ValueError(f"Duplicate {key}: {value}")
        out[value] = row
    return out


def per_field_scores(truth: list[str], predicted: list[str | None]) -> dict[str, Any]:
    """Simple exact accuracy and macro F1, with missing predictions counted as errors."""
    assert truth and len(truth) == len(predicted)
    accuracy = sum(a == b for a, b in zip(truth, predicted)) / len(truth)
    labels = sorted(set(truth) | {v for v in predicted if v is not None})
    f1s = []
    for label in labels:
        tp = sum(a == label and b == label for a, b in zip(truth, predicted))
        fp = sum(a != label and b == label for a, b in zip(truth, predicted))
        fn = sum(a == label and b != label for a, b in zip(truth, predicted))
        f1s.append((2 * tp / (2 * tp + fp + fn)) if 2 * tp + fp + fn else 0.0)
    return {"accuracy": round(accuracy, 4), "macro_f1": round(sum(f1s)/len(f1s), 4), "n": len(truth)}


def evaluate(gold_cases: list[dict[str, Any]], predictions: list[dict[str, Any]]) -> dict[str, Any]:
    gold_by_id = index_unique(gold_cases, "paper_id")
    pred_by_id = index_unique(predictions, "paper_id")
    unknown = set(pred_by_id) - set(gold_by_id)
    if unknown:
        raise ValueError(f"Unexpected predictions for papers: {sorted(unknown)}")

    errors = []
    valid = {}
    grounded_quote_count = 0
    quoted_count = 0
    for paper_id, pred in pred_by_id.items():
        source = gold_by_id[paper_id]["sections"]
        try:
            # Perform exact named-section quote check and Pydantic rules.
            audit = parse_and_check(json.dumps(pred), paper_id, source)
            valid[paper_id] = audit
        except Exception as exc:
            errors.append({"paper_id": paper_id, "error": str(exc).splitlines()[0]})
        for quote in pred.get("evidence", []):
            quoted_count += 1
            if quote.get("quote") in source.get(quote.get("section"), ""):
                grounded_quote_count += 1

    rows = []
    for paper_id, case in gold_by_id.items():
        predicted = valid.get(paper_id)
        gold = case["gold"]
        for f in FIELDS:
            expected = gold[f]
            actual = getattr(predicted, f).value if predicted is not None else None
            if expected != actual:
                rows.append({"case_id": case["case_id"], "field": f,
                             "expected": expected, "predicted": actual})

    field_scores = {}
    for field in FIELDS:
        field_scores[field] = per_field_scores(
            [case["gold"][field] for case in gold_cases],
            [getattr(valid[case["paper_id"]], field).value if case["paper_id"] in valid else None
             for case in gold_cases],
        )
    return {
        "n_cases": len(gold_cases),
        "n_predictions": len(predictions),
        "valid_predictions": len(valid),
        "schema_and_literal_quote_pass_rate": round(len(valid)/len(gold_cases), 4),
        "literal_quote_match_rate": round(grounded_quote_count/quoted_count, 4) if quoted_count else None,
        "literal_quote_count": quoted_count,
        "field_scores": field_scores,
        "label_mismatches": rows,
        "invalid_outputs": errors,
        "important_limit": "Exact quotations are not semantic evidence entailment checks.",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold", type=Path, default=ROOT/'gold'/'gold_cases.jsonl')
    parser.add_argument("--predictions", type=Path, default=ROOT/'gold'/'predictions_demo.jsonl')
    args = parser.parse_args()
    results = evaluate(read_jsonl(args.gold), read_jsonl(args.predictions))
    print(json.dumps(results, indent=2, ensure_ascii=False))

if __name__ == '__main__':
    main()
