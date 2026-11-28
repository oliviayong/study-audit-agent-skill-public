"""Revised scientific output contract. Keep audit_schema.py as v0.1 legacy.

This is an evidence-aware reporting contract, NOT a certified risk-of-bias tool.
The validators enforce internal structural consistency, not scientific truth.
"""
from __future__ import annotations
from enum import Enum
from typing import Literal
from pydantic import Field, model_validator
from .schema import ValidationAudit, EvidenceStatus, ValidationType, EvidenceTarget, DataIndependence


class ThresholdDataSource(str, Enum):
    DEVELOPMENT = "development_data"
    FINAL_VALIDATION = "final_validation_data"
    UNCLEAR = "unclear"
    NOT_APPLICABLE = "not_applicable"


class ValidationAuditV2(ValidationAudit):
    """Separate development tuning from unbiased validation, and audit thresholds."""
    audit_schema_version: Literal["0.2"]
    development_tuning_status: EvidenceStatus
    development_tuning_method: str | None = None
    internal_validation_status: EvidenceStatus
    threshold_selection_status: EvidenceStatus
    threshold_selection_method: str | None = None
    threshold_selection_data_source: ThresholdDataSource
    leakage_assessment_scope: Literal["reported_steps_only"]
    external_independence_scope: Literal[
        "site_or_source_level", "patient_level", "image_or_record_level",
        "temporal", "not_established", "not_applicable"
    ]
    external_independence_limitations: str = Field(min_length=1)
    leakage_uncertainties: str = Field(min_length=1)
    leakage_procedure_summary: str | None = None

    @model_validator(mode="after")
    def v02_consistency(self) -> "ValidationAuditV2":
        targets = {q.supports for q in self.evidence}
        has_internal = self.validation_type in (
            ValidationType.INTERNAL, ValidationType.INTERNAL_AND_EXTERNAL)
        if has_internal and self.internal_validation_status != EvidenceStatus.REPORTED:
            raise ValueError("v0.2: internal validation requires a reported internal evaluation; tuning alone is not enough")
        if not has_internal and self.internal_method:
            raise ValueError("v0.2: internal_method must be null if an internal performance validation was not classified")
        if self.internal_validation_status == EvidenceStatus.REPORTED and not has_internal:
            raise ValueError("v0.2: reported internal validation conflicts with validation_type")
        if self.development_tuning_status == EvidenceStatus.REPORTED:
            if not self.development_tuning_method or EvidenceTarget.DEVELOPMENT_TUNING not in targets:
                raise ValueError("v0.2: reported development tuning requires method plus explicit quotation")
        elif self.development_tuning_method:
            raise ValueError("v0.2: don't claim a tuning method when tuning is not reported")
        if self.threshold_selection_status == EvidenceStatus.REPORTED:
            if not self.threshold_selection_method or EvidenceTarget.THRESHOLD_SELECTION not in targets:
                raise ValueError("v0.2: reported threshold selection requires method plus quotation")
            if self.threshold_selection_data_source == ThresholdDataSource.NOT_APPLICABLE:
                raise ValueError("v0.2: threshold source cannot be not_applicable when thresholds were selected")
        elif self.threshold_selection_method or self.threshold_selection_data_source in (
            ThresholdDataSource.DEVELOPMENT, ThresholdDataSource.FINAL_VALIDATION):
            raise ValueError("v0.2: threshold claims require reported threshold selection")
        if self.leakage_concern.value in ("potential_concern", "confirmed_procedural_issue") and not self.leakage_procedure_summary:
            raise ValueError("v0.2: a leakage concern requires a precise description of the reported procedure")
        if self.external_data_independence == DataIndependence.INDEPENDENT and self.external_independence_scope in ("not_established", "not_applicable"):
            raise ValueError("v0.2: confirmed source independence needs a supported, precise independence scope")
        if self.external_validation_status == EvidenceStatus.EXPLICITLY_NOT_PERFORMED:
            if self.external_independence_scope != "not_applicable":
                raise ValueError("v0.2: no external validation means independence scope is not_applicable")
            if self.external_data_independence != DataIndependence.NOT_APPLICABLE:
                raise ValueError("v0.2: no external validation means external independence is not_applicable")
        if self.external_validation_status != EvidenceStatus.REPORTED and self.external_data_independence == DataIndependence.INDEPENDENT:
            raise ValueError("v0.2: can't confirm external independence when external validation is not reported")
        if self.source_scope.value == "unavailable":
            if any(status == EvidenceStatus.REPORTED for status in (
                self.development_tuning_status, self.internal_validation_status, self.threshold_selection_status)):
                raise ValueError("v0.2: unavailable text cannot support reported procedures")
        return self
