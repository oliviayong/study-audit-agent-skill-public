"""Schema v0.3 rules (rubric v0.3, pilot decisions A1–A4, C1–C2). No network or LLM calls."""
import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from study_audit.schema_v2 import ValidationAuditV2
from study_audit.schema_v3 import ValidationAuditV3, ungrounded_quotes_v3

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "examples" / "v03_synthetic_audit.json").read_text(encoding="utf-8"))
METHODS = json.loads((ROOT / "examples" / "v03_synthetic_methods.json").read_text(encoding="utf-8"))


def audit(**changes):
    data = copy.deepcopy(BASE)
    data.update(changes)
    return data


def cohort(name):
    return next(c for c in BASE["cohorts"] if c["name"] == name)


def no_threshold(data, status="not_applicable"):
    """Make the audit threshold-free (C2) and drop threshold evidence and records."""
    data.update(threshold_selection_status=status, threshold_selection_method=None,
                threshold_selection_data_source="not_applicable", threshold_role="not_applicable",
                threshold_analyses=[])
    data["evidence"] = [e for e in data["evidence"] if e["supports"] != "threshold_selection"]
    return data


# --- base example and versioning ---------------------------------------------------------

def test_synthetic_v03_example_is_valid_and_grounded():
    a = ValidationAuditV3.model_validate(BASE)
    assert a.validation_type.value == "internal_and_external"
    assert ungrounded_quotes_v3(a, METHODS) == []


def test_v02_example_still_validates_under_v02():
    v02 = json.loads((ROOT / "examples" / "v02_synthetic_audit.json").read_text(encoding="utf-8"))
    assert ValidationAuditV2.model_validate(v02).audit_schema_version == "0.2"
    with pytest.raises(ValidationError):
        ValidationAuditV3.model_validate(v02)


# --- R1: per-cohort classification and the same-source held-out rule (A1) -------------------

def test_same_source_heldout_is_internal_not_external():
    # Calling the same-source "clinical validation" set external, with no different-source cohort.
    data = audit(validation_type="external_validation", internal_method=None,
                 internal_validation_status="not_reported_in_accessible_text",
                 cohorts=[c for c in BASE["cohorts"] if c["name"] != "second clinical validation set"])
    with pytest.raises(ValidationError, match="R1"):
        ValidationAuditV3.model_validate(data)


def test_tuning_split_alone_cannot_support_internal_validation():
    data = audit(cohorts=[cohort("training (80%)"), cohort("tuning (20%)"), cohort("second clinical validation set")])
    with pytest.raises(ValidationError, match="same-source final-evaluation cohort"):
        ValidationAuditV3.model_validate(data)


def test_documented_temporal_separation_counts_as_external():
    later = copy.deepcopy(cohort("first clinical validation set"))
    later.update(name="later cohort", separation_level="temporal")
    data = audit(validation_type="external_validation", internal_method=None,
                 internal_validation_status="not_reported_in_accessible_text",
                 cohorts=[cohort("training (80%)"), cohort("tuning (20%)"), later])
    data["evidence"] = [e for e in data["evidence"] if e["supports"] != "internal_method"]
    assert ValidationAuditV3.model_validate(data).external_validation_status.value == "reported"


def test_external_reported_requires_external_cohort():
    data = audit(cohorts=[c for c in BASE["cohorts"] if c["name"] != "second clinical validation set"])
    with pytest.raises(ValidationError, match="different-source"):
        ValidationAuditV3.model_validate(data)


def test_tuning_cohort_requires_relation_fields():
    data = audit()
    del data["cohorts"][1]["source_relation"]
    with pytest.raises(ValidationError, match="source_relation and separation_level are required"):
        ValidationAuditV3.model_validate(data)


def test_tuning_cohort_requires_reported_tuning_status():
    data = audit(development_tuning_status="not_reported_in_accessible_text", development_tuning_method=None)
    data["evidence"] = [e for e in data["evidence"] if e["supports"] != "development_tuning"]
    with pytest.raises(ValidationError, match="development_tuning cohort"):
        ValidationAuditV3.model_validate(data)


# --- §5 thresholds: R4a/R4b, C2, A4 ---------------------------------------------------------

