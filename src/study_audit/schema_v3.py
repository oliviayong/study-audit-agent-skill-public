"""Output contract v0.3 — per-cohort and per-analysis records (rubric v0.3).

v0.2 (`schema_v2.py`) is kept unchanged as the frozen baseline. v0.3 follows
`references/audit-rubric-v03.md`, revised after the five-paper pilot
(`docs/pilot/adjudication_log.md`). Rule tags (R1, A4, C2, ...) refer to that rubric.

The validators enforce structural consistency between the summary labels and
the per-cohort / per-analysis records. They do not establish scientific truth.
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .schema import (
    DataIndependence,
    EvidenceStatus,
    EvidenceTarget,
    LeakageConcern,
    SourceScope,
    ValidationAudit,
    ValidationType,
)


class ThresholdDataSourceV3(str, Enum):
    DEVELOPMENT = "development_data"
    FINAL_VALIDATION = "final_validation_data"
    PREDEFINED_EXTERNAL = "predefined_external_standard"  # R4a
    UNCLEAR = "unclear"
    NOT_APPLICABLE = "not_applicable"


class ThresholdRole(str, Enum):  # R4b
    DEPLOYABLE_RULE = "deployable_rule"
    COMPARISON_OPERATING_POINT = "comparison_operating_point"
    NOT_APPLICABLE = "not_applicable"


class CohortRole(str, Enum):  # R1, P6: role, not the authors' name for the set
    TRAINING = "training"
    DEVELOPMENT_TUNING = "development_tuning"
    FINAL_PERFORMANCE_EVALUATION = "final_performance_evaluation"


class SourceRelation(str, Enum):
    SAME_SOURCE = "same_source_as_development"
    DIFFERENT_SOURCE = "different_source"
    UNCLEAR = "unclear"


class SeparationLevel(str, Enum):
    SITE_OR_SOURCE = "site_or_source_level"
    PATIENT = "patient_level"
    IMAGE_OR_RECORD = "image_or_record_level"
    TEMPORAL = "temporal"
    NOT_ESTABLISHED = "not_established"


class QuoteRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    section: str = Field(min_length=1)
    quote: str = Field(min_length=1, description="Exact excerpt from the named section")


class EvaluationCohort(BaseModel):
    """One dataset/cohort, classified by its role before any summary label (R1)."""

    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, description="Name as written by the authors")
    role: CohortRole
    source_relation: SourceRelation | None = Field(
        default=None, description="Required for tuning and final-evaluation cohorts")
    separation_level: SeparationLevel | None = Field(
        default=None, description="Required for tuning and final-evaluation cohorts")
    evidence: list[QuoteRef] = Field(min_length=1)

    @model_validator(mode="after")
    def _relation_required(self) -> "EvaluationCohort":
        if self.role != CohortRole.TRAINING and (self.source_relation is None or self.separation_level is None):
            raise ValueError(f"cohort {self.name!r}: source_relation and separation_level are required for role {self.role.value}")
        return self

    @property
    def is_internal_evaluation(self) -> bool:
        """Same-source held-out final evaluation (R1). Documented temporal separation counts as external."""
        return (self.role == CohortRole.FINAL_PERFORMANCE_EVALUATION
                and self.source_relation == SourceRelation.SAME_SOURCE
                and self.separation_level != SeparationLevel.TEMPORAL)

    @property
    def is_external_evaluation(self) -> bool:
        """Different source, or same source with documented temporal separation (R1 a/b)."""
        if self.role != CohortRole.FINAL_PERFORMANCE_EVALUATION:
            return False
        return (self.source_relation == SourceRelation.DIFFERENT_SOURCE
                or (self.source_relation == SourceRelation.SAME_SOURCE
                    and self.separation_level == SeparationLevel.TEMPORAL))


class ThresholdAnalysis(BaseModel):
    """One threshold-based analysis of the evaluated model (A4)."""

    model_config = ConfigDict(extra="forbid")
    analysis: str = Field(min_length=1, description="Task/endpoint and metric, e.g. 'mortality: alert at 80% sensitivity'")
    is_primary: bool = Field(description="True for the analysis behind the paper's primary results")
    status: EvidenceStatus
    data_source: ThresholdDataSourceV3
    role: ThresholdRole
    evidence: list[QuoteRef] = Field(default_factory=list)


_ABSENT = (EvidenceStatus.NOT_APPLICABLE, EvidenceStatus.NOT_REPORTED, EvidenceStatus.NOT_ACCESSIBLE)


def _threshold_rules(where: str, status: EvidenceStatus, source: ThresholdDataSourceV3,
                     role: ThresholdRole) -> None:
    """Rules shared by the summary threshold fields and each per-analysis record (§5, §9, C2)."""
    if status != EvidenceStatus.REPORTED and source not in (
            ThresholdDataSourceV3.UNCLEAR, ThresholdDataSourceV3.NOT_APPLICABLE):
        raise ValueError(f"v0.3 {where}: a specific threshold data source requires status 'reported'")
    if status == EvidenceStatus.REPORTED and source == ThresholdDataSourceV3.NOT_APPLICABLE:
        raise ValueError(f"v0.3 {where}: a reported threshold selection needs a data source")
    if status == EvidenceStatus.NOT_APPLICABLE and source != ThresholdDataSourceV3.NOT_APPLICABLE:
        raise ValueError(f"v0.3 {where}: threshold-free evaluation (C2) needs data source 'not_applicable'")
    if (role == ThresholdRole.NOT_APPLICABLE) != (status in _ABSENT):
        raise ValueError(f"v0.3 {where}: threshold_role 'not_applicable' iff no threshold-based evaluation")


class ValidationAuditV3(ValidationAudit):
    """Summary labels derived from per-cohort and per-threshold-analysis records."""

    audit_schema_version: Literal["0.3"]
    cohorts: list[EvaluationCohort] = Field(default_factory=list)
    development_tuning_status: EvidenceStatus
    development_tuning_method: str | None = None
    internal_validation_status: EvidenceStatus
    threshold_selection_status: EvidenceStatus
    threshold_selection_method: str | None = None
    threshold_selection_data_source: ThresholdDataSourceV3
    threshold_role: ThresholdRole
    threshold_analyses: list[ThresholdAnalysis] = Field(default_factory=list)
    leakage_assessment_scope: Literal["reported_steps_only"]
    external_independence_scope: Literal[
        "site_or_source_level", "patient_level", "image_or_record_level",
        "temporal", "not_established", "not_applicable"
    ]
    external_independence_limitations: str = Field(min_length=1)
    leakage_uncertainties: str = Field(min_length=1)
    leakage_procedure_summary: str | None = None
    leakage_reporting_gaps: list[str] = Field(default_factory=list)  # R3a

    def all_quotes(self) -> Iterator[QuoteRef | object]:
        """Every quote in the audit: summary evidence, cohort evidence, threshold-analysis evidence."""
        yield from self.evidence
        for cohort in self.cohorts:
            yield from cohort.evidence
        for analysis in self.threshold_analyses:
            yield from analysis.evidence

    @model_validator(mode="after")
    def v03_consistency(self) -> "ValidationAuditV3":
        targets = {q.supports for q in self.evidence}
        unavailable = self.source_scope == SourceScope.UNAVAILABLE

        # --- unavailable source (checked first: no records can exist)
        if unavailable:
            if self.cohorts or self.threshold_analyses:
                raise ValueError("v0.3: unavailable text cannot support cohort or threshold records")
            if any(s == EvidenceStatus.REPORTED for s in (
                    self.development_tuning_status, self.internal_validation_status, self.threshold_selection_status)):
                raise ValueError("v0.3: unavailable text cannot support reported procedures")

        # --- R1: summary validation labels must agree with the cohort records
        has_internal_cohort = any(c.is_internal_evaluation for c in self.cohorts)
        has_external_cohort = any(c.is_external_evaluation for c in self.cohorts)
        internal_type = self.validation_type in (ValidationType.INTERNAL, ValidationType.INTERNAL_AND_EXTERNAL)
        external_type = self.validation_type in (ValidationType.EXTERNAL, ValidationType.INTERNAL_AND_EXTERNAL)
        internal_reported = self.internal_validation_status == EvidenceStatus.REPORTED
        external_reported = self.external_validation_status == EvidenceStatus.REPORTED
        if internal_type != internal_reported:
            raise ValueError("v0.3 R1: internal validation_type and internal_validation_status='reported' must agree; tuning alone is not internal validation")
        if internal_reported != has_internal_cohort:
            raise ValueError("v0.3 R1: internal_validation_status='reported' requires (and is required by) a same-source final-evaluation cohort")
        if external_reported != has_external_cohort:
            raise ValueError("v0.3 R1: external_validation_status='reported' requires (and is required by) a different-source or documented-temporal final-evaluation cohort")
        if not internal_type and self.internal_method:
            raise ValueError("v0.3: internal_method must be null without an internal performance validation")
        if any(c.role == CohortRole.DEVELOPMENT_TUNING for c in self.cohorts) and \
                self.development_tuning_status != EvidenceStatus.REPORTED:
            raise ValueError("v0.3: a development_tuning cohort requires development_tuning_status='reported'")

        # --- Development tuning (carried over from v0.2)
        if self.development_tuning_status == EvidenceStatus.REPORTED:
            if not self.development_tuning_method or EvidenceTarget.DEVELOPMENT_TUNING not in targets:
                raise ValueError("v0.3: reported development tuning requires method plus quotation")
        elif self.development_tuning_method:
            raise ValueError("v0.3: don't claim a tuning method when tuning is not reported")

        # --- §4 external independence (carried over from v0.2)
        if self.external_data_independence == DataIndependence.INDEPENDENT and \
                self.external_independence_scope in ("not_established", "not_applicable"):
            raise ValueError("v0.3: confirmed independence needs a supported, precise scope")
        if self.external_validation_status == EvidenceStatus.EXPLICITLY_NOT_PERFORMED and (
                self.external_independence_scope != "not_applicable"
                or self.external_data_independence != DataIndependence.NOT_APPLICABLE):
            raise ValueError("v0.3: no external validation means independence and scope are not_applicable")
        if not external_reported and self.external_data_independence == DataIndependence.INDEPENDENT:
            raise ValueError("v0.3: can't confirm external independence when external validation is not reported")

        # --- §5 thresholds: summary fields, per-analysis records, A4 primary rule
        _threshold_rules("summary", self.threshold_selection_status,
                         self.threshold_selection_data_source, self.threshold_role)
        if self.threshold_selection_status == EvidenceStatus.REPORTED:
            if not self.threshold_selection_method or EvidenceTarget.THRESHOLD_SELECTION not in targets:
                raise ValueError("v0.3: reported threshold selection requires method plus quotation")
        elif self.threshold_selection_method:
            raise ValueError("v0.3: threshold method requires reported threshold selection")
        for a in self.threshold_analyses:
            _threshold_rules(f"threshold analysis {a.analysis!r}", a.status, a.data_source, a.role)
            if a.status == EvidenceStatus.REPORTED and not a.evidence:
                raise ValueError(f"v0.3: reported threshold analysis {a.analysis!r} requires a quotation")
        if self.threshold_analyses:
            primary = [a for a in self.threshold_analyses if a.is_primary]
            if len(primary) != 1:
                raise ValueError("v0.3 A4: exactly one threshold analysis must be marked is_primary")
            p = primary[0]
            if (p.status, p.data_source, p.role) != (
                    self.threshold_selection_status, self.threshold_selection_data_source, self.threshold_role):
                raise ValueError("v0.3 A4: summary threshold fields must match the primary threshold analysis")

        # --- §6 leakage (carried over from v0.2)
        if self.leakage_concern in (LeakageConcern.POTENTIAL_CONCERN, LeakageConcern.CONFIRMED_PROCEDURAL_ISSUE) \
                and not self.leakage_procedure_summary:
            raise ValueError("v0.3: a leakage concern requires a precise description of the reported procedure")

        return self


def ungrounded_quotes_v3(audit: ValidationAuditV3, sections: Mapping[str, str]) -> list[str]:
    """Quotes (summary, cohort, threshold-analysis) that are not exact substrings of their named section."""
    bad = []
    for q in audit.all_quotes():
        if q.section not in sections or q.quote not in sections[q.section]:
            bad.append(f"{q.section}: {q.quote}")
    return bad
