"""MCP server: tool discovery, fail-closed statuses and input checks. Offline: fake models, no network, $0."""
import asyncio
import json
from pathlib import Path

import pytest

pytest.importorskip("mcp")
from mcp import Client  # noqa: E402

from study_audit import mcp_server  # noqa: E402
from study_audit.budget import BudgetExceeded  # noqa: E402
from study_audit.pilot_run import LABEL_FIELDS  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
METHODS = json.loads((ROOT / "examples" / "v03_synthetic_methods.json").read_text(encoding="utf-8"))["Methods"]
FACTS = json.loads((ROOT / "examples" / "v04_synthetic_facts.json").read_text(encoding="utf-8"))
PID = FACTS["paper_id"]
SUPPORTS = json.dumps({"quote_label": "supports", "quote_reason": "Quote supports the claim.",
                       "context_label": "supports", "context_reason": "Context agrees with the claim."})


def fake(reply, calls=None):
    def generate(prompt):
        if calls is not None:
            calls.append(prompt)
        if isinstance(reply, Exception):
            raise reply
        return reply(prompt) if callable(reply) else reply
    return generate


def audit(**kw):
    kw.setdefault("generate", fake(json.dumps(FACTS)))
    kw.setdefault("judge", fake(SUPPORTS))
    return mcp_server.run_audit(PID, kw.pop("methods", METHODS), "https://example.org/synthetic", **kw)


def test_all_checks_pass_gives_passed_checks_with_labels_and_quotes():
    out = audit()
    assert out["status"] == "passed_checks" and out["gate"]["can_auto_release"] is True
    assert set(out["labels"]) == set(LABEL_FIELDS)
    assert out["claims"] and all(c["quotes"] and c["verdict"] for c in out["claims"])
    for c in out["claims"]:                       # every quote is verbatim in the supplied Methods
        assert all(q["quote"] in METHODS for q in c["quotes"])
    assert out["schema_version"] == mcp_server.SERVED_VERSION == "0.4"
    assert out["external_paper_search"] is False and "do not rewrite" in out["notice"]


def test_no_methods_means_no_verdict_and_no_model_call():
    calls = []
    for text in ("", "Gulshan V et al. Development and validation of a deep learning algorithm. JAMA 2016."):
        out = audit(methods=text, generate=fake(json.dumps(FACTS), calls), judge=fake(SUPPORTS, calls))
        assert out["status"] == "no_verdict" and out["labels"] is None
    assert calls == []


def test_judge_that_does_not_support_gives_needs_review():
    weak = json.dumps({"quote_label": "insufficient_evidence", "quote_reason": "Quote does not show it.",
                       "context_label": "supports", "context_reason": "Context agrees with the claim."})
    out = audit(judge=fake(weak))
    assert out["status"] == "needs_review" and out["gate"]["issues"]
    assert out["labels"] is not None              # the audit is still returned, flagged for review


def test_failed_judge_calls_fail_closed():
    out = audit(judge=fake(ConnectionError("network down")))
    assert out["status"] == "needs_review" and out["gate"]["can_auto_release"] is False
    assert all("judge_error" in c for c in out["claims"])


def test_budget_stop_is_an_error_not_a_verdict():
    out = audit(generate=fake(BudgetExceeded("Budget of $0.30 reached")))
    assert out["status"] == "error" and "budget" in out["reason"] and out["labels"] is None


def test_fabricated_quote_is_rejected():
    bad = json.loads(json.dumps(FACTS))
    bad["cohorts"][0]["evidence"][0]["quote"] = "This sentence is not in the Methods at all."
    out = audit(generate=fake(json.dumps(bad)))
    assert out["status"] == "error" and out["labels"] is None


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
            assert data["schema_version"] == "0.4" and data["labels"] == list(LABEL_FIELDS)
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
    assert out["status"] == "passed_checks" and out["cost_usd"] > 0
    monkeypatch.setenv("STUDY_AUDIT_MCP_MAX_USD", "0.001")      # below the first call's cost
    capped = mcp_server.audit_methods(PID, METHODS)
    assert capped["status"] in ("error", "needs_review") and capped["status"] != "passed_checks"
