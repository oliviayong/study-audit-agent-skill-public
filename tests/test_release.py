"""Per-label release (v0.6 gate, docs/changelog_v06.md §G): synthetic runs, no model calls."""
import pytest

from study_audit import release as rl
from study_audit.gold_tools import LABEL_FIELDS

GOLD = {f: "g" for f in LABEL_FIELDS}


def audit(**over):
    return {**GOLD, "threshold_decision_basis": "selected_threshold", **over}


def test_agreed_label_is_released_and_leakage_always_reviewed():
    d = rl.release_labels([audit(), audit(), audit()])
    assert d["validation_type"].status == rl.AUTO and d["validation_type"].label == "g"
    assert d["validation_type"].reasons == []
    leak = d["leakage_concern"]
    assert leak.status == rl.REVIEW and leak.label == "g" and "always reviewed" in leak.reasons[0]


def test_two_of_three_shows_majority_as_tentative_with_every_run():
    d = rl.release_labels([audit(threshold_role="x"), audit(), audit()])["threshold_role"]
    assert d.status == rl.REVIEW and d.label == "g"
    assert d.run_labels == ["x", "g", "g"] and "runs disagree" in d.reasons[0]


def test_three_different_answers_have_no_label():
    d = rl.release_labels([audit(validation_type="a"), audit(validation_type="b"), audit()])["validation_type"]
    assert d.status == rl.REVIEW and d.label is None


def test_missing_run_blocks_release():
    d = rl.release_labels([audit(), None, audit()])["validation_type"]
    assert d.status == rl.REVIEW and d.label == "g" and d.run_labels == ["g", None, "g"]
    assert "only 2 of 3 runs" in d.reasons[0]


def test_wrong_run_count_is_an_error():
    with pytest.raises(ValueError):
        rl.release_labels([audit(), audit()])


def test_judge_issue_does_not_block_release_but_is_attached():
    issues = [[{"case_id": "G01", "field": "threshold_selection", "issue": "citation_needs_revision"}], [],
              [{"case_id": None, "issue": "no_assessable_claim_pairs"}]]
    d = rl.release_labels([audit(), audit(), audit()], gate_issues=issues)
    t = d["threshold_selection_status"]
    assert t.status == rl.AUTO and t.judge_notes == [{"run": 1, **issues[0][0]}]
    assert d["threshold_decision_basis"].judge_notes and d["validation_type"].judge_notes == []


def test_structured_labels_compare_by_value():
    d = rl.release_labels([audit(validation_type={"a": 1, "b": 2}), audit(validation_type={"b": 2, "a": 1}),
                           audit(validation_type={"a": 1, "b": 2})])
    assert d["validation_type"].status == rl.AUTO


def test_score_release_counts_one_slot_per_paper_and_skips_main_text():
    gold = {"p": {"labels": {**GOLD, "threshold_decision_basis": "selected_threshold"},
                  "label_evidence_location": {"external_validation_status": "main_text"}}}
    runs = {"p": [{"audit": audit(validation_type="x")}, {"audit": audit(validation_type="x")},
                  {"audit": audit(validation_type="x", threshold_role="y")}]}
    s = rl.score_release(runs, gold)
    assert s["slots"] == 9                                   # 10 labels minus 1 main-text
    assert s["released"] == 7                                # leakage reviewed, threshold_role disagrees
    assert s["released_correct"] == 6                        # validation_type released but wrong
    assert s["by_field"]["validation_type"] == {"slots": 1, "released": 1, "released_correct": 0}
