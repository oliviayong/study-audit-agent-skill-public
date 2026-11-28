import pytest
from pathlib import Path
from study_audit.real_paper import source_sections, main
from study_audit.audit import build_prompt


def test_source_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        source_sections(tmp_path / 'not_here.txt')


def test_input_length_validation(tmp_path):
    path = tmp_path / 'short.txt'
    path.write_text('too short', encoding='utf-8')
    with pytest.raises(ValueError, match='too short'):
        source_sections(path)


def test_preview_does_not_need_key_or_call_api(tmp_path, capsys):
    path = tmp_path / 'sample.txt'
    path.write_text('Methods: ' + 'The study used a holdout assessment. ' * 10, encoding='utf-8')
    main(['--methods-file',str(path),'--mode','preview'])
    assert 'No API usage' in capsys.readouterr().out


def test_prompt_not_called_synthetic_for_real_paper():
    prompt = build_prompt('PMID:27898976', {'Methods':'A scientific source paragraph.'})
    assert 'ONE synthetic biomedical ML paper' not in prompt
    assert 'ONE biomedical ML paper' in prompt
