"""Pipeline v0.4 end to end: facts-only prompt, derivation, retry, strict output, budget, trace. Mocked model."""
import copy
import json
from pathlib import Path

import pytest

from study_audit import pilot_run, real_paper
from study_audit.audit import audit_paper, build_prompt, parse_and_check
from study_audit.schema_v4 import ValidationAuditV4

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = json.loads((ROOT / "examples" / "v03_synthetic_methods.json").read_text(encoding="utf-8"))
FACTS = json.loads((ROOT / "examples" / "v04_synthetic_facts.json").read_text(encoding="utf-8"))
PAPER_ID = FACTS["paper_id"]
V03_LABELS = json.loads((ROOT / "examples" / "v03_synthetic_audit.json").read_text(encoding="utf-8"))
URL = "https://example.org/synthetic"


def test_v04_prompt_asks_for_facts_not_labels():
    p = build_prompt(PAPER_ID, SECTIONS, schema_version="0.4")
    assert "extracting METHODOLOGICAL FACTS" in p and "code derives them" in p
    assert "# Study Audit Rubric v0.4" in p
    assert '"selection_data"' in p and '"stated_purpose"' in p
    assert "Version 0.3 critical rules" not in p
    assert '"validation_type"' not in p          # the model is not asked for summary labels


def test_parse_derives_full_record():
    audit = parse_and_check(json.dumps(FACTS), PAPER_ID, SECTIONS, schema_version="0.4")
    assert isinstance(audit, ValidationAuditV4)
    assert audit.validation_type.value == "internal_and_external"
    assert audit.threshold_role.value == "deployable_rule"
    assert audit.facts.paper_id == PAPER_ID


def test_fabricated_quote_in_threshold_facts_is_rejected():
    bad = copy.deepcopy(FACTS)
    bad["threshold_analyses"][0]["selection_data_quote"]["quote"] = "Thresholds were tuned on the test set."
    with pytest.raises(ValueError, match="Quote does not appear"):
        parse_and_check(json.dumps(bad), PAPER_ID, SECTIONS, schema_version="0.4")


def test_label_output_is_rejected_then_retried_and_traced():
    labels_instead_of_facts = dict(V03_LABELS, paper_id=PAPER_ID)
    attempts, prompts = [], []

    def generate(prompt):
        prompts.append(prompt)
        return json.dumps(labels_instead_of_facts if len(prompts) == 1 else FACTS)

    audit = audit_paper(PAPER_ID, SECTIONS, generate, max_attempts=2, schema_version="0.4",
                        on_attempt=lambda a, e: attempts.append((a, e is None)))
    assert audit.audit_schema_version == "0.4"
    assert attempts == [(1, False), (2, True)]
    assert "PREVIOUS VALIDATION FAILURE" in prompts[1]


def mock_openai(monkeypatch, audit_text, *, input_tokens=4000, output_tokens=800, seen=None):
    def generator(model, *, instructions, json_schema=None, **_):
        if instructions.startswith("Audit ONLY"):
            if seen is not None:
                seen["audit_json_schema"] = json_schema
            def audit(prompt):
                audit.last_usage = {"input_tokens": input_tokens, "output_tokens": output_tokens}
                return audit_text
            audit.last_usage = None
            return audit
        def judge(prompt):
            judge.last_usage = {"input_tokens": 500, "output_tokens": 50}
            return json.dumps({"quote_label": "supports", "quote_reason": "Quote supports the claim.",
                               "context_label": "supports", "context_reason": "Context agrees with the claim."})
        judge.last_usage = None
        return judge
    monkeypatch.setattr(real_paper, "openai_generator", generator)
    monkeypatch.setenv("OPENAI_API_KEY", "TEST_KEY_NEVER_SENT")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-6.1-terra")


