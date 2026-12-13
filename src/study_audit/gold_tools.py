"""Gold records for the post-freeze discovery and holdout sets.

    study-audit-gold template --set holdout     # one draft gold file per assigned paper (never overwrites)
    study-audit-gold check --set holdout        # validate every gold file; exit 1 on any error
    study-audit-gold check --set holdout --require-final   # also require annotation_status 'final'

A gold file holds FACTS (`AuditFactsV4`, or `AuditFactsV5` for v0.5 development gold); labels are derived by the version's `derive_audit`, exactly
as for the pipeline. `check` enforces what the annotation guideline (docs/annotation_guideline_v04.md)
requires and what a reviewer cannot see at a glance:

- the facts validate against the frozen v0.4 schema (the same validators the model output must pass);
- every quote is a verbatim substring of the paper's Methods file (whitespace-normalized), unless the
  record says quotes are not redistributable (then quotes are paraphrases and are only listed);
- every label field has an evidence location (`methods`, `supplement`, `main_text`);
- provenance is recorded: who annotated, and whether the facts were written before any model output
  for this paper was seen. Holdout gold must be written before (`written_before_model_output: true`).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .audit import ROOT
from .audit import FACT_VERSIONS

LABEL_FIELDS = (
    "validation_type", "development_tuning_status", "internal_validation_status",
    "external_validation_status", "external_data_independence", "external_independence_scope",
    "threshold_selection_status", "threshold_selection_data_source", "threshold_role", "leakage_concern",
)
SETS = ("discovery", "holdout")
# Frozen rubrics the holdout is scored with: v0.5 primary, v0.4 comparison (docs/holdout_preregistration.md §3-4).
HOLDOUT_GOLD_VERSIONS = ("0.4", "0.5")
VERSION_FIELDS = {"0.4": LABEL_FIELDS, "0.5": LABEL_FIELDS + ("threshold_decision_basis",)}


def label_fields(version: str) -> tuple[str, ...]:
    return VERSION_FIELDS[version]
ASSIGNMENT_CSV = ROOT / "selection" / "assignment.csv"
INPUTS = ROOT / "inputs"
LOCATIONS = {"methods", "supplement", "main_text"}
STATUSES = {"draft", "reviewed", "final"}


def gold_dir(set_name: str, version: str = "0.4") -> Path:
    return ROOT / "gold" / f"{set_name}_v{version.replace('.', '')}"


def read_assignment(path: Path = ASSIGNMENT_CSV) -> list[dict[str, str]]:
    if not path.exists():
        raise SystemExit(f"{path} not found: run `study-audit-candidates assign` first")
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def papers_in(set_name: str, assignment: list[dict[str, str]] | None = None) -> list[dict[str, str]]:
    return [r for r in (assignment if assignment is not None else read_assignment()) if r["set"] == set_name]


# --- template ---------------------------------------------------------------------------------

def template_record(paper: dict[str, str], version: str = "0.4") -> dict[str, Any]:
    """A draft gold record: metadata filled from the assignment, facts left for the annotator."""
    licence = (paper.get("license") or "").lower()
    return {
        "paper_key": paper["paper_key"],
        "rubric_version": version,
        "split": paper["set"],
        "stratum": paper["stratum"],
        "pmid": paper["pmid"],
        "pmcid": paper["pmcid"],
        "title": paper["title"],
        "source": {
            "url": f"https://pmc.ncbi.nlm.nih.gov/articles/{paper['pmcid']}/",
            "license": paper.get("license") or "unknown",
            "quotes_redistributable": licence.startswith("cc by"),
        },
        "annotation": {
            "status": "draft",
            "annotators": [],
            "written_before_model_output": paper["set"] == "holdout",
            "notes": "",
        },
        "label_evidence_location": {f: "methods" for f in label_fields(version)},
        "facts": None,
    }


def write_templates(set_name: str, *, out_dir: Path | None = None, version: str = "0.4",
                    assignment: list[dict[str, str]] | None = None) -> list[Path]:
    out_dir = out_dir or gold_dir(set_name, version)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for paper in papers_in(set_name, assignment):
        path = out_dir / f"{paper['paper_key']}.json"
        if path.exists():
            continue                                   # never overwrite annotation work
        path.write_text(json.dumps(template_record(paper, version), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(path)
    return written


# --- check ------------------------------------------------------------------------------------

def _norm(text: str) -> str:
    text = text.replace(" ", " ").replace(" ", " ").replace("‐", "-").replace("‑", "-")
    return re.sub(r"\s+", " ", text).strip()


def check_record(rec: dict[str, Any], *, methods_text: str | None, require_final: bool = False) -> dict[str, Any]:
    """Return {'errors': [...], 'warnings': [...], 'labels': {...} | None, 'quotes': n}."""
    errors: list[str] = []
    warnings: list[str] = []
    ann = rec.get("annotation") or {}
    status = ann.get("status")
    if status not in STATUSES:
        errors.append(f"annotation.status must be one of {sorted(STATUSES)}, got {status!r}")
    if require_final and status != "final":
        errors.append(f"annotation.status is {status!r}, not 'final'")
    if status in ("reviewed", "final") and not ann.get("annotators"):
        errors.append("annotation.annotators is empty")
    if rec.get("split") == "holdout" and ann.get("written_before_model_output") is not True:
        errors.append("holdout gold must be written before any model output is seen (written_before_model_output: true)")
    version = str(rec.get("rubric_version", "0.4"))
    if version not in FACT_VERSIONS:
        errors.append(f"rubric_version must be one of {sorted(FACT_VERSIONS)}, got {version!r}")
        return {"errors": errors, "warnings": warnings, "labels": None, "quotes": 0}
    fields = label_fields(version)
    loc = rec.get("label_evidence_location") or {}
    missing = [f for f in fields if f not in loc]
    bad = {f: v for f, v in loc.items() if v not in LOCATIONS}
    if missing:
        errors.append(f"label_evidence_location missing {missing}")
    if bad:
        errors.append(f"label_evidence_location values must be in {sorted(LOCATIONS)}: {bad}")

    if rec.get("facts") is None:
        errors.append("facts not filled in yet")
        return {"errors": errors, "warnings": warnings, "labels": None, "quotes": 0}
    try:
        facts_model, derive = FACT_VERSIONS[version]
        facts = facts_model.model_validate(rec["facts"])
    except ValidationError as exc:
        errors.append(f"facts do not validate against v{version}: " + "; ".join(
            f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()))
        return {"errors": errors, "warnings": warnings, "labels": None, "quotes": 0}

    quotes = list(facts.all_quotes())
    if (rec.get("source") or {}).get("quotes_redistributable", True):
        if methods_text is None:
            errors.append("Methods file not found in inputs/; cannot verify quotes (run `study-audit-candidates fetch`)")
        else:
            hay = _norm(methods_text)
            for q in quotes:
                if _norm(q.quote) not in hay:
                    where = "methods" if q.section.lower().startswith("methods") else q.section
                    msg = f"quote not found verbatim in Methods [{q.section}]: {q.quote[:90]!r}"
                    # Quotes from other sections of the same paper (supplement/main text) cannot be checked here.
                    (errors if where == "methods" else warnings).append(msg)
    else:
        warnings.append(f"quotes are paraphrases (licence not redistributable); {len(quotes)} quotes not checked")

    derived = derive(facts).model_dump(mode="json")
    labels = {f: derived[f] for f in fields}
    outside = [f for f in fields if loc.get(f, "methods") != "methods"]
    if outside:
        warnings.append(f"decisive evidence outside Methods for {outside}: scored separately as not Methods-answerable")
    return {"errors": errors, "warnings": warnings, "labels": labels, "quotes": len(quotes)}


def check_set(set_name: str, *, directory: Path | None = None, inputs: Path = INPUTS, version: str = "0.4",
              require_final: bool = False, assignment: list[dict[str, str]] | None = None) -> dict[str, Any]:
    directory = directory or gold_dir(set_name, version)
    expected = {p["paper_key"] for p in papers_in(set_name, assignment)}
    found = {p.stem for p in directory.glob("*.json")} if directory.exists() else set()
    report: dict[str, Any] = {"set": set_name, "missing_files": sorted(expected - found),
                              "unexpected_files": sorted(found - expected), "papers": {}}
    for key in sorted(found & expected):
        rec = json.loads((directory / f"{key}.json").read_text(encoding="utf-8"))
        methods = inputs / f"{key}_methods.txt"
        report["papers"][key] = check_record(rec, methods_text=methods.read_text(encoding="utf-8") if methods.exists() else None,
                                             require_final=require_final)
    report["ok"] = (not report["missing_files"] and not report["unexpected_files"]
                    and all(not r["errors"] for r in report["papers"].values()))
    return report


def _print_report(rep: dict[str, Any]) -> None:
    for key, r in rep["papers"].items():
        mark = "OK " if not r["errors"] else "ERR"
        print(f"{mark} {key}: {r['quotes']} quotes" + (f" · leakage={r['labels']['leakage_concern']} · "
                                                      f"validation={r['labels']['validation_type']}" if r["labels"] else ""))
        for e in r["errors"]:
            print(f"     error: {e}")
        for w in r["warnings"]:
            print(f"     warning: {w}")
    if rep["missing_files"]:
        print(f"missing gold files: {rep['missing_files']} (run `study-audit-gold template --set {rep['set']}`)")
    if rep["unexpected_files"]:
        print(f"files not in the {rep['set']} assignment: {rep['unexpected_files']}")
    done = sum(not r["errors"] for r in rep["papers"].values())
    print(f"\n{rep['set']}: {done}/{len(rep['papers']) + len(rep['missing_files'])} gold records pass")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    t = sub.add_parser("template", help="write draft gold files for an assigned set (never overwrites)")
    t.add_argument("--set", choices=SETS, required=True)
    t.add_argument("--version", choices=sorted(VERSION_FIELDS), default="0.4")
    c = sub.add_parser("check", help="validate gold files for a set")
    c.add_argument("--set", choices=SETS, required=True)
    c.add_argument("--version", choices=sorted(VERSION_FIELDS), default="0.4")
    c.add_argument("--require-final", action="store_true", help="also require annotation.status == 'final'")
    args = parser.parse_args(argv)
    if args.set == "holdout" and args.version not in HOLDOUT_GOLD_VERSIONS:
        raise SystemExit(f"holdout gold must use a frozen rubric: {', '.join(HOLDOUT_GOLD_VERSIONS)} "
                         "(docs/holdout_preregistration.md §4)")
    if args.command == "template":
        written = write_templates(args.set, version=args.version)
        print(f"{len(written)} new draft gold files in {gold_dir(args.set, args.version)}")
        return
    rep = check_set(args.set, version=args.version, require_final=args.require_final)
    _print_report(rep)
    raise SystemExit(0 if rep["ok"] else 1)


if __name__ == "__main__":
    main()
