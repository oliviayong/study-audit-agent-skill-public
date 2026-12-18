"""Run the study audit on the pilot papers and compare the output with gold labels.

    study-audit-pilot run --mode preview                       # check inputs, no API calls
    study-audit-pilot run --mode live --runs 1                 # paid: Methods-only (B1)
    study-audit-pilot run --mode live --fallback               # paid: with same-paper sections (B2)
    study-audit-pilot run --mode live --strict-output          # API-enforced output schema
    study-audit-pilot compare results/pilot_v04/<label>        # re-score saved outputs
    study-audit-pilot run --set discovery --mode live --runs 3 # post-freeze discovery set (gold optional)
    study-audit-pilot run --set holdout --schema-version 0.5 --runs 3 --mode live --label <arm>
                                                               # once per arm, registered settings only (see holdout_guard)
    study-audit-pilot consistency results/discovery_v04/<label> # run-to-run agreement, no gold needed

Inputs (git-ignored) are looked up as `inputs/<paper_key>_methods.txt` and, with
--fallback, `inputs/<paper_key>_same_paper.json`. Gold comes from `gold/pilot_v04/`
(facts; labels derived by schema_v4) or `gold/pilot_v03/` (labels). Pilot papers are
development data: scores here check rubric/pipeline behaviour, not generalization.

Stop conditions: each paper has a cost cap (--max-usd-per-paper, enforced before every model
call) and the batch has a total cap (--max-usd-total, checked between runs).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import gold_tools, real_paper
from .audit import ROOT
from .schema_v3 import EvaluationCohort, QuoteRef
from .audit import FACT_VERSIONS
from .entailment_eval import reasoning_effort as _configured_effort


def reasoning_effort():
    """The effort the audit subprocesses send (they read this project's .env)."""
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    return _configured_effort()

LABEL_FIELDS = (
    "validation_type", "development_tuning_status", "internal_validation_status",
    "external_validation_status", "external_data_independence", "external_independence_scope",
    "threshold_selection_status", "threshold_selection_data_source", "threshold_role", "leakage_concern",
)
# --- holdout: run once per arm, with the registered settings (docs/holdout_preregistration.md §3, §7, §9) ---
HOLDOUT_RUN_VERSIONS = ("0.4", "0.5")          # the two frozen arms; any other version is refused
# holdout2 (docs/holdout2_preregistration.md §3, Amendment 1): v0.6 primary, v0.5 comparison; ruler gold/holdout2_v06
HOLDOUT2_RUN_VERSIONS = ("0.5", "0.6")
HOLDOUT2_RULER_VERSIONS = ("0.6",)
HOLDOUT_SETTINGS = {"runs": 3, "fallback": False, "no_judge": False, "strict_output": False, "timeout": 120.0}
HOLDOUT_MODEL = "gpt-6.1-terra"
HOLDOUT_MAX_RETRIES = 2                        # per original run, infrastructure failures only (§7)
INFRA_ERRORS = {"APIConnectionError", "APITimeoutError", "RateLimitError", "InternalServerError",
                "ConnectionError", "TimeoutError"}
GOLD_DIRS = {"0.3": ROOT / "gold" / "pilot_v03", "0.4": ROOT / "gold" / "pilot_v04", "0.5": ROOT / "gold" / "pilot_v05"}
RESULTS_ROOTS = {"0.3": ROOT / "results" / "pilot_v03", "0.4": ROOT / "results" / "pilot_v04",
                 "0.5": ROOT / "results" / "pilot_v05"}
DEFAULT_INPUTS = ROOT / "inputs"


def load_gold(gold_dir: Path) -> dict[str, dict[str, Any]]:
    """Gold records keyed by paper. v0.4 records hold facts; their labels are derived by schema_v4."""
    gold = {}
    for p in sorted(gold_dir.glob("*.json")):
        rec = json.loads(p.read_text(encoding="utf-8"))
        if "facts" in rec and rec["facts"] is None:
            continue                                   # draft template, not annotated yet
        if "facts" in rec:
            version = rec["facts"].get("audit_schema_version", "0.4")
            facts_model, derive = FACT_VERSIONS[version]
            derived = derive(facts_model.model_validate(rec["facts"])).model_dump(mode="json")
            rec["labels"] = {f: derived[f] for f in gold_tools.label_fields(version)}
            rec["cohorts"] = derived["cohorts"]
            rec["leakage_reporting_gaps"] = derived["leakage_reporting_gaps"]
        gold[p.stem] = rec
    return gold


def _cohort_counts(cohorts: list[dict]) -> dict[str, int]:
    placeholder = [QuoteRef(section="-", quote="-")]
    counts = Counter()
    for c in cohorts:
        try:
            ec = EvaluationCohort(evidence=placeholder, **{k: c.get(k) for k in ("name", "role", "source_relation", "separation_level")})
        except Exception:
            counts["invalid"] += 1
            continue
        counts["internal_evaluation" if ec.is_internal_evaluation else
               "external_evaluation" if ec.is_external_evaluation else ec.role.value] += 1
    return dict(counts)


def compare_one(gold: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """Field-by-field comparison of one saved pipeline result with its gold record."""
    audit = result.get("audit") or {}
    gold_labels = gold["labels"]
    fields = list(gold_labels)                      # v0.5 gold adds threshold_decision_basis
    mismatches = {f: {"gold": gold_labels[f], "predicted": audit.get(f)}
                  for f in fields if audit.get(f) != gold_labels[f]}
    location = gold.get("label_evidence_location") or {}
    methods_fields = [f for f in fields if location.get(f, "methods") == "methods"]
    gold_cohorts = _cohort_counts(gold["cohorts"])
    pred_cohorts = _cohort_counts(audit.get("cohorts") or [])
    gate = result.get("evidence_quality_gate") or {}
    usage = result.get("usage") or {}
    return {
        "fields_correct": len(fields) - len(mismatches),
        "fields_total": len(fields),
        # Fields whose decisive evidence is in Methods: separates reasoning errors from missing input.
        "methods_fields_correct": sum(f not in mismatches for f in methods_fields),
        "methods_fields_total": len(methods_fields),
        "mismatches": {f: {**v, "evidence_location": location.get(f, "methods")} for f, v in mismatches.items()},
        # Compare PRESENCE of internal/external evaluation cohorts; counts differ legitimately
        # (e.g. one test cohort per hospital vs one combined record) and are kept for information.
        "cohort_counts": {"gold": gold_cohorts, "predicted": pred_cohorts,
                          "match": all((gold_cohorts.get(k, 0) > 0) == (pred_cohorts.get(k, 0) > 0)
                                       for k in ("internal_evaluation", "external_evaluation"))},
        "leakage_reporting_gaps": {"gold": len(gold.get("leakage_reporting_gaps", [])),
                                   "predicted": len(audit.get("leakage_reporting_gaps") or [])},
        "gate_status": gate.get("status"),
        "gate_issues": len(gate.get("issues") or []),
        "fallback_used": (result.get("evidence_scope") or {}).get("fallback_invoked"),
        "cost_usd": usage.get("cost_usd"),
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "model_calls": usage.get("calls"),
        "latency_s_max": usage.get("latency_s_max"),
    }


def _gold_dir_for(results_dir: Path) -> Path:
    cfg = results_dir / "run_config.json"
    conf = json.loads(cfg.read_text(encoding="utf-8")) if cfg.exists() else {}
    if conf.get("paper_set") in gold_tools.SETS:
        version = conf.get("schema_version", "0.4")
        return gold_tools.gold_dir(conf["paper_set"], gold_tools.GOLD_VERSION_FOR_RUN.get(version, version))
    return GOLD_DIRS[conf.get("schema_version", "0.3")]


def consistency_dir(results_dir: Path) -> dict[str, Any]:
    """Run-to-run agreement of every derived label, per paper. Needs no gold: disagreement between
    repeated runs on the same input points at spec ambiguity (or model noise), never at the answer."""
    by_paper: dict[str, list[dict[str, Any]]] = {}
    for path in sorted(results_dir.glob("*_run*.json")):
        audit = json.loads(path.read_text(encoding="utf-8")).get("audit") or {}
        by_paper.setdefault(path.stem.rsplit("_run", 1)[0], []).append(audit)
    papers = {}
    extra = ("threshold_decision_basis",) if any("threshold_decision_basis" in a for v in by_paper.values() for a in v) else ()
    names = LABEL_FIELDS + extra
    for key, audits in by_paper.items():
        fields = {f: [a.get(f) for a in audits] for f in names}
        papers[key] = {"runs": len(audits),
                       "unstable": {f: dict(Counter(map(str, v))) for f, v in fields.items() if len(set(map(str, v))) > 1},
                       "leakage": dict(Counter(map(str, fields["leakage_concern"]))),
                       "cohort_counts": [_cohort_counts(a.get("cohorts") or []) for a in audits]}
    n = sum(len(names) for p in papers.values() if p["runs"] > 1)
    stable = sum(len(names) - len(p["unstable"]) for p in papers.values() if p["runs"] > 1)
    summary = {"results_dir": str(results_dir), "papers": papers, "fields_stable": stable, "fields_compared": n,
               "per_field_unstable": {f: sorted(k for k, p in papers.items() if f in p["unstable"]) for f in names}}
    lines = [f"# Run-to-run consistency — `{results_dir.name}`", "",
             "No gold used. A field is *stable* if every run of a paper derived the same value. "
             "Stable does not mean correct: a consistent error only shows up against gold.", "",
             f"- Stable fields: **{stable} / {n}** (papers with ≥2 runs)", "",
             "| Paper | Runs | Unstable fields (value × runs) | leakage_concern |", "|---|---|---|---|"]
    for key, p in papers.items():
        un = "; ".join(f"`{f}`: " + ", ".join(f"{v}×{c}" for v, c in d.items()) for f, d in p["unstable"].items()) or "—"
        lk = ", ".join(f"{v}×{c}" for v, c in p["leakage"].items())
        lines.append(f"| {key} | {p['runs']} | {un} | {lk} |")
    lines += ["", "## Unstable papers per field", "", "| Field | Papers |", "|---|---|"]
    lines += [f"| `{f}` | {', '.join(v) or '—'} |" for f, v in summary["per_field_unstable"].items()]
    (results_dir / "consistency.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (results_dir / "consistency.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary


def compare_dir(results_dir: Path, gold_dir: Path | None = None) -> dict[str, Any]:
    """Score every `<paper_key>_run<N>.json` in a results directory; write report.md and summary.json."""
    gold = load_gold(gold_dir or _gold_dir_for(results_dir))
    rows, failures = [], []
    for path in sorted(results_dir.glob("*_run*.json")):
        if path.name.endswith(".trace.jsonl"):
            continue
        key = path.stem.rsplit("_run", 1)[0]
        if key not in gold:
            continue
        rows.append({"paper": key, "file": path.name, **compare_one(gold[key], json.loads(path.read_text(encoding="utf-8")))})
    fail_path = results_dir / "failures.json"
    if fail_path.exists():
        failures = json.loads(fail_path.read_text(encoding="utf-8"))
    all_fields = list(dict.fromkeys(f for g in gold.values() for f in g["labels"])) or list(LABEL_FIELDS)
    per_field = {f: sum(f not in r["mismatches"] for r in rows) for f in all_fields}
    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    summary = {
        "results_dir": str(results_dir), "n_results": len(rows), "n_failures": len(failures),
        "field_accuracy": {f: round(per_field[f] / len(rows), 3) if rows else None for f in all_fields},
        "fields_correct_total": sum(r["fields_correct"] for r in rows),
        "fields_total": sum(r["fields_total"] for r in rows),
        "methods_fields_correct_total": sum(r["methods_fields_correct"] for r in rows),
        "methods_fields_total": sum(r["methods_fields_total"] for r in rows),
        "exact_match_results": sum(not r["mismatches"] for r in rows),
        "cost_usd_total": round(sum(costs), 4) if costs else None,
        "tokens_total": {"input": sum(r["input_tokens"] or 0 for r in rows), "output": sum(r["output_tokens"] or 0 for r in rows)},
        "rows": rows, "failures": failures,
    }
    (results_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (results_dir / "report.md").write_text(_report(summary), encoding="utf-8")
    return summary


def _report(s: dict[str, Any]) -> str:
    lines = [f"# Pilot comparison — `{Path(s['results_dir']).name}`", "",
             "Development data only (pilot papers shaped the rubric). Not a generalization estimate.", "",
             f"- Results scored: **{s['n_results']}** · failed runs: **{s['n_failures']}**",
             f"- Fields correct: **{s['fields_correct_total']} / {s['fields_total']}** · exact-match results: **{s['exact_match_results']}**",
             f"- Fields answerable from Methods: **{s['methods_fields_correct_total']} / {s['methods_fields_total']}** correct",
             f"- Cost: **${s['cost_usd_total']}** · tokens in/out: {s['tokens_total']['input']}/{s['tokens_total']['output']}",
             "", "## Per-paper results", "",
             "| Paper | File | Fields | Methods-answerable | Cohorts (int/ext) | Gate | Fallback | Cost | Mismatches (gold → predicted [evidence location]) |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in s["rows"]:
        mm = "; ".join(f"`{f}`: {v['gold']} → {v['predicted']} [{v['evidence_location']}]"
                       for f, v in r["mismatches"].items()) or "—"
        lines.append(f"| {r['paper']} | {r['file']} | {r['fields_correct']}/{r['fields_total']} | "
                     f"{r['methods_fields_correct']}/{r['methods_fields_total']} | "
                     f"{'yes' if r['cohort_counts']['match'] else 'no'} | {r['gate_status']} | {r['fallback_used']} | "
                     f"{r['cost_usd']} | {mm} |")
    lines += ["", "## Per-field accuracy", "", "| Field | Accuracy |", "|---|---|"]
    lines += [f"| `{f}` | {a} |" for f, a in s["field_accuracy"].items()]
    if s["failures"]:
        lines += ["", "## Failed or skipped runs", "", "| Paper | Run | Error |", "|---|---|---|"]
        lines += [f"| {f['paper']} | {f['run']} | {f['error_type']}: {f['error'][:200]} |" for f in s["failures"]]
    return "\n".join(lines) + "\n"


def run(papers: list[str], *, mode: str, runs: int, fallback: bool, judge: bool, label: str,
        schema_version: str = "0.4", strict_output: bool = False, timeout: float = 120.0,
        max_usd_per_paper: float | None = None, max_usd_total: float | None = None,
        gold_dir: Path | None = None, inputs_dir: Path = DEFAULT_INPUTS,
        results_root: Path | None = None, paper_meta: dict[str, dict[str, str]] | None = None,
        paper_set: str | None = None, only_runs: dict[str, list[int]] | None = None,
        provenance: dict[str, Any] | None = None) -> Path | None:
    """paper_meta maps key -> {'pmid', 'url'} for papers that have no gold yet (discovery set).
    only_runs maps key -> run numbers to (re)do instead of 1..runs (holdout infrastructure retries)."""
    gold_dir = gold_dir or GOLD_DIRS[schema_version]
    results_root = results_root or RESULTS_ROOTS[schema_version]
    gold = load_gold(gold_dir) if gold_dir.exists() else {}
    meta_for = {k: {"pmid": g["pmid"], "url": g["source"]["url"]} for k, g in gold.items()}
    meta_for.update(paper_meta or {})
    unknown = [p for p in papers if p not in meta_for]
    if unknown:
        raise SystemExit(f"Unknown paper keys: {unknown}; available: {sorted(meta_for)}")
    out_dir = results_root / label
    if mode == "live":
        if out_dir.exists():
            raise SystemExit(f"Refusing to reuse existing results directory: {out_dir}")
        out_dir.mkdir(parents=True)
    failures, spent = [], 0.0
    for key in papers:
        g = meta_for[key]
        methods = inputs_dir / f"{key}_methods.txt"
        companion = inputs_dir / f"{key}_same_paper.json"
        base = ["--methods-file", str(methods), "--mode", mode, "--schema-version", schema_version,
                "--paper-id", f"PMID:{g['pmid']}", "--primary-source-url", g["url"],
                "--timeout", str(timeout)]
        if fallback and companion.exists():
            base += ["--same-paper-sections-file", str(companion)]
        if judge:
            base += ["--judge"]
        if strict_output:
            base += ["--strict-output"]
        if max_usd_per_paper is not None:
            base += ["--max-usd", str(max_usd_per_paper)]
        indices = only_runs.get(key, []) if only_runs else range(1, (runs if mode == "live" else 1) + 1)
        for i in indices:
            if mode == "live" and max_usd_total is not None and spent >= max_usd_total:
                failures.append({"paper": key, "run": i, "error_type": "BudgetExceeded",
                                 "error": f"batch cap ${max_usd_total:.2f} reached (spent ${spent:.4f}); run skipped"})
                print(f"SKIPPED {key} run {i}: batch budget reached")
                continue
            print(f"\n=== {key} · run {i} · {mode} · v{schema_version}{' · fallback' if fallback else ''} ===")
            out_file = out_dir / f"{key}_run{i}.json"
            args = list(base) + (["--out", str(out_file)] if mode == "live" else [])
            try:
                real_paper.main(args)
            except (Exception, SystemExit) as exc:  # keep going; record the failure
                failures.append({"paper": key, "run": i, "error_type": type(exc).__name__, "error": str(exc)})
                print(f"FAILED: {type(exc).__name__}: {exc}")
            if mode == "live" and out_file.exists():
                spent += (json.loads(out_file.read_text(encoding="utf-8")).get("usage") or {}).get("cost_usd") or 0.0
    if mode != "live":
        if failures:
            raise SystemExit(f"{len(failures)} preview failure(s): {failures}")
        print("\nPreview OK: all inputs and provenance checks passed. No API calls were made.")
        return None
    meta = {"label": label, "created_at_utc": datetime.now(timezone.utc).isoformat(), "papers": papers,
            "runs": runs, "fallback": fallback, "judge": judge, "schema_version": schema_version,
            "strict_output": strict_output, "timeout_s": timeout, "reasoning_effort": reasoning_effort(),
            "max_usd_per_paper": max_usd_per_paper, "max_usd_total": max_usd_total, "paper_set": paper_set,
            **(provenance or {})}
    (out_dir / "run_config.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    (out_dir / "failures.json").write_text(json.dumps(failures, indent=2) + "\n", encoding="utf-8")
    cons = consistency_dir(out_dir)
    print(f"\nRun-to-run stable fields: {cons['fields_stable']}/{cons['fields_compared']} · report: {out_dir / 'consistency.md'}")
    if not any(k in gold for k in papers):
        print("No gold for these papers yet: accuracy not scored.")
        return out_dir
    summary = compare_dir(out_dir, gold_dir)
    print(f"\nFields correct: {summary['fields_correct_total']}/{summary['fields_total']} "
          f"(Methods-answerable {summary['methods_fields_correct_total']}/{summary['methods_fields_total']}) · "
          f"cost ${summary['cost_usd_total']} · failed runs: {summary['n_failures']} · report: {out_dir / 'report.md'}")
    return out_dir


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def _freeze_tests_pass() -> None:
    """holdout2 runs only frozen code: the v0.5 and v0.6 freeze tests must pass at this commit."""
    import subprocess
    import sys
    tests = [str(ROOT / "tests" / n) for n in ("test_freeze_v05.py", "test_freeze_v06.py")]
    res = subprocess.run([sys.executable, "-m", "pytest", "-q", *tests], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        raise SystemExit("Refusing to run holdout2: the freeze tests fail (a frozen rubric, prompt or schema changed)\n"
                         + res.stdout[-1500:])


def holdout_guard(args: argparse.Namespace, results_root: Path) -> dict[str, Any]:
    """Refuse any holdout or holdout2 run the registered plan does not allow; return provenance for run_config.json."""
    set_name = getattr(args, "set", None) or "holdout"
    versions, gold_versions, plan = (
        (HOLDOUT2_RUN_VERSIONS, HOLDOUT2_RULER_VERSIONS, "docs/holdout2_preregistration.md") if set_name == "holdout2"
        else (HOLDOUT_RUN_VERSIONS, gold_tools.HOLDOUT_GOLD_VERSIONS, "docs/holdout_preregistration.md"))
    if args.schema_version not in versions:
        raise SystemExit(f"the {set_name} set is run only with the frozen arms {', '.join(versions)} ({plan} §3)")
    if (getattr(args, "papers", "") or "").strip():
        raise SystemExit(f"the {set_name} set is run on all its papers (§2: all {len(gold_tools.papers_in(set_name))} "
                         "papers); --papers is not allowed")
    if args.mode != "live":
        return {}
    for version in gold_versions:
        rep = gold_tools.check_set(set_name, version=version, require_final=True)
        if not rep["ok"]:
            gold_tools._print_report(rep)
            raise SystemExit(f"Refusing to run the {set_name} set: every gold record must pass "
                             f"`study-audit-gold check --set {set_name} --version {version} --require-final` first.")
    if set_name == "holdout2":
        _freeze_tests_pass()
    wrong = {k: getattr(args, k) for k, v in HOLDOUT_SETTINGS.items() if getattr(args, k) != v}
    if args.retry_of and "runs" in wrong:
        wrong.pop("runs")                       # a retry redoes only the failed runs
    if wrong:
        raise SystemExit(f"holdout settings differ from the registered plan {HOLDOUT_SETTINGS}: {wrong}")
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    model = os.getenv("OPENAI_MODEL")
    if model != HOLDOUT_MODEL:
        raise SystemExit(f"holdout model must be {HOLDOUT_MODEL} (registered), got {model!r}")
    if _git("status", "--porcelain").strip():
        raise SystemExit("commit every change before a holdout run: the run must map to one commit")
    provenance = {"git_commit": _git("rev-parse", "HEAD").strip(), "model": model, "retry_of": args.retry_of}
    previous = {d.parent.name: json.loads(d.read_text(encoding="utf-8"))
                for d in sorted(results_root.glob("*/run_config.json"))}
    if not args.retry_of:
        if previous:
            raise SystemExit(f"v{args.schema_version} has already been run on {set_name} ({sorted(previous)}); "
                             "a completed run is never repeated (§7). Failed runs: --retry-of <label>")
        return provenance
    orig = previous.get(args.retry_of)
    if orig is None or orig.get("retry_of"):
        raise SystemExit(f"--retry-of must name an original {set_name} run in {results_root}")
    retries = [label for label, conf in previous.items() if conf.get("retry_of") == args.retry_of]
    if len(retries) >= HOLDOUT_MAX_RETRIES:
        raise SystemExit(f"{args.retry_of} has been retried {len(retries)} times; the limit is {HOLDOUT_MAX_RETRIES} (§7)")
    todo: dict[str, list[int]] = {}
    for f in json.loads((results_root / args.retry_of / "failures.json").read_text(encoding="utf-8")):
        done = any((results_root / d / f"{f['paper']}_run{f['run']}.json").exists() for d in [args.retry_of, *retries])
        if f.get("error_type") in INFRA_ERRORS and not done:
            todo.setdefault(f["paper"], []).append(f["run"])
    if not todo:
        raise SystemExit(f"{args.retry_of}: no run failed for an infrastructure reason without output; nothing to retry")
    return {**provenance, "only_runs": todo}


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="run the pipeline on pilot papers")
    r.add_argument("--mode", choices=["preview", "live"], default="preview")
    r.add_argument("--schema-version", choices=sorted(set(GOLD_DIRS) | set(FACT_VERSIONS)), default="0.4")
    r.add_argument("--papers", default="", help="comma-separated paper keys (default: all gold papers)")
    r.add_argument("--runs", type=int, default=1, help="repeats per paper (live mode)")
    r.add_argument("--fallback", action="store_true", help="supply same-paper sections when available (B2)")
    r.add_argument("--no-judge", action="store_true", help="skip the LLM evidence judge (cheaper)")
    r.add_argument("--strict-output", action="store_true", help="API-enforced output schema (Structured Outputs)")
    r.add_argument("--timeout", type=float, default=120.0, help="per-request timeout in seconds")
    r.add_argument("--max-usd-per-paper", type=float, default=0.50, help="cost cap per paper run")
    r.add_argument("--max-usd-total", type=float, default=5.00, help="cost cap for the whole batch")
    r.add_argument("--label", default=None, help="results sub-directory name (default: timestamp)")
    r.add_argument("--set", choices=gold_tools.SETS, default=None,
                   help="post-freeze paper set from selection/assignment.csv instead of the pilot papers")
    r.add_argument("--retry-of", default=None,
                   help="holdout only: redo the infrastructure-failed runs of this results label (at most twice)")
    c = sub.add_parser("compare", help="re-score a saved results directory")
    c.add_argument("results_dir", type=Path)
    k = sub.add_parser("consistency", help="run-to-run agreement of a saved results directory (no gold)")
    k.add_argument("results_dir", type=Path)
    args = parser.parse_args(argv)
    if args.command == "consistency":
        s = consistency_dir(args.results_dir)
        print(f"Stable fields: {s['fields_stable']}/{s['fields_compared']} · report: {args.results_dir / 'consistency.md'}")
        return
    if args.command == "compare":
        s = compare_dir(args.results_dir)
        print(f"Fields correct: {s['fields_correct_total']}/{s['fields_total']} · report: {args.results_dir / 'report.md'}")
        return
    label = args.label or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ("_B2" if args.fallback else "_B1")
    extra: dict[str, Any] = {}
    if args.set:
        if args.retry_of and args.set not in ("holdout", "holdout2"):
            raise SystemExit("--retry-of is for holdout and holdout2 runs only")
        if args.schema_version not in FACT_VERSIONS:
            raise SystemExit(f"post-freeze sets use fact-extraction versions ({', '.join(FACT_VERSIONS)})")
        assigned = gold_tools.papers_in(args.set)
        tag = args.schema_version.replace(".", "")
        results_root = ROOT / "results" / f"{args.set}_v{tag}"
        provenance = holdout_guard(args, results_root) if args.set in ("holdout", "holdout2") else {}
        only_runs = provenance.pop("only_runs", None)
        gold_version = ("0.6" if args.set == "holdout2"        # one ruler for both holdout2 arms (§5)
                        else gold_tools.GOLD_VERSION_FOR_RUN.get(args.schema_version, args.schema_version))
        extra = {"gold_dir": gold_tools.gold_dir(args.set, gold_version), "results_root": results_root,
                 "only_runs": only_runs, "provenance": provenance,
                 "paper_meta": {p["paper_key"]: {"pmid": p["pmid"], "url": f"https://pmc.ncbi.nlm.nih.gov/articles/{p['pmcid']}/"}
                                for p in assigned},
                 "paper_set": args.set}
        default_papers = [p["paper_key"] for p in assigned]
    else:
        if args.schema_version not in GOLD_DIRS:
            raise SystemExit(f"v{args.schema_version} has no pilot gold; run it with --set")
        default_papers = sorted(load_gold(GOLD_DIRS[args.schema_version]))
    papers = [p.strip() for p in args.papers.split(",") if p.strip()] or default_papers
    if extra.get("only_runs"):
        papers = [p for p in default_papers if p in extra["only_runs"]]
    run(papers, mode=args.mode, runs=args.runs, fallback=args.fallback, judge=not args.no_judge, label=label,
        schema_version=args.schema_version, strict_output=args.strict_output, timeout=args.timeout,
        max_usd_per_paper=args.max_usd_per_paper, max_usd_total=args.max_usd_total, **extra)


if __name__ == "__main__":
    main()
