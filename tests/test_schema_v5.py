"""v0.5 (D1: multiclass argmax). v0.4 behaviour must be unchanged; v0.5 only adds the argmax kind."""
import json
import hashlib
from pathlib import Path

import pytest
from pydantic import ValidationError

from study_audit import audit, gold_tools, pilot_run
from study_audit.schema_v4 import AuditFactsV4, derive_audit as derive_v4
from study_audit.schema_v5 import AuditFactsV5, DecisionBasis, derive_audit as derive_v5

ROOT = Path(__file__).resolve().parents[1]
FROZEN = {"src/study_audit/schema_v4.py": "7ad0db0726ca0a1e", "references/audit-rubric-v04.md": "f775701f17508849"}


def q(t, s="Methods"):
    return {"section": s, "quote": t}


def base(**over):
    f = {
        "paper_id": "PMID:1", "audit_schema_version": "0.5", "source_scope": "full_text_methods",
        "no_model_performance_evaluation": False,
        "cohorts": [{"name": "train", "role": "training", "evidence": [q("train")]},
                    {"name": "test", "role": "final_performance_evaluation", "source_relation": "same_source_as_development",
                     "separation_level": "patient_level", "evidence": [q("test")]}],
        "development_tuning_quote": None, "development_tuning_method": None, "external_not_performed_quote": None,
        "evaluation_is_threshold_free": False, "threshold_analyses": [],
        "leakage_concern": "no_concern_identified", "leakage_procedure_summary": None, "leakage_quotes": [],
        "leakage_reporting_gaps": [], "leakage_uncertainties": "-", "external_independence_limitations": "-",
        "assessment_note": "-",
    }
    f.update(over)
    return f


def argmax(**over):
    a = {"kind": "argmax", "analysis": "5-class top-1 accuracy", "supports_primary_results": True,
         "criterion_quote": None, "selection_data": "unstated", "selection_data_quote": None,
         "stated_purpose": "unstated", "stated_purpose_quote": None, "evidence": [q("five classes")]}
    a.update(over)
    return a


def selected(**over):
    a = {"kind": "selected_threshold", "analysis": "binary at 99% specificity", "supports_primary_results": True,
         "criterion_quote": q("set to 99% specificity"), "selection_data": "development_data",
         "selection_data_quote": q("on the validation split"), "stated_purpose": "intended_use",
         "stated_purpose_quote": q("for screening"), "evidence": [q("sensitivity at 99% specificity")]}
    a.update(over)
    return a


THR = ("threshold_selection_status", "threshold_selection_data_source", "threshold_role")


def labels(rec):
    return tuple(getattr(rec, f).value for f in THR)


def test_frozen_v04_files_are_unchanged():
    for path, prefix in FROZEN.items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest().startswith(prefix), path


def test_v04_prompt_has_no_v05_text():
    p4 = audit.build_prompt("PMID:1", {"Methods": "x"}, schema_version="0.4").split("JSON output schema")[0]
    p5 = audit.build_prompt("PMID:1", {"Methods": "x"}, schema_version="0.5").split("JSON output schema")[0]
    assert "argmax" not in p4 and "kind=argmax" in p5 and "rubric v0.5" in p5


def test_argmax_only_is_not_applicable_not_insufficient():
    rec = derive_v5(AuditFactsV5.model_validate(base(threshold_analyses=[argmax()])))
    assert labels(rec) == ("not_applicable", "not_applicable", "not_applicable")
    assert rec.threshold_decision_basis == DecisionBasis.ARGMAX and rec.threshold_analyses == []


def test_argmax_rejects_selection_facts():
    for bad in ({"criterion_quote": q("cut-off 0.5")}, {"selection_data": "final_test_data", "selection_data_quote": q("on test")},
                {"stated_purpose": "comparison", "stated_purpose_quote": q("to compare")}):
        with pytest.raises(ValidationError, match="argmax decision has no selection"):
            AuditFactsV5.model_validate(base(threshold_analyses=[argmax(**bad)]))


