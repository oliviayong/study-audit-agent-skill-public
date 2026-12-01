"""Output contract v0.4 — the model extracts FACTS; code derives every label.

Design (rubric v0.4): the LLM only reports what the paper states, each fact backed by a
verbatim quote. Deterministic functions in this module apply the rubric rules (R1, A4–A6,
C1–C6) and build a complete v0.3-compatible record, so the existing evidence judge, quality
gate and same-paper fallback keep working unchanged. Running the v0.3 validators on the
derived record turns them into assertions on this derivation code.

v0.3 (`schema_v3.py`) is kept unchanged as the baseline.
"""
from __future__ import annotations

from collections.abc import Iterator
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .schema import DataIndependence, EvidenceQuote, EvidenceStatus, EvidenceTarget, LeakageConcern, SourceScope, ValidationType
from .schema_v3 import (
    CohortRole, EvaluationCohort, QuoteRef, SeparationLevel, SourceRelation,
    ThresholdAnalysis, ThresholdDataSourceV3, ThresholdRole, ValidationAuditV3,
)


# ----------------------------------------------------------------------------------------
# Facts the model extracts
# ----------------------------------------------------------------------------------------

class SelectionData(str, Enum):
    DEVELOPMENT = "development_data"          # set on training / tuning / development data
    FINAL_TEST = "final_test_data"            # set or adjusted on the final test data
    EXTERNAL_STANDARD = "external_standard"   # fixed by a guideline or external standard
    UNSTATED = "unstated"                     # the paper does not say


class StatedPurpose(str, Enum):
    COMPARISON = "comparison"        # authors say: to compare / to report at a matched point
    INTENDED_USE = "intended_use"    # authors say: suits intended use (e.g. screening)
    UNSTATED = "unstated"


class ThresholdFacts(BaseModel):
    """What the paper states about ONE threshold-based analysis of the evaluated model."""

    model_config = ConfigDict(extra="forbid")
    analysis: str = Field(min_length=1, description="Task/endpoint and thresholded metric")
    supports_primary_results: bool = Field(description="Reported as part of the paper's primary results")
    criterion_quote: QuoteRef | None = Field(description="Verbatim sentence stating HOW the threshold was chosen (e.g. 'set to 80% sensitivity'); null if not stated")
    selection_data: SelectionData
    selection_data_quote: QuoteRef | None = Field(description="Verbatim sentence stating WHICH data the threshold was set on; null only if unstated")
    stated_purpose: StatedPurpose = Field(description="Purpose the authors give for THIS threshold or operating point itself (A7); a reason for choosing a metric does not count")
    stated_purpose_quote: QuoteRef | None = Field(description="Verbatim sentence giving the purpose of this threshold/operating point; null only if stated_purpose is 'unstated'")
    evidence: list[QuoteRef] = Field(min_length=1, description="Verbatim sentence(s) showing this thresholded analysis exists")

    @model_validator(mode="after")
    def _quotes_back_the_facts(self) -> "ThresholdFacts":
        if self.selection_data != SelectionData.UNSTATED and self.selection_data_quote is None:
            raise ValueError(f"threshold analysis {self.analysis!r}: selection_data requires selection_data_quote")
        if self.selection_data == SelectionData.UNSTATED and self.selection_data_quote is not None:
            raise ValueError(f"threshold analysis {self.analysis!r}: selection_data_quote given but selection_data is 'unstated'")
        # A7: a purpose is a checkable fact only with the sentence that states it.
        if self.stated_purpose != StatedPurpose.UNSTATED and self.stated_purpose_quote is None:
            raise ValueError(f"threshold analysis {self.analysis!r}: stated_purpose requires stated_purpose_quote")
        if self.stated_purpose == StatedPurpose.UNSTATED and self.stated_purpose_quote is not None:
            raise ValueError(f"threshold analysis {self.analysis!r}: stated_purpose_quote given but stated_purpose is 'unstated'")
        return self


