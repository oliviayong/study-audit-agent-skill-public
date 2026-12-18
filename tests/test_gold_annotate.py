"""Round-2 gold by API: blind one-paper calls, one repair round, holdout2 blocked, four-way comparison."""
import json

import pytest

from study_audit import gold_annotate as ga, gold_tools
from study_audit.api_screen import TokenBudget
from study_audit.gold_tools import gold_dir

SRC = "d_multiclass_argmax_38887841"             # a reviewed discovery gold record, reused as valid facts
PAPER = {"paper_key": "d2_survival_1", "set": "discovery2", "stratum": "survival", "pmid": "1", "pmcid": "PMC1",
         "title": "T", "license": "cc by"}


def facts():
    return json.loads((gold_dir("discovery", "0.5") / f"{SRC}.json").read_text())["facts"]


@pytest.fixture
def env(tmp_path, monkeypatch):
    from study_audit.schema_v5 import AuditFactsV5
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    (inputs / f"{PAPER['paper_key']}_methods.txt").write_text(
        " ".join(q.quote for q in AuditFactsV5.model_validate(facts()).all_quotes()))
    monkeypatch.setattr(ga, "WORK", inputs / "gold_r2")
    (inputs / "gold_r2" / "discovery2" / "papers").mkdir(parents=True)
    (inputs / "gold_r2" / "discovery2" / "papers" / f"{PAPER['paper_key']}.md").write_text("PACKET")
    return inputs, tmp_path / "traces"


def reply(f):
    return "```json\n" + json.dumps({"paper_key": PAPER["paper_key"], "evidence_location": {}, "facts": f,
                                     "notes": "n"}) + "\n```"


def test_valid_reply_is_saved_after_one_call(env):
    inputs, traces = env
    seen = []
    def call(messages):
        seen.append(messages)
        return reply(facts()), {"input_tokens": 10, "output_tokens": 5}
    res = ga.annotate_provider("gemini", [PAPER], "discovery2", call=call, inputs=inputs, trace_dir=traces)
    assert res["saved"] == [PAPER["paper_key"]] and len(seen) == 1
    assert seen[0] == [{"role": "user", "content": "PACKET"}]          # one paper, nothing else
    assert (ga.work_dir("discovery2") / "gemini_output" / f"{PAPER['paper_key']}.json").exists()
    assert "PACKET" not in (traces / "discovery2_gemini.jsonl").read_text()   # traces hold no text
    # resumable: a second run makes no call
    ga.annotate_provider("gemini", [PAPER], "discovery2", call=lambda m: 1 / 0, inputs=inputs, trace_dir=traces)


def test_non_verbatim_quote_gets_one_repair_round(env):
    inputs, traces = env
    bad = facts()
    bad["leakage_quotes"][0]["quote"] = "A paraphrase that is not in the paper."
    replies = iter([reply(bad), reply(facts())])
    calls = []
    def call(messages):
        calls.append(messages)
        return next(replies), {"input_tokens": 1, "output_tokens": 1}
    res = ga.annotate_provider("grok", [PAPER], "discovery2", call=call, inputs=inputs, trace_dir=traces)
    assert res["saved"] == [PAPER["paper_key"]] and len(calls) == 2
    assert "verbatim" in calls[1][-1]["content"] and calls[1][-2]["role"] == "assistant"


def test_still_invalid_after_repair_is_kept_aside(env):
    inputs, traces = env
    res = ga.annotate_provider("kimi", [PAPER], "discovery2", call=lambda m: ("not json", {"input_tokens": 1, "output_tokens": 1}),
                               inputs=inputs, trace_dir=traces)
    assert res["invalid"] and not res["saved"]
    assert (ga.work_dir("discovery2") / "kimi_output" / f"{PAPER['paper_key']}.invalid.txt").exists()


def test_token_budget_stops_the_provider(env):
    inputs, traces = env
    res = ga.annotate_provider("gemini", [PAPER], "discovery2", call=lambda m: 1 / 0, budget=TokenBudget(0),
                               inputs=inputs, trace_dir=traces)
    assert "token budget" in res["failed"][0]["error"]


def test_holdout2_gold_uses_the_frozen_v06_rubric_only():
    from study_audit import review
    packet = review.build_packet(PAPER, "x", "holdout2")
    assert "Rubric v0.6, frozen" in packet and "**frozen 2026-12-17**" in packet
    assert '"audit_schema_version": "0.5"' not in packet and '"audit_schema_version": "0.6"' in packet
    assert ga.RUBRIC_VERSIONS["holdout2"] == "0.6" and gold_tools.HOLDOUT2_GOLD_VERSIONS == ("0.5", "0.6")
    with pytest.raises(SystemExit):                       # no unfrozen or old rubric for holdout2 gold
        gold_tools.main(["template", "--set", "holdout2", "--version", "0.4"])
    with pytest.raises(SystemExit, match="frozen arms"):   # only the two frozen arms may run on holdout2
        from study_audit import pilot_run
        pilot_run.main(["run", "--mode", "preview", "--set", "holdout2", "--schema-version", "0.4"])


def test_nd_licence_quotes_are_not_redistributable():
    rec = gold_tools.template_record({**PAPER, "set": "holdout2", "license": "CC BY-NC-ND"}, "0.6")
    assert rec["source"]["quotes_redistributable"] is False
    assert gold_tools.template_record({**PAPER, "set": "holdout2", "license": "CC BY"}, "0.6")["source"]["quotes_redistributable"]


def test_round2_sets_read_the_round2_assignment():
    keys = [p["paper_key"] for p in gold_tools.papers_in("discovery2")]
    assert len(keys) == 65 and all(k.startswith("d2_") for k in keys)
    assert len(gold_tools.papers_in("holdout2")) == 100 and len(gold_tools.papers_in("holdout")) == 20


def test_summary_flags_claude_alone_and_counts_agreement():
    from study_audit.review import FIELDS
    base = {f: "a" for f in FIELDS}
    claude = dict(base, leakage_concern="x")
    src = {n: {"labels": dict(base), "facts": None, "location": {}, "notes": ""} for n in ("gemini", "grok", "kimi")}
    src["claude"] = {"labels": claude, "facts": None, "location": {}, "notes": ""}
    rep = {"set": "discovery2", "providers": ["gemini", "grok", "kimi"], "papers_complete": 1,
           "fields_unanimous": len(FIELDS) - 1, "fields_total": len(FIELDS),
           "papers": {"p": {"title": "T", "stratum": "s", "sources": src, "problems": {},
                            "disagreements": ["leakage_concern"], "location_disagreements": []}}}
    sm = ga.summarize(rep)
    assert sm["claude_alone"] == [("p", "leakage_concern", "x", "a")]
    assert sm["pair"]["gemini"] == [len(FIELDS) - 1, len(FIELDS)]
    assert "只有 Claude 不同" in ga.render_report(rep)
