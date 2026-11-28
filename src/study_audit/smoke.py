"""No-cost end-to-end v0.2 smoke test. All LLM responses are deliberate fixtures."""
import json
from pathlib import Path

from .evidence import audit_claim_pairs, extract_quote_context, judge_pair_with_context
from .gate import assess_evidence_quality
from .audit import audit_paper

root = Path(__file__).resolve().parents[2]  # repository root


def main() -> None:
    sections = json.loads((root / 'examples/v02_synthetic_methods.json').read_text())
    fixture = (root / 'examples/v02_synthetic_audit.json').read_text()
    model_output = lambda prompt: fixture  # Mock, not a real model.
    audit = audit_paper('SYNTHETIC-TUNING-ONLY', sections, model_output, schema_version='0.2')
    rows = []
    for pair in audit_claim_pairs(audit):
        context = extract_quote_context(pair['quote'], sections, section=pair['section'])
        # Simulate a citation problem on the first pair, while the larger context supports the claim.
        quote_result = 'insufficient_evidence' if pair['supports_field'] == 'development_tuning' else 'supports'
        fixture_verdict = json.dumps({
            'quote_label': quote_result,
            'quote_reason': 'Synthetic fixture checks the citation only.',
            'context_label': 'supports',
            'context_reason': 'Synthetic fixture checks the supplied context.'
        })
        verdict = judge_pair_with_context(pair['quote'], pair['claim'], context,
                                          lambda prompt: fixture_verdict)
        rows.append({**pair, 'verdict': verdict.model_dump(mode='json')})
    gate = assess_evidence_quality(audit, rows)
    print('MOCK v0.2 study audit: validation_type =', audit.validation_type.value)
    print('Development tuning =', audit.development_tuning_status.value)
    print('Internal performance validation =', audit.internal_validation_status.value)
    print('Threshold selection =', audit.threshold_selection_status.value)
    print('Evidence quality gate =', gate.status)
    print('Needs review:', gate.issues)
    print('No API calls made; outputs are simulated.')


if __name__ == "__main__":
    main()
