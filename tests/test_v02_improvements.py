"""New v0.2 protections; all mock/injected, no network or production services."""
import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from study_audit.schema_v2 import ValidationAuditV2
from study_audit.evidence import audit_claim_pairs
from study_audit.gate import assess_evidence_quality
from study_audit.audit import audit_paper, build_prompt, parse_and_check

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = {
    "Methods": (
        "The development set was divided into 80% training for weights and 20% tuning for "
        "hyperparameter choice and early stopping. "
        "The locked model was finally evaluated on an independently collected dataset "
        "from hospitals in France, which was not used during development. "
        "Two operating thresholds were selected on the development set before final evaluation."
    )
}


def record():
    return {
        "paper_id": "SYNTHETIC-TUNING-ONLY",
        "source_scope": "full_text_methods",
        "validation_type": "external_validation",
        "internal_method": None,
        "external_validation_status": "reported",
        "external_data_independence": "independent",
        "leakage_concern": "no_concern_identified",
        "assessment_note": "Only development tuning, not an independent internal performance test, was reported. "
                           "An external final evaluation was performed; no confirmed leakage is identified in these excerpts.",
        "audit_schema_version": "0.2",
        "development_tuning_status": "reported",
        "development_tuning_method": "80/20 training/tuning for hyperparameter choice and early stopping",
        "internal_validation_status": "not_reported_in_accessible_text",
        "threshold_selection_status": "reported",
        "threshold_selection_method": "Two thresholds selected before final evaluation",
        "threshold_selection_data_source": "development_data",
        "external_independence_scope": "site_or_source_level",
        "external_independence_limitations": "Patient-level duplicate checks not described in the quoted excerpt.",
        "leakage_assessment_scope": "reported_steps_only",
        "leakage_uncertainties": "Other preprocessing steps and supplement were not reviewed.",
        "leakage_procedure_summary": None,
        "evidence": [
            {"section": "Methods", "quote": SECTIONS["Methods"].split(" The locked")[0],
             "supports": "development_tuning"},
            {"section": "Methods", "quote": "The locked model was finally evaluated on an independently collected dataset from hospitals in France, which was not used during development.",
             "supports": "external_validation"},
            {"section": "Methods", "quote": "Two operating thresholds were selected on the development set before final evaluation.",
             "supports": "threshold_selection"},
        ],
    }


def test_v02_real_paper_mistake_is_prevented():
    data = record()
    assert data["evidence"][0]["quote"] in SECTIONS["Methods"]
    a = parse_and_check(json.dumps(data), data["paper_id"], SECTIONS, schema_version="0.2")
    assert a.validation_type.value == "external_validation"
    assert a.development_tuning_status.value == "reported"
    assert a.internal_validation_status.value == "not_reported_in_accessible_text"
    assert a.threshold_selection_data_source.value == "development_data"


def test_wrong_both_classification_rejected_even_if_fake_internal_quote_exists():
    data = record()
    data["validation_type"] = "internal_and_external"
    data["internal_method"] = "20% tuning set"  # NOT an unbiased internal test
    data["evidence"].append({"section": "Methods", "quote": data["evidence"][0]["quote"],
                             "supports": "internal_method"})
    with pytest.raises(ValidationError, match="tuning alone"):
        ValidationAuditV2.model_validate(data)


def test_threshold_selection_cannot_be_reported_without_quote():
    data = record()
    data["evidence"] = [e for e in data["evidence"] if e["supports"] != "threshold_selection"]
    with pytest.raises(ValidationError, match="threshold selection requires"):
        ValidationAuditV2.model_validate(data)


def test_external_nonperformance_makes_independence_not_applicable():
    data = record()
    data.update(validation_type="unclear", external_validation_status="explicitly_not_performed",
                external_data_independence="unclear", external_independence_scope="not_established",
                threshold_selection_status="not_reported_in_accessible_text",
                threshold_selection_method=None, threshold_selection_data_source="unclear")
    data["evidence"] = [e for e in data["evidence"] if e["supports"] != "external_validation" and e["supports"] != "threshold_selection"]
    data["evidence"].append({"section":"Methods", "quote":"No external validation was performed.", "supports":"external_validation"})
    with pytest.raises(ValidationError, match="independence scope is not_applicable"):
        ValidationAuditV2.model_validate(data)
    data.update(external_data_independence="not_applicable", external_independence_scope="not_applicable")
    assert ValidationAuditV2.model_validate(data).external_data_independence.value == "not_applicable"


def test_precise_independence_scope_required():
    data = record()
    data["external_independence_scope"] = "not_established"
    with pytest.raises(ValidationError, match="independence scope"):
        ValidationAuditV2.model_validate(data)


def test_v02_prompt_does_not_include_gold_and_requires_thresholds():
    prompt = build_prompt("SYNTHETIC-TUNING-ONLY", SECTIONS, schema_version="0.2")
    assert "not itself establish a held-out internal" in prompt
    assert "THRESHOLD" in prompt
    assert "NEVER transfer Methods" in prompt
    assert "gold_cases" not in prompt


def test_retry_and_reject_wrong_source_id():
    data = record()
    wrong = copy.deepcopy(data)
    wrong["paper_id"] = "OTHER-PAPER"
    answers = iter([json.dumps(wrong), json.dumps(data)])
    audit = audit_paper(data["paper_id"], SECTIONS, lambda _: next(answers), schema_version="0.2")
    assert audit.paper_id == data["paper_id"]


def verdict_rows(audit, label="supports", context_label="supports"):
    return [
        {**pair, "verdict": {"quote_label": label, "context_label": context_label,
                              "quote_reason": "The quote warrants this claim.",
                              "context_reason": "The context warrants this claim."}}
        for pair in audit_claim_pairs(audit)
    ]


