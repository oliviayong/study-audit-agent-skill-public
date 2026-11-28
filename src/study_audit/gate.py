"""Conservative, inspectable quality gate for one Study Audit result.

Does not auto-edit citations or assertions. A fallible LLM judge verdict is not
expert validation; this gate only enforces how those verdicts are acted upon.
"""
from __future__ import annotations
from typing import Any, Iterable
from pydantic import BaseModel, ConfigDict
from .evidence import audit_claim_pairs


class EvidenceQualityGate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str  # passed_checks | needs_review | not_checked
    can_auto_release: bool
    checked_pairs: int
    total_pairs: int
    issues: list[dict[str, Any]]
    limitations: list[str]


def assess_evidence_quality(audit, verdict_rows: Iterable[dict] | None) -> EvidenceQualityGate:
    """Require quote support even when surrounding context supports a broader claim.

    Missing or malformed/extra verdicts are review issues. This is a gate for
    presenting *audited claims as verified*, not a claim the paper is accurate.
    """
    pairs = audit_claim_pairs(audit)
    limitations = [
        "A second LLM judgment does not establish scientific truth or clinical validity.",
        "The context window may exclude other relevant passages and the supplement.",
    ]
    if verdict_rows is None:
        return EvidenceQualityGate(
            status="not_checked", can_auto_release=False, checked_pairs=0,
            total_pairs=len(pairs), issues=[], limitations=limitations)

    rows = list(verdict_rows)
    by_id = {}
    issues: list[dict] = []
    for row in rows:
        cid = row.get("case_id")
        if cid in by_id:
            issues.append({"case_id": cid, "issue": "duplicate_verdict"})
        else:
            by_id[cid] = row
    expected_ids = {p["case_id"] for p in pairs}
    for cid in by_id.keys() - expected_ids:
        issues.append({"case_id": cid, "issue": "unexpected_verdict"})

    checked = 0
    for pair in pairs:
        cid = pair["case_id"]
        row = by_id.get(cid)
        if row is None:
            issues.append({"case_id": cid, "field": pair["supports_field"], "issue": "missing_verdict"})
            continue
        # Prevent merging a judgment about an unrelated quote or claim.
        if any(row.get(k) != pair[k] for k in ("paper_id", "section", "quote", "claim", "supports_field")):
            issues.append({"case_id": cid, "field": pair["supports_field"], "issue": "verdict_pair_mismatch"})
            continue
        verdict = row.get("verdict") or {}
        q = verdict.get("quote_label")
        c = verdict.get("context_label")
        if q not in {"supports", "contradicts", "insufficient_evidence"} or c not in {
            "supports", "contradicts", "insufficient_evidence"}:
            issues.append({"case_id": cid, "field": pair["supports_field"], "issue": "invalid_verdict"})
            continue
        checked += 1
        if q == "supports" and c == "supports":
            continue
        if q == "contradicts" or c == "contradicts":
            issue = "claim_contradicted_or_inconsistent"
        elif q != "supports" and c == "supports":
            issue = "citation_needs_revision"
        else:
            issue = "insufficient_support_in_supplied_context"
        issues.append({"case_id": cid, "field": pair["supports_field"],
                       "issue": issue, "quote_label": q, "context_label": c})

    # A coverage caveat: no_concern is not proof that all leakage routes were excluded.
    if audit.leakage_concern.value == "no_concern_identified":
        limitations.append("'no_concern_identified' applies only to assessed reported steps, not the full research pipeline.")

    if not pairs:
        issues.append({"case_id": None, "issue": "no_assessable_claim_pairs"})
    status = "needs_review" if issues else "passed_checks"
    return EvidenceQualityGate(status=status, can_auto_release=(status == "passed_checks"),
                               checked_pairs=checked, total_pairs=len(pairs),
                               issues=issues, limitations=limitations)
