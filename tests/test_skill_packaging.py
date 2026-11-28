"""Packaging regression checks. Not an integration or scientific evaluation."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills' / 'study_quality_audit' / 'SKILL.md'
RUBRIC = ROOT / 'skills' / 'study_quality_audit' / 'references' / 'audit-rubric.md'


def test_skill_present_and_has_frontmatter():
    text = SKILL.read_text(encoding='utf-8')
    assert text.startswith('---\n')
    fm = text.split('---\n', 2)[1]
    assert 'name: study_quality_audit' in fm
    assert 'description:' in fm


def test_skill_trigger_and_negative_routing_examples():
    text = SKILL.read_text(encoding='utf-8')
    for marker in ('methodology', 'trustworthy', 'leakage', 'threshold', 'routine summaries', 'few'):
        assert marker in text.lower()


def test_methods_first_and_no_related_paper_policy():
    text = SKILL.read_text(encoding='utf-8')
    for marker in ('Methods-first', 'same-paper', 'Never open, search', 'one or a few', 'Do not use publications referenced'):
        assert marker.lower() in text.lower()


def test_mandatory_checker_and_gate_truthfulness():
    text = SKILL.read_text(encoding='utf-8')
    for marker in ('Mandatory Evidence Checker', 'not_checked', 'needs_review', 'NOT a callable Python Evidence Checker'):
        assert marker in text


def test_reference_file_available_and_current():
    text = RUBRIC.read_text(encoding='utf-8')
    for marker in ('Threshold selection', 'Methods-first', 'source scope', 'internal validation'):
        assert marker.lower() in text.lower()


def test_readme_discloses_standalone_scope_and_limitations():
    text = (ROOT / 'README.md').read_text(encoding='utf-8')
    assert 'standalone' in text.lower()
    assert '## Limitations' in text
    assert 'not_checked' in text and 'needs_review' in text


def test_package_modules_present():
    pkg = ROOT / 'src' / 'study_audit'
    for file in ('schema_v2.py', 'scope.py', 'gate.py', 'evidence.py', 'real_paper.py', 'audit.py'):
        assert (pkg / file).is_file()
