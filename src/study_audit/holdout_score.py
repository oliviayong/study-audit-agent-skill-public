"""Score the holdout run exactly as registered (docs/holdout_preregistration.md §5-§6).

    study-audit-holdout-score --v05 results/holdout_v05/<label> [retry dirs...] \\
                              --v04 results/holdout_v04/<label> [retry dirs...]
    study-audit-holdout-score --set discovery --v05 ... --v04 ...     # dry run on development data

Written and committed before any holdout output exists, so the scoring cannot be shaped by the results.

Rules, all from the preregistration:
- Scored fields: the 10 v0.4 labels; Methods-answerable only (gold evidence location `methods`).
- Denominator: papers x 3 runs x Methods-answerable fields. A run with no output counts every slot wrong.
- Ruler: both arms against the v0.5 gold; v0.4 against its own gold is reported alongside.
- Primary: v0.5 accuracy, paper-level bootstrap 95% CI (10,000 resamples, seed 0, percentile).
- Decision: launch v0.5 unless (1) its accuracy is more than 2 points below v0.4's (same ruler), or
  (2) on 2 or more papers whose gold basis is `selected_threshold`, v0.5 records `threshold_free` or `argmax`
  in 2 or more of 3 runs.
Retry directories (`--retry-of`, infrastructure failures only) fill run slots the original run left empty.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

from . import gold_tools
from .audit import ROOT
from .pilot_run import LABEL_FIELDS, load_gold

RUNS = 3
THRESHOLD_FIELDS = ("threshold_selection_status", "threshold_selection_data_source", "threshold_role")
BOOTSTRAP_N, BOOTSTRAP_SEED = 10_000, 0
MARGIN = 0.02                       # decision rule 1: more than 2 percentage points below v0.4
HIDDEN_BASES = {"threshold_free", "argmax"}
HIDDEN_MIN_RUNS, HIDDEN_MIN_PAPERS = 2, 2


# --- loading ------------------------------------------------------------------------------------

def load_runs(dirs: list[Path], papers: list[str], runs: int = RUNS) -> dict[str, list[dict | None]]:
    """paper -> [result or None] for runs 1..runs. Earlier directories win; later ones fill empty slots."""
    out: dict[str, list[dict | None]] = {k: [None] * runs for k in papers}
    for d in dirs:
        for k in papers:
            for i in range(runs):
                path = d / f"{k}_run{i + 1}.json"
                if out[k][i] is None and path.exists():
                    out[k][i] = json.loads(path.read_text(encoding="utf-8"))
    return out


def methods_fields(gold_rec: dict[str, Any], fields=LABEL_FIELDS) -> list[str]:
    loc = gold_rec.get("label_evidence_location") or {}
    return [f for f in fields if loc.get(f, "methods") == "methods"]


def check_dirs(dirs: list[Path], version: str, set_name: str) -> None:
    """Each directory must be a run of this arm on this set; on the holdout, later ones are retries of the first."""
    for i, d in enumerate(dirs):
        conf = json.loads((d / "run_config.json").read_text(encoding="utf-8"))
        if conf.get("schema_version") != version or conf.get("paper_set") != set_name:
            raise SystemExit(f"{d}: run of v{conf.get('schema_version')} on {conf.get('paper_set')}, "
                             f"expected v{version} on {set_name}")
        if set_name == "holdout" and conf.get("retry_of") != (None if i == 0 else dirs[0].name):
            raise SystemExit(f"{d}: on the holdout, give the original run first, then its --retry-of runs")


# --- per paper ----------------------------------------------------------------------------------

def score_paper(results: list[dict | None], gold_rec: dict[str, Any], *, methods_only: bool = True,
                fields=LABEL_FIELDS) -> dict[str, Any]:
    scored = methods_fields(gold_rec, fields) if methods_only else list(fields)
    correct, wrong = 0, Counter()
    for res in results:
        audit = (res or {}).get("audit") or {}
        for f in scored:
            if res is not None and audit.get(f) == gold_rec["labels"][f]:
                correct += 1
            else:
                wrong[f] += 1
    return {"correct": correct, "n": len(scored) * len(results), "wrong": dict(wrong), "fields": scored}


def _acc(c: int, n: int) -> float | None:
    return c / n if n else None


def bootstrap(per_a: dict[str, tuple[int, int]], per_b: dict[str, tuple[int, int]] | None = None,
              n_boot: int = BOOTSTRAP_N, seed: int = BOOTSTRAP_SEED) -> tuple[float, float]:
    """Percentile 95% CI of accuracy (or of accuracy a - b when per_b is given), resampling papers."""
    keys = sorted(per_a)
    rng = random.Random(seed)
    stats = []
    for _ in range(n_boot):
        sample = [rng.choice(keys) for _ in keys]
        acc_a = sum(per_a[k][0] for k in sample) / sum(per_a[k][1] for k in sample)
        if per_b is None:
            stats.append(acc_a)
        else:
            stats.append(acc_a - sum(per_b[k][0] for k in sample) / sum(per_b[k][1] for k in sample))
    stats.sort()
    return stats[int(0.025 * n_boot)], stats[int(0.975 * n_boot) - 1]


def sign_test(diffs: list[int]) -> dict[str, Any]:
    """Two-sided exact sign test on per-paper differences; ties dropped."""
    up, down = sum(d > 0 for d in diffs), sum(d < 0 for d in diffs)
    n = up + down
    p = 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(max(up, down), n + 1)) / 2 ** n)
    return {"better": up, "worse": down, "ties": len(diffs) - n, "p_two_sided": p}


# --- arms ---------------------------------------------------------------------------------------

def score_arm(runs: dict[str, list[dict | None]], gold: dict[str, dict], *, methods_only: bool = True) -> dict[str, Any]:
    per = {k: score_paper(runs[k], gold[k], methods_only=methods_only) for k in runs}
    c, n = sum(p["correct"] for p in per.values()), sum(p["n"] for p in per.values())
    by_field = Counter()
    for p in per.values():
        by_field.update(p["wrong"])
    return {"correct": c, "n": n, "accuracy": _acc(c, n), "per_paper": per, "wrong_by_field": dict(by_field)}


def stability(runs: dict[str, list[dict | None]]) -> dict[str, int]:
    stable = compared = 0
    for results in runs.values():
        if any(r is None for r in results):
            continue                                   # needs all 3 runs
        audits = [r.get("audit") or {} for r in results]
        for f in LABEL_FIELDS:
            compared += 1
            stable += len({json.dumps(a.get(f)) for a in audits}) == 1
    return {"stable": stable, "compared": compared}


def gate(runs: dict[str, list[dict | None]], gold: dict[str, dict]) -> dict[str, Any]:
    """v0.5 quality gate: share released, release precision, share of erroneous runs held back."""
    attempted = released = released_ok = with_error = held_back = 0
    for k, results in runs.items():
        for res in results:
            attempted += 1
            if res is None:
                continue                               # no output: not released, not scorable
            ok = score_paper([res], gold[k])["wrong"] == {}
            rel = bool((res.get("evidence_quality_gate") or {}).get("can_auto_release"))
            released += rel
            released_ok += rel and ok
            if not ok:
                with_error += 1
                held_back += not rel
    return {"runs_attempted": attempted, "released": released, "released_all_correct": released_ok,
            "runs_with_error": with_error, "errors_held_back": held_back,
            "share_released": _acc(released, attempted), "release_precision": _acc(released_ok, released),
            "share_errors_held_back": _acc(held_back, with_error)}


def usage(runs: dict[str, list[dict | None]]) -> dict[str, Any]:
    done = [r for rs in runs.values() for r in rs if r is not None]
    u = [r.get("usage") or {} for r in done]
    p50 = [x["latency_s_p50"] for x in u if x.get("latency_s_p50") is not None]
    mx = [x["latency_s_max"] for x in u if x.get("latency_s_max") is not None]
    return {"runs_with_output": len(done), "runs_without_output": sum(r is None for rs in runs.values() for r in rs),
            "cost_usd": round(sum(x.get("cost_usd") or 0 for x in u), 4),
            "latency_s_p50_median": statistics.median(p50) if p50 else None, "latency_s_max": max(mx) if mx else None}


def hidden_threshold_papers(runs5: dict[str, list[dict | None]], gold5: dict[str, dict]) -> list[dict[str, Any]]:
    """Decision rule 2: selected-threshold gold recorded as threshold_free/argmax in >= 2 of 3 v0.5 runs."""
    out = []
    for k, results in runs5.items():
        if gold5[k]["labels"].get("threshold_decision_basis") != "selected_threshold":
            continue
        bases = [((r or {}).get("audit") or {}).get("threshold_decision_basis") if r else None for r in results]
        hits = sum(b in HIDDEN_BASES for b in bases)
        out.append({"paper": k, "bases": bases, "hidden_runs": hits, "flipped": hits >= HIDDEN_MIN_RUNS})
    return out


# --- everything ---------------------------------------------------------------------------------

def score(v05_dirs: list[Path], v04_dirs: list[Path], *, set_name: str = "holdout",
          papers: list[str] | None = None) -> dict[str, Any]:
    g5 = load_gold(gold_tools.gold_dir(set_name, "0.5"))
    g4 = load_gold(gold_tools.gold_dir(set_name, "0.4"))
    papers = papers or [p["paper_key"] for p in gold_tools.papers_in(set_name)]
    missing = [k for k in papers if k not in g5 or k not in g4]
    if missing:
        raise SystemExit(f"no gold for {missing}")
    check_dirs(v05_dirs, "0.5", set_name)
    check_dirs(v04_dirs, "0.4", set_name)
    r5, r4 = load_runs(v05_dirs, papers), load_runs(v04_dirs, papers)
    a5, a4 = score_arm(r5, g5), score_arm(r4, g5)                    # same ruler: v0.5 gold
    per5 = {k: (p["correct"], p["n"]) for k, p in a5["per_paper"].items()}
    per4 = {k: (p["correct"], p["n"]) for k, p in a4["per_paper"].items()}
    flips = hidden_threshold_papers(r5, g5)
    n_flipped = sum(f["flipped"] for f in flips)
    rule1 = (a4["accuracy"] - a5["accuracy"]) > MARGIN
    rule2 = n_flipped >= HIDDEN_MIN_PAPERS
    strata = {}
    for k in papers:
        s = strata.setdefault(g5[k].get("stratum", "?"), {"papers": 0, "v05": [0, 0], "v04": [0, 0]})
        s["papers"] += 1
        for arm, per in (("v05", per5), ("v04", per4)):
            s[arm][0] += per[k][0]; s[arm][1] += per[k][1]
    return {
        "set": set_name, "papers": papers, "v05_dirs": [str(d) for d in v05_dirs], "v04_dirs": [str(d) for d in v04_dirs],
        "primary": {"v05_correct": a5["correct"], "n": a5["n"], "v05_accuracy": a5["accuracy"],
                    "ci95": bootstrap(per5)},
        "same_ruler": {"v04_correct": a4["correct"], "v04_accuracy": a4["accuracy"],
                       "difference": a5["accuracy"] - a4["accuracy"], "difference_ci95": bootstrap(per5, per4),
                       "sign_test": sign_test([per5[k][0] - per4[k][0] for k in papers])},
        "v04_own_gold": {k: v for k, v in score_arm(r4, g4).items() if k in ("correct", "n", "accuracy")},
        "threshold_field_errors": {arm: {f: a["wrong_by_field"].get(f, 0) for f in THRESHOLD_FIELDS}
                                   for arm, a in (("v05", a5), ("v04", a4))},
        "wrong_by_field": {"v05": a5["wrong_by_field"], "v04": a4["wrong_by_field"]},
        "per_paper": {k: {"stratum": g5[k].get("stratum"), "v05": per5[k], "v04": per4[k],
                          "v05_wrong": a5["per_paper"][k]["wrong"], "v04_wrong": a4["per_paper"][k]["wrong"]}
                      for k in papers},
        "per_stratum": strata,
        "gate_v05": gate(r5, g5),
        "stability": {"v05": stability(r5), "v04": stability(r4)},
        "all_fields": {arm: {k: v for k, v in score_arm(r, g5, methods_only=False).items() if k in ("correct", "n", "accuracy")}
                       for arm, r in (("v05", r5), ("v04", r4))},
        "usage": {"v05": usage(r5), "v04": usage(r4)},
        "extra_dirs": {"v05": len(v05_dirs) - 1, "v04": len(v04_dirs) - 1},
        "hidden_threshold": flips,
        "decision": {"rule1_more_than_2pp_below": rule1, "rule2_hidden_threshold_papers": n_flipped,
                     "rule2_triggered": rule2, "outcome": "keep v0.4" if (rule1 or rule2) else "launch v0.5"},
    }


def _pct(x: float | None) -> str:
    return "—" if x is None else f"{100 * x:.1f}%"


def report(s: dict[str, Any]) -> str:
    p, sr, d = s["primary"], s["same_ruler"], s["decision"]
    lo, hi = p["ci95"]; dlo, dhi = sr["difference_ci95"]; st = sr["sign_test"]
    lines = [f"# Holdout score ({s['set']})", "",
             "Generated by `study-audit-holdout-score` (docs/holdout_preregistration.md §5-§6). "
             "Methods-answerable fields; both arms on the v0.5 gold.", "",
             "## Primary", "",
             f"- v0.5 accuracy: **{p['v05_correct']}/{p['n']} = {_pct(p['v05_accuracy'])}**, "
             f"95% CI {_pct(lo)} to {_pct(hi)} (paper bootstrap, {BOOTSTRAP_N} resamples, seed {BOOTSTRAP_SEED})", "",
             "## Decision", "",
             f"- Rule 1 (v0.5 more than 2 points below v0.4): **{'triggered' if d['rule1_more_than_2pp_below'] else 'not triggered'}**",
             f"- Rule 2 (selected-threshold papers hidden in ≥2 of 3 runs): **{d['rule2_hidden_threshold_papers']} paper(s)**, "
             f"{'triggered' if d['rule2_triggered'] else 'not triggered'} (threshold: {HIDDEN_MIN_PAPERS})",
             f"- Outcome: **{d['outcome']}**", "",
             "## Secondary", "",
             f"1. v0.4 same ruler: {sr['v04_correct']}/{p['n']} = {_pct(sr['v04_accuracy'])}; "
             f"v0.5 − v0.4 = **{100 * sr['difference']:+.1f} pp**, 95% CI {100 * dlo:+.1f} to {100 * dhi:+.1f}; "
             f"sign test: {st['better']} better, {st['worse']} worse, {st['ties']} tied, p = {st['p_two_sided']:.3f}. "
             f"v0.4 on its own gold: {s['v04_own_gold']['correct']}/{s['v04_own_gold']['n']} = {_pct(s['v04_own_gold']['accuracy'])}",
             "2. Threshold-field errors: " + "; ".join(
                 f"{arm} " + ", ".join(f"{f.replace('threshold_', '')} {n}" for f, n in e.items())
                 for arm, e in s["threshold_field_errors"].items()),
             "3. Per paper and per field: tables below",
             "4. Per stratum (descriptive): tables below"]
    g = s["gate_v05"]
    lines.append(f"5. Gate (v0.5): released {g['released']}/{g['runs_attempted']} ({_pct(g['share_released'])}); "
                 f"release precision {g['released_all_correct']}/{g['released']} ({_pct(g['release_precision'])}); "
                 f"runs with an error held back {g['errors_held_back']}/{g['runs_with_error']} ({_pct(g['share_errors_held_back'])})")
    lines.append("6. Stability (10 fields identical in all 3 runs): " + "; ".join(
        f"{arm} {v['stable']}/{v['compared']}" for arm, v in s["stability"].items()))
    lines.append("7. All fields incl. main text: " + "; ".join(
        f"{arm} {v['correct']}/{v['n']} = {_pct(v['accuracy'])}" for arm, v in s["all_fields"].items()))
    lines.append("8. Cost, latency, failures: " + "; ".join(
        f"{arm} ${u['cost_usd']}, median p50 {u['latency_s_p50_median']} s, max {u['latency_s_max']} s, "
        f"runs without output {u['runs_without_output']}, retry dirs {s['extra_dirs'][arm]}"
        for arm, u in s["usage"].items()))
    lines += ["", "## Per paper (Methods-answerable correct / slots)", "",
              "| Paper | Stratum | v0.5 | v0.4 | v0.5 wrong fields | v0.4 wrong fields |", "|---|---|---|---|---|---|"]
    fmt = lambda w: ", ".join(f"{f}×{n}" for f, n in sorted(w.items())) or "—"
    for k, r in s["per_paper"].items():
        lines.append(f"| {k} | {r['stratum']} | {r['v05'][0]}/{r['v05'][1]} | {r['v04'][0]}/{r['v04'][1]} | "
                     f"{fmt(r['v05_wrong'])} | {fmt(r['v04_wrong'])} |")
    lines += ["", "## Wrong slots per field", "", "| Field | v0.5 | v0.4 |", "|---|---|---|"]
    lines += [f"| `{f}` | {s['wrong_by_field']['v05'].get(f, 0)} | {s['wrong_by_field']['v04'].get(f, 0)} |" for f in LABEL_FIELDS]
    lines += ["", "## Per stratum (descriptive only)", "", "| Stratum | Papers | v0.5 | v0.4 |", "|---|---|---|---|"]
    for name, r in sorted(s["per_stratum"].items()):
        lines.append(f"| {name} | {r['papers']} | {r['v05'][0]}/{r['v05'][1]} | {r['v04'][0]}/{r['v04'][1]} |")
    lines += ["", "## Rule 2 detail (gold basis selected_threshold)", "", "| Paper | v0.5 basis per run | Flipped |", "|---|---|---|"]
    lines += [f"| {f['paper']} | {', '.join(map(str, f['bases']))} | {'yes' if f['flipped'] else 'no'} |" for f in s["hidden_threshold"]]
    return "\n".join(lines) + "\n"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--v05", type=Path, nargs="+", required=True, help="v0.5 results dir, then its retry dirs")
    ap.add_argument("--v04", type=Path, nargs="+", required=True, help="v0.4 results dir, then its retry dirs")
    ap.add_argument("--set", choices=("discovery", "holdout"), default="holdout")   # round 1 only
    ap.add_argument("--out", type=Path, default=None, help="output directory (default results/<set>_score)")
    args = ap.parse_args(argv)
    for d in args.v05 + args.v04:
        if not (d / "run_config.json").is_file():
            raise SystemExit(f"not a results directory (no run_config.json): {d}")
    s = score(args.v05, args.v04, set_name=args.set)
    out = args.out or ROOT / "results" / f"{args.set}_score"
    out.mkdir(parents=True, exist_ok=True)
    (out / "score.json").write_text(json.dumps(s, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "score.md").write_text(report(s), encoding="utf-8")
    p = s["primary"]
    print(f"v0.5 {p['v05_correct']}/{p['n']} = {_pct(p['v05_accuracy'])} (CI {_pct(p['ci95'][0])}-{_pct(p['ci95'][1])}); "
          f"v0.4 same ruler {_pct(s['same_ruler']['v04_accuracy'])}; decision: {s['decision']['outcome']} -> {out / 'score.md'}")


if __name__ == "__main__":
    main()
