"""Pipeline wiring for schema v0.3: prompt, parsing, quote grounding, CLI. Mocked model only."""
import copy
import hashlib
import json
from pathlib import Path

import pytest

from study_audit.audit import (
    AuditFailed, SCHEMA_VERSIONS, audit_paper, build_prompt, parse_and_check, rubric_path,
)
from study_audit.schema_v3 import ValidationAuditV3

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = json.loads((ROOT / "examples" / "v03_synthetic_methods.json").read_text(encoding="utf-8"))
GOOD = json.loads((ROOT / "examples" / "v03_synthetic_audit.json").read_text(encoding="utf-8"))
PAPER_ID = GOOD["paper_id"]


def test_v03_is_registered_with_its_rubric():
    assert SCHEMA_VERSIONS["0.3"] == ("audit-rubric-v03.md", ValidationAuditV3)
    assert rubric_path("0.3").name == "audit-rubric-v03.md"


def test_unknown_schema_version_is_rejected():
    with pytest.raises(ValueError, match="Unsupported schema_version"):
        build_prompt(PAPER_ID, SECTIONS, schema_version="0.9")


def test_v03_prompt_has_rubric_schema_and_rules_but_older_prompts_unchanged():
    p3 = build_prompt(PAPER_ID, SECTIONS, schema_version="0.3")
    assert "Version 0.3 critical rules" in p3
    assert "Same-source held-out rule" in p3
    assert "# Study Audit Rubric v0.3" in p3           # rubric v0.3 text
    assert '"threshold_analyses"' in p3 and '"cohorts"' in p3   # v0.3 JSON schema
    assert "Version 0.2 critical rules" not in p3
    p2 = build_prompt(PAPER_ID, SECTIONS, schema_version="0.2")
    assert "Version 0.3 critical rules" not in p2 and "Version 0.2 critical rules" in p2


def test_v03_output_parses_and_returns_v3_model():
    audit = audit_paper(PAPER_ID, SECTIONS, lambda _: json.dumps(GOOD), schema_version="0.3")
    assert isinstance(audit, ValidationAuditV3)
    assert audit.validation_type.value == "internal_and_external"
    assert len(audit.cohorts) == 4


def test_fabricated_cohort_quote_is_rejected():
    bad = copy.deepcopy(GOOD)
    bad["cohorts"][3]["evidence"][0]["quote"] = "A third validation set came from Country D."
    with pytest.raises(ValueError, match="Quote does not appear"):
        parse_and_check(json.dumps(bad), PAPER_ID, SECTIONS, schema_version="0.3")


def test_fabricated_threshold_analysis_quote_is_rejected():
    bad = copy.deepcopy(GOOD)
    bad["threshold_analyses"][1]["evidence"][0]["section"] = "Results"
    with pytest.raises(ValueError, match="unknown section"):
        parse_and_check(json.dumps(bad), PAPER_ID, SECTIONS, schema_version="0.3")


def test_v02_style_output_is_rejected_under_v03_and_retried_with_feedback():
    # The classic error: same-source held-out set called external, with no cohort records.
    v02_style = json.loads((ROOT / "examples" / "v02_synthetic_audit.json").read_text(encoding="utf-8"))
    v02_style["paper_id"] = PAPER_ID
    prompts = []

    def generate(prompt):
        prompts.append(prompt)
        return json.dumps(v02_style if len(prompts) == 1 else GOOD)

    audit = audit_paper(PAPER_ID, SECTIONS, generate, max_attempts=2, schema_version="0.3")
    assert audit.audit_schema_version == "0.3"
    assert len(prompts) == 2 and "PREVIOUS VALIDATION FAILURE" in prompts[1]


def test_inconsistent_cohort_summary_fails_after_bounded_retries():
    bad = copy.deepcopy(GOOD)
    bad["cohorts"] = [c for c in bad["cohorts"] if c["name"] != "first clinical validation set"]
    with pytest.raises(AuditFailed, match="R1"):
        audit_paper(PAPER_ID, SECTIONS, lambda _: json.dumps(bad), max_attempts=2, schema_version="0.3")


def test_cli_end_to_end_v03_with_mock_model_and_judge(monkeypatch, tmp_path):
    """Mock only the network boundary; run the real CLI, schema, quote checks, judge and gate."""
    from study_audit import real_paper
    methods = tmp_path / "methods.txt"
    methods.write_text(SECTIONS["Methods"], encoding="utf-8")
    out = tmp_path / "result.json"

    def mocked_generator(model, *, instructions, **_):
        if instructions.startswith("Audit ONLY"):
            return lambda prompt: json.dumps(GOOD)
        return lambda prompt: json.dumps({
            "quote_label": "supports", "quote_reason": "Quote supports the claim.",
            "context_label": "supports", "context_reason": "Context agrees."})

    monkeypatch.setattr(real_paper, "openai_generator", mocked_generator)
    monkeypatch.setenv("OPENAI_API_KEY", "TEST_KEY_NEVER_SENT")
    monkeypatch.setenv("OPENAI_MODEL", "synthetic-model")
    real_paper.main(["--methods-file", str(methods), "--mode", "live", "--judge",
                     "--schema-version", "0.3", "--paper-id", PAPER_ID,
                     "--primary-source-url", "https://example.org/synthetic", "--out", str(out)])
    result = json.loads(out.read_text(encoding="utf-8"))
    assert result["audit_schema_version"] == "0.3"
    assert result["audit"]["cohorts"][2]["source_relation"] == "same_source_as_development"
    assert result["rubric_sha256"] == hashlib.sha256(rubric_path("0.3").read_bytes()).hexdigest()
    assert result["evidence_quality_gate"]["status"] == "passed_checks"
    assert result["evidence_scope"]["fallback_invoked"] is False   # nothing unresolved, no companion file


def test_cli_v03_accepts_same_paper_fallback_flag(tmp_path, capsys):
    from study_audit import real_paper
    methods = tmp_path / "methods.txt"
    methods.write_text(SECTIONS["Methods"], encoding="utf-8")
    companion = tmp_path / "companion.json"
    companion.write_text(json.dumps({
        "paper_id": PAPER_ID, "primary_source_url": "https://example.org/synthetic",
        "sections": {"Supplementary Methods": "Additional same-paper preprocessing details."}}), encoding="utf-8")
    real_paper.main(["--methods-file", str(methods), "--mode", "preview", "--schema-version", "0.3",
                     "--paper-id", PAPER_ID, "--primary-source-url", "https://example.org/synthetic",
                     "--same-paper-sections-file", str(companion)])
    assert "Supplementary Methods" in capsys.readouterr().out
