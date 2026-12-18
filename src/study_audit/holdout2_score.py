"""Score the holdout2 run exactly as registered (docs/holdout2_preregistration.md §5-§6, Amendment 1).

    study-audit-holdout2-score --v06 results/holdout2_v06/<label> [retry dirs...] \\
                               --v05 results/holdout2_v05/<label> [retry dirs...]
    study-audit-holdout2-score --set discovery2 --v06 ... --v05 ...    # dry run on development data

Written and committed before any holdout2 output exists, so the scoring cannot be shaped by the results.

Rules, all from the preregistration:
- Scored fields: the 10 labels in `pilot_run.LABEL_FIELDS`, Methods-answerable only (gold evidence location
  `methods`). Denominator: papers x 3 runs x Methods-answerable fields; a run with no output counts every slot wrong.
- Ruler: both arms against `gold/holdout2_v06/`. v0.5 against its own gold is reported alongside when that gold
  exists.
- Primary: v0.6 accuracy, paper-level bootstrap 95% CI (10,000 resamples, seed 0, percentile).
- Decision (§6): launch v0.6 unless (1) its accuracy is more than 2 points below v0.5's (same ruler); (2) the
  number of selected_threshold papers recorded threshold_free or argmax in >= 2 of 3 runs is at least 2 higher
  for v0.6 than for v0.5; (3) on the 10 leakage_positive papers v0.6 records a leakage concern in fewer runs than
  v0.5. Superiority: only if the paired bootstrap CI of the difference excludes 0.
- Secondary metrics 1-10 of §5, plus 7b (Amendment 1): per-label release precision and coverage, each arm with
  its own release rule (`release.py`), with paper-bootstrap CIs.
- The GLMM (§5.3) is fitted in R (`lme4`) from `slots.csv`; if R or lme4 is missing, or the model does not
  converge, that is reported and the formula is not changed.
Retry directories (`--retry-of`, infrastructure failures only) fill run slots the original run left empty.
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from . import gold_tools
from .audit import ROOT
from .holdout_score import (BOOTSTRAP_N, BOOTSTRAP_SEED, THRESHOLD_FIELDS, _acc, _pct, bootstrap, load_runs,
                            score_arm, score_paper, sign_test, stability, usage)
from .holdout_score import gate as run_gate
from .pilot_run import LABEL_FIELDS, load_gold
from .release import AUTO, release_from_results

RUNS = 3
MARGIN = 0.02                                   # rule 1: more than 2 percentage points below v0.5
HIDDEN_BASES = {"threshold_free", "argmax"}
HIDDEN_MIN_RUNS, HIDDEN_EXTRA = 2, 2            # rule 2: at least 2 more such papers than v0.5
CONCERN = {"potential_concern", "confirmed_procedural_issue"}
LEAK_STRATUM = "leakage_positive"
GLMM_FORMULA = "correct ~ version + (1|paper) + (1|label) + (1|paper:label)"


def check_dirs(dirs: list[Path], version: str, set_name: str) -> None:
    for i, d in enumerate(dirs):
        conf = json.loads((d / "run_config.json").read_text(encoding="utf-8"))
        if conf.get("schema_version") != version or conf.get("paper_set") != set_name:
            raise SystemExit(f"{d}: run of v{conf.get('schema_version')} on {conf.get('paper_set')}, "
                             f"expected v{version} on {set_name}")
        if set_name == "holdout2" and conf.get("retry_of") != (None if i == 0 else dirs[0].name):
            raise SystemExit(f"{d}: on holdout2, give the original run first, then its --retry-of runs")


def _audit(r: dict | None) -> dict:
    return ((r or {}).get("audit") or {}) if r else {}


def hidden_threshold(runs: dict[str, list[dict | None]], gold: dict[str, dict]) -> list[dict[str, Any]]:
    out = []
    for k, results in runs.items():
        if gold[k]["labels"].get("threshold_decision_basis") != "selected_threshold":
            continue
        bases = [_audit(r).get("threshold_decision_basis") if r else None for r in results]
        hits = sum(b in HIDDEN_BASES for b in bases)
        out.append({"paper": k, "bases": bases, "flipped": hits >= HIDDEN_MIN_RUNS})
    return out


def leakage(runs: dict[str, list[dict | None]], gold: dict[str, dict]) -> dict[str, Any]:
    """§5.4: runs recording a concern on the leakage_positive papers; on papers whose gold leakage evidence is
    outside Methods, how often not_assessable vs no_concern_identified is recorded."""
    pos = [k for k in runs if gold[k].get("stratum") == LEAK_STRATUM]
    concern = sum(_audit(r).get("leakage_concern") in CONCERN for k in pos for r in runs[k])
    outside = [k for k in runs if (gold[k].get("label_evidence_location") or {}).get("leakage_concern") != "methods"]
    rec = Counter(_audit(r).get("leakage_concern") for k in outside for r in runs[k])
    return {"leakage_positive_papers": len(pos), "runs": len(pos) * RUNS, "runs_with_concern": concern,
            "outside_methods_papers": len(outside),
            "outside_not_assessable": rec.get("not_assessable", 0), "outside_no_concern": rec.get("no_concern_identified", 0),
            "outside_runs": len(outside) * RUNS}


def per_label(runs: dict[str, list[dict | None]], gold: dict[str, dict]) -> dict[str, Any]:
    out = {}
    for f in LABEL_FIELDS:
        per = {}
        for k, results in runs.items():
            sc = score_paper(results, gold[k], fields=(f,))
            if sc["n"]:
                per[k] = (sc["correct"], sc["n"])
        c, n = sum(v[0] for v in per.values()), sum(v[1] for v in per.values())
        out[f] = {"correct": c, "n": n, "accuracy": _acc(c, n), "ci95": bootstrap(per) if per else None}
    return out


def release_metric(runs: dict[str, list[dict | None]], gold: dict[str, dict]) -> dict[str, Any]:
    """Amendment 1 (7b): per-label release, one slot per paper and Methods-answerable label."""
    per = {}
    for k, results in runs.items():
        loc = gold[k].get("label_evidence_location") or {}
        use = [f for f in LABEL_FIELDS if loc.get(f, "methods") == "methods"]
        if not use:
            continue
        dec = release_from_results(results, fields=use, runs=len(results))
        rel = [f for f in use if dec[f].status == AUTO]
        ok = sum(dec[f].label == gold[k]["labels"][f] for f in rel)
        per[k] = {"slots": len(use), "released": len(rel), "correct": ok}
    slots = sum(v["slots"] for v in per.values()); rel = sum(v["released"] for v in per.values())
    ok = sum(v["correct"] for v in per.values())
    prec_per = {k: (v["correct"], v["released"]) for k, v in per.items() if v["released"]}
    cov_per = {k: (v["released"], v["slots"]) for k, v in per.items()}
    return {"slots": slots, "released": rel, "released_correct": ok, "precision": _acc(ok, rel),
            "coverage": _acc(rel, slots), "precision_ci95": bootstrap(prec_per) if prec_per else None,
            "coverage_ci95": bootstrap(cov_per) if cov_per else None}


def write_slots(path: Path, arms: dict[str, dict[str, list[dict | None]]], gold: dict[str, dict]) -> int:
    """One row per Methods-answerable slot (paper, label, run, version, correct) for the GLMM."""
    n = 0
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["paper", "label", "run", "version", "correct"])
        for version, runs in arms.items():
            for k, results in runs.items():
                loc = gold[k].get("label_evidence_location") or {}
                for i, r in enumerate(results):
                    for f in LABEL_FIELDS:
                        if loc.get(f, "methods") != "methods":
                            continue
                        ok = r is not None and _audit(r).get(f) == gold[k]["labels"][f]
                        w.writerow([k, f, i + 1, version, int(ok)]); n += 1
    return n


GLMM_R = """suppressMessages(library(lme4))
d <- read.csv("{csv}"); d$version <- relevel(factor(d$version), ref = "v05")
m1 <- glmer({formula}, data = d, family = binomial)
m0 <- glmer(correct ~ 1 + (1|paper) + (1|label) + (1|paper:label), data = d, family = binomial)
b <- fixef(m1)["versionv06"]; se <- sqrt(diag(vcov(m1)))[["versionv06"]]
lr <- anova(m0, m1)
conv <- length(m1@optinfo$conv$lme4$messages) == 0
cat(sprintf('{{"or": %f, "lo": %f, "hi": %f, "lr_chisq": %f, "lr_p": %g, "converged": %s}}\\n',
            exp(b), exp(b - 1.96 * se), exp(b + 1.96 * se), lr$Chisq[2], lr$`Pr(>Chisq)`[2], tolower(conv)))