class AuditFactsV4(BaseModel):
    """Everything the model outputs for v0.4. No summary labels: those are derived."""

    model_config = ConfigDict(extra="forbid")
    paper_id: str = Field(min_length=1)
    audit_schema_version: Literal["0.4"]
    source_scope: SourceScope
    no_model_performance_evaluation: bool = Field(description="True only if the paper evaluates no predictive/model performance")
    cohorts: list[EvaluationCohort]
    development_tuning_quote: QuoteRef | None = Field(description="Verbatim tuning description when tuning happens WITHOUT a separate tuning cohort (e.g. CV inside training); else null")
    development_tuning_method: str | None = Field(description="Short description of development tuning; null if none is reported")
    external_not_performed_quote: QuoteRef | None = Field(description="Verbatim author statement that external validation was NOT performed; else null")
    evaluation_is_threshold_free: bool = Field(description="True if every reported result of the evaluated model is a curve or AUC with no single operating point of the model (C7); comparator operating points do not count; an explicit statement is not needed")
    threshold_analyses: list[ThresholdFacts]
    leakage_concern: LeakageConcern
    leakage_procedure_summary: str | None
    leakage_quotes: list[QuoteRef]
    leakage_reporting_gaps: list[str]
    leakage_uncertainties: str = Field(min_length=1)
    external_independence_limitations: str = Field(min_length=1)
    assessment_note: str = Field(min_length=1)

    def all_quotes(self) -> Iterator[QuoteRef]:
        for c in self.cohorts:
            yield from c.evidence
        for q in (self.development_tuning_quote, self.external_not_performed_quote):
            if q is not None:
                yield q
        for a in self.threshold_analyses:
            for q in (a.criterion_quote, a.selection_data_quote, a.stated_purpose_quote, *a.evidence):
                if q is not None:
                    yield q
        yield from self.leakage_quotes

    @model_validator(mode="after")
    def _facts_are_coherent(self) -> "AuditFactsV4":
        if self.source_scope == SourceScope.UNAVAILABLE:
            if self.cohorts or self.threshold_analyses or self.leakage_quotes or self.development_tuning_quote:
                raise ValueError("v0.4: unavailable text cannot support cohorts, thresholds or quotes")
            if self.leakage_concern != LeakageConcern.NOT_ASSESSABLE:
                raise ValueError("v0.4: unavailable text requires leakage_concern 'not_assessable'")
        for c in self.cohorts:
            if c.source_relation == SourceRelation.DIFFERENT_SOURCE and c.separation_level == SeparationLevel.NOT_ESTABLISHED:
                raise ValueError(f"v0.4: cohort {c.name!r} from a different source is separated at least at site/source level")
        if self.external_not_performed_quote and any(c.is_external_evaluation for c in self.cohorts):
            raise ValueError("v0.4: an external cohort contradicts the 'external validation not performed' quote")
        if self.evaluation_is_threshold_free and self.threshold_analyses:
            raise ValueError("v0.4: a threshold-free evaluation has no threshold analyses")
        tuning = self.development_tuning_quote is not None or any(c.role == CohortRole.DEVELOPMENT_TUNING for c in self.cohorts)
        if tuning != bool(self.development_tuning_method):
            raise ValueError("v0.4: development_tuning_method is required exactly when tuning is reported (tuning cohort or tuning quote)")
        if self.leakage_concern in (LeakageConcern.POTENTIAL_CONCERN, LeakageConcern.CONFIRMED_PROCEDURAL_ISSUE):
            if not self.leakage_quotes or not self.leakage_procedure_summary:
                raise ValueError("v0.4: a leakage concern requires the quoted procedure and a summary")
        if self.no_model_performance_evaluation and any(
                c.role == CohortRole.FINAL_PERFORMANCE_EVALUATION for c in self.cohorts):
            raise ValueError("v0.4: final-evaluation cohorts contradict no_model_performance_evaluation")
        return self


# ----------------------------------------------------------------------------------------
# Deterministic rules (rubric v0.4 §5–§6). Each rule tag points to docs/pilot/adjudication_log.md
# ----------------------------------------------------------------------------------------

_DATA_SOURCE = {
    SelectionData.DEVELOPMENT: ThresholdDataSourceV3.DEVELOPMENT,
    SelectionData.FINAL_TEST: ThresholdDataSourceV3.FINAL_VALIDATION,
    SelectionData.EXTERNAL_STANDARD: ThresholdDataSourceV3.PREDEFINED_EXTERNAL,
    SelectionData.UNSTATED: ThresholdDataSourceV3.UNCLEAR,
}


