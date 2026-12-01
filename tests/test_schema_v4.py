"""v0.4: facts in, labels by code. Each test pins one rubric rule to deterministic code. No LLM calls."""
import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from study_audit.schema_v3 import ValidationAuditV3
from study_audit.schema_v4 import (
    AuditFactsV4, SelectionData, StatedPurpose, ThresholdFacts, derive_audit, derive_threshold, pick_primary,
)

ROOT = Path(__file__).resolve().parents[1]
FACTS = json.loads((ROOT / "examples" / "v04_synthetic_facts.json").read_text(encoding="utf-8"))
Q = {"section": "Methods", "quote": "q"}


def facts(**changes):
    data = copy.deepcopy(FACTS)
    data.update(changes)
    return AuditFactsV4.model_validate(data)


def thr(**kw):
    base = dict(analysis="a", supports_primary_results=True, criterion_quote=None, selection_data="unstated",
                selection_data_quote=None, stated_purpose="unstated", stated_purpose_quote=None, evidence=[Q])
    base.update(kw)
    if base["stated_purpose"] != "unstated" and "stated_purpose_quote" not in kw:
        base["stated_purpose_quote"] = Q
    return ThresholdFacts.model_validate(base)


# --- threshold rules ---------------------------------------------------------------------

@pytest.mark.parametrize("kw, expected", [
    # C6: criterion OR data stated -> reported
    (dict(criterion_quote=Q), ("reported", "unclear", "comparison_operating_point")),                       # Rajkomar alert
    (dict(selection_data="development_data", selection_data_quote=Q), ("reported", "development_data", "deployable_rule")),  # Rajkomar F1
    ({}, ("insufficient_evidence", "unclear", "comparison_operating_point")),                               # Weng
    # C4: set on the test data -> comparison point, whatever the stated purpose
    (dict(criterion_quote=Q, selection_data="final_test_data", selection_data_quote=Q, stated_purpose="intended_use"),
     ("reported", "final_validation_data", "comparison_operating_point")),                                  # Zech
    # A5: fixed before test, purpose decides
    (dict(selection_data="development_data", selection_data_quote=Q, stated_purpose="comparison"),
     ("reported", "development_data", "comparison_operating_point")),                                       # Gulshan OP1
    (dict(selection_data="development_data", selection_data_quote=Q, stated_purpose="intended_use"),
     ("reported", "development_data", "deployable_rule")),                                                  # Gulshan OP2
    (dict(selection_data="external_standard", selection_data_quote=Q),
     ("reported", "predefined_external_standard", "deployable_rule")),                                      # R4a
])
def test_derive_threshold(kw, expected):
    status, source, role = derive_threshold(thr(**kw))
    assert (status.value, source.value, role.value) == expected


def test_purpose_requires_its_quote():                                          # A7
    with pytest.raises(ValidationError, match="requires stated_purpose_quote"):
        thr(stated_purpose="comparison", stated_purpose_quote=None)
    with pytest.raises(ValidationError, match="stated_purpose is 'unstated'"):
        thr(stated_purpose_quote=Q)


def test_metric_purpose_does_not_make_the_threshold_a_comparison_point():     # A7 (Rajkomar F1)
    f1 = thr(selection_data="development_data", selection_data_quote=Q)        # purpose unstated
    alert = thr(analysis="alert", criterion_quote=Q, stated_purpose="intended_use")
    assert derive_threshold(f1)[2].value == "deployable_rule"
    assert pick_primary([alert, f1]) is f1


def test_primary_tie_break_prefers_deployable_rule():
    comparison = thr(analysis="first", criterion_quote=Q)
    deployable = thr(analysis="second", selection_data="development_data", selection_data_quote=Q)
    assert pick_primary([comparison, deployable]).analysis == "second"          # A5 / A6


def test_primary_ignores_secondary_analyses_and_falls_back_to_first():
    secondary = thr(analysis="secondary", supports_primary_results=False, selection_data="development_data", selection_data_quote=Q)
    first = thr(analysis="first", criterion_quote=Q)
    second = thr(analysis="second", criterion_quote=Q)
    assert pick_primary([secondary, first, second]).analysis == "first"         # A4


def test_selection_data_requires_its_quote():
    with pytest.raises(ValidationError, match="requires selection_data_quote"):
        thr(selection_data="development_data")


# --- validation rules (R1) -----------------------------------------------------------------

def test_synthetic_facts_derive_expected_labels():
    a = derive_audit(facts())
    assert a.validation_type.value == "internal_and_external"
    assert (a.internal_validation_status.value, a.external_validation_status.value) == ("reported", "reported")
    assert (a.external_data_independence.value, a.external_independence_scope) == ("independent", "site_or_source_level")
    assert [t.is_primary for t in a.threshold_analyses] == [True, False]


def test_derived_record_passes_v03_validators():
    record = derive_audit(facts()).model_dump(mode="json")
    record.pop("facts")
    record["audit_schema_version"] = "0.3"
    ValidationAuditV3.model_validate(record)      # derivation is consistent by construction


def test_same_source_heldout_is_internal_only():
    cohorts = [c for c in FACTS["cohorts"] if c["name"] != "second clinical validation set"]
    a = derive_audit(facts(cohorts=cohorts))
    assert a.validation_type.value == "internal_validation"
    assert (a.external_validation_status.value, a.external_data_independence.value) == ("not_reported_in_accessible_text", "not_applicable")