"""


def glmm(slots_csv: Path) -> dict[str, Any]:
    if not shutil.which("Rscript"):
        return {"status": "not run: Rscript not found", "formula": GLMM_FORMULA}
    script = slots_csv.with_name("glmm.R")
    script.write_text(GLMM_R.format(csv=slots_csv.as_posix(), formula=GLMM_FORMULA), encoding="utf-8")
    p = subprocess.run(["Rscript", str(script)], capture_output=True, text=True, timeout=1800)
    line = next((x for x in p.stdout.splitlines() if x.startswith("{")), None)
    if p.returncode or not line:
        return {"status": "failed", "formula": GLMM_FORMULA, "stderr": p.stderr[-800:]}
    return {"status": "ok", "formula": GLMM_FORMULA, **json.loads(line)}


def score(v06_dirs: list[Path], v05_dirs: list[Path], *, set_name: str = "holdout2", out: Path | None = None,
          run_glmm: bool = True) -> dict[str, Any]:
    ruler_version = "0.6" if set_name == "holdout2" else gold_tools.GOLD_VERSION_FOR_RUN.get("0.6", "0.6")
    g = load_gold(gold_tools.gold_dir(set_name, ruler_version))
    own5_dir = gold_tools.gold_dir(set_name, "0.5")
    g5_own = load_gold(own5_dir) if own5_dir.exists() and set_name == "holdout2" else None
    papers = [p["paper_key"] for p in gold_tools.papers_in(set_name)]
    missing = [k for k in papers if k not in g]
    if missing:
        raise SystemExit(f"no gold for {missing}")
    check_dirs(v06_dirs, "0.6", set_name)
    check_dirs(v05_dirs, "0.5", set_name)
    r6, r5 = load_runs(v06_dirs, papers), load_runs(v05_dirs, papers)
    a6, a5 = score_arm(r6, g), score_arm(r5, g)
    per6 = {k: (p["correct"], p["n"]) for k, p in a6["per_paper"].items()}
    per5 = {k: (p["correct"], p["n"]) for k, p in a5["per_paper"].items()}
    diff = a6["accuracy"] - a5["accuracy"]
    diff_ci = bootstrap(per6, per5)
    h6, h5 = hidden_threshold(r6, g), hidden_threshold(r5, g)
    n6, n5 = sum(x["flipped"] for x in h6), sum(x["flipped"] for x in h5)
    l6, l5 = leakage(r6, g), leakage(r5, g)
    rule1 = (a5["accuracy"] - a6["accuracy"]) > MARGIN
    rule2 = n6 - n5 >= HIDDEN_EXTRA
    rule3 = l6["runs_with_concern"] < l5["runs_with_concern"]
    strata: dict[str, Any] = {}
    for k in papers:
        s = strata.setdefault(g[k].get("stratum", "?"), {"papers": 0, "v06": [0, 0], "v05": [0, 0]})
        s["papers"] += 1
        for arm, per in (("v06", per6), ("v05", per5)):
            s[arm][0] += per[k][0]; s[arm][1] += per[k][1]
    glmm_res: dict[str, Any] = {"status": "not run"}
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        n_slots = write_slots(out / "slots.csv", {"v06": r6, "v05": r5}, g)
        glmm_res = glmm(out / "slots.csv") if run_glmm else {"status": "not run (--no-glmm)"}
        glmm_res["slots"] = n_slots
    return {
        "set": set_name, "papers": len(papers), "v06_dirs": [str(d) for d in v06_dirs],
        "v05_dirs": [str(d) for d in v05_dirs], "ruler": str(gold_tools.gold_dir(set_name, ruler_version)),
        "primary": {"v06_correct": a6["correct"], "n": a6["n"], "v06_accuracy": a6["accuracy"], "ci95": bootstrap(per6)},
        "difference": {"v05_correct": a5["correct"], "v05_accuracy": a5["accuracy"], "v06_minus_v05": diff,
                       "ci95": diff_ci, "superior": diff_ci[0] > 0,
                       "sign_test": sign_test([per6[k][0] - per5[k][0] for k in papers])},
        "v05_own_gold": ({k: v for k, v in score_arm(r5, g5_own).items() if k in ("correct", "n", "accuracy")}
                         if g5_own else "not available"),
        "per_label": {"v06": per_label(r6, g), "v05": per_label(r5, g)},
        "glmm": glmm_res,
        "leakage": {"v06": l6, "v05": l5},
        "threshold_field_errors": {arm: {f: a["wrong_by_field"].get(f, 0) for f in THRESHOLD_FIELDS}
                                   for arm, a in (("v06", a6), ("v05", a5))},
        "hidden_threshold": {"v06": h6, "v05": h5, "v06_papers": n6, "v05_papers": n5},
        "per_stratum": strata,
        "gate_per_run": {"v06": run_gate(r6, g), "v05": run_gate(r5, g)},
        "release_per_label": {"v06": release_metric(r6, g), "v05": release_metric(r5, g)},
        "stability": {"v06": stability(r6), "v05": stability(r5)},
        "all_fields": {arm: {k: v for k, v in score_arm(r, g, methods_only=False).items() if k in ("correct", "n", "accuracy")}
                       for arm, r in (("v06", r6), ("v05", r5))},
        "usage": {"v06": usage(r6), "v05": usage(r5)},
        "retry_dirs": {"v06": len(v06_dirs) - 1, "v05": len(v05_dirs) - 1},
        "per_paper": {k: {"stratum": g[k].get("stratum"), "v06": per6[k], "v05": per5[k],
                          "v06_wrong": a6["per_paper"][k]["wrong"], "v05_wrong": a5["per_paper"][k]["wrong"]}
                      for k in papers},
        "decision": {"rule1_more_than_2pp_below": rule1, "rule2_hidden_threshold_extra": n6 - n5,
                     "rule2_triggered": rule2, "rule3_fewer_leakage_concern_runs": rule3,
                     "outcome": "keep v0.5" if (rule1 or rule2 or rule3) else "launch v0.6"},
    }


def _ci(ci) -> str:
    return "—" if not ci else f"{_pct(ci[0])} to {_pct(ci[1])}"


def report(s: dict[str, Any]) -> str:
    p, d, dec = s["primary"], s["difference"], s["decision"]
    st = d["sign_test"]
    L = [f"# Holdout2 score ({s['set']}, {s['papers']} papers)", "",
         "Generated by `study-audit-holdout2-score` (docs/holdout2_preregistration.md §5-§6, Amendment 1). "
         f"Methods-answerable fields; both arms on `{s['ruler']}`.", "",
         "## Primary", "",
         f"- v0.6 accuracy: **{p['v06_correct']}/{p['n']} = {_pct(p['v06_accuracy'])}**, 95% CI {_ci(p['ci95'])} "
         f"(paper bootstrap, {BOOTSTRAP_N} resamples, seed {BOOTSTRAP_SEED})", "",
         "## Decision (§6)", "",
         f"- Rule 1 (v0.6 more than 2 points below v0.5): **{'triggered' if dec['rule1_more_than_2pp_below'] else 'not triggered'}**",
         f"- Rule 2 (hidden selected-threshold papers, v0.6 minus v0.5 >= 2): **{dec['rule2_hidden_threshold_extra']:+d}**, "
         f"{'triggered' if dec['rule2_triggered'] else 'not triggered'}",
         f"- Rule 3 (fewer leakage-concern runs on leakage_positive papers): v0.6 {s['leakage']['v06']['runs_with_concern']} vs "
         f"v0.5 {s['leakage']['v05']['runs_with_concern']} of {s['leakage']['v06']['runs']}, "
         f"**{'triggered' if dec['rule3_fewer_leakage_concern_runs'] else 'not triggered'}**",
         f"- Outcome: **{dec['outcome']}**", "",
         "## Secondary", "",
         f"1. v0.5 same ruler: {d['v05_correct']}/{p['n']} = {_pct(d['v05_accuracy'])}; v0.6 − v0.5 = "
         f"**{100 * d['v06_minus_v05']:+.1f} pp**, 95% CI {100 * d['ci95'][0]:+.1f} to {100 * d['ci95'][1]:+.1f} "
         f"({'superior' if d['superior'] else 'not shown superior'}); sign test {st['better']} better, {st['worse']} worse, "
         f"{st['ties']} tied, p = {st['p_two_sided']:.3f}. v0.5 on its own gold: "
         + (f"{s['v05_own_gold']['correct']}/{s['v05_own_gold']['n']} = {_pct(s['v05_own_gold']['accuracy'])}"
            if isinstance(s["v05_own_gold"], dict) else s["v05_own_gold"]),
         "2. Per-label accuracy: table below"]
    gm = s["glmm"]
    L.append("3. GLMM `" + gm.get("formula", GLMM_FORMULA) + "`: " + (
        f"version OR {gm['or']:.3f} (95% Wald CI {gm['lo']:.3f} to {gm['hi']:.3f}), LR χ² {gm['lr_chisq']:.2f}, "
        f"p = {gm['lr_p']:.3g}, converged: {gm['converged']}" if gm.get("status") == "ok" else gm.get("status", "not run")))
    for arm in ("v06", "v05"):
        lk = s["leakage"][arm]
        L.append(f"4. Leakage ({arm}): concern in {lk['runs_with_concern']}/{lk['runs']} runs on the "
                 f"{lk['leakage_positive_papers']} leakage_positive papers; gold leakage evidence outside Methods on "
                 f"{lk['outside_methods_papers']} papers: not_assessable {lk['outside_not_assessable']}, "
                 f"no_concern {lk['outside_no_concern']} of {lk['outside_runs']} runs")
    L.append("5. Threshold-field errors: " + "; ".join(
        f"{arm} " + ", ".join(f"{f.replace('threshold_', '')} {n}" for f, n in e.items())
        for arm, e in s["threshold_field_errors"].items())
        + f". Hidden selected-threshold papers: v0.6 {s['hidden_threshold']['v06_papers']}, v0.5 {s['hidden_threshold']['v05_papers']}")
    L.append("6. Per stratum (descriptive): table below")
    for arm in ("v06", "v05"):
        g = s["gate_per_run"][arm]
        L.append(f"7. Per-run gate ({arm}): released {g['released']}/{g['runs_attempted']} ({_pct(g['share_released'])}); "
                 f"release precision {g['released_all_correct']}/{g['released']} ({_pct(g['release_precision'])}); "
                 f"errors held back {g['errors_held_back']}/{g['runs_with_error']} ({_pct(g['share_errors_held_back'])})")
    for arm in ("v06", "v05"):
        r = s["release_per_label"][arm]
        L.append(f"7b. Per-label release ({arm}): precision {r['released_correct']}/{r['released']} = {_pct(r['precision'])} "
                 f"(CI {_ci(r['precision_ci95'])}); coverage {r['released']}/{r['slots']} = {_pct(r['coverage'])} "
                 f"(CI {_ci(r['coverage_ci95'])})")
    L.append("8. Stability (labels identical in all 3 runs): " + "; ".join(
        f"{arm} {v['stable']}/{v['compared']}" for arm, v in s["stability"].items()))
    L.append("9. All fields incl. main text: " + "; ".join(
        f"{arm} {v['correct']}/{v['n']} = {_pct(v['accuracy'])}" for arm, v in s["all_fields"].items()))
    L.append("10. Cost, latency, failures: " + "; ".join(
        f"{arm} ${u['cost_usd']}, median p50 {u['latency_s_p50_median']} s, max {u['latency_s_max']} s, "
        f"runs without output {u['runs_without_output']}, retry dirs {s['retry_dirs'][arm]}" for arm, u in s["usage"].items()))
    L += ["", "## Per-label accuracy", "", "| Label | v0.6 | v0.6 CI | v0.5 | v0.5 CI |", "|---|---|---|---|---|"]
    for f in LABEL_FIELDS:
        a, b = s["per_label"]["v06"][f], s["per_label"]["v05"][f]
        L.append(f"| `{f}` | {a['correct']}/{a['n']} {_pct(a['accuracy'])} | {_ci(a['ci95'])} | "
                 f"{b['correct']}/{b['n']} {_pct(b['accuracy'])} | {_ci(b['ci95'])} |")
    L += ["", "## Per stratum (descriptive only)", "", "| Stratum | Papers | v0.6 | v0.5 |", "|---|---|---|---|"]
    for name, r in sorted(s["per_stratum"].items()):
        L.append(f"| {name} | {r['papers']} | {r['v06'][0]}/{r['v06'][1]} | {r['v05'][0]}/{r['v05'][1]} |")
    fmt = lambda w: ", ".join(f"{f}×{n}" for f, n in sorted(w.items())) or "—"
    L += ["", "## Per paper (Methods-answerable correct / slots)", "",
          "| Paper | Stratum | v0.6 | v0.5 | v0.6 wrong | v0.5 wrong |", "|---|---|---|---|---|---|"]
    for k, r in s["per_paper"].items():
        L.append(f"| {k} | {r['stratum']} | {r['v06'][0]}/{r['v06'][1]} | {r['v05'][0]}/{r['v05'][1]} | "
                 f"{fmt(r['v06_wrong'])} | {fmt(r['v05_wrong'])} |")
    return "\n".join(L) + "\n"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--v06", type=Path, nargs="+", required=True, help="v0.6 results dir, then its retry dirs")
    ap.add_argument("--v05", type=Path, nargs="+", required=True, help="v0.5 results dir, then its retry dirs")
    ap.add_argument("--set", choices=("holdout2", "discovery2"), default="holdout2")
    ap.add_argument("--out", type=Path, default=None, help="output directory (default results/<set>_score)")
    ap.add_argument("--no-glmm", action="store_true", help="skip the R model (dry runs only)")
    args = ap.parse_args(argv)
    for d in args.v06 + args.v05:
        if not (d / "run_config.json").is_file():
            raise SystemExit(f"not a results directory (no run_config.json): {d}")
    out = args.out or ROOT / "results" / f"{args.set}_score"
    s = score(args.v06, args.v05, set_name=args.set, out=out, run_glmm=not args.no_glmm)
    (out / "score.json").write_text(json.dumps(s, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "score.md").write_text(report(s), encoding="utf-8")
    p = s["primary"]
    print(f"v0.6 {p['v06_correct']}/{p['n']} = {_pct(p['v06_accuracy'])} (CI {_ci(p['ci95'])}); "
          f"v0.5 {_pct(s['difference']['v05_accuracy'])}; decision: {s['decision']['outcome']} -> {out / 'score.md'}")


if __name__ == "__main__":
    main()