def derive_threshold(f: ThresholdFacts) -> tuple[EvidenceStatus, ThresholdDataSourceV3, ThresholdRole]:
    """Status, data source and role of one threshold analysis."""
    # C6: the selection is 'reported' if the criterion OR the data it was set on is stated.
    stated = f.criterion_quote is not None or f.selection_data != SelectionData.UNSTATED
    status = EvidenceStatus.REPORTED if stated else EvidenceStatus.INSUFFICIENT
    # C4/C1: only a threshold known to be fixed before final evaluation can be a deployable rule;
    # A5: among those, the authors' stated purpose decides.
    fixed_before_test = f.selection_data in (SelectionData.DEVELOPMENT, SelectionData.EXTERNAL_STANDARD)
    if fixed_before_test and f.stated_purpose != StatedPurpose.COMPARISON:
        role = ThresholdRole.DEPLOYABLE_RULE
    else:
        role = ThresholdRole.COMPARISON_OPERATING_POINT
    return status, _DATA_SOURCE[f.selection_data], role


def pick_primary(analyses: list[ThresholdFacts]) -> ThresholdFacts:
    """A4: choose among analyses behind the primary results; A5 tie-break: prefer a deployable rule, else first reported."""
    candidates = [a for a in analyses if a.supports_primary_results] or analyses
    deployable = [a for a in candidates if derive_threshold(a)[2] == ThresholdRole.DEPLOYABLE_RULE]
    return (deployable or candidates)[0]


_SCOPE_RANK = [SeparationLevel.SITE_OR_SOURCE, SeparationLevel.TEMPORAL, SeparationLevel.PATIENT,
               SeparationLevel.IMAGE_OR_RECORD, SeparationLevel.NOT_ESTABLISHED]


