"""Per-label release (v0.6 gate, owner approved 2026-12-16; docs/changelog_v06.md §G).

The v0.5 gate (`gate.py`) gives one verdict per audit run. With each label about 90% right, all labels
of a run are rarely right together, so a whole-run gate cannot reach useful precision. This module
decides each label on its own, from several independent runs of the same paper:

1. A label is `auto_released` only if every expected run produced it and all runs agree.
2. `leakage_concern` is always `needs_review` (stable leakage labels were right only about half the time).
3. The judge's quote checks do not decide release (they did not change precision on discovery2 and halved
   coverage); they are attached to the label they concern, as notes for the reviewer.

Nothing here changes a label. A label needing review is still shown, with the reason and every run's answer.
`gate.py` is unchanged, so frozen v0.4/v0.5 results keep their registered gate.
"""
from __future__ import annotations

import json
from collections import Counter
from typing import Any, Iterable, Sequence

from pydantic import BaseModel, ConfigDict

from .gold_tools import LABEL_FIELDS

RELEASE_FIELDS = LABEL_FIELDS + ("threshold_decision_basis",)
ALWAYS_REVIEW = frozenset({"leakage_concern"})
DEFAULT_RUNS = 3

# Judge claims name an evidence field; these are the labels each one supports.
ISSUE_FIELD_LABELS: dict[str, tuple[str, ...]] = {
    "internal_method": ("validation_type", "internal_validation_status"),
    "external_validation": ("validation_type", "external_validation_status", "external_data_independence",
                            "external_independence_scope"),
    "development_tuning": ("development_tuning_status",),
    "threshold_selection": ("threshold_selection_status", "threshold_selection_data_source", "threshold_role",
                            "threshold_decision_basis"),
    "leakage_concern": ("leakage_concern",),
}

AUTO, REVIEW = "auto_released", "needs_review"


