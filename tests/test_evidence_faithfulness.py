import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from study_audit.evaluate import read_jsonl
from study_audit.evidence import (
    JudgeFailed, SupportVerdict, build_judge_prompt, judge_pair, verify_quote_in_methods
)
from study_audit.entailment_eval import evaluate_pairs, run_batch

ROOT = Path(__file__).resolve().parents[1]


def test_label_schema_rejects_invalid_support_label():
    with pytest.raises(ValidationError):
        SupportVerdict.model_validate({"label": "nice_quote", "reason": "That looks correct to me"})


def test_prompt_does_not_include_gold_labels():
    prompt = build_judge_prompt("five-fold cross-validation", "The model was validated internally")
    assert '"quote"' in prompt and '"claim"' in prompt
    assert "gold_support" not in prompt
    assert "reference answer" not in prompt


def test_retry_only_after_bad_json():
    outputs = iter(["bad-json", json.dumps({"label": "supports", "reason": "Quote explicitly reports this."})])
    seen = []
    def gen(prompt):
        seen.append(prompt)
        return next(outputs)
    verdict = judge_pair("foo", "bar", gen)
    assert verdict.label.value == "supports"
    assert len(seen) == 2 and "Prior response failed" in seen[1]


def test_no_retry_to_chase_scientific_correctness():
    calls = []
    def gen(prompt):
        calls.append(prompt)
        return json.dumps({"label": "contradicts", "reason": "A fabricated but valid reasoning string."})
    verdict = judge_pair("foo", "bar", gen)
    assert verdict.label.value == "contradicts"
    assert len(calls) == 1


def test_all_invalid_raises_judge_failed():
    with pytest.raises(JudgeFailed):
        judge_pair("foo", "bar", lambda _: "not json")


def test_quote_must_exist_in_its_paper():
    sources = {"X": {"sections": {"Methods": "The cohort was independent."}}}
    verify_quote_in_methods("cohort was independent", "X", sources)
    with pytest.raises(ValueError, match="not found verbatim"):
        verify_quote_in_methods("no cohort was independent", "X", sources)


def test_gold_set_has_three_label_types_and_exact_quotes():
    pairs = read_jsonl(ROOT / "gold" / "claim_quote_pairs.jsonl")
    sources = {p["paper_id"]: p for p in read_jsonl(ROOT / "gold" / "gold_cases.jsonl")}
    assert len(pairs) == 7
    assert {p["gold_support"] for p in pairs} == {"supports", "contradicts", "insufficient_evidence"}
    for p in pairs:
        verify_quote_in_methods(p["quote"], p["paper_id"], sources)


def test_mock_eval_is_six_of_seven_and_does_not_modify_gold(tmp_path):
    pairs = read_jsonl(ROOT / "gold" / "claim_quote_pairs.jsonl")
    sources = read_jsonl(ROOT / "gold" / "gold_cases.jsonl")
    mock = read_jsonl(ROOT / "gold" / "entailment_predictions_mock.jsonl")
    scores = run_batch(pairs, sources, tmp_path / "mock", mode="mock", mock_verdicts=mock)
    assert scores["n_pairs"] == 7
    assert scores["n_valid_predictions"] == 7
    assert scores["support_accuracy"] == 0.8571
    assert [e["case_id"] for e in scores["mismatches"]] == ["P01"]
    assert (tmp_path / "mock" / "run_config.json").exists()
    with pytest.raises(FileExistsError):
        run_batch(pairs, sources, tmp_path / "mock", mode="mock", mock_verdicts=mock)


def test_missing_prediction_counts_as_error():
    pairs = read_jsonl(ROOT / "gold" / "claim_quote_pairs.jsonl")
    mock = read_jsonl(ROOT / "gold" / "entailment_predictions_mock.jsonl")
    result = evaluate_pairs(pairs, mock[:1])
    assert result["output_pass_rate"] == round(1/7, 4)
    assert len(result["mismatches"]) >= 6


def test_live_injected_judge_does_not_get_gold_label(tmp_path):
    pairs = read_jsonl(ROOT / "gold" / "claim_quote_pairs.jsonl")[:1]
    sources = read_jsonl(ROOT / "gold" / "gold_cases.jsonl")
    seen = []
    def gen(prompt):
        seen.append(prompt)
        return json.dumps({"label": "insufficient_evidence", "reason": "Internal CV does not imply external validation."})
    metrics = run_batch(pairs, sources, tmp_path / "live", mode="live", generate_json=gen,
                        model_id="fake_llm")
    assert metrics["support_accuracy"] == 1
    assert len(seen) == 1
    assert '"gold_support"' not in seen[0]
    assert '"reason"' not in seen[0] # model never sees gold annotation rationale


def test_audit_evidence_bridge_exposes_unsupported_quote():
    from study_audit.evidence import audit_claim_pairs
    from study_audit.audit import parse_and_check
    audit_path = ROOT / "examples" / "audit_with_unsupported_quote.json"
    source = json.loads((ROOT / "examples" / "methods_001.json").read_text())
    audit_raw = audit_path.read_text()
    audit = parse_and_check(audit_raw, "SYNTHETIC-VALIDATION-001", source)
    pairs = audit_claim_pairs(audit)
    assert len(pairs) == 3
    assertion = [p for p in pairs if p["supports_field"] == "validation_type"][0]
    assert assertion["quote"] == "We collected gene expression data from 200 patients."
    assert assertion["claim"] == "The study used an internal model validation procedure."


def test_audit_evidence_bridge_skips_nonreported_without_claim():
    from study_audit.evidence import audit_claim_pairs
    from study_audit.schema import ValidationAudit
    audit = ValidationAudit.model_validate({
        "paper_id": "x", "source_scope": "full_text_methods",
        "validation_type": "unclear", "external_validation_status": "not_reported_in_accessible_text",
        "external_data_independence": "unclear", "leakage_concern": "not_assessable",
        "assessment_note": "No validation described",
        "evidence": [{"section": "Methods", "quote": "Collected data from patients.",
                     "supports": "validation_type"}]
    })
    assert audit_claim_pairs(audit) == []
