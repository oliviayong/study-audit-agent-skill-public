"""deterministic batch smoke tests, zero network calls."""
import copy
import json
from pathlib import Path

import pytest

from study_audit.evaluate import read_jsonl
from study_audit.live_eval import run_batch

ROOT = Path(__file__).resolve().parents[1]
CASES = read_jsonl(ROOT / 'gold' / 'gold_cases.jsonl')
DEMO = {p['paper_id']: p for p in read_jsonl(ROOT / 'gold' / 'predictions_demo.jsonl')}


def test_batch_writes_predictions_metrics_and_config(tmp_path):
    def fake(prompt):
        # V01's original demo prediction is valid; fake must not need labels.
        assert '"gold":' not in prompt
        assert '"annotation_rationale":' not in prompt
        return json.dumps(DEMO['SYNTHETIC-V01'])

    path = tmp_path / 'baseline_01'
    result = run_batch(CASES, fake, out_dir=path, model_id='mock', limit=1)
    assert result['n_cases'] == 1
    assert result['n_predictions'] == 1
    assert result['valid_predictions'] == 1
    assert len(read_jsonl(path / 'predictions_live.jsonl')) == 1
    assert len(read_jsonl(path / 'raw_responses.jsonl')) == 1
    assert (path / 'metrics.json').exists()
    assert (path / 'run_config.json').exists()
    assert read_jsonl(path / 'failures.jsonl') == []


def test_failed_first_generation_is_retried_and_saved(tmp_path):
    called = 0

    def fake(prompt):
        nonlocal called
        called += 1
        if called == 1:
            return '{"paper_id": "SYNTHETIC-V01", "validation_type": "nonsense"}'
        assert 'PREVIOUS VALIDATION FAILURE' in prompt
        return json.dumps(DEMO['SYNTHETIC-V01'])

    path = tmp_path / 'retry'
    result = run_batch(CASES, fake, out_dir=path, model_id='mock', limit=1)
    assert called == 2
    assert result['valid_predictions'] == 1
    assert len(read_jsonl(path / 'raw_responses.jsonl')) == 2


def test_all_invalid_outputs_count_as_missing(tmp_path):
    path = tmp_path / 'invalid'
    result = run_batch(CASES, lambda _: '{"not":"an audit"}',
                       out_dir=path, model_id='mock', limit=1)
    assert result['valid_predictions'] == 0
    assert result['n_cases'] == 1
    assert result['n_predictions'] == 0
    assert result['schema_and_literal_quote_pass_rate'] == 0.0
    assert result['field_scores']['validation_type']['accuracy'] == 0.0
    assert len(read_jsonl(path / 'failures.jsonl')) == 1
    assert len(read_jsonl(path / 'raw_responses.jsonl')) == 2


def test_api_exception_is_recorded_without_schema_retry(tmp_path):
    called = 0

    def failing(prompt):
        nonlocal called
        called += 1
        raise RuntimeError('synthetic transport outage')

    path = tmp_path / 'api_failure'
    result = run_batch(CASES, failing, out_dir=path, model_id='mock', limit=1)
    assert called == 1
    assert result['valid_predictions'] == 0
    assert result['generation_failures'][0]['stage'] == 'api_or_runtime_error'


def test_existing_run_directory_never_overwritten(tmp_path):
    path = tmp_path / 'saved'
    path.mkdir()
    marker = path / 'DO_NOT_OVERWRITE'
    marker.write_text('important')
    with pytest.raises(FileExistsError):
        run_batch(CASES, lambda _: '', out_dir=path, model_id='mock', limit=1)
    assert marker.read_text() == 'important'