def derive_audit(facts: AuditFactsV4) -> "ValidationAuditV4":
    """Build the full, internally consistent audit record from the model's facts."""
    cohorts = facts.cohorts
    unavailable = facts.source_scope == SourceScope.UNAVAILABLE
    internal = [c for c in cohorts if c.is_internal_evaluation]
    external = [c for c in cohorts if c.is_external_evaluation]
    unclear_final = any(c.role == CohortRole.FINAL_PERFORMANCE_EVALUATION
                        and c.source_relation == SourceRelation.UNCLEAR for c in cohorts)
    tuning_cohorts = [c for c in cohorts if c.role == CohortRole.DEVELOPMENT_TUNING]
    evidence: list[EvidenceQuote] = []

    def cite(q: QuoteRef, target: EvidenceTarget) -> None:
        evidence.append(EvidenceQuote(section=q.section, quote=q.quote, supports=target))

    def distinctive(c: EvaluationCohort) -> QuoteRef:
        # Cohorts often share a general sentence (e.g. "development data came from X"); cite the
        # first quote specific to this cohort so the judge checks evidence for THIS cohort's role.
        shared = {q.quote for o in cohorts if o is not c for q in o.evidence}
        return next((q for q in c.evidence if q.quote not in shared), c.evidence[0])

    # --- R1: validation labels from cohort records
    if unavailable:
        validation_type = ValidationType.UNCLEAR
        internal_status = external_status = tuning_status = EvidenceStatus.NOT_ACCESSIBLE
    else:
        if facts.no_model_performance_evaluation:
            validation_type = ValidationType.NOT_APPLICABLE
        else:
            validation_type = {(True, True): ValidationType.INTERNAL_AND_EXTERNAL,
                               (True, False): ValidationType.INTERNAL,
                               (False, True): ValidationType.EXTERNAL,
                               (False, False): ValidationType.UNCLEAR}[(bool(internal), bool(external))]
        fallback_status = EvidenceStatus.INSUFFICIENT if unclear_final else EvidenceStatus.NOT_REPORTED
        internal_status = EvidenceStatus.REPORTED if internal else fallback_status
        if external:
            external_status = EvidenceStatus.REPORTED
        elif facts.external_not_performed_quote is not None:
            external_status = EvidenceStatus.EXPLICITLY_NOT_PERFORMED
        else:
            external_status = fallback_status
        tuning_status = (EvidenceStatus.REPORTED if tuning_cohorts or facts.development_tuning_quote
                         else EvidenceStatus.NOT_REPORTED)

    if internal:
        cite(distinctive(internal[0]), EvidenceTarget.INTERNAL_METHOD)
    if external:
        cite(distinctive(external[0]), EvidenceTarget.EXTERNAL_VALIDATION)
    elif facts.external_not_performed_quote is not None:
        cite(facts.external_not_performed_quote, EvidenceTarget.EXTERNAL_VALIDATION)
    if tuning_status == EvidenceStatus.REPORTED:
        cite(distinctive(tuning_cohorts[0]) if tuning_cohorts else facts.development_tuning_quote,
             EvidenceTarget.DEVELOPMENT_TUNING)

    # --- §4 external independence
    if external:
        independence = DataIndependence.INDEPENDENT
        scope = min((c.separation_level for c in external), key=_SCOPE_RANK.index).value
    elif external_status == EvidenceStatus.INSUFFICIENT:
        independence, scope = DataIndependence.UNCLEAR, "not_established"
    else:
        independence, scope = DataIndependence.NOT_APPLICABLE, "not_applicable"

    # --- §5 thresholds (A4, A5, C2, C4, C6)
    analyses: list[ThresholdAnalysis] = []
    if unavailable:
        t_status, t_source, t_role, t_method = (EvidenceStatus.NOT_ACCESSIBLE, ThresholdDataSourceV3.NOT_APPLICABLE,
                                                ThresholdRole.NOT_APPLICABLE, None)
    elif facts.evaluation_is_threshold_free:
        t_status, t_source, t_role, t_method = (EvidenceStatus.NOT_APPLICABLE, ThresholdDataSourceV3.NOT_APPLICABLE,
                                                ThresholdRole.NOT_APPLICABLE, None)
    elif not facts.threshold_analyses:
        t_status, t_source, t_role, t_method = (EvidenceStatus.NOT_REPORTED, ThresholdDataSourceV3.NOT_APPLICABLE,
                                                ThresholdRole.NOT_APPLICABLE, None)
    else:
        primary = pick_primary(facts.threshold_analyses)
        for a in facts.threshold_analyses:
            status, source, role = derive_threshold(a)
            quotes = [q for q in (a.criterion_quote, a.selection_data_quote, a.stated_purpose_quote) if q is not None] + list(a.evidence)
            analyses.append(ThresholdAnalysis(analysis=a.analysis, is_primary=a is primary, status=status,
                                              data_source=source, role=role, evidence=quotes))
        t_status, t_source, t_role = derive_threshold(primary)
        t_method = primary.analysis if t_status == EvidenceStatus.REPORTED else None
        if t_status == EvidenceStatus.REPORTED:
            # The judged claim names the data source, so cite the sentence that states it when there is one.
            cite(primary.selection_data_quote or primary.criterion_quote, EvidenceTarget.THRESHOLD_SELECTION)

    for q in facts.leakage_quotes:
        cite(q, EvidenceTarget.LEAKAGE_CONCERN)

    return ValidationAuditV4(
        paper_id=facts.paper_id, source_scope=facts.source_scope, audit_schema_version="0.4",
        validation_type=validation_type,
        internal_method="; ".join(f"{c.name} ({c.separation_level.value})" for c in internal) or None,
        external_validation_status=external_status, external_data_independence=independence,
        leakage_concern=facts.leakage_concern, evidence=evidence, assessment_note=facts.assessment_note,
        cohorts=cohorts,
        development_tuning_status=tuning_status,
        development_tuning_method=facts.development_tuning_method if tuning_status == EvidenceStatus.REPORTED else None,
        internal_validation_status=internal_status,
        threshold_selection_status=t_status, threshold_selection_method=t_method,
        threshold_selection_data_source=t_source, threshold_role=t_role, threshold_analyses=analyses,
        leakage_assessment_scope="reported_steps_only",
        external_independence_scope=scope,
        external_independence_limitations=facts.external_independence_limitations,
        leakage_uncertainties=facts.leakage_uncertainties,
        leakage_procedure_summary=facts.leakage_procedure_summary,
        leakage_reporting_gaps=facts.leakage_reporting_gaps,
        facts=facts,
    )


class ValidationAuditV4(ValidationAuditV3):
    """Derived record: v0.3 fields (all computed) plus the facts they came from."""

    audit_schema_version: Literal["0.4"]  # type: ignore[assignment]
    facts: AuditFactsV4
