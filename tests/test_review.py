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


def test_discovery_packet_is_unchanged_since_its_review():
    """The 2026-12-03 discovery review must stay reproducible: same rules, schema and rubric text."""
    import hashlib
    text = review.build_packet({"paper_key": "d_x", "title": "T", "pmcid": "PMC1"}, "PAPER TEXT")
    assert hashlib.sha256(text.encode()).hexdigest()[:16] == "e42b60f5c23704bd"


def test_holdout_packet_uses_the_frozen_v05_rulebook_and_stays_blind():
    from study_audit.schema_v5 import AuditFactsV5, D5_SEGMENTATION
    h = {"paper_key": "h_x", "title": "T", "pmcid": "PMC1", "set": "holdout"}
    text = review.build_packet(h, "## [METHODS] Methods\n\nPAPER BODY", "holdout")
    assert review.RUBRIC_V05.read_text() in text                      # the whole frozen v0.5 rubric
    assert "Rubric v0.4" not in text and "Rubric v0.5, frozen" in text
    assert json.dumps(AuditFactsV5.model_json_schema(), indent=1) in text   # the schema the model gets, untouched
    assert json.dumps(D5_SEGMENTATION)[1:-1] in text                  # D5 reaches the annotator
    assert "PAPER BODY" in text and "h_x" in text
    g = gold()                                                        # no gold, notes or model output
    assert g["annotation"]["notes"][:60] not in text and g["facts"]["leakage_procedure_summary"] not in text


def test_markdown_autolinks_in_quotes_are_unwrapped_and_nothing_else():
    reply = {"facts": {"cohorts": [{"evidence": [{"section": "Methods > Data", "quote":
             "from the TCGA database ([https://portal.gdc.cancer.gov](https://portal.gdc.cancer.gov)), which"}]}],
             "assessment_note": "see [https://x.org](https://x.org)"}}
    out = review.parse_other("```json\n" + json.dumps(reply) + "\n```")
    assert out["facts"]["cohorts"][0]["evidence"][0]["quote"] == "from the TCGA database (https://portal.gdc.cancer.gov), which"
    assert out["facts"]["assessment_note"] == "see [https://x.org](https://x.org)"     # only quotes are touched
    # a link whose text differs from its target is not an autolink: left alone, so the verbatim check still fails
    other = {"quote": "see [the portal](https://portal.gdc.cancer.gov)"}
    assert review.unwrap_autolinks(other) == other

