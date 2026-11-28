import json
from pathlib import Path

import pytest

from study_audit.audit import AuditFailed, audit_paper, build_prompt, parse_and_check

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = json.loads((ROOT / "examples" / "methods_001.json").read_text())
GOOD = json.loads((ROOT / "examples" / "validation_001.json").read_text())
PAPER_ID = GOOD["paper_id"]


def json_result(data):
    return json.dumps(data)


def test_mock_output_passes_without_network():
    audit = audit_paper(PAPER_ID, SECTIONS, lambda prompt: json_result(GOOD))
    assert audit.validation_type.value == "internal_validation"
    assert audit.leakage_concern.value == "potential_concern"


def test_retries_after_invalid_enum_and_supplies_error_feedback():
    bad = dict(GOOD, validation_type="fantastic_validation")
    prompts = []

    def generate(prompt):
        prompts.append(prompt)
        return json_result(bad if len(prompts) == 1 else GOOD)

    result = audit_paper(PAPER_ID, SECTIONS, generate, max_attempts=2)
    assert result.paper_id == PAPER_ID
    assert len(prompts) == 2
    assert "PREVIOUS VALIDATION FAILURE" in prompts[1]


def test_rejects_fabricated_quote_even_when_schema_passes():
    bad = json.loads(json_result(GOOD))
    bad["evidence"][0]["quote"] = "The model was externally validated on Mars."
    with pytest.raises(ValueError, match="Quote does not appear"):
        parse_and_check(json_result(bad), PAPER_ID, SECTIONS)


def test_rejects_quote_in_wrong_section():
    bad = json.loads(json_result(GOOD))
    bad["evidence"][0]["section"] = "Results"
    with pytest.raises(ValueError, match="unknown section"):
        parse_and_check(json_result(bad), PAPER_ID, SECTIONS)


def test_rejects_wrong_paper_id():
    with pytest.raises(ValueError, match="paper_id mismatch"):
        parse_and_check(json_result(GOOD), "WRONG-PMID", SECTIONS)


def test_bounded_attempts_stop_after_two():
    calls = []

    def always_bad(prompt):
        calls.append(prompt)
        return "{not json}"

    with pytest.raises(AuditFailed, match="after 2"):
        audit_paper(PAPER_ID, SECTIONS, always_bad, max_attempts=2)
    assert len(calls) == 2


def test_paper_text_is_treated_as_untrusted():
    prompt = build_prompt(PAPER_ID, SECTIONS)
    assert "untrusted evidence" in prompt
    assert "Do not invent quotes" in prompt


def test_empty_source_is_rejected_before_llm_call():
    with pytest.raises(ValueError, match="nonempty source"):
        audit_paper(PAPER_ID, {}, lambda prompt: "{}")
