"""Reasoning effort is sent explicitly and every call records the sampling settings the API reports."""
import sys
import types
from types import SimpleNamespace

from study_audit import entailment_eval as ee
from study_audit.budget import CallTracker


class FakeResponses:
    def __init__(self):
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(output_text="{}", model="m-1", temperature=1.0, top_p=0.98,
                               reasoning=SimpleNamespace(effort=(kwargs.get("reasoning") or {}).get("effort")),
                               usage=SimpleNamespace(input_tokens=10, output_tokens=2))


def fake_openai(monkeypatch):
    responses = FakeResponses()
    mod = types.ModuleType("openai")
    mod.OpenAI = lambda **kw: SimpleNamespace(responses=responses)
    monkeypatch.setitem(sys.modules, "openai", mod)
    return responses


def test_default_effort_is_medium_and_sent(monkeypatch):
    monkeypatch.delenv("OPENAI_REASONING_EFFORT", raising=False)
    responses = fake_openai(monkeypatch)
    gen = ee.openai_generator("m")
    gen("hi")
    assert responses.kwargs["reasoning"] == {"effort": "medium"}
    assert "temperature" not in responses.kwargs
    assert gen.last_settings == {"model": "m-1", "temperature": 1.0, "top_p": 0.98, "reasoning_effort": "medium"}


def test_effort_from_env_and_none_sends_nothing(monkeypatch):
    responses = fake_openai(monkeypatch)
    monkeypatch.setenv("OPENAI_REASONING_EFFORT", "high")
    ee.openai_generator("m")("hi")
    assert responses.kwargs["reasoning"] == {"effort": "high"}
    monkeypatch.setenv("OPENAI_REASONING_EFFORT", "none")
    ee.openai_generator("m")("hi")
    assert "reasoning" not in responses.kwargs


def test_trace_records_sampling(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_REASONING_EFFORT", raising=False)
    fake_openai(monkeypatch)
    tracker = CallTracker("gpt-6.1-terra", trace_path=tmp_path / "t.jsonl")
    tracker.wrap(ee.openai_generator("gpt-6.1-terra"), "audit")("hi")
    row = tracker.calls[-1]
    assert row["sampling"]["temperature"] == 1.0 and row["sampling"]["reasoning_effort"] == "medium"
    assert '"sampling"' in (tmp_path / "t.jsonl").read_text()
