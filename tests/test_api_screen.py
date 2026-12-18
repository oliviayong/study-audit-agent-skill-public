"""Blind API screens: one independent call per paper, resumable, bounded by a token budget (no network)."""
import csv
import json

from study_audit import api_screen as s

CONFIG = {"strata": {"cv_only": {"covers": "CV only"}}}
ROWS = [{"candidate_id": f"c{i}", "stratum": "cv_only", "pmid": str(i), "title": f"T{i}", "pub_types": "", "journal": ""}
        for i in range(1, 4)]


def fake(answers):
    seen = []
    def call(system, user):
        seen.append(user)
        return answers.pop(0), {"input_tokens": 100, "output_tokens": 10}
    return call, seen


def setup(monkeypatch, tmp_path):
    monkeypatch.setattr(s, "ABSTRACTS", tmp_path / "abs")
    monkeypatch.setattr(s, "fetch_abstract", lambda pmid: f"abstract {pmid}")
    monkeypatch.setattr(s, "cached_abstract", lambda pmid: f"abstract {pmid}")


def ok(label):
    return json.dumps({"eligible": label, "failed_criteria": [], "reason": "r"})


def test_one_paper_per_call_and_resumable(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    call, seen = fake([ok("yes"), ok("no"), "```json\n" + ok("unsure") + "\n```"])
    res = s.screen_provider("gemini", ROWS, CONFIG, call=call, out_dir=tmp_path, trace_dir=tmp_path)
    assert res["failures"] == [] and len(seen) == 3
    assert all(f"abstract {i}" in u and sum(f"abstract {j}" in u for j in range(1, 4)) == 1 for i, u in zip(range(1, 4), seen))
    rows = list(csv.DictReader((tmp_path / "gemini_round4.csv").open()))
    assert [r["gemini_eligible"] for r in rows] == ["yes", "no", "unsure"]
    call2, seen2 = fake([])
    s.screen_provider("gemini", ROWS, CONFIG, call=call2, out_dir=tmp_path, trace_dir=tmp_path)
    assert seen2 == []                                   # nothing re-screened


def test_unparsable_is_retried_once_then_recorded_as_failure(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    call, _ = fake(["not json", ok("yes"), "bad", "bad again", ok("no")])
    res = s.screen_provider("grok", ROWS, CONFIG, call=call, out_dir=tmp_path, trace_dir=tmp_path)
    assert [f["candidate_id"] for f in res["failures"]] == ["c2"]
    rows = list(csv.DictReader((tmp_path / "grok_round4.csv").open()))
    assert [r["candidate_id"] for r in rows] == ["c1", "c3"]


def test_token_budget_stops_the_provider(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    call, seen = fake([ok("yes"), ok("yes"), ok("yes")])
    res = s.screen_provider("kimi", ROWS, CONFIG, call=call, budget=s.TokenBudget(150), out_dir=tmp_path, trace_dir=tmp_path)
    assert len(seen) == 2 and "token budget" in res["failures"][-1]["error"]


def test_screeners_are_pinned_and_differ_from_the_audited_model():
    for p in s.PROVIDERS.values():
        assert "latest" not in p["screen_model"] and "latest" not in p["gold_model"]
        assert not p["screen_model"].startswith("gpt-")
