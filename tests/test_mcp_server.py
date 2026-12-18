"""MCP server: tool discovery, the user's paragraph, per-label release, fail-closed statuses and input checks.
Offline: fake models, no network, $0."""
import asyncio
import json
from pathlib import Path

import pytest

pytest.importorskip("mcp")
from mcp import Client  # noqa: E402

from study_audit import mcp_server  # noqa: E402
from study_audit.budget import BudgetExceeded  # noqa: E402
from study_audit.pilot_run import LABEL_FIELDS  # noqa: E402
from study_audit.release import RELEASE_FIELDS  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
METHODS = json.loads((ROOT / "examples" / "v03_synthetic_methods.json").read_text(encoding="utf-8"))["Methods"]
FACTS = json.loads((ROOT / "examples" / "v04_synthetic_facts.json").read_text(encoding="utf-8"))
FACTS["audit_schema_version"] = "0.6"                 # the example is v0.4; v0.6 also names each analysis's kind
for _a in FACTS["threshold_analyses"]:
    _a["kind"] = "selected_threshold"
PID = FACTS["paper_id"]
SUPPORTS = json.dumps({"quote_label": "supports", "quote_reason": "Quote supports the claim.",
                       "context_label": "supports", "context_reason": "Context agrees with the claim."})


def fake(reply, calls=None):
    def generate(prompt):
        if calls is not None:
            calls.append(prompt)
        r = reply.pop(0) if isinstance(reply, list) else reply
        if isinstance(r, Exception):
            raise r
        return r(prompt) if callable(r) else r
    return generate


def audit(**kw):
    kw.setdefault("generate", fake(json.dumps(FACTS)))
    kw.setdefault("judge", fake(SUPPORTS))
    return mcp_server.run_audit(PID, kw.pop("methods", METHODS), "https://example.org/synthetic", **kw)


def test_user_gets_one_paragraph_and_developers_get_the_labels():
    out = audit()
    assert out["status"] == "answered" and out["schema_version"] == mcp_server.SERVED_VERSION == "0.6"
    answer = out["answer"]
    paragraph, _, sources = answer.partition("\n\nSources\n")
    assert "\n" not in paragraph and "expert review" not in answer
    assert "[1]" in paragraph and sources.startswith("[1] Methods")
    for c in out["details"]["citations"]:                         # every cited quote is verbatim in the Methods
        assert all(q["quote"] in METHODS and q["start"] == METHODS.find(q["quote"]) for q in c["quotes"])
    assert not any(f in answer for f in RELEASE_FIELDS)          # no label names in the user's text
    assert "potential_concern" not in answer and "no_concern_identified" not in answer
    d = out["details"]
    assert d["runs"] == 3 and len(d["run_results"]) == 3 and set(d["labels"]) == set(RELEASE_FIELDS)
    for run in d["run_results"]:                                   # every quote is verbatim in the Methods
        assert all(q["quote"] in METHODS for c in run["claims"] for q in c["quotes"])
    assert d["labels"]["leakage_concern"]["status"] == "needs_review"   # always reviewed
    assert out["external_paper_search"] is False and "do not show it" in out["notice"]
    assert "labels" not in out and "claims" not in out             # nothing label-shaped at the top level


def test_disagreeing_runs_add_a_caution_and_never_state_it_plainly():
    from study_audit.answer import CHECK, compose_answer
    from study_audit.release import release_labels
    base = {"validation_type": "internal_validation", "external_validation_status": "not_reported_in_accessible_text",
            "external_data_independence": "not_applicable", "external_independence_scope": "not_applicable",
            "development_tuning_status": "reported", "threshold_decision_basis": "threshold_free",
            "leakage_concern": "potential_concern", "leakage_procedure_summary": "Slices of one scan were split at random."}
    agree = [dict(base) for _ in range(3)]
    plain = compose_answer(release_labels(agree, fields=list(base)[:-1]), agree)
    assert CHECK not in plain.split("There may be")[0]            # agreed validation and threshold: stated plainly
    assert "There may be a data-leakage risk. Slices of one scan were split at random." in plain
    assert "worth checking by a person" in plain                   # leakage is always reviewed
    split = [dict(base), dict(base), {**base, "threshold_decision_basis": "not_reported"}]
    hedged = compose_answer(release_labels(split, fields=list(base)[:-1]), split)
    assert "do not depend on a chosen decision threshold. " + CHECK in hedged
    none = [dict(base), {**base, "validation_type": "external_validation"}, {**base, "validation_type": "unclear"}]
    assert compose_answer(release_labels(none, fields=list(base)[:-1]), none).startswith(
        "The audit could not reach a consistent answer about how the model was tested.")


def test_no_methods_means_no_verdict_and_no_model_call():
    calls = []
    for text in ("", "Gulshan V et al. Development and validation of a deep learning algorithm. JAMA 2016."):
        out = audit(methods=text, generate=fake(json.dumps(FACTS), calls), judge=fake(SUPPORTS, calls))
        assert out["status"] == "no_verdict" and out["details"] is None and "not available" in out["answer"]
    assert calls == []


