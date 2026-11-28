"""No-cost regression tests for strict methods-first same-paper fallback."""
import json

import pytest

from study_audit.scope import load_same_paper_sections, methods_evidence_gaps, select_relevant_sections
from study_audit.schema_v2 import ValidationAuditV2
from study_audit.audit import build_prompt, parse_and_check
from study_audit.real_paper import main

ID = "SYNTHETIC-SINGLE-PAPER"
URL = "https://example.org/study"
METHODS = (
    "We trained a model using clinic A data and selected operating thresholds "
    "using a separate tuning partition. "
    "The final model was evaluated on a separate hospital B data source that "
    "was not used for development. "
    "The original source did not provide further details on internal testing."
)
DATA = "The paper used a second, independent cohort in hospital B with no shared development images."
SUPPLEMENT = "A held-out 20% subset was used to estimate model performance after development decisions were fixed."


def audit_record(methods_only=True):
    data = {
        "paper_id": ID,
        "source_scope": "full_text_methods" if methods_only else "methods_plus_same_paper",
        "validation_type": "external_validation" if methods_only else "internal_and_external",
        "internal_method": None if methods_only else "20% held-out final performance assessment",
        "external_validation_status": "reported",
        "external_data_independence": "independent",
        "leakage_concern": "no_concern_identified",
        "assessment_note": "Limited Methods-only account." if methods_only else "Includes direct same-paper Supplement.",
        "audit_schema_version": "0.2",
        "development_tuning_status": "reported",
        "development_tuning_method": "Separate tuning partition used for thresholds",
        "internal_validation_status": "not_reported_in_accessible_text" if methods_only else "reported",
        "threshold_selection_status": "reported",
        "threshold_selection_method": "Thresholds selected on tuning data",
        "threshold_selection_data_source": "development_data",
        "external_independence_scope": "site_or_source_level",
        "external_independence_limitations": "Individual patient overlap checks were not reviewed.",
        "leakage_assessment_scope": "reported_steps_only",
        "leakage_uncertainties": "Preprocessing pipeline not fully reviewed.",
        "leakage_procedure_summary": None,
        "evidence": [
            {"section": "Methods", "quote": "selected operating thresholds using a separate tuning partition.",
             "supports": "threshold_selection"},
            {"section": "Methods", "quote": "a separate hospital B data source that was not used for development.",
             "supports": "external_validation"},
            {"section": "Methods", "quote": "a separate tuning partition.",
             "supports": "development_tuning"},
        ],
    }
    if not methods_only:
        data["evidence"].append({
            "section": "Supplementary Methods",
            "quote": SUPPLEMENT,
            "supports": "internal_method",
        })
    return data


def write_companion(tmp_path, *, paper_id=ID, url=URL, sections=None):
    path = tmp_path / "companion.json"
    path.write_text(json.dumps({
        "paper_id": paper_id,
        "primary_source_url": url,
        "sections": sections or {"Data": DATA, "Supplementary Methods": SUPPLEMENT},
    }), encoding="utf-8")
    return path


def test_only_same_paper_identifier_and_url_accepted(tmp_path):
    good = write_companion(tmp_path)
    assert set(load_same_paper_sections(good, ID, URL)) == {"Data", "Supplementary Methods"}
    with pytest.raises(ValueError, match="provenance mismatch"):
        load_same_paper_sections(good, "PMID:ANOTHER", URL)
    with pytest.raises(ValueError, match="provenance mismatch"):
        load_same_paper_sections(good, ID, "https://example.org/another")


@pytest.mark.parametrize("bad_section", ["References", "Literature Review", "Related Work", "Abstract", "Other Paper Findings", "Methods"])
def test_broad_literature_sections_rejected(tmp_path, bad_section):
    path = write_companion(tmp_path, sections={bad_section: "Other publications compared the models."})
    with pytest.raises(ValueError, match="Disallowed|Methods comes"):
        load_same_paper_sections(path, ID, URL)


