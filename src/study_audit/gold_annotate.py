"""Round-2 gold: three blind AI annotators by API, then one disagreement report for the owner.

    study-audit-gold-annotate packets --set discovery2                  # free: fetch full text, write packets
    study-audit-gold-annotate run --set discovery2 --papers k1,k2       # PAID trial: owner's go-ahead first
    study-audit-gold-annotate run --set discovery2                      # PAID: all papers, owner's go-ahead first
    study-audit-gold-annotate compare --set discovery2                  # Claude draft vs the three annotators

Protocol (docs/holdout2_preregistration.md §4; the same protocol is used for discovery2):
- Claude drafts the gold facts in gold/<set>_v05/ BEFORE reading any annotator reply.
- Each annotator gets one paper per call: the same blind packet as the holdout-1 review (`review.build_packet`:
  rules, frozen v0.5 rubric, facts schema, the paper). No gold, no notes, no model output, no other annotator.
- Annotators: the pinned `gold_model` of each provider in `api_screen.PROVIDERS` (no OpenAI model: the audited
  model is an OpenAI model).
- A reply goes through the same validation as gold (`gold_tools.check_record`). If it fails (bad JSON, a quote
  that is not verbatim), the errors go back once in the same conversation, as in the manual Gemini review.
- `compare` lists every field where the four sources do not all agree; the owner decides each one.

Packets and replies hold paper text: they stay in inputs/ (git-ignored). Call traces (tokens, latency, no text)
go to results/gold_annotate/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .api_screen import PROVIDERS, TokenBudget
from .audit import ROOT
from .gold_tools import INPUTS, check_record, gold_dir, papers_in, template_record
from .review import FIELDS, FIELD_ZH, _evidence_for, build_packet, labels_of, other_record, parse_other

SETS = ("discovery2", "holdout2")      # holdout2 opened by the v0.6 freeze (Amendment 1, 2026-12-17)
RUBRIC_VERSIONS = {"discovery2": "0.5", "holdout2": "0.6"}
WORK = INPUTS / "gold_r2"
TRACES = ROOT / "results" / "gold_annotate"
GOLD_TOKEN_BUDGET = 6_000_000          # per provider per command, input + output
MAX_OUTPUT_TOKENS = 32_000             # reasoning models think before the JSON
SYSTEM = "You are a careful methodology annotator. Follow the task exactly and return only the JSON object."

Call = Callable[[list[dict[str, str]]], tuple[str, dict]]


def work_dir(set_name: str) -> Path:
    return WORK / set_name


def _check_set(set_name: str) -> None:
    if set_name not in SETS:
        raise SystemExit(f"{set_name}: gold annotation by API is set up for {SETS} only "
                         "(holdout2 waits for the v0.6 freeze, docs/holdout2_preregistration.md §4)")


def write_packets(set_name: str, *, fetch=None, only: list[str] | None = None) -> list[Path]:
    from .candidates import extract_full_text, fetch_jats
    _check_set(set_name)
    fetch = fetch or fetch_jats
    out = work_dir(set_name) / "papers"
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for p in papers_in(set_name):
        if only is not None and p["paper_key"] not in only:
            continue
        path = out / f"{p['paper_key']}.md"
        if path.exists():
            continue
        path.write_text(build_packet(p, extract_full_text(fetch(p["pmcid"])), set_name), encoding="utf-8")
        written.append(path)
        time.sleep(0.4)                # NCBI: <= 3 requests per second without a key
    return written


def openai_compatible_chat(provider: str, model: str) -> Call:
    from openai import OpenAI
    spec = PROVIDERS[provider]
    client = OpenAI(api_key=os.environ[spec["key"]], base_url=spec["base_url"], timeout=900)

    def call(messages: list[dict[str, str]]) -> tuple[str, dict]:
        resp = client.chat.completions.create(model=model, max_tokens=MAX_OUTPUT_TOKENS,
                                              messages=[{"role": "system", "content": SYSTEM}, *messages])
        u = resp.usage
        return resp.choices[0].message.content or "", {"input_tokens": getattr(u, "prompt_tokens", 0) or 0,
                                                        "output_tokens": getattr(u, "completion_tokens", 0) or 0}
    return call


def validate_reply(paper: dict[str, str], text: str, provider: str, *, inputs: Path = INPUTS) -> list[str]:
    """Errors that would stop the reply from being compared (empty list = usable)."""
    try:
        reply = parse_other(text)
    except (json.JSONDecodeError, ValueError) as exc:
        return [f"the reply is not one valid JSON object: {exc}"]
    methods = inputs / f"{paper['paper_key']}_methods.txt"
    rec = other_record(template_record(paper, RUBRIC_VERSIONS[paper["set"]]), reply, provider)
    return check_record(rec, methods_text=methods.read_text(encoding="utf-8") if methods.exists() else None)["errors"]


def repair_message(errors: list[str]) -> str:
    return ("Your JSON has these problems:\n- " + "\n- ".join(errors) +
            "\n\nFix them and output the COMPLETE corrected JSON object again (only the JSON). "
            "Quotes from [METHODS] sections must be copied character by character.")


def annotate_provider(provider: str, papers: list[dict[str, str]], set_name: str, *, call: Call | None = None,
                      budget: TokenBudget | None = None, inputs: Path = INPUTS, trace_dir: Path = TRACES,
                      sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """One provider over the papers; resumable (papers with a saved reply are skipped)."""
    model = PROVIDERS[provider]["gold_model"]
    call = call or openai_compatible_chat(provider, model)
    budget = budget or TokenBudget(GOLD_TOKEN_BUDGET)
    out = work_dir(set_name) / f"{provider}_output"
    out.mkdir(parents=True, exist_ok=True)
    trace_dir.mkdir(parents=True, exist_ok=True)
    trace = trace_dir / f"{set_name}_{provider}.jsonl"
    result: dict[str, Any] = {"provider": provider, "model": model, "saved": [], "invalid": [], "failed": []}
    with trace.open("a", encoding="utf-8") as tf:
        for p in papers:
            key = p["paper_key"]
            if (out / f"{key}.json").exists():
                continue
            packet = (work_dir(set_name) / "papers" / f"{key}.md").read_text(encoding="utf-8")
            messages = [{"role": "user", "content": packet}]
            text, errors, err = None, None, None
            for turn in (1, 2):                       # turn 2 = the one repair round
                for attempt in range(1, 4):           # transient API errors
                    try:
                        budget.check()
                        t0 = time.time()
                        text, usage = call(messages)
                        budget.add(usage["input_tokens"] + usage["output_tokens"])
                        tf.write(json.dumps({"paper_key": key, "provider": provider, "model": model, "turn": turn,
                                             "attempt": attempt, "latency_s": round(time.time() - t0, 1), **usage,
                                             "packet_sha256": hashlib.sha256(packet.encode()).hexdigest()[:16],
                                             "utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}) + "\n")
                        tf.flush()
                        err = None
                        break
                    except RuntimeError as exc:       # token budget reached
                        err = str(exc)
                        break
                    except Exception as exc:          # network / API error; message only, never the key
                        err = f"{type(exc).__name__}: {str(exc)[:200]}"
                        sleep(15 * attempt)
                if err:
                    break
                errors = validate_reply(p, text, provider, inputs=inputs)
                if not errors:
                    break
                messages += [{"role": "assistant", "content": text}, {"role": "user", "content": repair_message(errors)}]
            if err:
                result["failed"].append({"paper_key": key, "error": err})
                if "token budget" in err:
                    break
                continue
            if errors:
                (out / f"{key}.invalid.txt").write_text(text, encoding="utf-8")
                result["invalid"].append({"paper_key": key, "errors": errors[:3]})
            else:
                (out / f"{key}.json").write_text(text, encoding="utf-8")
                result["saved"].append(key)
    result["tokens_used"] = budget.used
    return result


# --- compare ----------------------------------------------------------------------------------

def compare_all(set_name: str, providers: list[str], *, inputs: Path = INPUTS) -> dict[str, Any]:
    """Claude's draft and every annotator's reply, label by label."""
    _check_set(set_name)
    rows: dict[str, Any] = {}
    for p in papers_in(set_name):
        key = p["paper_key"]
        row: dict[str, Any] = {"title": p["title"], "stratum": p["stratum"], "sources": {}, "problems": {}}
        rows[key] = row
        gp = gold_dir(set_name, RUBRIC_VERSIONS[set_name]) / f"{key}.json"
        draft = json.loads(gp.read_text(encoding="utf-8")) if gp.exists() else None
        if draft and draft.get("facts"):
            row["sources"]["claude"] = {"labels": labels_of(draft["facts"]), "facts": draft["facts"],
                                        "location": draft["label_evidence_location"],
                                        "notes": draft["annotation"].get("notes", "")}
        else:
            row["problems"]["claude"] = "draft missing"
        for prov in providers:
            path = work_dir(set_name) / f"{prov}_output" / f"{key}.json"
            if not path.exists():
                row["problems"][prov] = "invalid reply" if path.with_suffix(".invalid.txt").exists() else "no reply"
                continue
            reply = parse_other(path.read_text(encoding="utf-8"))
            rec = other_record(template_record(p, RUBRIC_VERSIONS[set_name]), reply, prov)
            methods = inputs / f"{key}_methods.txt"
            chk = check_record(rec, methods_text=methods.read_text(encoding="utf-8") if methods.exists() else None)
            if chk["errors"]:
                row["problems"][prov] = "; ".join(chk["errors"][:2])
                continue
            row["sources"][prov] = {"labels": labels_of(rec["facts"]), "facts": rec["facts"],
                                    "location": rec["label_evidence_location"], "notes": reply.get("notes", "")}
        src = row["sources"]
        row["disagreements"] = [f for f in FIELDS if len({s["labels"][f] for s in src.values()}) > 1]
        row["location_disagreements"] = [f for f in FIELDS if len({s["location"].get(f) for s in src.values()}) > 1]
    full = [r for r in rows.values() if not r["problems"]]
    return {"set": set_name, "providers": providers, "papers": rows, "papers_complete": len(full),
            "fields_unanimous": sum(len(FIELDS) - len(r["disagreements"]) for r in full),
            "fields_total": len(full) * len(FIELDS)}


def summarize(rep: dict[str, Any]) -> dict[str, Any]:
    """Agreement statistics over papers where every source has valid labels."""
    names = ["claude", *rep["providers"]]
    full = {k: r for k, r in rep["papers"].items() if not r["problems"]}
    pair = {n: [0, 0] for n in rep["providers"]}
    per_field = Counter()
    claude_alone, split_votes = [], []
    for key, r in full.items():
        src = r["sources"]
        for f in FIELDS:
            c = src["claude"]["labels"][f]
            for n in rep["providers"]:
                pair[n][0] += src[n]["labels"][f] == c
                pair[n][1] += 1
            if f in r["disagreements"]:
                per_field[f] += 1
                others = {src[n]["labels"][f] for n in rep["providers"]}
                if len(others) == 1 and c not in others:
                    claude_alone.append((key, f, c, next(iter(others))))
                elif len({src[n]["labels"][f] for n in names}) >= 3:
                    split_votes.append((key, f))
    return {"pair": pair, "per_field": per_field, "claude_alone": claude_alone, "split_votes": split_votes,
            "papers_with_disagreement": sum(bool(r["disagreements"]) for r in full.values())}


def render_report(rep: dict[str, Any]) -> str:
    names = ["claude", *rep["providers"]]
    sm = summarize(rep)
    lines = [f"# Gold 裁决表：{rep['set']}（Claude 草稿 + {', '.join(rep['providers'])}）", "",
             "Claude 的草稿在读任何 AI 回答之前写完；三个 AI 各自盲标（一篇一调用，看不到别人的答案）。", "",
             "## 总览", "",
             f"- 四方都齐的论文 {rep['papers_complete']} 篇；四方一致的字段 {rep['fields_unanimous']}/{rep['fields_total']}；"
             f"有分歧的论文 {sm['papers_with_disagreement']} 篇。",
             "- 四方一致的字段直接采用；有分歧的字段在下面逐条列出，需要你决定。", "",
             "### 每个 AI 和 Claude 的一致率（字段级）", "", "| AI | 一致 | 比例 |", "|---|---|---|"]
    for n, (a, t) in sm["pair"].items():
        lines.append(f"| {n} | {a}/{t} | {a / t:.0%} |" if t else f"| {n} | 0/0 | — |")
    lines += ["", "### 分歧最多的字段", "", "| 字段 | 有分歧的论文数 |", "|---|---|"]
    for f, c in sm["per_field"].most_common():
        lines.append(f"| {FIELD_ZH[f]}（`{f}`） | {c} |")
    lines += ["", f"### 三个 AI 一致、只有 Claude 不同（{len(sm['claude_alone'])} 处，Claude 最可能错）", "",
              "| 论文 | 字段 | Claude | 三个 AI |", "|---|---|---|---|"]
    lines += [f"| `{k}` | `{f}` | `{c}` | `{o}` |" for k, f, c, o in sm["claude_alone"]] or ["| — | | | |"]
    lines += ["", f"三方以上各不相同的字段：{len(sm['split_votes'])} 处（多半是规则本身不清楚，值得记成 v0.6 候选）。", "",
              "## 每篇论文", "", "| 论文 | 缺失/问题 | 不一致字段 |", "|---|---|---|"]
    for key, r in rep["papers"].items():
        probs = "; ".join(f"{k}: {v}" for k, v in r["problems"].items()) or "—"
        lines.append(f"| `{key}` | {probs} | {', '.join(r['disagreements']) or '—'} |")
    for key, r in rep["papers"].items():
        if not r["disagreements"]:
            continue
        src = r["sources"]
        lines += ["", f"## `{key}` — {r['title']}", "",
                  "| 字段 | " + " | ".join(n for n in names if n in src) + " |", "|---|" + "---|" * len(src)]
        for f in FIELDS:
            mark = "**" if f in r["disagreements"] else ""
            lines.append(f"| {mark}{f}{mark} | " + " | ".join(f"`{src[n]['labels'][f]}`" for n in names if n in src) + " |")
        lines.append("")
        for i, f in enumerate(r["disagreements"], 1):
            votes = Counter(s["labels"][f] for s in src.values())
            lines += [f"### 分歧 {i}：{FIELD_ZH[f]}（`{f}`）", "",
                      "| | " + " | ".join(n for n in names if n in src) + " |",
                      "|---|" + "---|" * len(src),
                      "| 标签 | " + " | ".join(f"`{src[n]['labels'][f]}`" for n in names if n in src) + " |",
                      "| 证据位置 | " + " | ".join(str(src[n]["location"].get(f)) for n in names if n in src) + " |", "",
                      "票数：" + "，".join(f"`{k}` {v}" for k, v in votes.most_common()), ""]
            for n in names:
                if n in src:
                    lines += [f"**{n} 的依据**", "", _evidence_for(f, src[n]["facts"]), ""]
            lines += ["**你的决定**：" + "　".join(f"☐ `{k}`" for k in votes) + "　☐ 都不对 / 需要讨论", ""]
        for n in names:
            if n in src and src[n]["notes"]:
                lines += [f"**{n} 的备注**：{src[n]['notes']}", ""]
    return "\n".join(lines) + "\n"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("packets", "run", "compare"):
        s = sub.add_parser(name)
        s.add_argument("--set", choices=SETS, required=True)
        if name != "compare":
            s.add_argument("--papers", help="comma-separated paper keys (default: the whole set)")
        if name != "packets":
            s.add_argument("--providers", default="gemini,grok,kimi")
        if name == "run":
            s.add_argument("--workers", type=int, default=1, help="parallel calls per provider (one paper per call)")
    args = ap.parse_args(argv)
    only = args.papers.split(",") if getattr(args, "papers", None) else None
    if args.command == "packets":
        written = write_packets(args.set, only=only)
        print(f"{len(written)} new packets -> {work_dir(args.set) / 'papers'}")
        return
    providers = [p.strip() for p in args.providers.split(",") if p.strip()]
    if args.command == "compare":
        rep = compare_all(args.set, providers)
        path = work_dir(args.set) / "disagreements.md"
        path.write_text(render_report(rep), encoding="utf-8")
        print(f"{rep['papers_complete']} papers complete · fields unanimous {rep['fields_unanimous']}/{rep['fields_total']} -> {path}")
        return
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    if any(PROVIDERS[p]["gold_model"] == os.environ.get("OPENAI_MODEL", "") for p in providers):
        raise SystemExit("an annotator is the audited model")
    papers = [p for p in papers_in(args.set) if only is None or p["paper_key"] in only]
    if only is not None and len(papers) != len(set(only)):
        raise SystemExit(f"not in {args.set}: {sorted(set(only) - {p['paper_key'] for p in papers})}")
    missing = [p["paper_key"] for p in papers if not (work_dir(args.set) / "papers" / f"{p['paper_key']}.md").exists()]
    if missing:
        raise SystemExit(f"no packet for {missing[:3]}...: run `packets` first")
    w = max(1, args.workers)
    budgets = {pr: TokenBudget(GOLD_TOKEN_BUDGET) for pr in providers}      # one budget per provider, shared by its workers
    jobs = [(pr, papers[i::w], budgets[pr]) for pr in providers for i in range(w)]
    with ThreadPoolExecutor(len(jobs)) as ex:
        for res in ex.map(lambda j: annotate_provider(j[0], j[1], args.set, budget=j[2]), jobs):
            print(f"{res['provider']} ({res['model']}): saved {len(res['saved'])}, invalid {len(res['invalid'])}, "
                  f"failed {len(res['failed'])}, tokens {res['tokens_used']}"
                  + (f"\n  e.g. {res['failed'][0]}" if res["failed"] else "")
                  + (f"\n  e.g. {res['invalid'][0]}" if res["invalid"] else ""))


if __name__ == "__main__":
    main()
