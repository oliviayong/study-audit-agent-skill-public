"""Batch pilot runner and gold comparison. Synthetic gold/inputs and a mocked model only."""
import copy
import json
from pathlib import Path

import pytest

from study_audit import pilot_run, real_paper

ROOT = Path(__file__).resolve().parents[1]
METHODS = json.loads((ROOT / "examples" / "v03_synthetic_methods.json").read_text(encoding="utf-8"))["Methods"]
AUDIT = json.loads((ROOT / "examples" / "v03_synthetic_audit.json").read_text(encoding="utf-8"))
URL = "https://example.org/synthetic"


@pytest.fixture
def workspace(tmp_path):
    gold_dir, inputs_dir, results_root = tmp_path / "gold", tmp_path / "inputs", tmp_path / "results"
    gold_dir.mkdir(); inputs_dir.mkdir()
    gold = {"paper_key": "syn", "pmid": "SYN1", "source": {"url": URL},
            "labels": {f: AUDIT[f] for f in pilot_run.LABEL_FIELDS},
            "cohorts": [{k: c.get(k) for k in ("name", "role", "source_relation", "separation_level")} for c in AUDIT["cohorts"]],
            "leakage_reporting_gaps": AUDIT["leakage_reporting_gaps"]}
    (gold_dir / "syn.json").write_text(json.dumps(gold), encoding="utf-8")
    (inputs_dir / "syn_methods.txt").write_text(METHODS, encoding="utf-8")
    return gold_dir, inputs_dir, results_root


def mock_model(monkeypatch, audit_json):
    def generator(model, *, instructions, **_):
        if instructions.startswith("Audit ONLY"):
            return lambda prompt: audit_json
        return lambda prompt: json.dumps({"quote_label": "supports", "quote_reason": "ok",
                                          "context_label": "supports", "context_reason": "ok"})
    monkeypatch.setattr(real_paper, "openai_generator", generator)
    monkeypatch.setenv("OPENAI_API_KEY", "TEST_KEY_NEVER_SENT")
    monkeypatch.setenv("OPENAI_MODEL", "synthetic-model")


def kwargs(ws):
    gold_dir, inputs_dir, results_root = ws
    return dict(gold_dir=gold_dir, inputs_dir=inputs_dir, results_root=results_root, schema_version="0.3")


def test_preview_checks_inputs_without_writing_results(workspace):
    assert pilot_run.run(["syn"], mode="preview", runs=1, fallback=False, judge=True, label="p", **kwargs(workspace)) is None
    assert not (workspace[2] / "p").exists()


def test_unknown_paper_key_is_rejected(workspace):
    with pytest.raises(SystemExit, match="Unknown paper keys"):
        pilot_run.run(["nope"], mode="preview", runs=1, fallback=False, judge=True, label="p", **kwargs(workspace))


def test_live_run_with_mock_scores_all_fields(monkeypatch, workspace):
    mock_model(monkeypatch, json.dumps(dict(AUDIT, paper_id="PMID:SYN1")))
    out = pilot_run.run(["syn"], mode="live", runs=2, fallback=False, judge=True, label="L", **kwargs(workspace))
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["n_results"] == 2 and summary["n_failures"] == 0
    assert summary["fields_correct_total"] == summary["fields_total"] == 20
    assert summary["rows"][0]["cohort_counts"]["match"] is True
    assert "Fields correct: **20 / 20**" in (out / "report.md").read_text(encoding="utf-8")
    assert json.loads((out / "run_config.json").read_text())["schema_version"] == "0.3"


def test_existing_results_directory_is_never_reused(monkeypatch, workspace):
    mock_model(monkeypatch, json.dumps(dict(AUDIT, paper_id="PMID:SYN1")))
    pilot_run.run(["syn"], mode="live", runs=1, fallback=False, judge=False, label="L", **kwargs(workspace))
    with pytest.raises(SystemExit, match="Refusing to reuse"):
        pilot_run.run(["syn"], mode="live", runs=1, fallback=False, judge=False, label="L", **kwargs(workspace))


def test_failed_run_is_recorded_and_batch_continues(monkeypatch, workspace):
    mock_model(monkeypatch, "not json at all")
    out = pilot_run.run(["syn"], mode="live", runs=2, fallback=False, judge=False, label="F", **kwargs(workspace))
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["n_results"] == 0 and summary["n_failures"] == 2
    assert summary["failures"][0]["error_type"] == "AuditFailed"


def test_compare_one_reports_mismatch_and_cohort_error():
    gold = {"labels": {f: AUDIT[f] for f in pilot_run.LABEL_FIELDS},
            "cohorts": [{k: c.get(k) for k in ("name", "role", "source_relation", "separation_level")} for c in AUDIT["cohorts"]]}
    wrong = copy.deepcopy(AUDIT)
    wrong["validation_type"] = "external_validation"
    wrong["cohorts"][2]["source_relation"] = "different_source"   # same-source held-out called external
    row = pilot_run.compare_one(gold, {"audit": wrong})
    assert row["mismatches"] == {"validation_type": {"gold": "internal_and_external", "predicted": "external_validation",
                                                    "evidence_location": "methods"}}
    assert row["cohort_counts"]["match"] is False


def test_cohort_match_uses_presence_not_counts():
    gold = {"labels": {f: AUDIT[f] for f in pilot_run.LABEL_FIELDS},
            "cohorts": [{k: c.get(k) for k in ("name", "role", "source_relation", "separation_level")} for c in AUDIT["cohorts"]]}
    split = copy.deepcopy(AUDIT)
    extra = copy.deepcopy(split["cohorts"][2]); extra["name"] = "same-source test, hospital B"
    split["cohorts"].append(extra)                      # two internal cohorts instead of one
    assert pilot_run.compare_one(gold, {"audit": split})["cohort_counts"]["match"] is True
