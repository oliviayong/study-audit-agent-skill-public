import json

import pytest

from study_audit import gold_tools as g
from study_audit import pilot_run

METHODS = ("Patients from 2010-2015 formed the training set. "
           "Patients treated in 2016 formed the temporal test set.\n"
           "The threshold was fixed at 0.5.")

ASSIGNMENT = [
    {"paper_key": "h_temporal_1", "set": "holdout", "stratum": "temporal", "pmid": "1", "pmcid": "PMC1",
     "title": "T1", "license": "cc by", "split_seed": "1"},
    {"paper_key": "d_temporal_2", "set": "discovery", "stratum": "temporal", "pmid": "2", "pmcid": "PMC2",
     "title": "T2", "license": "", "split_seed": "1"},
]


def q(text, section="Methods"):
    return {"section": section, "quote": text}


def facts(train_quote="Patients from 2010-2015 formed the training set."):
    return {
        "paper_id": "PMID:1", "audit_schema_version": "0.4", "source_scope": "full_text_methods",
        "no_model_performance_evaluation": False,
        "cohorts": [
            {"name": "train", "role": "training", "evidence": [q(train_quote)]},
            {"name": "2016 test", "role": "final_performance_evaluation", "source_relation": "same_source_as_development",
             "separation_level": "temporal", "evidence": [q("Patients treated in 2016 formed the temporal test set.")]},
        ],
        "development_tuning_quote": None, "development_tuning_method": None, "external_not_performed_quote": None,
        "evaluation_is_threshold_free": False, "threshold_analyses": [],
        "leakage_concern": "no_concern_identified", "leakage_procedure_summary": None, "leakage_quotes": [],
        "leakage_reporting_gaps": [], "leakage_uncertainties": "none", "external_independence_limitations": "none",
        "assessment_note": "test",
    }


def filled(status="final", **ann):
    rec = g.template_record(ASSIGNMENT[0])
    rec["facts"] = facts()
    rec["annotation"].update(status=status, annotators=["A"], **ann)
    return rec


def test_template_fills_metadata_and_never_overwrites(tmp_path):
    written = g.write_templates("holdout", out_dir=tmp_path, assignment=ASSIGNMENT)
    assert [p.name for p in written] == ["h_temporal_1.json"]
    rec = json.loads(written[0].read_text())
    assert rec["facts"] is None and rec["annotation"]["written_before_model_output"] is True
    assert rec["source"]["quotes_redistributable"] is True and rec["source"]["url"].endswith("/PMC1/")
    written[0].write_text('{"edited": true}')
    assert g.write_templates("holdout", out_dir=tmp_path, assignment=ASSIGNMENT) == []
    assert json.loads(written[0].read_text()) == {"edited": True}
    d = g.template_record(ASSIGNMENT[1])
    assert d["source"]["quotes_redistributable"] is False and d["annotation"]["written_before_model_output"] is False


def test_check_passes_good_record_and_derives_labels():
    r = g.check_record(filled(), methods_text=METHODS, require_final=True)
    assert r["errors"] == [] and r["quotes"] == 2
    assert r["labels"]["validation_type"] == "external_validation"      # temporal same-source counts as external (R1)


def test_check_catches_non_verbatim_quote_with_whitespace_tolerance():
    rec = filled()
    rec["facts"] = facts(train_quote="Patients from 2010-2015   formed\nthe training set.")   # whitespace only: fine
    assert g.check_record(rec, methods_text=METHODS)["errors"] == []
    rec["facts"] = facts(train_quote="Patients from 2010-2014 formed the training set.")      # changed text
    errs = g.check_record(rec, methods_text=METHODS)["errors"]
    assert any("not found verbatim" in e for e in errs)


def test_check_skips_quote_match_for_paraphrased_licence():
    rec = filled()
    rec["source"]["quotes_redistributable"] = False
    rec["facts"] = facts(train_quote="Paraphrase: training patients were from 2010 to 2015.")
    r = g.check_record(rec, methods_text=METHODS)
    assert r["errors"] == [] and any("paraphrases" in w for w in r["warnings"])


def test_check_rejects_invalid_facts_drafts_and_late_holdout_gold():
    rec = filled()
    rec["facts"]["leakage_concern"] = "potential_concern"          # concern without quotes is invalid in v0.4
    assert any("do not validate" in e for e in g.check_record(rec, methods_text=METHODS)["errors"])
    assert any("not filled" in e for e in g.check_record(g.template_record(ASSIGNMENT[0]), methods_text=METHODS)["errors"])
    assert any("not 'final'" in e for e in g.check_record(filled(status="draft"), methods_text=METHODS, require_final=True)["errors"])
    late = filled(written_before_model_output=False)
    assert any("written before" in e for e in g.check_record(late, methods_text=METHODS)["errors"])


def test_check_set_reports_missing_files(tmp_path):
    (tmp_path / "gold").mkdir()
    (tmp_path / "in").mkdir()
    rep = g.check_set("holdout", directory=tmp_path / "gold", inputs=tmp_path / "in", assignment=ASSIGNMENT)
    assert not rep["ok"] and rep["missing_files"] == ["h_temporal_1"]
    (tmp_path / "gold" / "h_temporal_1.json").write_text(json.dumps(filled()))
    (tmp_path / "in" / "h_temporal_1_methods.txt").write_text(METHODS)
    assert g.check_set("holdout", directory=tmp_path / "gold", inputs=tmp_path / "in", assignment=ASSIGNMENT,
                       require_final=True)["ok"]


def test_holdout_live_run_is_refused_until_gold_is_final(monkeypatch):
    monkeypatch.setattr(g, "papers_in", lambda s, a=None: [ASSIGNMENT[0]])
    monkeypatch.setattr(g, "check_set", lambda *a, **k: {"ok": False, "papers": {}, "missing_files": ["h_temporal_1"],
                                                         "unexpected_files": [], "set": "holdout"})
    called = []
    monkeypatch.setattr(pilot_run, "run", lambda *a, **k: called.append(1))
    with pytest.raises(SystemExit, match="Refusing to run the holdout"):
        pilot_run.main(["run", "--set", "holdout", "--mode", "live"])
    assert called == []


def test_consistency_reports_unstable_fields_without_gold(tmp_path):
    base = {f: "x" for f in pilot_run.LABEL_FIELDS}
    for i, leak in enumerate(["no_concern_identified", "potential_concern", "potential_concern"], 1):
        (tmp_path / f"d_p_run{i}.json").write_text(json.dumps({"audit": {**base, "leakage_concern": leak, "cohorts": []}}))
    s = pilot_run.consistency_dir(tmp_path)
    p = s["papers"]["d_p"]
    assert p["runs"] == 3 and list(p["unstable"]) == ["leakage_concern"]
    assert p["leakage"] == {"no_concern_identified": 1, "potential_concern": 2}
    assert (s["fields_stable"], s["fields_compared"]) == (9, 10)
    assert "d_p" in (tmp_path / "consistency.md").read_text()