def test_mixed_paper_uses_the_selected_threshold_as_primary():
    rec = derive_v5(AuditFactsV5.model_validate(base(threshold_analyses=[argmax(), selected()])))
    assert labels(rec) == ("reported", "development_data", "deployable_rule")
    assert rec.threshold_decision_basis == DecisionBasis.SELECTED_THRESHOLD
    assert [a.analysis for a in rec.threshold_analyses] == ["binary at 99% specificity"]


def test_basis_for_threshold_free_and_not_reported():
    free = derive_v5(AuditFactsV5.model_validate(base(evaluation_is_threshold_free=True)))
    assert free.threshold_decision_basis == DecisionBasis.THRESHOLD_FREE and labels(free)[0] == "not_applicable"
    none = derive_v5(AuditFactsV5.model_validate(base()))
    assert none.threshold_decision_basis == DecisionBasis.NOT_REPORTED and labels(none)[0] == "not_reported_in_accessible_text"
    with pytest.raises(ValidationError, match="threshold-free"):
        AuditFactsV5.model_validate(base(evaluation_is_threshold_free=True, threshold_analyses=[argmax()]))


def test_v05_equals_v04_when_there_is_no_argmax():
    f5 = base(threshold_analyses=[selected(), selected(kind="selected_threshold", analysis="second", supports_primary_results=False,
                                                       selection_data="final_test_data", stated_purpose="unstated",
                                                       stated_purpose_quote=None)])
    f4 = json.loads(json.dumps(f5))
    f4["audit_schema_version"] = "0.4"
    for a in f4["threshold_analyses"]:
        a.pop("kind")
    r4 = derive_v4(AuditFactsV4.model_validate(f4)).model_dump(mode="json", exclude={"facts", "audit_schema_version"})
    r5 = derive_v5(AuditFactsV5.model_validate(f5)).model_dump(mode="json", exclude={"facts", "audit_schema_version",
                                                                                   "threshold_decision_basis"})
    assert r4 == r5


def test_parse_and_check_v05_derives_from_facts():
    sections = {"Methods": "train test five classes"}
    raw = json.dumps(base(threshold_analyses=[argmax()]))
    rec = audit.parse_and_check(raw, "PMID:1", sections, schema_version="0.5")
    assert rec.audit_schema_version == "0.5" and rec.threshold_decision_basis == DecisionBasis.ARGMAX


def test_pilot_gold_v05_keeps_every_v04_label():
    g4, g5 = pilot_run.load_gold(pilot_run.GOLD_DIRS["0.4"]), pilot_run.load_gold(pilot_run.GOLD_DIRS["0.5"])
    assert set(g4) == set(g5)
    for k in g4:
        assert {f: g5[k]["labels"][f] for f in pilot_run.LABEL_FIELDS} == g4[k]["labels"], k
    assert g5["esteva2017"]["labels"]["threshold_decision_basis"] == "argmax"
    assert g5["gulshan2016"]["labels"]["threshold_decision_basis"] == "selected_threshold"


def test_discovery_gold_v05_changes_only_the_argmax_papers():
    g4 = {k: v for k, v in pilot_run.load_gold(gold_tools.gold_dir("discovery", "0.4")).items()}
    g5 = {k: v for k, v in pilot_run.load_gold(gold_tools.gold_dir("discovery", "0.5")).items()}
    changed = {k for k in g4 if {f: g5[k]["labels"][f] for f in pilot_run.LABEL_FIELDS} != g4[k]["labels"]}
    # c078, c072 and (batch 2) c061: argmax-only, not_reported -> not_applicable.
    # c040, c042: segmentation Dice/HD is threshold-free in v0.5 gold only (owner decision 3, 2026-12-03; rubric D5)
    # Every other paper, including all binary classifiers, keeps its v0.4 labels.
    assert changed == {"d_leakage_positive_34749641", "d_nlp_omics_38972881", "d_multiclass_argmax_39590742",
                       "d_segmentation_38373289", "d_segmentation_39382818"}
    assert g5["d_multiclass_argmax_38887841"]["labels"]["threshold_decision_basis"] == "selected_threshold"   # c022 mixed
    for k in ("d_segmentation_38373289", "d_segmentation_39382818"):   # D5
        assert g5[k]["labels"]["threshold_decision_basis"] == "threshold_free", k
        assert g4[k]["labels"]["threshold_selection_status"] == "not_reported_in_accessible_text", k   # v0.4 gold frozen


