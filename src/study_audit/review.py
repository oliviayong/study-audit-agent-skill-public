"""Two-AI gold review: a blind packet for a second annotator, and a disagreement report.

    study-audit-review packet  --set discovery --out ~/Desktop/learnwise/gold_review_packet
    study-audit-review compare --set discovery --other-dir ~/Desktop/learnwise/gold_review_packet/gemini_output
    study-audit-review packet  --set holdout --out ~/Desktop/learnwise/holdout_review_packet [--papers k1,k2]

Packet rules by set:
- discovery: unchanged since the 2026-12-03 review (rubric v0.4 text, v0.4 threshold-free wording, D1 added
  inline), so that review stays reproducible.
- discovery2 (round 2 development): the same packet as holdout, frozen v0.5 rubric: the launched version is the
  starting point for v0.6.
- holdout2: the frozen v0.6 rubric and schema (v0.6 frozen 2026-12-17).
- holdout: the FROZEN v0.5 rubric and the v0.5 facts schema exactly as the audited model gets them, so both
  annotators and the model apply one rulebook (docs/holdout_preregistration.md §4).

Protocol (docs/annotation_guideline_v04.md §7):
- Annotator A (Claude) writes the gold facts in gold/discovery_v05/ (v0.4 gold is the same facts without
  argmax analyses, `schema_v5._as_v4`).
- Annotator B (a different model family, e.g. Gemini) gets ONLY the packet: the rules, the output format
  and the paper. The packet never contains gold, notes or model output (test).
- Both sets of facts go through the same validation and the same label derivation. Labels that differ
  are listed with both sides' evidence; the owner decides each one.
Neither annotator is the audited model.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from .audit import ROOT
from .gold_tools import INPUTS, LABEL_FIELDS, check_record, gold_dir, papers_in
from .schema_v4 import AuditFactsV4, derive_audit as derive_v4
from .schema_v5 import AuditFactsV5, _as_v4, derive_audit as derive_v5
from .schema_v6 import AuditFactsV6

FIELDS = LABEL_FIELDS + ("threshold_decision_basis",)
LOCATION_GROUPS = {
    "validation": LABEL_FIELDS[:6],
    "threshold": ("threshold_selection_status", "threshold_selection_data_source", "threshold_role",
                  "threshold_decision_basis"),
    "leakage": ("leakage_concern",),
}
RUBRIC = ROOT / "references" / "audit-rubric-v04.md"          # discovery packet (historical)
RUBRIC_V05 = ROOT / "references" / "audit-rubric-v05.md"      # holdout packet (frozen)
RUBRIC_V06 = ROOT / "references" / "audit-rubric-v06.md"      # holdout2 packet (frozen 2026-12-17)

FIELD_ZH = {
    "validation_type": "验证方式（内部/外部/两者）",
    "development_tuning_status": "是否报告了开发阶段调参",
    "internal_validation_status": "是否有内部验证",
    "external_validation_status": "是否有外部验证",
    "external_data_independence": "外部数据是否独立",
    "external_independence_scope": "外部独立性的层级",
    "threshold_selection_status": "阈值选择是否报告",
    "threshold_selection_data_source": "阈值在哪部分数据上选的",
    "threshold_role": "阈值的用途",
    "leakage_concern": "数据泄露风险",
    "threshold_decision_basis": "模型如何做出判定（阈值/多分类取最大/无阈值指标）",
}

INSTRUCTIONS = """\
# Gold annotation task: one biomedical machine-learning paper

You are an expert reviewer of clinical machine-learning methodology. Read the paper below and record
the FACTS that the rubric asks for, as one JSON object. Labels are NOT annotated: a program derives them
from your facts. You work independently: you will not see anyone else's answer.

## Rules
1. **This paper only.** Use only the text below. No outside knowledge (not the dataset's public
   documentation, not other papers, not a published critique of this paper).
2. **Whole paper.** Read Methods first, then use other sections where Methods are silent. Sections
   marked `[METHODS]` are the Methods. Record where the decisive evidence for each group of labels is
   (`evidence_location`, below).
3. **Quotes are verbatim.** Copy the shortest full sentence that establishes the fact, exactly as
   written (keep citations like [12], keep typos). Never join two sentences or paraphrase. A program
   checks every quote from a `[METHODS]` section character by character.
4. **Section names in quotes:** `Methods > <subsection title>` for `[METHODS]` text,
   `Main text > <section title>` for other body sections, `Supplement > <title>` for supplement sections.
