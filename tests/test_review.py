"""Two-AI gold review: the packet is blind, and the comparison uses the same validation and derivation as gold."""
import json
from pathlib import Path

from study_audit import review
from study_audit.gold_tools import gold_dir

KEY = "d_multiclass_argmax_38887841"          # c022: selected threshold + argmax, leakage potential_concern
PAPER = {"paper_key": KEY, "title": "T", "pmcid": "PMC1", "set": "discovery"}


def gold():
    return json.loads((gold_dir("discovery", "0.5") / f"{KEY}.json").read_text())


def methods_dir(tmp_path):
    """Paper text is git-ignored; a stand-in Methods file made of the gold's own quotes."""
    from study_audit.schema_v5 import AuditFactsV5
    d = tmp_path / "inputs"
    d.mkdir()
    quotes = AuditFactsV5.model_validate(gold()["facts"]).all_quotes()
    (d / f"{KEY}_methods.txt").write_text(" ".join(q.quote for q in quotes))
    return d


def test_packet_is_blind_and_carries_rules_schema_and_paper():
    text = review.build_packet(PAPER, "## [METHODS] Methods\n\nPAPER BODY")
    g = gold()
    assert "PAPER BODY" in text and KEY in text
    assert review.RUBRIC.read_text().splitlines()[0] in text
    assert '"kind"' in text and "argmax" in text
    assert "C-index" not in json.dumps(review.packet_schema()["properties"]["evaluation_is_threshold_free"])
    assert g["annotation"]["notes"][:60] not in text
    assert g["facts"]["leakage_procedure_summary"] not in text


def test_identical_facts_agree_and_a_changed_fact_is_one_disagreement(tmp_path):
    g = gold()
    reply = {"paper_key": KEY, "evidence_location": {"validation": "methods", "threshold": "methods", "leakage": "methods"},
             "facts": g["facts"], "notes": "same"}
    (tmp_path / f"{KEY}.json").write_text("Here you go:\n```json\n" + json.dumps(reply) + "\n```")
    rep = review.compare("discovery", tmp_path, "gemini", inputs=methods_dir(tmp_path))
    assert rep["papers"][KEY]["status"] == "compared" and rep["papers"][KEY]["agree"] == 11
    changed = json.loads(json.dumps(reply))
    changed["facts"]["leakage_concern"] = "no_concern_identified"
    changed["facts"]["leakage_quotes"] = []
    changed["facts"]["leakage_procedure_summary"] = None
    (tmp_path / f"{KEY}.json").write_text(json.dumps(changed))
    inputs = tmp_path / "inputs"
    r = review.compare("discovery", tmp_path, "gemini", inputs=inputs)["papers"][KEY]
    assert [d["field"] for d in r["disagreements"]] == ["leakage_concern"]
    assert "Claude" in review.render_report(review.compare("discovery", tmp_path, "gemini", inputs=inputs))


def test_non_verbatim_quote_is_sent_back_not_compared(tmp_path):
    inputs = methods_dir(tmp_path)
    g = gold()
    g["facts"]["leakage_quotes"][0]["quote"] = "All samples were normalised together."     # paraphrase
    reply = {"paper_key": KEY, "evidence_location": {}, "facts": g["facts"], "notes": ""}
    (tmp_path / f"{KEY}.json").write_text(json.dumps(reply))
    r = review.compare("discovery", tmp_path, "gemini", inputs=inputs)["papers"][KEY]
    assert r["status"] == "other_invalid" and any("verbatim" in e for e in r["errors"])


def test_labels_of_drops_argmax_for_v04_labels():
    labels = review.labels_of(gold()["facts"])
    assert labels["threshold_decision_basis"] == "selected_threshold" and labels["threshold_selection_status"] == "reported"
