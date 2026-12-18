"""holdout2: the run guard and the registered scoring. Offline, $0: no model call, no holdout2 output read."""
import argparse
from pathlib import Path

import pytest

from study_audit import holdout2_score as hs
from study_audit import pilot_run


def args(**kw):
    base = dict(set="holdout2", schema_version="0.6", papers="", mode="live", runs=3, fallback=False,
                no_judge=False, strict_output=False, timeout=120.0, retry_of=None)
    base.update(kw)
    return argparse.Namespace(**base)


def test_only_the_frozen_arms_and_all_papers(tmp_path):
    with pytest.raises(SystemExit, match="frozen arms"):
        pilot_run.holdout_guard(args(schema_version="0.4"), tmp_path)
    with pytest.raises(SystemExit, match="--papers"):
        pilot_run.holdout_guard(args(papers="h2_x"), tmp_path)


def test_live_run_needs_final_gold(tmp_path, monkeypatch):
    monkeypatch.setattr(pilot_run.gold_tools, "check_set", lambda *a, **k: {"ok": False, "papers": {}, "missing_files": [],
                                                                          "unexpected_files": [], "set": "holdout2"})
    monkeypatch.setattr(pilot_run.gold_tools, "_print_report", lambda rep: None)
    with pytest.raises(SystemExit, match="--require-final"):
        pilot_run.holdout_guard(args(), tmp_path)


def test_live_run_needs_registered_settings_model_clean_tree_and_no_repeat(tmp_path, monkeypatch):
    monkeypatch.setattr(pilot_run.gold_tools, "check_set", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(pilot_run, "_freeze_tests_pass", lambda: None)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("OPENAI_MODEL", "gpt-6.1-terra")
    with pytest.raises(SystemExit, match="registered plan"):
        pilot_run.holdout_guard(args(runs=1), tmp_path)
    monkeypatch.setattr(pilot_run, "_git", lambda *a: " M x.py" if a[0] == "status" else "abc\n")
    with pytest.raises(SystemExit, match="commit every change"):
        pilot_run.holdout_guard(args(), tmp_path)
    monkeypatch.setattr(pilot_run, "_git", lambda *a: "" if a[0] == "status" else "abc\n")
    monkeypatch.setenv("OPENAI_MODEL", "other-model")
    with pytest.raises(SystemExit, match="model must be"):
        pilot_run.holdout_guard(args(), tmp_path)
    monkeypatch.setenv("OPENAI_MODEL", "gpt-6.1-terra")
    assert pilot_run.holdout_guard(args(), tmp_path)["git_commit"] == "abc"
    (tmp_path / "first").mkdir()
    (tmp_path / "first" / "run_config.json").write_text("{}")
    with pytest.raises(SystemExit, match="never repeated"):
        pilot_run.holdout_guard(args(), tmp_path)


def test_freeze_tests_pass_at_this_commit():
    pilot_run._freeze_tests_pass()


def _run(**labels):
    return {"audit": labels}


def test_decision_rules():
    gold = {"p1": {"stratum": "leakage_positive", "labels": {"threshold_decision_basis": "selected_threshold",
                                                            "leakage_concern": "potential_concern"},
                   "label_evidence_location": {"leakage_concern": "methods"}},
            "p2": {"stratum": "survival", "labels": {"threshold_decision_basis": "selected_threshold",
                                                    "leakage_concern": "no_concern_identified"},
                   "label_evidence_location": {"leakage_concern": "main_text"}}}
    hidden = {k: [_run(threshold_decision_basis="argmax", leakage_concern="no_concern_identified")] * 3 for k in gold}
    shown = {k: [_run(threshold_decision_basis="selected_threshold", leakage_concern="potential_concern")] * 3 for k in gold}
    assert sum(x["flipped"] for x in hs.hidden_threshold(hidden, gold)) == 2
    assert sum(x["flipped"] for x in hs.hidden_threshold(shown, gold)) == 0
    lk_hidden, lk_shown = hs.leakage(hidden, gold), hs.leakage(shown, gold)
    assert lk_shown["runs_with_concern"] == 3 and lk_hidden["runs_with_concern"] == 0   # rule 3 compares these
    assert lk_hidden["outside_methods_papers"] == 1 and lk_hidden["outside_no_concern"] == 3


def test_scorer_refuses_runs_of_the_wrong_arm(tmp_path):
    d = tmp_path / "r"
    d.mkdir()
    (d / "run_config.json").write_text('{"schema_version": "0.5", "paper_set": "holdout2"}')
    with pytest.raises(SystemExit, match="expected v0.6"):
        hs.check_dirs([d], "0.6", "holdout2")
