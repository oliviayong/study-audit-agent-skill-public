"""Blind abstract screens by other providers' models, one independent call per paper (scale-up, round 4).

    study-audit-api-screen run --providers gemini,grok,kimi --seed 20261215     # writes selection/screens/
    study-audit-api-screen import --seed 20261215                               # merges into candidates.csv

Same criteria and prompt as `study-audit-candidates prescreen` (SCREEN_INSTRUCTIONS, screen_prompt), so every
screener answers the same question. Each call carries one paper only: no screener sees another screener's
answer or another paper. Providers are reached through their OpenAI-compatible endpoints; keys come from .env
and are never printed. Cost is bounded by a token budget per provider (prices for these providers are not in
budget.PRICES_PER_1M, so a dollar cap cannot be enforced here; the owner also set a spending cap in each
provider's console). Abstracts are cached in inputs/abstracts/ (git-ignored).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from pydantic import ValidationError

from .audit import ROOT
from .candidates import (CANDIDATES_CSV, CANDIDATE_FIELDS, SCREEN_INSTRUCTIONS, ScreenDecision, fetch_abstract,
                         import_screen, load_strata, read_csv, screen_prompt, write_csv)

SCREENS = ROOT / "selection" / "screens"
ABSTRACTS = ROOT / "inputs" / "abstracts"
TRACES = ROOT / "results" / "api_screen"

# Pinned model versions (not "latest" aliases), chosen by the owner on 2026-12-15.
PROVIDERS: dict[str, dict[str, str]] = {
    "gemini": {"key": "GEMINI_API_KEY", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
               "screen_model": "gemini-3.8-flash", "gold_model": "gemini-3.1-pro-preview"},
    "grok": {"key": "XAI_API_KEY", "base_url": "https://api.x.ai/v1",
             "screen_model": "grok-4.20-0309-non-reasoning", "gold_model": "grok-4.7"},
    "kimi": {"key": "MOONSHOT_API_KEY", "base_url": "https://api.moonshot.ai/v1",      # international platform
             "screen_model": "kimi-k3", "gold_model": "kimi-k3.1-pro"},
}
JSON_SUFFIX = ('\n\nReturn ONE JSON object only, no prose, with exactly these keys: '
               '"eligible" ("yes" | "no" | "unsure"), '
               '"failed_criteria" (list, each one of "not_primary_ml_human_biomedical", "does_not_fit_stratum", '
               '"excluded_article_type"; empty if none), "reason" (one sentence).')
SCREEN_TOKEN_BUDGET = 1_500_000            # per provider, input + output, for one screening round
MAX_OUTPUT_TOKENS = 4000                   # reasoning models spend output tokens before answering


class TokenBudget:
    def __init__(self, limit: int):
        self.limit, self.used, self.lock = limit, 0, threading.Lock()

    def check(self) -> None:
        with self.lock:
            if self.used >= self.limit:
                raise RuntimeError(f"token budget {self.limit} reached")

    def add(self, n: int) -> None:
        with self.lock:
            self.used += n


def cached_abstract(pmid: str, get_abstract: Callable[[str], str] = fetch_abstract) -> str:
    ABSTRACTS.mkdir(parents=True, exist_ok=True)
    path = ABSTRACTS / f"{pmid}.txt"
    if not path.exists():
        for attempt in range(4):
            try:
                path.write_text(get_abstract(pmid), encoding="utf-8")
                break
            except Exception:                    # Europe PMC 503s come and go
                if attempt == 3:
                    raise
                time.sleep(10 * (attempt + 1))
    return path.read_text(encoding="utf-8")


def parse_decision(text: str) -> ScreenDecision:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.strip("`").removeprefix("json").strip()
    start, end = raw.find("{"), raw.rfind("}")
    return ScreenDecision.model_validate_json(raw[start:end + 1] if start >= 0 else raw)


def openai_compatible(provider: str, model: str) -> Callable[[str, str], tuple[str, dict]]:
    from openai import OpenAI
    spec = PROVIDERS[provider]
    client = OpenAI(api_key=os.environ[spec["key"]], base_url=spec["base_url"], timeout=180)

    def call(system: str, user: str) -> tuple[str, dict]:
        resp = client.chat.completions.create(model=model, max_tokens=MAX_OUTPUT_TOKENS,
                                              messages=[{"role": "system", "content": system},
                                                        {"role": "user", "content": user}])
        u = resp.usage
        return resp.choices[0].message.content or "", {"input_tokens": getattr(u, "prompt_tokens", 0) or 0,
                                                        "output_tokens": getattr(u, "completion_tokens", 0) or 0}
    return call


def screen_provider(provider: str, rows: list[dict], config: dict, *, call=None, budget: TokenBudget | None = None,
                    out_dir: Path = SCREENS, trace_dir: Path = TRACES, tag: str = "round4") -> dict[str, Any]:
    """Screen rows with one provider; resumable (rows already in the output CSV are skipped)."""
    model = PROVIDERS[provider]["screen_model"]
    call = call or openai_compatible(provider, model)
    budget = budget or TokenBudget(SCREEN_TOKEN_BUDGET)
    out_dir.mkdir(parents=True, exist_ok=True); trace_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{provider}_{tag}.csv"
    trace = trace_dir / f"{provider}_{tag}.jsonl"
    done = {r["candidate_id"] for r in csv.DictReader(out.open())} if out.exists() else set()
    new_file = not out.exists()
    failures = []
    with out.open("a", newline="", encoding="utf-8") as fh, trace.open("a", encoding="utf-8") as tf:
        w = csv.writer(fh)
        if new_file:
            w.writerow(["candidate_id", f"{provider}_eligible", "failed_criteria", "reason"])
        for r in rows:
            if r["candidate_id"] in done:
                continue
            prompt = screen_prompt(r, config["strata"][r["stratum"]], cached_abstract(r["pmid"])) + JSON_SUFFIX
            decision, err = None, None
            for attempt in range(1, 3):          # one retry on unparsable output or a transient API error
                try:
                    budget.check()
                    t0 = time.time()
                    text, usage = call(SCREEN_INSTRUCTIONS, prompt)
                    budget.add(usage["input_tokens"] + usage["output_tokens"])
                    tf.write(json.dumps({"candidate_id": r["candidate_id"], "provider": provider, "model": model,
                                         "attempt": attempt, "latency_s": round(time.time() - t0, 2), **usage,
                                         "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()[:16],
                                         "utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}) + "\n")
                    decision = parse_decision(text)
                    break
                except RuntimeError as exc:      # budget reached: stop this provider
                    err = str(exc); break
                except (ValidationError, ValueError, json.JSONDecodeError) as exc:
                    err = f"unparsable: {exc}"[:200]
                except Exception as exc:          # network / API error
                    err = f"{type(exc).__name__}: {exc}"[:200]; time.sleep(5)
            if decision is None:
                failures.append({"candidate_id": r["candidate_id"], "error": err})
                if err and "token budget" in err:
                    break
                continue
            w.writerow([r["candidate_id"], decision.eligible, ";".join(decision.failed_criteria), decision.reason])
            fh.flush(); tf.flush()
    return {"provider": provider, "model": model, "tokens_used": budget.used, "failures": failures}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run"); r.add_argument("--providers", default="gemini,grok,kimi"); r.add_argument("--seed", required=True)
    r.add_argument("--limit", type=int, default=None, help="screen only the first N rows (trial)")
    i = sub.add_parser("import"); i.add_argument("--seed", required=True); i.add_argument("--providers", default="gemini,grok,kimi")
    args = ap.parse_args(argv)
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    config, rows = load_strata(), read_csv(CANDIDATES_CSV)
    target = [x for x in rows if x.get("seed") == args.seed]
    providers = [p.strip() for p in args.providers.split(",") if p.strip()]
    if args.command == "run":
        audited = os.environ.get("OPENAI_MODEL", "")
        if any(PROVIDERS[p]["screen_model"] == audited for p in providers):
            raise SystemExit("a screener is the audited model")
        target = target[: args.limit] if args.limit else target
        with ThreadPoolExecutor(len(providers)) as ex:
            for res in ex.map(lambda p: screen_provider(p, target, config), providers):
                print(f"{res['provider']} ({res['model']}): tokens {res['tokens_used']}, failures {len(res['failures'])}"
                      + (f" e.g. {res['failures'][0]}" if res["failures"] else ""))
        return
    for p in providers:
        path = SCREENS / f"{p}_round4.csv"
        left = import_screen(rows, list(csv.DictReader(path.open(encoding="utf-8"))), prefix=p)
        print(f"{p}: merged {path.name}; {len([x for x in left if x in {t['candidate_id'] for t in target}])} round rows unlabelled")
    write_csv(CANDIDATES_CSV, rows, CANDIDATE_FIELDS)


if __name__ == "__main__":
    main()
