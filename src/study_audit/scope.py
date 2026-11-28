"""Strict paper-boundary control for the Study Audit v0.2.1 prototype.

All source text is manually provided. There is NO retrieval or external-paper search.
The matching identifier and URL are provenance checks on submitted metadata,
NOT proof that a human uploaded the correct source text.
"""
from __future__ import annotations

import json
from pathlib import Path
from collections.abc import Mapping
from .schema import EvidenceStatus, DataIndependence, LeakageConcern

# Exclude narrative literature review/reference content, even from the same document.
_FORBIDDEN = ("references", "bibliography", "literature review", "related work", "cited literature", "abstract")
# Only specific sections with potential methodological evidence are allowed.
_METHOD_SECTIONS = ("supplement", "appendix", "protocol", "experiment", "statistical", "analysis", "model", "algorithm", "preprocess", "training", "validation", "evaluation", "design")
_DATA_SECTIONS = ("data", "dataset", "cohort", "participant", "study population", "sample", "material", "population")
_RESULT_SECTIONS = ("result", "performance")
_DISCUSSION_SECTIONS = ("discussion", "limitation")


def _kind(section: str) -> str:
    name = section.casefold().strip()
    if any(part in name for part in _FORBIDDEN):
        return "forbidden"
    if any(part in name for part in _METHOD_SECTIONS):
        return "methods_related"
    if any(part in name for part in _DATA_SECTIONS):
        return "data_related"
    if any(part in name for part in _RESULT_SECTIONS):
        return "results"
    if any(part in name for part in _DISCUSSION_SECTIONS):
        return "discussion"
    return "other"


def load_same_paper_sections(path: Path, paper_id: str, source_url: str) -> dict[str, str]:
    """Load only explicitly identified same-paper companion sections.

    Input must be a JSON object with matching paper_id, primary_source_url and
    sections mapping. Reject unrelated/unknown chapter types instead of scanning
    arbitrary literature. Supplementary sections belong to the SAME study.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Companion sections input must be an object")
    if data.get("paper_id") != paper_id or data.get("primary_source_url") != source_url:
        raise ValueError("Same-paper provenance mismatch: paper_id and primary_source_url must match")
    sections = data.get("sections")
    if not isinstance(sections, dict) or not sections:
        raise ValueError("Expected nonempty sections mapping")
    result = {}
    for heading, content in sections.items():
        if not isinstance(heading, str) or not heading.strip() or heading.casefold().strip() == "methods":
            raise ValueError("Only named companion sections allowed; Methods comes from --methods-file")
        kind = _kind(heading)
        if kind in ("forbidden", "other"):
            raise ValueError(f"Disallowed companion section: {heading!r}")
        if not isinstance(content, str) or not content.strip():
            raise ValueError(f"Missing text for section {heading!r}")
        result[heading] = content.strip()
    return result


def methods_evidence_gaps(audit) -> list[str]:
    """Identify missing METHOD-LEVEL evidence; never read extras just because they exist."""
    gaps = []
    if audit.internal_validation_status in (
        EvidenceStatus.NOT_REPORTED, EvidenceStatus.INSUFFICIENT, EvidenceStatus.NOT_ACCESSIBLE
    ):
        gaps.append("internal_performance_validation")
    if audit.external_validation_status in (
        EvidenceStatus.NOT_REPORTED, EvidenceStatus.INSUFFICIENT, EvidenceStatus.NOT_ACCESSIBLE
    ):
        gaps.append("external_validation")
    if audit.external_data_independence == DataIndependence.UNCLEAR:
        gaps.append("dataset_independence")
    if audit.threshold_selection_status in (
        EvidenceStatus.NOT_REPORTED, EvidenceStatus.INSUFFICIENT, EvidenceStatus.NOT_ACCESSIBLE
    ):
        gaps.append("threshold_selection")
    if audit.development_tuning_status in (
        EvidenceStatus.NOT_REPORTED, EvidenceStatus.INSUFFICIENT, EvidenceStatus.NOT_ACCESSIBLE
    ):
        gaps.append("development_tuning")
    if audit.leakage_concern == LeakageConcern.NOT_ASSESSABLE:
        gaps.append("leakage_assessment")
    return gaps


def select_relevant_sections(sections: Mapping[str, str], gaps: list[str]) -> dict[str, str]:
    """Only read companion chapters tied to an unresolved audit criterion.

    Results may only supplement evaluation reporting; Discussion only authors'
    own limitations. Neither proves unreported procedure/independence safeguards.
    """
    if not gaps:
        return {}
    picked = {}
    for heading, text in sections.items():
        kind = _kind(heading)
        if kind == "methods_related":
            picked[heading] = text
        elif kind == "data_related" and any(g in gaps for g in (
            "internal_performance_validation", "external_validation",
            "dataset_independence", "development_tuning", "leakage_assessment"
        )):
            picked[heading] = text
        elif kind == "results" and any(g in gaps for g in (
            "internal_performance_validation", "external_validation"
        )):
            picked[heading] = text
        elif kind == "discussion" and "leakage_assessment" in gaps:
            picked[heading] = text
    return picked