def test_predefined_external_standard_is_accepted():
    data = audit(threshold_selection_data_source="predefined_external_standard")
    data["threshold_analyses"][0]["data_source"] = "predefined_external_standard"
    assert ValidationAuditV3.model_validate(data).threshold_selection_data_source.value == "predefined_external_standard"


def test_inferred_threshold_procedure_stays_unclear():
    # A2: thresholds used but procedure not stated -> insufficient_evidence; a specific source is not allowed.
    data = audit(threshold_selection_status="insufficient_evidence", threshold_selection_method=None,
                 threshold_selection_data_source="final_validation_data", threshold_role="comparison_operating_point",
                 threshold_analyses=[])
    data["evidence"] = [e for e in data["evidence"] if e["supports"] != "threshold_selection"]
    with pytest.raises(ValidationError, match="requires status 'reported'"):
        ValidationAuditV3.model_validate(data)
    data["threshold_selection_data_source"] = "unclear"
    assert ValidationAuditV3.model_validate(data).threshold_role.value == "comparison_operating_point"


def test_threshold_free_evaluation_is_not_applicable():
    # C2: curves swept over all thresholds.
    assert ValidationAuditV3.model_validate(no_threshold(audit())).threshold_selection_status.value == "not_applicable"


def test_threshold_free_evaluation_rejects_a_role():
    data = no_threshold(audit())
    data["threshold_role"] = "comparison_operating_point"
    with pytest.raises(ValidationError, match="threshold_role 'not_applicable' iff"):
        ValidationAuditV3.model_validate(data)


def test_threshold_based_evaluation_requires_a_role():
    data = audit(threshold_role="not_applicable")
    data["threshold_analyses"][0]["role"] = "not_applicable"
    with pytest.raises(ValidationError, match="threshold_role 'not_applicable' iff"):
        ValidationAuditV3.model_validate(data)


def test_exactly_one_primary_threshold_analysis():
    data = audit()
    data["threshold_analyses"][1]["is_primary"] = True
    with pytest.raises(ValidationError, match="exactly one threshold analysis"):
        ValidationAuditV3.model_validate(data)


def test_summary_threshold_fields_must_match_primary_analysis():
    data = audit()
    data["threshold_analyses"][0]["is_primary"] = False
    data["threshold_analyses"][1]["is_primary"] = True  # primary now: final_validation_data / comparison
    with pytest.raises(ValidationError, match="must match the primary"):
        ValidationAuditV3.model_validate(data)


def test_reported_threshold_analysis_requires_quote():
    data = audit()
    data["threshold_analyses"][1]["evidence"] = []
    with pytest.raises(ValidationError, match="requires a quotation"):
        ValidationAuditV3.model_validate(data)


# --- §6 leakage: R3a reporting gaps ---------------------------------------------------------

def test_reporting_gap_recorded_without_raising_concern():
    a = ValidationAuditV3.model_validate(audit())
    assert a.leakage_concern.value == "no_concern_identified" and a.leakage_reporting_gaps


def test_potential_concern_still_requires_procedure_summary():
    data = audit(leakage_concern="potential_concern")
    data["evidence"].append({"section": "Methods", "quote": "Pixel intensities were normalized per image.",
                             "supports": "leakage_concern"})
    with pytest.raises(ValidationError, match="precise description"):
        ValidationAuditV3.model_validate(data)


# --- quote grounding covers cohort and threshold-analysis quotes ------------------------------

def test_ungrounded_cohort_quote_is_detected():
    data = audit()
    data["cohorts"][3]["evidence"][0]["quote"] = "An invented sentence about a Country D cohort."
    bad = ungrounded_quotes_v3(ValidationAuditV3.model_validate(data), METHODS)
    assert bad == ["Methods: An invented sentence about a Country D cohort."]


def test_unavailable_source_cannot_carry_records():
    data = no_threshold(audit(), status="not_accessible")
    data.update(source_scope="unavailable", validation_type="unclear", internal_method=None,
                external_validation_status="not_accessible", external_data_independence="not_applicable",
                external_independence_scope="not_applicable", leakage_concern="not_assessable",
                internal_validation_status="not_accessible", development_tuning_status="not_accessible",
                development_tuning_method=None, evidence=[])
    with pytest.raises(ValidationError, match="unavailable text cannot support cohort"):
        ValidationAuditV3.model_validate(data)
    data["cohorts"] = []
    assert ValidationAuditV3.model_validate(data).source_scope.value == "unavailable"
