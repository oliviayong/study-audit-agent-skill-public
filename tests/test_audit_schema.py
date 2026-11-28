import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from study_audit.schema import ValidationAudit, ungrounded_quotes

ROOT = Path(__file__).resolve().parents[1]


def example_data():
    return json.loads((ROOT / "examples" / "validation_001.json").read_text())


def test_synthetic_internal_validation_passes():
    audit = ValidationAudit.model_validate(example_data())
    assert audit.validation_type.value == "internal_validation"
    assert audit.leakage_concern.value == "potential_concern"
    assert audit.external_validation_status.value == "not_reported_in_accessible_text"


def test_quote_grounding_in_supplied_methods():
    audit = ValidationAudit.model_validate(example_data())
    methods = (
        "We collected gene expression data from 200 patients. "
        "Features were selected using the entire dataset. "
        "We then randomly split patients into 80% training and 20% testing sets."
    )
    assert ungrounded_quotes(audit, {"Methods": methods}) == []
    assert len(ungrounded_quotes(audit, {"Methods": "No methods excerpt available"})) == 2


def test_explicitly_not_performed_requires_quote():
    data = example_data()
    data["external_validation_status"] = "explicitly_not_performed"
    with pytest.raises(ValidationError, match="Explicit absence"):
        ValidationAudit.model_validate(data)


def test_credible_external_validation_requires_independence_and_quote():
    data = example_data()
    data["validation_type"] = "external_validation"
    data["internal_method"] = None
    data["external_validation_status"] = "reported"
    # Merely calling data 'external' does not establish independence.
    with pytest.raises(ValidationError, match="data independence"):
        ValidationAudit.model_validate(data)
    data["external_data_independence"] = "independent"
    with pytest.raises(ValidationError, match="supporting quotation"):
        ValidationAudit.model_validate(data)


def test_unavailable_article_cannot_claim_methods():
    data = example_data()
    data["source_scope"] = "unavailable"
    with pytest.raises(ValidationError, match="Unavailable article"):
        ValidationAudit.model_validate(data)


def test_uncertainty_does_not_mean_explicit_absence():
    data = example_data()
    data["external_validation_status"] = "insufficient_evidence"
    audit = ValidationAudit.model_validate(data)
    assert audit.external_validation_status.value != "explicitly_not_performed"


def test_extra_unexpected_field_is_rejected():
    data = example_data()
    data["overall_quality_score"] = 95
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        ValidationAudit.model_validate(data)


def test_invalid_enum_is_rejected():
    data = example_data()
    data["leakage_concern"] = "definitely_safe"
    with pytest.raises(ValidationError):
        ValidationAudit.model_validate(data)


def test_confirmed_external_validation_with_independent_cohort_passes():
    data = example_data()
    data.update({
        "validation_type": "external_validation",
        "internal_method": None,
        "external_validation_status": "reported",
        "external_data_independence": "independent",
        "leakage_concern": "no_concern_identified",
        "evidence": [{
            "section": "Methods",
            "quote": "The locked model was evaluated in an independently collected Hospital B cohort.",
            "supports": "external_validation",
        }],
    })
    assert ValidationAudit.model_validate(data).validation_type.value == "external_validation"


def test_explicit_no_external_validation_with_quote_passes():
    data = example_data()
    data["validation_type"] = "unclear"
    data["internal_method"] = None
    data["external_validation_status"] = "explicitly_not_performed"
    data["leakage_concern"] = "not_assessable"
    data["evidence"] = [{
        "section": "Limitations",
        "quote": "No external validation was performed in this study.",
        "supports": "external_validation",
    }]
    assert ValidationAudit.model_validate(data).external_validation_status.value == "explicitly_not_performed"


def test_unavailable_article_allows_conservative_output():
    data = {
        "paper_id": "SYNTHETIC-NO-FULLTEXT",
        "source_scope": "unavailable",
        "validation_type": "unclear",
        "internal_method": None,
        "external_validation_status": "not_accessible",
        "external_data_independence": "unclear",
        "leakage_concern": "not_assessable",
        "evidence": [],
        "assessment_note": "No abstract or full text is available for appraisal.",
    }
    assert ValidationAudit.model_validate(data).evidence == []
