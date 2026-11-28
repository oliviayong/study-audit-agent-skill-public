import json
from pathlib import Path

from study_audit.evaluate import read_jsonl

ROOT = Path(__file__).resolve().parents[1]


def test_manual_claim_quote_gold_uses_real_local_excerpts():
    cases = {c['paper_id']: c for c in read_jsonl(ROOT / 'gold' / 'gold_cases.jsonl')}
    pairs = read_jsonl(ROOT / 'gold' / 'claim_quote_pairs.jsonl')
    assert len(pairs) == 7
    assert {p['gold_support'] for p in pairs} == {'supports', 'contradicts', 'insufficient_evidence'}
    for pair in pairs:
        assert pair['quote'] in cases[pair['paper_id']]['sections']['Methods']
        assert pair['reason']