def test_gate_requires_quote_not_merely_context_support():
    audit = ValidationAuditV2.model_validate(record())
    rows = verdict_rows(audit)
    rows[0]["verdict"]["quote_label"] = "insufficient_evidence"
    gate = assess_evidence_quality(audit, rows)
    assert gate.status == "needs_review"
    assert gate.can_auto_release is False
    assert gate.issues[0]["issue"] == "citation_needs_revision"
    assert gate.checked_pairs == 3


def test_gate_catches_missing_verdict_and_does_not_autorepair():
    audit = ValidationAuditV2.model_validate(record())
    gate = assess_evidence_quality(audit, verdict_rows(audit)[:-1])
    assert gate.status == "needs_review"
    assert any(x["issue"] == "missing_verdict" for x in gate.issues)
    assert len(audit.evidence) == 3


def test_gate_rejects_verdict_from_different_quote():
    audit = ValidationAuditV2.model_validate(record())
    rows = verdict_rows(audit)
    rows[0]["quote"] = "not the original quote"
    gate = assess_evidence_quality(audit, rows)
    assert any(x["issue"] == "verdict_pair_mismatch" for x in gate.issues)


def test_gate_reports_not_checked_by_default():
    audit = ValidationAuditV2.model_validate(record())
    gate = assess_evidence_quality(audit, None)
    assert gate.status == "not_checked" and gate.can_auto_release is False


def test_gate_passes_only_when_all_quote_and_context_judgments_support():
    audit = ValidationAuditV2.model_validate(record())
    gate = assess_evidence_quality(audit, verdict_rows(audit))
    assert gate.status == "passed_checks"
    assert gate.can_auto_release is True
    assert gate.checked_pairs == 3


def test_full_real_paper_entry_v02_with_mock_api_and_gate(monkeypatch, tmp_path):
    """Mock ONLY the network boundary; exercise actual entry, schema, quote and gate."""
    from study_audit import real_paper as run_real_paper
    method_file = tmp_path / "methods.txt"
    method_file.write_text(SECTIONS["Methods"], encoding="utf-8")
    output = tmp_path / "result.json"
    prompts = []

    def mocked_generator(model, *, instructions, **_):
        assert model == "synthetic-model"
        if instructions.startswith("Audit ONLY"):
            def audit(prompt):
                prompts.append(prompt)
                return json.dumps(record())
            return audit
        def judge(prompt):
            prompts.append(prompt)
            assert '"methods_context"' in prompt
            # The first quote is marked weak despite surrounding-context support.
            insufficient = '"claim": "The paper describes development-stage model tuning' in prompt
            return json.dumps({
                "quote_label": "insufficient_evidence" if insufficient else "supports",
                "quote_reason": "The quote does not establish the full requested claim." if insufficient else "The quote supports the claim.",
                "context_label": "supports",
                "context_reason": "The context supplies the required methodological explanation."
            })
        return judge
    monkeypatch.setattr(run_real_paper, "openai_generator", mocked_generator)
    monkeypatch.setenv("OPENAI_API_KEY", "TEST_KEY_NEVER_SENT")
    monkeypatch.setenv("OPENAI_MODEL", "synthetic-model")
    run_real_paper.main([
        "--methods-file", str(method_file), "--mode", "live", "--judge",
        "--schema-version", "0.2", "--paper-id", "SYNTHETIC-TUNING-ONLY",
        "--primary-source-url", "https://example.org/synthetic",
        "--out", str(output)
    ])
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["audit_schema_version"] == "0.2"
    assert result["audit"]["validation_type"] == "external_validation"
    assert result["audit"]["threshold_selection_status"] == "reported"
    assert result["evidence_quality_gate"]["status"] == "needs_review"
    assert result["evidence_quality_gate"]["can_auto_release"] is False
    assert len(prompts) == 4
    assert result["primary_source_url"] == "https://example.org/synthetic"
    assert len(result["methods_sha256"]) == 64


def test_custom_paper_cannot_accidentally_use_gulshan_url(monkeypatch, tmp_path):
    from study_audit import real_paper as run_real_paper
    path = tmp_path / "methods.txt"
    path.write_text(SECTIONS["Methods"], encoding="utf-8")
    with pytest.raises(SystemExit):
        run_real_paper.main(["--methods-file", str(path), "--paper-id", "OTHER", "--mode", "preview"])


def test_judge_network_failure_still_saves_audit_and_blocks_release(monkeypatch, tmp_path):
    from study_audit import real_paper as run_real_paper
    methods = tmp_path / 'Methods.txt'
    methods.write_text(SECTIONS['Methods'], encoding='utf-8')
    output = tmp_path / 'output.json'
    def fake_generator(model, *, instructions, **_):
        if instructions.startswith('Audit ONLY'):
            return lambda _: json.dumps(record())
        return lambda _: (_ for _ in ()).throw(RuntimeError('mock judge unavailable'))
    monkeypatch.setattr(run_real_paper, 'openai_generator', fake_generator)
    monkeypatch.setenv('OPENAI_API_KEY', 'FAKE_TEST_KEY')
    monkeypatch.setenv('OPENAI_MODEL', 'mock')
    run_real_paper.main(['--methods-file', str(methods), '--mode', 'live', '--judge',
                         '--paper-id', 'SYNTHETIC-TUNING-ONLY',
                         '--primary-source-url', 'https://example.org/synthetic',
                         '--out', str(output)])
    saved = json.loads(output.read_text(encoding='utf-8'))
    assert saved['audit']['validation_type'] == 'external_validation'
    assert len(saved['judge_failures']) == 3
    assert saved['evidence_quality_gate']['status'] == 'needs_review'
    assert not saved['evidence_quality_gate']['can_auto_release']