def test_unclear_cohort_source_gives_insufficient_evidence():
    cohorts = copy.deepcopy([c for c in FACTS["cohorts"] if c["role"] != "final_performance_evaluation"])
    unclear = copy.deepcopy(FACTS["cohorts"][2]); unclear["source_relation"] = "unclear"
    a = derive_audit(facts(cohorts=cohorts + [unclear]))
    assert a.validation_type.value == "unclear"
    assert (a.internal_validation_status.value, a.external_validation_status.value) == ("insufficient_evidence", "insufficient_evidence")
    assert (a.external_data_independence.value, a.external_independence_scope) == ("unclear", "not_established")


def test_explicit_no_external_quote():
    cohorts = [c for c in FACTS["cohorts"] if c["name"] != "second clinical validation set"]
    a = derive_audit(facts(cohorts=cohorts, external_not_performed_quote=Q))
    assert a.external_validation_status.value == "explicitly_not_performed"


def test_external_quote_contradicting_external_cohort_is_rejected():
    with pytest.raises(ValidationError, match="contradicts"):
        facts(external_not_performed_quote=Q)


def test_tuning_method_required_exactly_when_tuning_reported():
    with pytest.raises(ValidationError, match="development_tuning_method is required"):
        facts(development_tuning_method=None)


def test_threshold_free_evaluation():
    a = derive_audit(facts(evaluation_is_threshold_free=True, threshold_analyses=[]))
    assert (a.threshold_selection_status.value, a.threshold_role.value) == ("not_applicable", "not_applicable")   # C2


def test_threshold_free_with_analyses_is_rejected():
    with pytest.raises(ValidationError, match="threshold-free"):
        facts(evaluation_is_threshold_free=True)


def test_leakage_concern_requires_quote_and_summary():
    with pytest.raises(ValidationError, match="leakage concern requires"):
        facts(leakage_concern="potential_concern")


def test_different_source_cohort_cannot_have_unestablished_separation():
    bad = copy.deepcopy(FACTS["cohorts"]); bad[3]["separation_level"] = "not_established"
    with pytest.raises(ValidationError, match="at least at site/source level"):
        facts(cohorts=bad)


# --- gold: pilot facts must derive exactly the adjudicated labels ---------------------------

EXPECTED = {  # adjudication log A1–A7, B1, C1–C6
    "gulshan2016": ("internal_and_external", "reported", "reported", "reported", "independent", "site_or_source_level",
                    "reported", "development_data", "deployable_rule", "no_concern_identified"),
    "weng2017": ("internal_validation", "reported", "reported", "not_reported_in_accessible_text", "not_applicable", "not_applicable",
                 "insufficient_evidence", "unclear", "comparison_operating_point", "no_concern_identified"),
    "esteva2017": ("internal_validation", "not_reported_in_accessible_text", "reported", "not_reported_in_accessible_text",
                   "not_applicable", "not_applicable", "not_applicable", "not_applicable", "not_applicable", "no_concern_identified"),
    "zech2018": ("internal_and_external", "reported", "reported", "reported", "independent", "site_or_source_level",
                 "reported", "final_validation_data", "comparison_operating_point", "no_concern_identified"),
    "rajkomar2018": ("internal_validation", "reported", "reported", "not_reported_in_accessible_text", "not_applicable", "not_applicable",
                     "reported", "development_data", "deployable_rule", "no_concern_identified"),
}
FIELDS = ("validation_type", "development_tuning_status", "internal_validation_status", "external_validation_status",
          "external_data_independence", "external_independence_scope", "threshold_selection_status",
          "threshold_selection_data_source", "threshold_role", "leakage_concern")


@pytest.mark.parametrize("key", sorted(EXPECTED))
def test_pilot_gold_facts_derive_adjudicated_labels(key):
    rec = json.loads((ROOT / "gold" / "pilot_v04" / f"{key}.json").read_text(encoding="utf-8"))
    derived = derive_audit(AuditFactsV4.model_validate(rec["facts"])).model_dump(mode="json")
    assert tuple(derived[f] for f in FIELDS) == EXPECTED[key]


# --- evidence selection for the judge -------------------------------------------------------

def test_cited_quote_is_specific_to_the_cohort_not_a_shared_sentence():
    shared = {"section": "Methods", "quote": "Development images came from site A."}
    own = {"section": "Methods", "quote": "The test set was sampled from site A without overlap."}
    data = copy.deepcopy(FACTS)
    for c in data["cohorts"]:
        c["evidence"] = [shared] + c["evidence"]
    a = derive_audit(AuditFactsV4.model_validate(data))
    cited = {e.supports.value: e.quote for e in a.evidence}
    assert cited["internal_method"] != shared["quote"]
    assert cited["external_validation"] != shared["quote"]


def test_threshold_citation_prefers_the_selection_data_sentence():
    a = derive_audit(facts())
    primary = next(t for t in FACTS["threshold_analyses"] if t["selection_data_quote"])
    cited = [e.quote for e in a.evidence if e.supports.value == "threshold_selection"]
    assert cited == [primary["selection_data_quote"]["quote"]]
