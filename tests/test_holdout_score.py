"""Scoring follows docs/holdout_preregistration.md §5-§6 (synthetic data; no holdout gold needed)."""
import json

import pytest

from study_audit import holdout_score as hs
from study_audit.pilot_run import LABEL_FIELDS

GOLD = {f: "g" for f in LABEL_FIELDS}


def gold(basis="selected_threshold", main_text=(), stratum="s"):
    return {"labels": {**GOLD, "threshold_decision_basis": basis}, "stratum": stratum,
            "label_evidence_location": {f: ("main_text" if f in main_text else "methods") for f in LABEL_FIELDS}}


def res(wrong=(), basis="selected_threshold", release=True):
    audit = {f: ("x" if f in wrong else "g") for f in LABEL_FIELDS} | {"threshold_decision_basis": basis}
    return {"audit": audit, "evidence_quality_gate": {"can_auto_release": release},
            "usage": {"cost_usd": 0.01, "latency_s_p50": 2.0, "latency_s_max": 5.0}}


def write(d, version, results, retry_of=None, set_name="holdout"):
    d.mkdir(parents=True)
    (d / "run_config.json").write_text(json.dumps({"schema_version": version, "paper_set": set_name, "retry_of": retry_of}))
    for (k, i), r in results.items():
        (d / f"{k}_run{i}.json").write_text(json.dumps(r))


@pytest.fixture
def two_papers(monkeypatch):
    golds = {"0.5": {"p1": gold(), "p2": gold(basis="threshold_free", main_text=("leakage_concern",))},
             "0.4": {"p1": gold(), "p2": gold(main_text=("leakage_concern",))}}
    monkeypatch.setattr(hs, "load_gold", lambda d: golds["0.5" if str(d).endswith("_v05") else "0.4"])
    monkeypatch.setattr(hs.gold_tools, "papers_in", lambda s: [{"paper_key": "p1"}, {"paper_key": "p2"}])


def test_failed_run_counts_every_slot_wrong_and_main_text_is_excluded(two_papers, tmp_path):
    full = {(k, i): res() for k in ("p1", "p2") for i in (1, 2, 3)}
    v5 = {**full}; del v5[("p1", 3)]                                 # one run without output
    write(tmp_path / "v5", "0.5", v5); write(tmp_path / "v4", "0.4", full)
    s = hs.score([tmp_path / "v5"], [tmp_path / "v4"])
    assert s["primary"]["n"] == 3 * 10 + 3 * 9                      # p2: leakage is main_text
    assert s["primary"]["v05_correct"] == 57 - 10 and s["same_ruler"]["v04_correct"] == 57
    assert s["usage"]["v05"]["runs_without_output"] == 1


def test_retry_fills_only_empty_slots(two_papers, tmp_path):
    full = {(k, i): res() for k in ("p1", "p2") for i in (1, 2, 3)}
    v5 = {**full}; del v5[("p1", 3)]
    write(tmp_path / "main", "0.5", v5)
    write(tmp_path / "retry1", "0.5", {("p1", 3): res(), ("p1", 1): res(wrong=LABEL_FIELDS)}, retry_of="main")
    write(tmp_path / "v4", "0.4", full)
    s = hs.score([tmp_path / "main", tmp_path / "retry1"], [tmp_path / "v4"])
    assert s["primary"]["v05_correct"] == s["primary"]["n"]          # original p1 run 1 kept, retry's ignored


def test_dirs_must_match_arm_and_retry_order(two_papers, tmp_path):
    write(tmp_path / "a", "0.4", {}); write(tmp_path / "b", "0.4", {})
    with pytest.raises(SystemExit, match="expected v0.5"):
        hs.score([tmp_path / "a"], [tmp_path / "b"])
    write(tmp_path / "c", "0.5", {}); write(tmp_path / "d", "0.5", {}, retry_of="other")
    with pytest.raises(SystemExit, match="original run first"):
        hs.score([tmp_path / "c", tmp_path / "d"], [tmp_path / "b"])


def test_rule1_margin_is_more_than_two_points(two_papers, tmp_path):
    full = {(k, i): res() for k in ("p1", "p2") for i in (1, 2, 3)}
    worse = {**full, ("p1", 1): res(wrong=("leakage_concern", "validation_type"))}   # 2/57 = 3.5 pp below
    write(tmp_path / "v5", "0.5", worse); write(tmp_path / "v4", "0.4", full)
    d = hs.score([tmp_path / "v5"], [tmp_path / "v4"])["decision"]
    assert d["rule1_more_than_2pp_below"] and d["outcome"] == "keep v0.4"


def test_rule1_one_slot_below_is_not_triggered(two_papers, tmp_path):
    full = {(k, i): res() for k in ("p1", "p2") for i in (1, 2, 3)}
    write(tmp_path / "v5", "0.5", {**full, ("p1", 1): res(wrong=("leakage_concern",))})   # 1/57 = 1.75 pp
    write(tmp_path / "v4", "0.4", full)
    assert hs.score([tmp_path / "v5"], [tmp_path / "v4"])["decision"]["outcome"] == "launch v0.5"


def test_rule2_counts_selected_threshold_papers_hidden_in_two_of_three_runs():
    g5 = {"a": gold(), "b": gold(), "c": gold(basis="threshold_free")}
    runs = {"a": [res(basis="argmax"), res(basis="threshold_free"), res()],          # 2 of 3 -> flipped
            "b": [res(basis="threshold_free"), res(), None],                         # 1 of 3 (failed run not a hit)
            "c": [res(basis="threshold_free")] * 3}                                  # gold not selected_threshold
    flips = {f["paper"]: f["flipped"] for f in hs.hidden_threshold_papers(runs, g5)}
    assert flips == {"a": True, "b": False}


def test_gate_metrics():
    g = {"a": gold()}
    runs = {"a": [res(), res(wrong=("leakage_concern",), release=True), res(wrong=("leakage_concern",), release=False)]}
    m = hs.gate(runs, g)
    assert (m["released"], m["released_all_correct"], m["runs_with_error"], m["errors_held_back"]) == (2, 1, 2, 1)


def test_sign_test_and_bootstrap_are_deterministic():
    assert hs.sign_test([1, 1, 1, 1, 1, 0, -1]) == {"better": 5, "worse": 1, "ties": 1, "p_two_sided": pytest.approx(0.21875)}
    per_a = {k: (8 + i % 3, 10) for i, k in enumerate("abcdefghij")}
    per_b = {k: (8, 10) for k in per_a}
    assert hs.bootstrap(per_a) == hs.bootstrap(per_a)
    lo, hi = hs.bootstrap(per_a, per_b)
    assert lo <= 0.09 <= hi


def test_stability_needs_all_three_runs():
    runs = {"a": [res(), res(), res(wrong=("leakage_concern",))], "b": [res(), None, res()]}
    assert hs.stability(runs) == {"stable": 9, "compared": 10}
