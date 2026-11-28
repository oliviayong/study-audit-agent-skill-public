"""Pilot gold labels (gold/pilot_v03) must obey the rubric v0.3 rules implemented in schema_v3."""
import json
from pathlib import Path

import pytest

from study_audit.schema import DataIndependence, EvidenceStatus, LeakageConcern, ValidationType
from study_audit.schema_v3 import (
    EvaluationCohort, QuoteRef, ThresholdDataSourceV3, ThresholdRole, _threshold_rules,
)

ROOT = Path(__file__).resolve().parents[1]
GOLD_DIR = ROOT / "gold" / "pilot_v03"
FILES = sorted(GOLD_DIR.glob("*.json"))
EXPECTED = {"gulshan2016", "weng2017", "esteva2017", "zech2018", "rajkomar2018"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def cohorts_of(gold):
    placeholder = [QuoteRef(section="gold", quote="see evidence")]
    return [EvaluationCohort(evidence=placeholder, **c) for c in gold["cohorts"]]


def test_all_five_pilot_papers_present_and_dev_only():
    assert {p.stem for p in FILES} == EXPECTED
    for p in FILES:
        g = load(p)
        assert g["split"] == "development_pilot" and g["rubric_version"] == "0.3-draft"


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_label_values_are_valid_enums(path):
    lab = load(path)["labels"]
    ValidationType(lab["validation_type"])
    for f in ("development_tuning_status", "internal_validation_status",
              "external_validation_status", "threshold_selection_status"):
        EvidenceStatus(lab[f])
    DataIndependence(lab["external_data_independence"])
    LeakageConcern(lab["leakage_concern"])
    ThresholdDataSourceV3(lab["threshold_selection_data_source"])
    ThresholdRole(lab["threshold_role"])


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_summary_labels_agree_with_cohorts(path):
    g = load(path)
    lab, cohorts = g["labels"], cohorts_of(g)
    internal = lab["validation_type"] in ("internal_validation", "internal_and_external")
    external = lab["validation_type"] in ("external_validation", "internal_and_external")
    assert internal == (lab["internal_validation_status"] == "reported") == any(c.is_internal_evaluation for c in cohorts)
    assert external == (lab["external_validation_status"] == "reported") == any(c.is_external_evaluation for c in cohorts)
    if any(c.role.value == "development_tuning" for c in cohorts):
        assert lab["development_tuning_status"] == "reported"


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_independence_rules(path):
    lab = load(path)["labels"]
    if lab["external_validation_status"] != "reported":
        assert lab["external_data_independence"] == "not_applicable"
        assert lab["external_independence_scope"] == "not_applicable"
    if lab["external_data_independence"] == "independent":
        assert lab["external_independence_scope"] not in ("not_established", "not_applicable")


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_threshold_rules_and_primary_analysis(path):
    g = load(path)
    lab = g["labels"]
    _threshold_rules("gold summary", EvidenceStatus(lab["threshold_selection_status"]),
                     ThresholdDataSourceV3(lab["threshold_selection_data_source"]), ThresholdRole(lab["threshold_role"]))
    analyses = g["threshold_analyses"]
    for a in analyses:
        _threshold_rules(a["analysis"], EvidenceStatus(a["status"]),
                         ThresholdDataSourceV3(a["data_source"]), ThresholdRole(a["role"]))
    if analyses:
        primary = [a for a in analyses if a["is_primary"]]
        assert len(primary) == 1
        p = primary[0]
        assert (p["status"], p["data_source"], p["role"]) == (
            lab["threshold_selection_status"], lab["threshold_selection_data_source"], lab["threshold_role"])


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_paraphrased_evidence_only_for_non_redistributable_sources(path):
    g = load(path)
    if not g["source"]["quotes_redistributable"]:
        assert all(e["verbatim"] is False for e in g["evidence"])
