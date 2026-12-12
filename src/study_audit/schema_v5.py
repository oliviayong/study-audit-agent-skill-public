"""Output contract v0.5 — v0.4 plus multiclass argmax decisions (rubric v0.5, change D1).

v0.4 is frozen (tag `rubric-v0.4-frozen`) and stays unchanged for the holdout run. v0.5 adds one fact
and one derived label; every other rule is v0.4's, applied by calling `schema_v4.derive_audit`.

D4 (discovery v0.5 run): names the all-threshold metrics (C-index, Brier/IBS, time-dependent AUC,
calibration and decision curves) in the threshold-free definition; survival risk groups at a cut-off are a
selected threshold. A definition change only: the derivation is unchanged.

D5 (discovery gold review 2026-12-03, decision 3; c040, c042): when no cut-off on the probability map is
stated, a pixel/voxel segmentation network's default output involves no chosen threshold, so its overlap
metrics (Dice, IoU, Hausdorff) count as threshold-free. Without D5 the rubric was silent on this, and D4's
"no class decision" wording pushed c042 to `selected_threshold`. Scope is narrow: a stated or tuned cut-off,
a case-level decision from the mask, and every classifier are unchanged. A definition change only.

D1 (discovery run 1, docs/discovery_v04_run1.md): v0.4 had two homes for an evaluation, "thresholded
analysis" and "threshold-free". A multiclass model that outputs the most probable class (argmax / top-k)
fits neither, so models recorded its accuracy/sensitivity as a threshold analysis with an unstated
selection, and code derived `insufficient_evidence`. This was 15 of 29 Methods-answerable errors.
v0.5 lets each analysis say which kind it is:

- `selected_threshold`: someone chose a cut-off (Youden, 0.5, fixed sensitivity, guideline cut-off ...);
- `argmax`: the predicted class is the most probable of more than two classes (or the top-k); no
  cut-off is chosen, so there is nothing whose selection could be reported or missing.

Derivation: the v0.4 threshold rules apply to `selected_threshold` analyses only. If there are none
and at least one `argmax` analysis exists, the three threshold labels are `not_applicable` (as for a
threshold-free evaluation) and the new label `threshold_decision_basis` says why.
"""
from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import Field, model_validator

from .schema import EvidenceStatus, SourceScope
from .schema_v3 import ThresholdDataSourceV3, ThresholdRole, ValidationAuditV3
from .schema_v4 import AuditFactsV4, SelectionData, StatedPurpose, ThresholdFacts, derive_audit as derive_audit_v4


class DecisionKind(str, Enum):
    SELECTED_THRESHOLD = "selected_threshold"
    ARGMAX = "argmax"


class DecisionBasis(str, Enum):
    """Derived (D1): how the evaluated model's reported decisions are made."""
    SELECTED_THRESHOLD = "selected_threshold"   # at least one selected-threshold analysis
    ARGMAX = "argmax"                           # only argmax / top-k decisions
    THRESHOLD_FREE = "threshold_free"           # only curves / AUC / concordance-type metrics
    NOT_REPORTED = "not_reported"               # operating-point results without any analysis recorded
    NOT_ACCESSIBLE = "not_accessible"


class ThresholdFactsV5(ThresholdFacts):
    kind: DecisionKind = Field(description=(
        "selected_threshold if a cut-off on a score/probability was chosen (stated or not); argmax if the "
        "prediction is the most probable of MORE THAN TWO classes (or the top-k), with no cut-off chosen. "
        "A multiclass task reported with accuracy/sensitivity/F1 and no cut-off anywhere in the text is argmax."))

    @model_validator(mode="after")
    def _argmax_has_no_selection(self) -> "ThresholdFactsV5":
        if self.kind == DecisionKind.ARGMAX:
            if (self.criterion_quote is not None or self.selection_data != SelectionData.UNSTATED
                    or self.stated_purpose != StatedPurpose.UNSTATED):
                raise ValueError(f"analysis {self.analysis!r}: an argmax decision has no selection criterion, "
                                 "selection data or threshold purpose (D1); use kind 'selected_threshold' if a cut-off was chosen")
        return self


