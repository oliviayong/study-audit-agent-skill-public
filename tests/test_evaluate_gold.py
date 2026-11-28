"""ground-truth and evaluator tests. No LLM or network calls."""
import copy
import json
from pathlib import Path

import pytest

from study_audit.evaluate import read_jsonl, evaluate, per_field_scores
from study_audit.audit import parse_and_check

ROOT = Path(__file__).resolve().parents[1]
CASES = read_jsonl(ROOT / 'gold' / 'gold_cases.jsonl')
PREDICTIONS = read_jsonl(ROOT / 'gold' / 'predictions_demo.jsonl')


def test_gold_has_unique_cases_and_required_fields():
    assert len(CASES) == 8
    assert len({c['paper_id'] for c in CASES}) == len(CASES)
    for case in CASES:
        assert case['sections']['Methods']
        assert set(case['gold']) == {
            'validation_type', 'external_validation_status',
            'external_data_independence', 'leakage_concern'}
        assert case['annotation_rationale']


def test_all_demo_predictions_pass_structure_and_quote_grounding():
    sources = {c['paper_id']: c['sections'] for c in CASES}
    for pred in PREDICTIONS:
        parse_and_check(json.dumps(pred), pred['paper_id'], sources[pred['paper_id']])


def test_scientifically_wrong_external_claim_still_passes_pydantic():
    pred = next(p for p in PREDICTIONS if p['paper_id'] == 'SYNTHETIC-V02')
    source = next(c['sections'] for c in CASES if c['paper_id'] == 'SYNTHETIC-V02')
    parsed = parse_and_check(json.dumps(pred), pred['paper_id'], source)
    assert parsed.validation_type.value == 'external_validation'
    assert source['Methods'].startswith('We evaluated')
    result = evaluate(CASES, PREDICTIONS)
    assert any(m['case_id'] == 'V02' and m['field'] == 'validation_type' for m in result['label_mismatches'])


def test_label_evaluation_detects_second_error():
    result = evaluate(CASES, PREDICTIONS)
    assert result['schema_and_literal_quote_pass_rate'] == 1.0
    assert result['literal_quote_match_rate'] == 1.0
    assert result['field_scores']['validation_type']['accuracy'] == 0.875
    assert result['field_scores']['leakage_concern']['accuracy'] == 0.875
    assert any(m['case_id'] == 'V06' and m['field'] == 'leakage_concern' for m in result['label_mismatches'])


def test_missing_predictions_reduce_accuracy():
    result = evaluate(CASES, PREDICTIONS[:-1])
    assert result['n_predictions'] == 7
    assert result['field_scores']['validation_type']['accuracy'] < 0.875


def test_nonexistent_quote_is_invalid_not_an_honest_faithfulness_pass():
    bad_preds = copy.deepcopy(PREDICTIONS)
    bad_preds[0]['evidence'][0]['quote'] = 'We used patients from Mars.'
    result = evaluate(CASES, bad_preds)
    assert result['valid_predictions'] == 7
    assert any(e['paper_id'] == 'SYNTHETIC-V01' for e in result['invalid_outputs'])


def test_aggregate_metric_is_exact_for_known_example():
    result = per_field_scores(['x','x','y'],['x','y','y'])
    assert result['accuracy'] == round(2/3,4)
    assert 0 <= result['macro_f1'] <= 1
