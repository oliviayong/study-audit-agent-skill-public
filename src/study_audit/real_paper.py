"""Run the study audit + optional context evidence judge on USER-SUPPLIED Methods.

Copyright-sensitive full-text is deliberately not packaged. Do not send gold labels to the model.
This script does not call any external retrieval or production service.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv

from .audit import FALLBACK_VERSIONS, SCHEMA_VERSIONS, ROOT, audit_paper, output_model, rubric_path
from .budget import CallTracker
from .structured_output import strict_json_schema
from .entailment_eval import openai_generator
from .evidence import audit_claim_pairs, extract_quote_context, judge_pair_with_context
from .gate import assess_evidence_quality
from .scope import load_same_paper_sections, methods_evidence_gaps, select_relevant_sections

def source_sections(methods_file: Path) -> dict[str, str]:
    if not methods_file.exists():
        raise FileNotFoundError(
            f"Methods file not found: {methods_file}. Copy original Methods text there locally."
        )
    body = methods_file.read_text(encoding='utf-8').strip()
    if len(body) < 100:
        raise ValueError("Methods input too short for this real-paper demonstration (min 100 characters)")
    return {'Methods': body}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--methods-file', type=Path, required=True,
                        help='Locally saved original Methods, not included in the package')
    parser.add_argument('--mode', choices=['preview','live'], default='preview')
    parser.add_argument('--paper-id', default='PMID:27898976')
    parser.add_argument('--schema-version', choices=sorted(SCHEMA_VERSIONS), default='0.2',
                        help='0.2 fixes tuning vs validation and adds threshold review; '
                             '0.3 adds per-cohort and per-threshold-analysis records (rubric v0.3 draft)')
    parser.add_argument('--primary-source-url', default='https://jamanetwork.com/journals/jama/fullarticle/2588763',
                        help='Provenance of the user-supplied Methods file; not a fetch URL')
    parser.add_argument('--out', type=Path,
                        help='NEW result file; never overwrites previous experiment')
    parser.add_argument('--same-paper-sections-file', type=Path,
                        help='Optional JSON containing ONLY other sections/supplement from the SAME paper. '
                             'Used only if Methods evidence is incomplete (v0.2 / v0.3).')
    parser.add_argument('--judge', action='store_true',
                        help='Also run context-aware semantic evidence judge (extra API calls)')
    parser.add_argument('--timeout', type=float, default=120.0,
                        help='Per-request timeout in seconds (network errors are retried twice by the client)')
    parser.add_argument('--max-usd', type=float, default=None,
                        help='Stop making model calls once this paper has cost this much (needs a known model price)')
    parser.add_argument('--max-attempts', type=int, default=2,
                        help='Output-validation attempts for the Methods-only audit')
    parser.add_argument('--fallback-max-attempts', type=int, default=3,
                        help='Output-validation attempts for the same-paper fallback audit')
    parser.add_argument('--strict-output', action='store_true',
                        help='Enforce the output JSON schema at the API (Structured Outputs, strict mode)')
    args=parser.parse_args(argv)
    if (args.paper_id != 'PMID:27898976' and
            args.primary_source_url == 'https://jamanetwork.com/journals/jama/fullarticle/2588763'):
        parser.error('For a different paper ID, provide its matching --primary-source-url')
    sections=source_sections(args.methods_file)
    if args.same_paper_sections_file and args.schema_version not in FALLBACK_VERSIONS:
        parser.error('--same-paper-sections-file requires --schema-version 0.2 or 0.3')
    # Check submitted same-paper metadata before making a paid API call.
    # No companion content is sent to the model until Methods-only audit finds gaps.
    companion = (
        load_same_paper_sections(args.same_paper_sections_file, args.paper_id,
                                 args.primary_source_url)
        if args.same_paper_sections_file else {}
    )
    print(f"Paper: {args.paper_id}; Methods: {len(sections['Methods'])} characters")
    if args.mode == 'preview':
        print('Preview only. Gold labels NOT included in model prompts. No API usage.')
        print(f'Available same-paper companion sections (held back): {list(companion)}')
        return
    if not args.out:
        parser.error('Live mode requires --out NEW_OUTPUT.json')
    if args.out.exists():
        parser.error('Refusing to overwrite an existing output file')
    load_dotenv(ROOT / '.env')
    model=os.getenv('OPENAI_MODEL')
    if not model or not os.getenv('OPENAI_API_KEY'):
        parser.error('Set OPENAI_MODEL and OPENAI_API_KEY in this project .env')
    try:
        tracker = CallTracker(model, max_usd=args.max_usd, trace_path=args.out.with_suffix('.trace.jsonl'))
    except ValueError as exc:
        parser.error(str(exc))
    schema = strict_json_schema(output_model(args.schema_version)) if args.strict_output else None
    generate=tracker.wrap(openai_generator(
        model, instructions='Audit ONLY the named paper Methods supplied. Return one JSON object only. '
            'Do not search, import facts about other papers, or invent Methods quotations.',
        timeout=args.timeout, json_schema=schema,
    ), 'audit')
    initial_audit=audit_paper(args.paper_id, sections, generate, max_attempts=args.max_attempts,
                              schema_version=args.schema_version,
                              on_attempt=lambda a, e: tracker.note_attempt('methods_only', a, e))
    gaps = methods_evidence_gaps(initial_audit) if args.schema_version in FALLBACK_VERSIONS else []
    selected = select_relevant_sections(companion, gaps)
    audit = initial_audit
    fallback_used = bool(selected)
    fallback_error = None
    if fallback_used:
        # Stage 2 is another complete audit, not a broad literature search.
        # Keep a usable Methods-only result if optional fallback fails.
        candidate_sections = {'Methods': sections['Methods'], **selected}
        try:
            audit = audit_paper(args.paper_id, candidate_sections, generate,
                                max_attempts=args.fallback_max_attempts, schema_version=args.schema_version,
                                on_attempt=lambda a, e: tracker.note_attempt('same_paper_fallback', a, e))
            sections = candidate_sections
        except Exception as exc:
            fallback_error = {'error_type': type(exc).__name__, 'error': str(exc)}
    result={
        'paper_id':args.paper_id,
        'source_origin':'user_supplied_original_methods',
        'primary_source_url':args.primary_source_url,
        'methods_sha256':hashlib.sha256(args.methods_file.read_bytes()).hexdigest(),
        'audit_schema_version':args.schema_version,
        'model_id':model,
        'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'rubric_sha256':hashlib.sha256(rubric_path(args.schema_version).read_bytes()).hexdigest(),
        'audit':audit.model_dump(mode='json'),
        'methods_only_audit':initial_audit.model_dump(mode='json') if fallback_used else None,
        'evidence_scope':{
            'paper_id': args.paper_id,
            'policy': 'single_paper_methods_first_conditional_same_paper_only',
            'methods_first': True,
            'unresolved_methods_criteria': gaps,
            'available_companion_sections': list(companion),
            'used_companion_sections': list(selected),
            'fallback_invoked': fallback_used,
            'fallback_succeeded': fallback_used and fallback_error is None,
            'fallback_error': fallback_error,
            'companion_input_sha256': (
                hashlib.sha256(args.same_paper_sections_file.read_bytes()).hexdigest()
                if args.same_paper_sections_file else None),
            'source_provenance_verification': 'user_attested_same_paper_metadata; source text not independently verified',
            'external_paper_search': False,
        },
        'evidence_verdicts':None,
        'evidence_quality_gate':None,
        'judge_failures':[],
        'scientific_ground_truth_status':'unverified; compare with human-reviewed anchors',
        'run_controls':{'strict_output': args.strict_output, 'timeout_s': args.timeout, 'max_usd': args.max_usd,
                        'max_attempts': args.max_attempts, 'fallback_max_attempts': args.fallback_max_attempts,
                        'trace_file': args.out.with_suffix('.trace.jsonl').name},
        'usage':None,
    }
    if args.judge:
        judge=tracker.wrap(openai_generator(model, instructions=(
            'Judge each quoted passage and its Methods context separately. '
            'Use only the provided quote and SAME-PAPER source section. Never use other publications. Return JSON.'
        ), timeout=args.timeout), 'judge')
        checked=[]
        for pair in audit_claim_pairs(audit):
            context=extract_quote_context(pair['quote'],sections,section=pair['section'])
            try:
                verdict=judge_pair_with_context(pair['quote'],pair['claim'],context,judge)
                checked.append({**pair,'methods_context':context,
                                'verdict':verdict.model_dump(mode='json')})
            except Exception as exc:
                # Persist the study audit even if an optional Judge fails.
                failure={'case_id': pair['case_id'], 'error_type':type(exc).__name__, 'error':str(exc)}
                result['judge_failures'].append(failure)
                checked.append({**pair, 'methods_context':context, 'verdict':None, 'judge_error':failure})
        result['evidence_verdicts']=checked
    result['evidence_quality_gate'] = assess_evidence_quality(
        audit, result['evidence_verdicts']).model_dump(mode='json')
    if fallback_error:
        # Failed optional evidence expansion is a review issue, not a successful audit.
        gate = result['evidence_quality_gate']
        gate['status'] = 'needs_review'
        gate['can_auto_release'] = False
        gate['issues'].append({'case_id': None, 'issue': 'same_paper_fallback_failed', **fallback_error})
    result['usage'] = tracker.summary()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open('x',encoding='utf-8') as handle:
        json.dump(result,handle,indent=2,ensure_ascii=False)
        handle.write('\n')
    print(f"Saved to {args.out}")
    print('Pydantic + exact quote validation passed. This does NOT establish scientific correctness.')
    print('Same-paper fallback:', 'used' if fallback_used else 'not used',
          '| supplemental sections:', list(selected), '| gaps:', gaps)
    print('Evidence quality gate:', result['evidence_quality_gate']['status'],
          '| eligible for automated release:', result['evidence_quality_gate']['can_auto_release'])
    for issue in result['evidence_quality_gate']['issues']:
        print('  REVIEW:', issue['case_id'], issue['field'] if 'field' in issue else '', issue['issue'])
    u = result['usage']
    print(f"Usage: {u['calls']} calls · tokens in/out {u['input_tokens']}/{u['output_tokens']} · "
          f"cost ${u['cost_usd']} · p50 latency {u['latency_s_p50']}s")

if __name__ == '__main__':
    main()