5. **Not stated means null / unstated.** Do not infer facts from tables or numbers. Do not guess.
{rule6}
7. Set `"audit_schema_version": "{facts_version}"` and `"source_scope": "full_text_methods"`.

## Output
Return ONLY one JSON object (no prose before or after), in this shape:

```json
{
  "paper_key": "<the paper key given below>",
  "evidence_location": {"validation": "methods", "threshold": "methods", "leakage": "methods"},
  "facts": { ... an object that follows the JSON schema below ... },
  "notes": "Your hard decisions, the alternatives you rejected and why, anything the rubric does not cover."
}
```

`evidence_location` values: `methods`, `main_text` or `supplement`, i.e. where the DECISIVE evidence
for that group is. `validation` covers the cohorts and validation labels, `threshold` the threshold
analyses, `leakage` the leakage judgment.

## Facts JSON schema

```json
{schema}
```

## Example of the facts shape (an invented paper, for format only)

```json
{example}
```

## {rubric_title}

{rubric}

---

# Paper key: {paper_key}
# Title: {title}

{paper}
"""

# Rule 6 as the discovery packet had it (kept verbatim so that review stays reproducible).
RULE6_DISCOVERY = """6. Use the rubric below for every definition. One addition to it, for multiclass models (v0.5 D1):
   every entry in `threshold_analyses` has `kind`:
   - `selected_threshold`: a cut-off on a score or probability was chosen (whether or not the paper
     says how). Binary tasks are always this kind.
   - `argmax`: the prediction is the most probable of MORE THAN TWO classes (or top-k), and no cut-off
     was chosen anywhere. A multiclass task reported with accuracy / sensitivity / F1 / a confusion
     matrix and no cut-off is `argmax`. An `argmax` entry has `criterion_quote: null`,
     `selection_data: "unstated"`, `selection_data_quote: null`, `stated_purpose: "unstated"`,
     `stated_purpose_quote: null`."""
RULE6_HOLDOUT = ("6. Use the rubric below (v0.5, frozen) for every definition, including `kind` for each threshold "
                 "analysis (D1), the threshold-free metrics (D4) and segmentation default output (D5).")

RULE6_HOLDOUT2 = ("6. Use the rubric below (v0.6, frozen) for every definition, including `kind` for each threshold "
                  "analysis, the leakage levels L1-L4 and the rules V, T, E, C, S and N1. "
                  "Set `audit_schema_version` to \"0.6\".")

EXAMPLE = {
    "paper_id": "PMID:1", "audit_schema_version": "0.5", "source_scope": "full_text_methods",
    "no_model_performance_evaluation": False,
    "cohorts": [
        {"name": "training set", "role": "training", "source_relation": None, "separation_level": None,
         "evidence": [{"section": "Methods > Data", "quote": "Images from 2010 to 2016 formed the training set."}]},
        {"name": "test set", "role": "final_performance_evaluation", "source_relation": "same_source_as_development",
         "separation_level": "patient_level",
         "evidence": [{"section": "Methods > Data", "quote": "A held-out test set of 300 patients was not used for training."}]},
    ],
    "development_tuning_quote": None, "development_tuning_method": None, "external_not_performed_quote": None,
    "evaluation_is_threshold_free": False,
    "threshold_analyses": [{
        "kind": "argmax", "analysis": "4-class top-1 accuracy", "supports_primary_results": True,
        "criterion_quote": None, "selection_data": "unstated", "selection_data_quote": None,
        "stated_purpose": "unstated", "stated_purpose_quote": None,
        "evidence": [{"section": "Methods > Evaluation", "quote": "We report the accuracy of the four-class prediction."}]}],
    "leakage_concern": "no_concern_identified", "leakage_procedure_summary": None, "leakage_quotes": [],
    "leakage_reporting_gaps": ["The data used to fit the normalization are not stated."],
    "leakage_uncertainties": "-", "external_independence_limitations": "-",
    "assessment_note": "Invented example.",
}


def packet_schema() -> dict[str, Any]:
    """v0.5 facts schema with the v0.4 threshold-free definition (D4 wording is still under review)."""
    schema = AuditFactsV5.model_json_schema()
    schema["properties"]["evaluation_is_threshold_free"]["description"] = (
        AuditFactsV4.model_json_schema()["properties"]["evaluation_is_threshold_free"]["description"])
    return schema


def build_packet(paper: dict[str, str], full_text: str, set_name: str = "discovery") -> str:
    if set_name == "holdout2":                        # v0.6 frozen 2026-12-17 (prereg Amendment 1)
        rule6, title = RULE6_HOLDOUT2, "Rubric v0.6, frozen (the definitions to apply)"
        schema, rubric, version = AuditFactsV6.model_json_schema(), RUBRIC_V06, "0.6"
    elif set_name in ("holdout", "discovery2"):
        rule6, title = RULE6_HOLDOUT, "Rubric v0.5, frozen (the definitions to apply)"
        schema, rubric, version = AuditFactsV5.model_json_schema(), RUBRIC_V05, "0.5"
    else:
        rule6, title = RULE6_DISCOVERY, "Rubric v0.4 (the definitions to apply)"
        schema, rubric, version = packet_schema(), RUBRIC, "0.5"
    return (INSTRUCTIONS
            .replace("{rule6}", rule6)
            .replace("{facts_version}", version)
            .replace("{rubric_title}", title)
            .replace("{schema}", json.dumps(schema, indent=1))
            .replace("{example}", json.dumps({**EXAMPLE, "audit_schema_version": version}, indent=1))
            .replace("{rubric}", rubric.read_text(encoding="utf-8"))
            .replace("{paper_key}", paper["paper_key"])
            .replace("{title}", paper["title"])
            .replace("{paper}", full_text))


README_ZH = """\
# Gold 复核材料包（给 Gemini 用）

