"""Offline Study Audit output contract (Pydantic v2).

This is an educational prototype, not a registered production Skill or a
validated risk-of-bias instrument.
"""
from __future__ import annotations

from enum import Enum
from typing import Mapping

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SourceScope(str, Enum):
    FULL_TEXT_METHODS = "full_text_methods"
    METHODS_PLUS_SAME_PAPER = "methods_plus_same_paper"
    FULL_TEXT_OTHER = "full_text_other"
    ABSTRACT_ONLY = "abstract_only"
    UNAVAILABLE = "unavailable"


class ValidationType(str, Enum):
    APPARENT_ONLY = "apparent_only"
    INTERNAL = "internal_validation"
    EXTERNAL = "external_validation"
    INTERNAL_AND_EXTERNAL = "internal_and_external"
    INDEPENDENT_BENCHMARK = "independent_benchmark"
    UNCLEAR = "unclear"
    NOT_APPLICABLE = "not_applicable"


class EvidenceStatus(str, Enum):
    REPORTED = "reported"
    EXPLICITLY_NOT_PERFORMED = "explicitly_not_performed"
    NOT_REPORTED = "not_reported_in_accessible_text"
    INSUFFICIENT = "insufficient_evidence"
    NOT_ACCESSIBLE = "not_accessible"
    NOT_APPLICABLE = "not_applicable"


class DataIndependence(str, Enum):
    INDEPENDENT = "independent"
    NOT_INDEPENDENT = "not_independent"
    UNCLEAR = "unclear"
    NOT_APPLICABLE = "not_applicable"


class LeakageConcern(str, Enum):
    NOT_ASSESSABLE = "not_assessable"
    NO_CONCERN_IDENTIFIED = "no_concern_identified"
    POTENTIAL_CONCERN = "potential_concern"
    CONFIRMED_PROCEDURAL_ISSUE = "confirmed_procedural_issue"


class EvidenceTarget(str, Enum):
    VALIDATION_TYPE = "validation_type"
    INTERNAL_METHOD = "internal_method"
    EXTERNAL_VALIDATION = "external_validation"
    LEAKAGE_CONCERN = "leakage_concern"
    DEVELOPMENT_TUNING = "development_tuning"
    THRESHOLD_SELECTION = "threshold_selection"


class EvidenceQuote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    section: str = Field(min_length=1, description="Section heading as reported")
    quote: str = Field(min_length=1, description="Exact excerpt from accessible paper text")
    supports: EvidenceTarget


class ValidationAudit(BaseModel):
    """Structured output for one paper's validation-method appraisal."""

    model_config = ConfigDict(extra="forbid")
    paper_id: str = Field(min_length=1)
    source_scope: SourceScope
    validation_type: ValidationType
    internal_method: str | None = None
    external_validation_status: EvidenceStatus
    external_data_independence: DataIndependence
    leakage_concern: LeakageConcern
    evidence: list[EvidenceQuote] = Field(default_factory=list)
    assessment_note: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_internal_consistency(self) -> "ValidationAudit":
        evidence_targets = {item.supports for item in self.evidence}

        if self.source_scope == SourceScope.UNAVAILABLE:
            if self.evidence or self.validation_type != ValidationType.UNCLEAR:
                raise ValueError("Unavailable article: no evidence or validation classification")
            if self.external_validation_status != EvidenceStatus.NOT_ACCESSIBLE:
                raise ValueError("Unavailable article requires external status 'not_accessible'")
            if self.leakage_concern != LeakageConcern.NOT_ASSESSABLE:
                raise ValueError("Unavailable article cannot be assessed for leakage")

        if self.validation_type in (ValidationType.EXTERNAL, ValidationType.INTERNAL_AND_EXTERNAL):
            if self.external_validation_status != EvidenceStatus.REPORTED:
                raise ValueError("Credible external validation requires 'reported' status")
            if self.external_data_independence != DataIndependence.INDEPENDENT:
                raise ValueError("Credible external validation requires confirmed data independence")

        if self.external_validation_status == EvidenceStatus.REPORTED:
            if self.validation_type not in (ValidationType.EXTERNAL, ValidationType.INTERNAL_AND_EXTERNAL):
                raise ValueError("External 'reported' status conflicts with validation type")
            if EvidenceTarget.EXTERNAL_VALIDATION not in evidence_targets:
                raise ValueError("Reported external validation requires a supporting quotation")

        if self.external_validation_status == EvidenceStatus.EXPLICITLY_NOT_PERFORMED:
            if EvidenceTarget.EXTERNAL_VALIDATION not in evidence_targets:
                raise ValueError("Explicit absence requires an author's exact supporting quotation")

        if self.validation_type in (ValidationType.INTERNAL, ValidationType.INTERNAL_AND_EXTERNAL):
            if not self.internal_method or EvidenceTarget.INTERNAL_METHOD not in evidence_targets:
                raise ValueError("Internal validation requires method description and quotation")

        if self.leakage_concern in (LeakageConcern.POTENTIAL_CONCERN,
                                     LeakageConcern.CONFIRMED_PROCEDURAL_ISSUE):
            if EvidenceTarget.LEAKAGE_CONCERN not in evidence_targets:
                raise ValueError("A methodological concern requires a supporting quotation")

        return self


def ungrounded_quotes(audit: ValidationAudit, source_sections: Mapping[str, str]) -> list[str]:
    """Return quotes that are not exact substrings of any supplied source section.

    This detects literal mismatches only. It does not judge whether the
    quoted text actually justifies the methodological conclusion.
    """
    return [
        item.quote for item in audit.evidence
        if not any(item.quote in section_text for section_text in source_sections.values())
    ]
