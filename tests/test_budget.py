"""Stop conditions and observability: cost cap, usage accounting, trace log, strict output schema."""
import json

import pytest

from study_audit.budget import PRICES_PER_1M, BudgetExceeded, CallTracker
from study_audit.schema_v4 import AuditFactsV4
from study_audit.structured_output import strict_json_schema


def fake_generator(input_tokens=1000, output_tokens=200, text='{"ok": true}'):
    def generate(prompt):
        generate.last_usage = {"input_tokens": input_tokens, "output_tokens": output_tokens}
        return text
    generate.last_usage = None
    return generate


def test_usage_and_cost_are_recorded(tmp_path):
    t = CallTracker("gpt-6.1-terra", trace_path=tmp_path / "t.jsonl")
    t.wrap(fake_generator(), "audit")("prompt")
    price_in, price_out = PRICES_PER_1M["gpt-6.1-terra"]
    s = t.summary()
    assert (s["calls"], s["input_tokens"], s["output_tokens"]) == (1, 1000, 200)
    assert s["cost_usd"] == pytest.approx((1000 * price_in + 200 * price_out) / 1e6)
    row = json.loads((tmp_path / "t.jsonl").read_text().splitlines()[0])
    assert row["event"] == "model_call" and row["purpose"] == "audit" and len(row["prompt_sha256"]) == 64


def test_budget_blocks_the_next_call_not_the_current_one(tmp_path):
    t = CallTracker("gpt-6.1-terra", max_usd=0.001, trace_path=tmp_path / "t.jsonl")
    call = t.wrap(fake_generator(input_tokens=2000, output_tokens=0), "audit")   # $0.002 > cap
    call("first")                                                               # allowed: under cap before the call
    with pytest.raises(BudgetExceeded):
        call("second")
    events = [json.loads(line)["event"] for line in (tmp_path / "t.jsonl").read_text().splitlines()]
    assert events == ["model_call", "budget_stop"]


def test_unknown_price_cannot_enforce_budget():
    with pytest.raises(ValueError, match="No price known"):
        CallTracker("some-unknown-model", max_usd=1.0)
    assert CallTracker("some-unknown-model").summary()["cost_usd"] is None   # tracking still works


def test_failed_call_is_recorded_and_reraised(tmp_path):
    def broken(prompt):
        raise TimeoutError("request timed out")
    t = CallTracker("gpt-6.1-terra", trace_path=tmp_path / "t.jsonl")
    with pytest.raises(TimeoutError):
        t.wrap(broken, "judge")("p")
    assert t.summary()["failed_calls"] == 1


def test_validation_attempts_are_traced(tmp_path):
    t = CallTracker("gpt-6.1-terra", trace_path=tmp_path / "t.jsonl")
    t.note_attempt("methods_only", 1, "Quote does not appear in section 'Methods'")
    t.note_attempt("methods_only", 2, None)
    rows = [json.loads(line) for line in (tmp_path / "t.jsonl").read_text().splitlines()]
    assert [(r["attempt"], r["accepted"]) for r in rows] == [(1, False), (2, True)]


def test_strict_schema_requires_every_key_and_forbids_extras():
    schema = strict_json_schema(AuditFactsV4)

    def objects(node):
        if isinstance(node, dict):
            if node.get("type") == "object" and "properties" in node:
                yield node
            for v in node.values():
                yield from objects(v)
        elif isinstance(node, list):
            for v in node:
                yield from objects(v)

    found = list(objects(schema))
    assert found
    for obj in found:
        assert obj["additionalProperties"] is False
        assert set(obj["required"]) == set(obj["properties"])
    text = json.dumps(schema)
    assert '"minLength"' not in text and '"default"' not in text and '"const"' not in text
    assert schema["properties"]["audit_schema_version"]["enum"] == ["0.4"]
