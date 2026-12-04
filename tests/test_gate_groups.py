"""Gate fix: fact-based audits are judged per claim with ALL of the claim's quotes (labels unchanged)."""
import json
from pathlib import Path

import pytest

from study_audit import evidence as ev
from study_audit.gate import assess_evidence_quality
from study_audit.schema_v4 import AuditFactsV4, derive_audit

ROOT = Path(__file__).resolve().parents[1]


def gold_audit(path):
    return derive_audit(AuditFactsV4.model_validate(json.loads((ROOT / path).read_text())["facts"]))


def test_leakage_claim_gets_every_leakage_quote():
    audit = gold_audit("gold/discovery_v04/d_leakage_positive_26161639.json")      # c075: SMOTE + 262/262 + CV split
    units = ev.fact_claim_groups(audit)
    leak = [u for u in units if u["supports_field"] == "leakage_concern"]
    assert len(leak) == 1 and len(leak[0]["quotes"]) == 3
    assert "262 preterm/262 term" in leak[0]["quote"] and "ten equal subsets" in leak[0]["quote"]


def test_each_evaluation_cohort_is_its_own_claim_with_its_own_quotes():
    audit = gold_audit("gold/discovery_v04/d_temporal_38971777.json")             # c007: temporal + cross-database
    ext = [u for u in ev.fact_claim_groups(audit) if u["supports_field"] == "external_validation"]
    assert len(ext) == 2
    assert any("later time period" in u["claim"] for u in ext) and any("different data source" in u["claim"] for u in ext)
    temporal = next(u for u in ext if "later time period" in u["claim"])
    assert "2017 to 2019" in temporal["quote"]


def test_no_claims_for_coverage_statements():
    audit = gold_audit("gold/discovery_v04/d_survival_37215773.json")             # threshold-free, no leakage concern
    fields = {u["supports_field"] for u in ev.fact_claim_groups(audit)}
    assert "threshold_selection" not in fields and "leakage_concern" not in fields


def test_claim_units_dispatch_keeps_legacy_pairs_for_old_versions():
    class Legacy:  # an audit without facts (v0.1-v0.3)
        facts = None
    with pytest.raises(AttributeError):
        ev.claim_units(Legacy())            # falls through to audit_claim_pairs, which needs a real legacy audit
    audit = gold_audit("gold/discovery_v04/d_leakage_positive_26161639.json")
    assert all(u["case_id"].startswith("G") for u in ev.claim_units(audit))


def test_group_context_is_bounded_and_contains_every_quote():
    sections = {"Methods": "A. " * 3000 + "First quote here. " + "B. " * 3000 + "Second quote here. " + "C. " * 3000}
    quotes = [{"section": "Methods", "quote": "First quote here."}, {"section": "Methods", "quote": "Second quote here."}]
    ctx = ev.extract_group_context(quotes, sections, window_chars=50, max_chars=500)
    assert "First quote here." in ctx and "Second quote here." in ctx and "[…]" in ctx and len(ctx) < 400
    short = {"Methods": "Short methods. First quote here."}
    assert ev.extract_group_context([quotes[0]], short) == short["Methods"]
    with pytest.raises(ValueError, match="verbatim"):
        ev.extract_group_context([{"section": "Methods", "quote": "absent"}], short)


def test_group_prompt_lists_all_quotes_and_judge_retries_bad_json():
    calls = []

    def gen(prompt):
        calls.append(prompt)
        if len(calls) == 1:
            return "not json"
        return json.dumps({"quote_label": "supports", "quote_reason": "both quotes together establish it",
                           "context_label": "supports", "context_reason": "context agrees with quotes"})
    v = ev.judge_group_with_context(["q one.", "q two."], "claim", "q one. q two.", gen)
    assert v.quote_label.value == "supports" and len(calls) == 2
    assert '"q one."' in calls[0] and '"q two."' in calls[0] and "read together" in calls[0]


def test_gate_passes_when_every_grouped_claim_is_supported_and_holds_otherwise():
    audit = gold_audit("gold/discovery_v04/d_leakage_positive_26161639.json")
    units = ev.claim_units(audit)
    ok = {"quote_label": "supports", "quote_reason": "x" * 10, "context_label": "supports", "context_reason": "x" * 10}
    rows = [{**u, "verdict": ok} for u in units]
    gate = assess_evidence_quality(audit, rows)
    assert gate.status == "passed_checks" and gate.can_auto_release and gate.total_pairs == len(units)
    rows[0] = {**rows[0], "verdict": {**ok, "quote_label": "insufficient_evidence"}}
    assert assess_evidence_quality(audit, rows).status == "needs_review"
    rows[0] = {**units[0], "quote": "tampered", "verdict": ok}
    assert any(i["issue"] == "verdict_pair_mismatch" for i in assess_evidence_quality(audit, rows).issues)


def test_negative_labels_get_checkable_claims_and_free_text_is_not_judged():
    audit = gold_audit("gold/discovery_v04/d_cv_only_38983780.json")             # c016: threshold insufficient, tuning reported
    units = ev.fact_claim_groups(audit)
    thr = [u for u in units if u["supports_field"] == "threshold_selection"]
    assert len(thr) == 1 and "yes/no decisions for a two-class outcome" in thr[0]["claim"] and "not stated" not in thr[0]["claim"]
    tuning = next(u for u in units if u["supports_field"] == "development_tuning")
    assert audit.development_tuning_method not in tuning["claim"]                # model free text stays out of claims
    leak = gold_audit("gold/discovery_v04/d_leakage_positive_26161639.json")
    claim = next(u for u in ev.fact_claim_groups(leak) if u["supports_field"] == "leakage_concern")["claim"]
    assert leak.leakage_procedure_summary not in claim