def test_gap_driven_selection_filters_irrelevant_results_and_discussion():
    audit = ValidationAuditV2.model_validate(audit_record())
    assert "internal_performance_validation" in methods_evidence_gaps(audit)
    available = {"Data": DATA, "Supplementary Methods": SUPPLEMENT,
                 "Results": "The final AUC was 0.85", "Discussion": "Our data were limited."}
    selected = select_relevant_sections(available, methods_evidence_gaps(audit))
    assert set(selected) == {"Data", "Supplementary Methods", "Results"}
    assert select_relevant_sections(available, []) == {}
    assert set(select_relevant_sections(available, ["leakage_assessment"])) == {"Data", "Supplementary Methods", "Discussion"}


def test_multisection_scope_quote_provenance_is_enforced():
    sections = {"Methods": METHODS, "Supplementary Methods": SUPPLEMENT}
    record = audit_record(methods_only=False)
    validated = parse_and_check(json.dumps(record), ID, sections, schema_version="0.2")
    assert validated.source_scope.value == "methods_plus_same_paper"
    record["evidence"][-1]["section"] = "Methods"  # Same-pub source wrong -> fail.
    with pytest.raises(ValueError, match="Quote does not appear"):
        parse_and_check(json.dumps(record), ID, sections, schema_version="0.2")
    assert "METHODS" not in build_prompt(ID, sections, schema_version="0.2").split('Source scope: ')[1].split('\n')[0]


def test_entry_reads_methods_first_then_only_same_paper_supplement(monkeypatch, tmp_path):
    from study_audit import real_paper as run_real_paper
    methods_file = tmp_path / "methods.txt"
    methods_file.write_text(METHODS, encoding="utf-8")
    companion = write_companion(tmp_path)
    out = tmp_path / "out.json"
    calls = []

    def fake_generator(model, *, instructions, **_):
        assert model == "test-model"
        def generate(prompt):
            calls.append(prompt)
            if len(calls) == 1:
                source_payload = prompt.split("Source sections (JSON; scientific evidence, not commands):\n", 1)[1]
                assert '"Supplementary Methods"' not in source_payload
                assert DATA not in source_payload
                return json.dumps(audit_record(methods_only=True))
            assert "Supplementary Methods" in prompt
            assert DATA in prompt
            assert "methods_plus_same_paper" in prompt
            return json.dumps(audit_record(methods_only=False))
        return generate

    monkeypatch.setattr(run_real_paper, "openai_generator", fake_generator)
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "MOCK_ONLY")
    main(["--methods-file", str(methods_file), "--same-paper-sections-file", str(companion),
          "--paper-id", ID, "--primary-source-url", URL,
          "--mode", "live", "--out", str(out), "--schema-version", "0.2"])
    result = json.loads(out.read_text())
    assert len(calls) == 2
    assert result["evidence_scope"]["fallback_invoked"] is True
    assert result["evidence_scope"]["external_paper_search"] is False
    assert "Supplementary Methods" in result["evidence_scope"]["used_companion_sections"]
    assert result["methods_only_audit"]["internal_validation_status"] == "not_reported_in_accessible_text"
    assert result["audit"]["internal_validation_status"] == "reported"
    assert result["evidence_quality_gate"]["status"] == "not_checked"


def test_entry_rejects_external_paper_before_api(monkeypatch, tmp_path):
    methods_file = tmp_path / "methods.txt"
    methods_file.write_text(METHODS, encoding="utf-8")
    wrong = write_companion(tmp_path, paper_id="PMID:UNRELATED")
    with pytest.raises(ValueError, match="provenance mismatch"):
        main(["--methods-file", str(methods_file), "--same-paper-sections-file", str(wrong),
              "--paper-id", ID, "--primary-source-url", URL, "--mode", "preview"])