def test_judge_findings_are_notes_for_developers_not_in_the_answer():
    weak = json.dumps({"quote_label": "insufficient_evidence", "quote_reason": "Quote does not show it.",
                       "context_label": "supports", "context_reason": "Context agrees with the claim."})
    out = audit(judge=fake(weak))
    assert out["status"] == "answered"
    notes = [n for d in out["details"]["labels"].values() for n in d["judge_notes"]]
    assert notes and "insufficient" not in out["answer"]


def test_failed_judge_calls_still_answer_with_errors_recorded():
    out = audit(judge=fake(ConnectionError("network down")))
    assert out["status"] == "answered"
    assert all("judge_error" in c for r in out["details"]["run_results"] for c in r["claims"])


def test_budget_stop_is_an_error_not_a_verdict():
    out = audit(generate=fake(BudgetExceeded("Budget of $0.30 reached")))
    assert out["status"] == "error" and "budget" in out["reason"] and out["answer"] is None


def test_one_finished_run_is_not_enough():
    bad = "not json"
    out = audit(generate=fake([json.dumps(FACTS)] + [bad] * 10))
    assert out["status"] == "error" and "only 1 of 3" in out["reason"] and out["answer"] is None


def test_fabricated_quote_is_rejected():
    bad = json.loads(json.dumps(FACTS))
    bad["cohorts"][0]["evidence"][0]["quote"] = "This sentence is not in the Methods at all."
    out = audit(generate=fake(json.dumps(bad)))
    assert out["status"] == "error" and out["answer"] is None


def test_input_limits_and_missing_model():
    assert audit(methods="x" * (mcp_server.MAX_METHODS_CHARS + 1))["status"] == "error"
    assert mcp_server.run_audit("", METHODS, generate=fake("{}"), judge=fake("{}"))["status"] == "error"
    assert audit(generate=None)["status"] == "error"


def test_mcp_client_discovers_both_tools_and_calls_get_rubric():
    async def main():
        async with Client(mcp_server.server) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert set(tools) == {"audit_methods", "get_rubric"}
            props = tools["audit_methods"].input_schema["properties"]
            assert {"paper_id", "methods_text", "source_url"} <= set(props)
            assert tools["audit_methods"].annotations.read_only_hint is True
            result = await client.call_tool("get_rubric", {})
            data = result.structured_content
            assert data["schema_version"] == "0.6" and data["labels"] == list(LABEL_FIELDS)
            assert "facts in, labels by code" in data["rubric_markdown"]
    asyncio.run(main())


def test_mcp_tool_call_with_short_methods_returns_no_verdict(monkeypatch):
    called = []
    monkeypatch.setattr(mcp_server, "_live_models", lambda: called.append(1) or (None, None, None))
    async def main():
        async with Client(mcp_server.server) as client:
            result = await client.call_tool("audit_methods", {"paper_id": "PMID:1", "methods_text": "too short"})
            assert result.structured_content["status"] == "no_verdict"
    asyncio.run(main())


def test_live_wiring_reports_cost_and_enforces_the_cap(monkeypatch):
    """audit_methods with the real tracker and a fake OpenAI client: the cost is reported, and the cap stops calls."""
    def generator(model, *, instructions, **_):
        def call(prompt):
            call.last_usage = {"input_tokens": 4000, "output_tokens": 800}
            return json.dumps(FACTS) if instructions.startswith("Audit ONLY") else SUPPORTS
        call.last_usage = None
        return call
    monkeypatch.setattr(mcp_server, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr(mcp_server, "openai_generator", generator)
    monkeypatch.setenv("OPENAI_API_KEY", "TEST_KEY_NEVER_SENT")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-6.1-terra")
    out = mcp_server.audit_methods(PID, METHODS)
    assert out["status"] == "answered" and out["cost_usd"] > 0
    monkeypatch.setenv("STUDY_AUDIT_MCP_MAX_USD", "0.001")      # below the first call's cost
    capped = mcp_server.audit_methods(PID, METHODS)
    assert capped["status"] == "error" and capped["answer"] is None


def test_locate_points_to_subheading_and_paragraph():
    from study_audit.answer import locate
    text = "Materials and Methods\nPatients\nFirst para.\nSecond para with the quote here.\nStatistical Analysis\nOnly para."
    assert locate("the quote here", text)["where"] == "Methods › Patients, paragraph 2"
    assert locate("Only para", text)["where"] == "Methods › Statistical Analysis, paragraph 1"
    assert locate("b sentence", "A sentence.\nThe b sentence.")["where"] == "Methods, paragraph 2"
    assert locate("not there", text) == {"where": "Methods", "start": None}


def test_not_described_sentences_carry_no_citation():
    from study_audit.answer import build_answer
    from study_audit.release import release_labels
    a = {"validation_type": "unclear", "development_tuning_status": "not_reported_in_accessible_text",
         "threshold_decision_basis": "not_reported", "leakage_concern": "not_assessable",
         "facts": {"leakage_quotes": [{"section": "Methods", "quote": "unused"}]}}
    runs = [a, a, a]
    out = build_answer(release_labels(runs, fields=[k for k in a if k != "facts"]), runs, "x")
    assert out["citations"] == [] and "[" not in out["text"] and "Sources" not in out["text"]