THRESHOLD_FREE_METRICS = ("ROC or sensitivity-specificity curves, AUC, time-dependent AUC, concordance index (C-index), "
                          "Brier score or integrated Brier score, calibration curves or slopes, decision curves")

# D5: one wording, used verbatim in the field description and in the v0.5 prompt (test checks both).
D5_SEGMENTATION = (
    "Segmentation (D5): when no cut-off on the probability map is stated anywhere, a pixel/voxel segmentation "
    "network's default output has no chosen threshold, so its Dice, IoU/Jaccard, Hausdorff or surface distances "
    "count as threshold-free. The reason is that no cut-off was chosen; Dice itself depends on how the mask was "
    "made. A stated or tuned cut-off, a case-level decision from the mask, or any classifier (binary or "
    "multiclass) is not covered.")
D5_EXAMPLES = (
    "Example threshold-free: 'Kidneys were segmented with nnU-Net; test-set Dice was 0.91' (no cut-off mentioned). "
    "Example selected_threshold: 'The probability map threshold was tuned to 0.35 on the validation set, and Dice "
    "was computed on the resulting mask' (selection_data development_data).")


class AuditFactsV5(AuditFactsV4):
    audit_schema_version: Literal["0.5"]  # type: ignore[assignment]
    evaluation_is_threshold_free: bool = Field(description=(
        "True if every reported result of the evaluated model is computed over all thresholds, with no single "
        f"operating point or class decision of the model: {THRESHOLD_FREE_METRICS} (D4). Survival risk groups split "
        "at a cut-off (median, X-tile, fixed score) are a selected threshold, not threshold-free. Comparator "
        "operating points do not count; an explicit statement is not needed (C7). " + D5_SEGMENTATION))
    threshold_analyses: list[ThresholdFactsV5]  # type: ignore[assignment]

    def selected(self) -> list[ThresholdFactsV5]:
        return [a for a in self.threshold_analyses if a.kind == DecisionKind.SELECTED_THRESHOLD]

    def argmax(self) -> list[ThresholdFactsV5]:
        return [a for a in self.threshold_analyses if a.kind == DecisionKind.ARGMAX]


class ValidationAuditV5(ValidationAuditV3):
    """Derived record: v0.4's labels plus `threshold_decision_basis`, and the v0.5 facts."""

    audit_schema_version: Literal["0.5"]  # type: ignore[assignment]
    threshold_decision_basis: DecisionBasis
    facts: AuditFactsV5


def _as_v4(facts: AuditFactsV5) -> AuditFactsV4:
    """The same facts in v0.4 form, with only the selected-threshold analyses."""
    data = facts.model_dump(mode="json")
    data["audit_schema_version"] = "0.4"
    data["threshold_analyses"] = [{k: v for k, v in a.items() if k != "kind"}
                                  for a in data["threshold_analyses"] if a["kind"] == DecisionKind.SELECTED_THRESHOLD.value]
    return AuditFactsV4.model_validate(data)


def derive_audit(facts: AuditFactsV5) -> ValidationAuditV5:
    """v0.4 derivation on the selected-threshold analyses; argmax-only evaluations get `not_applicable` (D1)."""
    record = derive_audit_v4(_as_v4(facts)).model_dump(mode="python", exclude={"facts", "audit_schema_version"})
    if facts.source_scope == SourceScope.UNAVAILABLE:
        basis = DecisionBasis.NOT_ACCESSIBLE
    elif facts.evaluation_is_threshold_free:
        basis = DecisionBasis.THRESHOLD_FREE
    elif facts.selected():
        basis = DecisionBasis.SELECTED_THRESHOLD
    elif facts.argmax():
        basis = DecisionBasis.ARGMAX
        record.update(threshold_selection_status=EvidenceStatus.NOT_APPLICABLE,
                      threshold_selection_data_source=ThresholdDataSourceV3.NOT_APPLICABLE,
                      threshold_role=ThresholdRole.NOT_APPLICABLE, threshold_selection_method=None)
    else:
        basis = DecisionBasis.NOT_REPORTED
    return ValidationAuditV5(**record, audit_schema_version="0.5", threshold_decision_basis=basis, facts=facts)