每篇论文一个文件，在 `papers/` 里，文件里已经包含了全部规则、输出格式和论文全文。

## 步骤（每篇论文一次，共 {n} 篇）

1. 在 Gemini 里**新开一个对话**（每篇都新开，避免前一篇影响后一篇）。
2. 把 `papers/<论文>.md` 整个文件上传，或复制全部内容粘贴进去，发送。
3. Gemini 会回一个 JSON。把它**原样**保存为 `gemini_output/<论文>.json`
   （文件名和 `papers/` 里的一样，只是扩展名改成 .json）。
   带不带 ```json 包裹都可以，程序会自动去掉。
4. 全部做完后告诉我，我运行对比程序。

## 注意

- **不要把 Claude 的草稿或任何结果给 Gemini 看。** 两边必须各自独立判断。
- 如果 Gemini 的回复被截断（JSON 不完整），在同一对话里说 "continue" 或 "please output the complete JSON again"。
- 对比程序如果发现 Gemini 的引文不是逐字照抄，会列出来。到时把错误信息贴回同一个对话，让它修正即可。

## 论文列表

{papers}
"""


def write_packet(set_name: str, out: Path, *, fetch=None, only: list[str] | None = None) -> list[Path]:
    from .candidates import extract_full_text, fetch_jats
    fetch = fetch or fetch_jats
    (out / "papers").mkdir(parents=True, exist_ok=True)
    (out / "gemini_output").mkdir(exist_ok=True)
    written = []
    papers = [p for p in papers_in(set_name) if only is None or p["paper_key"] in only]
    if only is not None and len(papers) != len(set(only)):
        raise SystemExit(f"not in the {set_name} set: {sorted(set(only) - {p['paper_key'] for p in papers})}")
    for p in papers:
        path = out / "papers" / f"{p['paper_key']}.md"
        path.write_text(build_packet(p, extract_full_text(fetch(p["pmcid"])), set_name), encoding="utf-8")
        written.append(path)
    listing = "\n".join(f"- `{p['paper_key']}` — {p['title']}" for p in papers)
    (out / "README_中文.md").write_text(README_ZH.replace("{n}", str(len(papers))).replace("{papers}", listing),
                                        encoding="utf-8")
    return written


# --- compare ----------------------------------------------------------------------------------

# A web chat app may render a URL inside a quote as a Markdown link, "[url](url)". Only that exact form,
# where the link text IS the URL, is turned back into the URL: the quote's words are never changed, so a
# quote that does not match the paper still fails the verbatim check.
_AUTOLINK = re.compile(r"\[(https?://[^\]\s]+)\]\(\1\)")


def unwrap_autolinks(obj: Any) -> Any:
    """Undo Markdown autolinks in every `quote` string of an annotator reply."""
    if isinstance(obj, dict):
        return {k: (_AUTOLINK.sub(r"\1", v) if k == "quote" and isinstance(v, str) else unwrap_autolinks(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [unwrap_autolinks(v) for v in obj]
    return obj


def parse_other(text: str) -> dict[str, Any]:
    """The annotator's reply: a JSON object, possibly wrapped in a ```json fence or surrounded by prose."""
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    body = fenced.group(1) if fenced else text[text.find("{"): text.rfind("}") + 1]
    return unwrap_autolinks(json.loads(body))


def other_record(base: dict[str, Any], reply: dict[str, Any], name: str) -> dict[str, Any]:
    """The reply in gold-record form, so it goes through the same `check_record` as the gold."""
    groups = reply.get("evidence_location") or {}
    location = {f: groups.get(g, "methods") for g, fields in LOCATION_GROUPS.items() for f in fields}
    return {**{k: v for k, v in base.items() if k not in ("facts", "annotation", "label_evidence_location")},
            "rubric_version": base.get("rubric_version", "0.5"),
            "annotation": {"status": "draft", "annotators": [name], "written_before_model_output": True,
                           "notes": reply.get("notes", "")},
            "label_evidence_location": location, "facts": reply.get("facts")}


def labels_of(facts_v5: dict[str, Any]) -> dict[str, str]:
    """All 11 labels from v0.5 facts: the 10 v0.4 labels (argmax analyses dropped) plus the decision basis.
    v0.6 facts are v0.5 facts with another version tag and the same label code, so they are read the same way."""
    if facts_v5.get("audit_schema_version") == "0.6":
        facts_v5 = {**facts_v5, "audit_schema_version": "0.5"}
    f5 = AuditFactsV5.model_validate(facts_v5)
    v4 = derive_v4(_as_v4(f5)).model_dump(mode="json")
    v5 = derive_v5(f5).model_dump(mode="json")
    return {**{f: v4[f] for f in LABEL_FIELDS}, "threshold_decision_basis": v5["threshold_decision_basis"]}


def _evidence_for(field: str, facts: dict[str, Any] | None) -> str:
    if not facts:
        return "_(no facts)_"
    out = []
    if field in LOCATION_GROUPS["validation"]:
        for c in facts.get("cohorts", []):
            out.append(f"- cohort **{c['name']}**: role `{c['role']}`, source `{c.get('source_relation')}`, "
                       f"separation `{c.get('separation_level')}`; " +
                       " / ".join(f"“{q['quote']}”" for q in c.get("evidence", [])[:2]))
        if field == "development_tuning_status" and facts.get("development_tuning_quote"):
            out.append(f"- tuning quote: “{facts['development_tuning_quote']['quote']}”")
    elif field in LOCATION_GROUPS["threshold"]:
        out.append(f"- evaluation_is_threshold_free: `{facts.get('evaluation_is_threshold_free')}`")
        for a in facts.get("threshold_analyses", []):
            crit = (a.get("criterion_quote") or {}).get("quote")
            out.append(f"- analysis **{a['analysis']}**: kind `{a.get('kind')}`, primary `{a['supports_primary_results']}`, "
                       f"selection_data `{a['selection_data']}`, purpose `{a['stated_purpose']}`"
                       + (f"; criterion “{crit}”" if crit else ""))
    else:
        out.append(f"- procedure: {facts.get('leakage_procedure_summary')}")
        out += [f"- quote: “{q['quote']}”" for q in facts.get("leakage_quotes", [])[:3]]
        out += [f"- reporting gap: {g}" for g in facts.get("leakage_reporting_gaps", [])[:3]]
    return "\n".join(out) or "_(nothing recorded)_"


def compare(set_name: str, other_dir: Path, name: str, *, inputs: Path = INPUTS) -> dict[str, Any]:
    rows: dict[str, Any] = {}
    for p in papers_in(set_name):
        key = p["paper_key"]
        gold_path = gold_dir(set_name, "0.5") / f"{key}.json"
        reply_path = other_dir / f"{key}.json"
        row: dict[str, Any] = {"title": p["title"]}
        rows[key] = row
        if not gold_path.exists() or json.loads(gold_path.read_text(encoding="utf-8")).get("facts") is None:
            row["status"] = "claude_gold_missing"
            continue
        gold = json.loads(gold_path.read_text(encoding="utf-8"))
        if not reply_path.exists():
            row["status"] = "other_missing"
            continue
        try:
            reply = parse_other(reply_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, ValueError) as exc:
            row.update(status="other_unparseable", errors=[str(exc)])
            continue
        methods = inputs / f"{key}_methods.txt"
        methods_text = methods.read_text(encoding="utf-8") if methods.exists() else None
        rec = other_record(gold, reply, name)
        chk = check_record(rec, methods_text=methods_text)
        if chk["errors"]:
            row.update(status="other_invalid", errors=chk["errors"])
            continue
        mine, theirs = labels_of(gold["facts"]), labels_of(rec["facts"])
        loc_mine, loc_theirs = gold["label_evidence_location"], rec["label_evidence_location"]
        diffs = [f for f in FIELDS if mine[f] != theirs[f]]
        row.update(status="compared", agree=len(FIELDS) - len(diffs), total=len(FIELDS),
                   disagreements=[{"field": f, "claude": mine[f], name: theirs[f],
                                   "claude_location": loc_mine.get(f), f"{name}_location": loc_theirs.get(f),
                                   "claude_evidence": _evidence_for(f, gold["facts"]),
                                   f"{name}_evidence": _evidence_for(f, rec["facts"])} for f in diffs],
                   location_diffs=[f for f in FIELDS if loc_mine.get(f) != loc_theirs.get(f)],
                   claude_notes=gold["annotation"].get("notes", ""), other_notes=reply.get("notes", ""),
                   warnings=chk["warnings"])
    done = [r for r in rows.values() if r.get("status") == "compared"]
    return {"set": set_name, "other": name, "papers": rows,
            "fields_agree": sum(r["agree"] for r in done), "fields_total": sum(r["total"] for r in done),
            "papers_compared": len(done)}


def render_report(rep: dict[str, Any]) -> str:
    name = rep["other"]
    lines = [f"# Gold 复核：Claude vs {name}（{rep['set']}）", "",
             f"已对比 {rep['papers_compared']} 篇；字段一致 {rep['fields_agree']}/{rep['fields_total']}。", "",
             "| 论文 | 状态 | 一致 | 不一致字段 |", "|---|---|---|---|"]
    for key, r in rep["papers"].items():
        if r["status"] == "compared":
            lines.append(f"| `{key}` | 已对比 | {r['agree']}/{r['total']} | "
                         f"{', '.join(d['field'] for d in r['disagreements']) or '—'} |")
        else:
            lines.append(f"| `{key}` | {r['status']} | | |")
    for key, r in rep["papers"].items():
        if r["status"] in ("other_invalid", "other_unparseable"):
            lines += ["", f"## `{key}`：{name} 的回复需要修正", "", "把下面的错误贴回同一个 Gemini 对话，让它修正后重新输出完整 JSON：", "", "```"]
            lines += r["errors"] + ["```"]
        if r["status"] != "compared" or not r["disagreements"]:
            continue
        lines += ["", f"## `{key}` — {r['title']}", ""]
        for i, d in enumerate(r["disagreements"], 1):
            lines += [f"### 分歧 {i}：{FIELD_ZH[d['field']]}（`{d['field']}`）", "",
                      f"| | Claude | {name} |", "|---|---|---|",
                      f"| 标签 | `{d['claude']}` | `{d[name]}` |",
                      f"| 关键证据位置 | {d['claude_location']} | {d[name + '_location']} |", "",
                      "**Claude 的依据**", "", d["claude_evidence"], "",
                      f"**{name} 的依据**", "", d[name + "_evidence"], "",
                      "**你的决定**：☐ Claude　☐ " + name + "　☐ 都不对 / 需要讨论", ""]
        lines += ["**Claude 的备注**", "", r["claude_notes"] or "—", "",
                  f"**{name} 的备注**", "", r["other_notes"] or "—", ""]
    return "\n".join(lines) + "\n"


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("packet", help="write the blind annotation packet (fetches full text from PMC)")
    p.add_argument("--set", choices=["discovery", "holdout", "discovery2"], required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--papers", help="comma-separated paper keys (default: the whole set), for batches")
    c = sub.add_parser("compare", help="compare a second annotator's replies with the gold")
    c.add_argument("--set", choices=["discovery", "holdout", "discovery2"], required=True)
    c.add_argument("--other-dir", type=Path, required=True)
    c.add_argument("--name", default="gemini")
    c.add_argument("--report", type=Path, help="markdown report path (default: <other-dir>/../disagreements.md)")
    args = parser.parse_args(argv)
    if args.command == "packet":
        if (ROOT in args.out.resolve().parents) or args.out.resolve() == ROOT:
            raise SystemExit("write the packet outside the repository: it contains full paper text")
        written = write_packet(args.set, args.out, only=args.papers.split(",") if args.papers else None)
        print(f"{len(written)} packets -> {args.out / 'papers'}; replies go to {args.out / 'gemini_output'}")
        return
    rep = compare(args.set, args.other_dir, args.name)
    report = args.report or args.other_dir.parent / "disagreements.md"
    report.write_text(render_report(rep), encoding="utf-8")
    (report.with_suffix(".json")).write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"compared {rep['papers_compared']} papers · fields agree {rep['fields_agree']}/{rep['fields_total']} -> {report}")
    for key, r in rep["papers"].items():
        if r["status"] != "compared":
            print(f"  {key}: {r['status']}")


if __name__ == "__main__":
    main()