class LabelRelease(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: str
    status: str                    # auto_released | needs_review
    label: Any                     # the agreed label; the majority label (tentative) if not agreed; None if no majority
    run_labels: list[Any]          # one entry per expected run; None where a run gave no output
    reasons: list[str]             # why it needs review; empty when released
    judge_notes: list[dict[str, Any]]   # judge issues about this label, from any run (information only)


def _key(value: Any) -> str:
    return json.dumps(value, sort_keys=True)


def labels_for_issue(issue_field: str | None) -> tuple[str, ...]:
    """The labels a judge issue concerns. An issue that names no field (e.g. no claims at all) concerns none."""
    if not issue_field:
        return ()
    return ISSUE_FIELD_LABELS.get(issue_field, (issue_field,) if issue_field in RELEASE_FIELDS else ())


def release_labels(audits: Sequence[dict | None], *, gate_issues: Sequence[Iterable[dict]] | None = None,
                   fields: Sequence[str] = RELEASE_FIELDS, runs: int = DEFAULT_RUNS,
                   always_review: frozenset[str] = ALWAYS_REVIEW) -> dict[str, LabelRelease]:
    """Decide each label from `runs` audits of one paper (an audit is a dict; None = the run gave no output).

    `gate_issues`, if given, holds each run's `evidence_quality_gate.issues`, attached as judge notes.
    """
    if len(audits) != runs:
        raise ValueError(f"expected {runs} runs, got {len(audits)}")
    notes: dict[str, list[dict]] = {f: [] for f in fields}
    for i, issues in enumerate(gate_issues or []):
        for issue in issues or []:
            for f in labels_for_issue(issue.get("field")):
                if f in notes:
                    notes[f].append({"run": i + 1, **issue})

    out: dict[str, LabelRelease] = {}
    for f in fields:
        values = [a.get(f) if a is not None else None for a in audits]
        present = [v for a, v in zip(audits, values) if a is not None]
        counts = Counter(_key(v) for v in present)
        top, top_n = counts.most_common(1)[0] if counts else (None, 0)
        agreed = len(present) == runs and len(counts) == 1
        label = json.loads(top) if top is not None and top_n * 2 > runs else None

        reasons = []
        if len(present) < runs:
            reasons.append(f"only {len(present)} of {runs} runs gave an answer")
        if len(counts) > 1:
            reasons.append(f"runs disagree ({', '.join(f'{n}x {json.loads(k)}' for k, n in counts.most_common())})")
        if f in always_review:
            reasons.append("always reviewed: leakage labels are often wrong even when runs agree")
        status = AUTO if agreed and f not in always_review else REVIEW
        out[f] = LabelRelease(field=f, status=status, label=label, run_labels=values,
                              reasons=[] if status == AUTO else reasons, judge_notes=notes[f])
    return out


def release_from_results(results: Sequence[dict | None], **kw) -> dict[str, LabelRelease]:
    """Same, from saved run files (each with `audit` and `evidence_quality_gate`)."""
    audits = [(r or {}).get("audit") if r else None for r in results]
    issues = [((r or {}).get("evidence_quality_gate") or {}).get("issues") or [] for r in results]
    return release_labels(audits, gate_issues=issues, **kw)


def summary(decisions: dict[str, LabelRelease]) -> dict[str, Any]:
    released = [f for f, d in decisions.items() if d.status == AUTO]
    return {"labels": len(decisions), "auto_released": len(released),
            "needs_review": [f for f, d in decisions.items() if d.status == REVIEW]}


# --- scoring against gold (development sets; the holdout2 amendment registers the same metric) -------------

def score_release(runs: dict[str, list[dict | None]], gold: dict[str, dict], *,
                  fields: Sequence[str] = LABEL_FIELDS, methods_only: bool = True) -> dict[str, Any]:
    """Per-label release precision and coverage. One slot per paper and label (not per run).

    precision = released labels equal to gold / released labels; coverage = released / all slots.
    Methods-answerable labels only by default (gold `label_evidence_location`), as in the registered scoring.
    """
    slots = released = correct = 0
    by_field: dict[str, list[int]] = {f: [0, 0, 0] for f in fields}      # slots, released, correct
    for k, results in runs.items():
        loc = gold[k].get("label_evidence_location") or {}
        use = [f for f in fields if not methods_only or loc.get(f, "methods") == "methods"]
        decisions = release_from_results(results, fields=use, runs=len(results))
        for f in use:
            d = decisions[f]
            rel = d.status == AUTO
            ok = rel and d.label == gold[k]["labels"][f]
            slots += 1; released += rel; correct += ok
            by_field[f][0] += 1; by_field[f][1] += rel; by_field[f][2] += ok
    rate = lambda a, b: a / b if b else None
    return {"slots": slots, "released": released, "released_correct": correct,
            "precision": rate(correct, released), "coverage": rate(released, slots),
            "by_field": {f: {"slots": s, "released": r, "released_correct": c} for f, (s, r, c) in by_field.items()}}


def main(argv=None) -> None:
    """study-audit-release-score --set discovery2 --version 0.5 results/discovery2_v05/<label> [more dirs]"""
    import argparse
    from pathlib import Path
    from . import gold_tools
    from .holdout_score import load_runs
    from .pilot_run import load_gold
    ap = argparse.ArgumentParser(description="Per-label release precision and coverage on a development set.")
    ap.add_argument("dirs", type=Path, nargs="+")
    ap.add_argument("--set", required=True, choices=[s for s in gold_tools.SETS if s not in gold_tools.HOLDOUT_SETS]
                    + ["holdout"])                         # round-1 holdout is development data now; holdout2 is refused
    ap.add_argument("--version", default="0.5")
    ap.add_argument("--all-fields", action="store_true", help="include labels whose gold evidence is outside Methods")
    args = ap.parse_args(argv)
    gold = load_gold(gold_tools.gold_dir(args.set, args.version))
    papers = [k for k in gold if any((d / f"{k}_run1.json").exists() for d in args.dirs)]
    s = score_release(load_runs(args.dirs, papers), gold, methods_only=not args.all_fields)
    pct = lambda x: "—" if x is None else f"{100 * x:.1f}%"
    print(f"{args.set}: {len(papers)} papers · released {s['released']}/{s['slots']} labels "
          f"(coverage {pct(s['coverage'])}) · correct {s['released_correct']}/{s['released']} (precision {pct(s['precision'])})")
    for f, v in s["by_field"].items():
        print(f"  {f}: released {v['released']}/{v['slots']}, correct {v['released_correct']}")


if __name__ == "__main__":
    main()
