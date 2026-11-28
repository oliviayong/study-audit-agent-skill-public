"""Context addition must NOT hide quote-only failures or fabricate source text."""
import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from study_audit.evidence import (
    ContextSupportVerdict, build_context_judge_prompt,
    extract_quote_context, judge_pair_with_context,
)

ROOT = Path(__file__).resolve().parents[1]


def valid_judgment():
    return {
        "quote_label": "insufficient_evidence",
        "quote_reason": "Collection of patients alone says nothing about validation.",
        "context_label": "supports",
        "context_reason": "Neighboring Methods report an 80/20 split for internal testing.",
    }


def test_returns_full_short_methods_and_keeps_quote_verbatim():
    source = json.loads((ROOT / "examples" / "methods_001.json").read_text())
    quote = "We collected gene expression data from 200 patients."
    assert extract_quote_context(quote, source) == source["Methods"]


def test_long_methods_context_bounded_around_exact_quote():
    quote = "The test set was held out."
    methods = "A" * 2000 + quote + "B" * 2000
    result = extract_quote_context(quote, {"Methods": methods}, window_chars=400,
                                   max_chars=400)
    assert quote in result and result in methods and len(result) <= 400
    assert "A" in result and "B" in result


def test_reject_missing_quote_or_section_and_zero_bound():
    with pytest.raises(ValueError, match="verbatim"):
        extract_quote_context("not actually here", {"Methods": "real content"})
    with pytest.raises(ValueError, match="Missing section"):
        extract_quote_context("a", {"Results": "a"})
    with pytest.raises(ValueError, match="exceeds"):
        extract_quote_context("long quote", {"Methods": "long quote"}, max_chars=4)
    with pytest.raises(ValueError, match="max_chars"):
        extract_quote_context("a", {"Methods": "a"}, max_chars=0)


def test_two_scopes_are_retained_distinctly():
    quote = "We collected data from 200 patients."
    context = quote + " We evaluated an independent 20% test set."
    claim = "The paper used a held-out test set."
    prompts = []
    def fake_gen(prompt):
        prompts.append(prompt)
        return json.dumps(valid_judgment())
    result = judge_pair_with_context(quote, claim, context, fake_gen)
    assert result.quote_label.value == "insufficient_evidence"
    assert result.context_label.value == "supports"
    assert len(prompts) == 1
    assert '"methods_context"' in prompts[0]
    assert "gold_support" not in prompts[0]
    assert "If the context supports a claim but the quote does not" in prompts[0]


def test_context_judge_retries_malformed_only():
    generated = iter(["wrong-json", json.dumps(valid_judgment())])
    seen = []
    def fake_gen(prompt):
        seen.append(prompt)
        return next(generated)
    r = judge_pair_with_context("hello", "test", "hello world", fake_gen)
    assert r.context_label.value == "supports"
    assert len(seen) == 2
    assert "Prior JSON/schema error" in seen[1]


def test_schema_rejects_missing_context_verdict():
    with pytest.raises(ValidationError):
        ContextSupportVerdict.model_validate({"quote_label": "supports", "quote_reason": "Clear quote."})


def test_legacy_prompt_unchanged():
    from study_audit.evidence import build_judge_prompt
    assert '"methods_context"' not in build_judge_prompt("x", "y")
    with pytest.raises(ValueError, match="Context must"):
        build_context_judge_prompt("missing", "a claim", "not containing the quote")


def test_preview_context_mode_contains_original_source(capsys, monkeypatch):
    from study_audit import check_evidence as check_audit_evidence
    monkeypatch.setattr(sys, "argv", ["check_audit_evidence.py", "--mode", "preview", "--scope", "methods"])
    check_audit_evidence.main()
    output = capsys.readouterr().out
    assert '"methods_context"' in output
    assert "We then randomly split patients into 80% training" in output
    assert "Preview only" in output


def test_live_context_mode_with_fake_judge(monkeypatch, tmp_path):
    from study_audit import check_evidence as check_audit_evidence
    captured = []
    def fake_openai_generator(model_id, *, instructions):
        assert "both the exact quote" in instructions
        def generate(prompt):
            captured.append(prompt)
            return json.dumps(valid_judgment())
        return generate
    monkeypatch.setattr(check_audit_evidence, "openai_generator", fake_openai_generator)
    monkeypatch.setattr(sys, "argv", ["check_audit_evidence.py", "--mode", "live", "--scope", "methods", "--out", str(tmp_path / "result.json")])
    monkeypatch.setenv("OPENAI_API_KEY", "FAKE_KEY_NOT_SENT")
    monkeypatch.setenv("OPENAI_MODEL", "fake-model")
    check_audit_evidence.main()
    result = json.loads((tmp_path / "result.json").read_text())
    assert result["scope"] == "methods"
    assert len(result["results"]) == len(captured) == 3
    assert result["results"][0]["verdict"]["context_label"] == "supports"