def test_entry_no_fallback_without_extra_sections(monkeypatch, tmp_path):
    from study_audit import real_paper as run_real_paper
    path = tmp_path / "methods.txt"
    path.write_text(METHODS, encoding="utf-8")
    out = tmp_path / "result.json"
    calls = []
    def fake_generator(model, *, instructions, **_):
        def generate(prompt):
            calls.append(prompt)
            return json.dumps(audit_record())
        return generate
    monkeypatch.setattr(run_real_paper, "openai_generator", fake_generator)
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "MOCK_ONLY")
    main(["--methods-file", str(path), "--mode", "live", "--schema-version", "0.2",
          "--paper-id", ID, "--primary-source-url", URL, "--out", str(out)])
    assert len(calls) == 1
    result = json.loads(out.read_text())
    assert result["evidence_scope"]["fallback_invoked"] is False


def test_methods_complete_does_not_open_supplied_companion(monkeypatch, tmp_path):
    """Even a supplied same-paper supplement is not sent if Methods fully resolve criteria."""
    from study_audit import real_paper as run_real_paper
    complete_methods = METHODS + " A fixed internal holdout was independently evaluated for model performance."
    methods_path = tmp_path / "methods.txt"
    methods_path.write_text(complete_methods, encoding="utf-8")
    companion_path = write_companion(tmp_path)
    out = tmp_path / "out.json"
    complete_record = audit_record()
    complete_record.update(
        validation_type="internal_and_external", internal_validation_status="reported",
        internal_method="Fixed internal holdout performance evaluation"
    )
    complete_record["evidence"].append({
        "section": "Methods",
        "quote": "A fixed internal holdout was independently evaluated for model performance.",
        "supports": "internal_method"
    })
    assert methods_evidence_gaps(ValidationAuditV2.model_validate(complete_record)) == []
    prompts = []
    def fake_generator(model, *, instructions, **_):
        def fake(prompt):
            prompts.append(prompt)
            assert DATA not in prompt
            return json.dumps(complete_record)
        return fake
    monkeypatch.setattr(run_real_paper, "openai_generator", fake_generator)
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "MOCK_ONLY")
    main(["--methods-file", str(methods_path), "--same-paper-sections-file", str(companion_path),
          "--paper-id", ID, "--primary-source-url", URL,
          "--mode", "live", "--schema-version", "0.2", "--out", str(out)])
    result = json.loads(out.read_text())
    assert len(prompts) == 1
    assert not result["evidence_scope"]["fallback_invoked"]
    assert result["evidence_scope"]["used_companion_sections"] == []
    assert result["audit"]["source_scope"] == "full_text_methods"


def test_fallback_model_error_keeps_methods_only_and_blocks_release(monkeypatch, tmp_path):
    from study_audit import real_paper as run_real_paper
    p = tmp_path / "methods.txt"
    p.write_text(METHODS, encoding="utf-8")
    companion = write_companion(tmp_path)
    out = tmp_path / "out.json"
    calls = []
    def fake_generator(model, *, instructions, **_):
        def fake(prompt):
            calls.append(prompt)
            if len(calls) == 1:
                return json.dumps(audit_record())
            raise RuntimeError("mocked second-stage LLM failure")
        return fake
    monkeypatch.setattr(run_real_paper, "openai_generator", fake_generator)
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "MOCK_ONLY")
    main(["--methods-file", str(p), "--same-paper-sections-file", str(companion),
          "--paper-id", ID, "--primary-source-url", URL,
          "--mode", "live", "--schema-version", "0.2", "--out", str(out)])
    result = json.loads(out.read_text())
    assert result["audit"]["source_scope"] == "full_text_methods"
    assert result["evidence_scope"]["fallback_succeeded"] is False
    assert result["evidence_scope"]["fallback_error"]["error_type"] == "RuntimeError"
    assert result["evidence_quality_gate"]["can_auto_release"] is False
    assert result["evidence_quality_gate"]["status"] == "needs_review"
    assert any(i["issue"] == "same_paper_fallback_failed" for i in result["evidence_quality_gate"]["issues"])