def cli(tmp_path, *extra):
    methods = tmp_path / "methods.txt"
    methods.write_text(SECTIONS["Methods"], encoding="utf-8")
    out = tmp_path / "result.json"
    real_paper.main(["--methods-file", str(methods), "--mode", "live", "--schema-version", "0.4",
                     "--paper-id", PAPER_ID, "--primary-source-url", URL, "--out", str(out), *extra])
    return out


def test_cli_v04_strict_output_usage_and_trace(monkeypatch, tmp_path):
    seen = {}
    mock_openai(monkeypatch, json.dumps(FACTS), seen=seen)
    out = cli(tmp_path, "--judge", "--strict-output", "--max-usd", "1.0")
    result = json.loads(out.read_text(encoding="utf-8"))
    assert seen["audit_json_schema"]["additionalProperties"] is False          # strict schema sent to the API
    assert result["audit"]["validation_type"] == "internal_and_external"
    assert result["audit"]["facts"]["paper_id"] == PAPER_ID
    assert result["run_controls"]["strict_output"] is True
    assert result["usage"]["calls"] >= 2 and result["usage"]["cost_usd"] > 0
    assert result["evidence_quality_gate"]["status"] == "passed_checks"
    events = [json.loads(l)["event"] for l in out.with_suffix(".trace.jsonl").read_text().splitlines()]
    assert events[0] == "model_call" and "validation" in events


def test_cli_budget_stops_judge_calls_and_blocks_release(monkeypatch, tmp_path):
    mock_openai(monkeypatch, json.dumps(FACTS), input_tokens=10_000, output_tokens=0)   # $0.01 per audit call
    out = cli(tmp_path, "--judge", "--max-usd", "0.005")
    result = json.loads(out.read_text(encoding="utf-8"))
    assert result["judge_failures"] and all(f["error_type"] == "BudgetExceeded" for f in result["judge_failures"])
    assert result["evidence_quality_gate"]["status"] == "needs_review"
    assert result["evidence_quality_gate"]["can_auto_release"] is False


# --- batch runner with v0.4 gold facts -------------------------------------------------------

@pytest.fixture
def v04_workspace(tmp_path):
    gold_dir, inputs_dir = tmp_path / "gold", tmp_path / "inputs"
    gold_dir.mkdir(); inputs_dir.mkdir()
    gold_facts = dict(FACTS, paper_id="PMID:SYN4")
    rec = {"paper_key": "syn", "pmid": "SYN4", "source": {"url": URL},
           "label_evidence_location": {"threshold_role": "supplement"}, "facts": gold_facts}
    (gold_dir / "syn.json").write_text(json.dumps(rec), encoding="utf-8")
    (inputs_dir / "syn_methods.txt").write_text(SECTIONS["Methods"], encoding="utf-8")
    return dict(gold_dir=gold_dir, inputs_dir=inputs_dir, results_root=tmp_path / "results", schema_version="0.4")


def test_pilot_v04_scores_derived_gold_and_methods_answerable_fields(monkeypatch, v04_workspace):
    mock_openai(monkeypatch, json.dumps(dict(FACTS, paper_id="PMID:SYN4")))
    out = pilot_run.run(["syn"], mode="live", runs=1, fallback=False, judge=False, label="V4",
                        max_usd_per_paper=0.5, **v04_workspace)
    s = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert s["fields_correct_total"] == s["fields_total"] == 10
    assert (s["methods_fields_correct_total"], s["methods_fields_total"]) == (9, 9)   # threshold_role needs the supplement
    assert s["cost_usd_total"] > 0


def test_pilot_batch_cap_skips_remaining_runs(monkeypatch, v04_workspace):
    mock_openai(monkeypatch, json.dumps(dict(FACTS, paper_id="PMID:SYN4")), input_tokens=100_000, output_tokens=0)  # $0.10
    out = pilot_run.run(["syn"], mode="live", runs=3, fallback=False, judge=False, label="CAP",
                        max_usd_total=0.05, **v04_workspace)
    s = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert s["n_results"] == 1
    assert [f["error_type"] for f in s["failures"]] == ["BudgetExceeded", "BudgetExceeded"]