def test_holdout_run_still_refuses_v05(monkeypatch):
    # Runs: v0.5 is allowed on the holdout only after step 3 of docs/holdout_preregistration.md §9.
    with pytest.raises(SystemExit, match="frozen v0.4"):
        pilot_run.main(["run", "--set", "holdout", "--schema-version", "0.5", "--mode", "preview"])


def test_holdout_gold_accepts_only_frozen_versions():
    # Gold: the registered plan scores v0.5 (primary) and v0.4 (comparison), so both gold sets are written.
    assert gold_tools.HOLDOUT_GOLD_VERSIONS == ("0.4", "0.5")


def test_d4_threshold_free_definition_names_all_threshold_metrics():
    p5 = audit.build_prompt("PMID:1", {"Methods": "x"}, schema_version="0.5")
    head5, schema5 = p5.split("JSON output schema", 1)
    head4 = audit.build_prompt("PMID:1", {"Methods": "x"}, schema_version="0.4").split("JSON output schema")[0]
    for term in ("C-index", "Brier", "time-dependent AUC", "decision curves", "risk groups"):
        assert term in head5, term
        assert term not in head4, term
    desc = AuditFactsV5.model_json_schema()["properties"]["evaluation_is_threshold_free"]["description"]
    assert "C-index" in desc and "risk groups" in desc
    assert "C-index" not in AuditFactsV4.model_json_schema()["properties"]["evaluation_is_threshold_free"]["description"]


def test_d4_changes_no_derivation():
    rec = derive_v5(AuditFactsV5.model_validate(base(evaluation_is_threshold_free=True)))
    assert labels(rec) == ("not_applicable",) * 3 and rec.threshold_decision_basis == DecisionBasis.THRESHOLD_FREE


def test_d5_segmentation_wording_in_prompt_and_schema_only_for_v05():
    from study_audit.schema_v5 import D5_EXAMPLES, D5_SEGMENTATION
    head5 = audit.build_prompt("PMID:1", {"Methods": "x"}, schema_version="0.5").split("JSON output schema")[0]
    head4 = audit.build_prompt("PMID:1", {"Methods": "x"}, schema_version="0.4").split("JSON output schema")[0]
    desc5 = AuditFactsV5.model_json_schema()["properties"]["evaluation_is_threshold_free"]["description"]
    desc4 = AuditFactsV4.model_json_schema()["properties"]["evaluation_is_threshold_free"]["description"]
    # same wording in both places the model reads
    assert D5_SEGMENTATION in head5 and D5_SEGMENTATION in desc5 and D5_EXAMPLES in head5
    # the reason, the tuned-cut-off counterexample and the classifier boundary are all stated
    assert "Dice itself depends on how the mask was made" in D5_SEGMENTATION
    assert "any classifier (binary or multiclass) is not covered" in D5_SEGMENTATION
    assert "tuned to 0.35 on the validation set" in D5_EXAMPLES
    # D5 follows the complete threshold-free sentence instead of splitting it
    assert head5.index("leave threshold_analyses empty.") < head5.index("Segmentation (D5)")
    # v0.4 stays frozen
    for text in (head4, desc4):
        assert "D5" not in text and "Dice" not in text
