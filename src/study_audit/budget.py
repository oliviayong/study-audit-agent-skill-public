"""Stop conditions and observability for model calls: cost budget, usage accounting, trace log.

The orchestration layer (not the model) decides whether another call may run. Every call
is recorded with token usage, latency and content hashes; validation failures from the
retry loop are recorded too, so a run can be audited after the fact.
"""
from __future__ import annotations

import hashlib
import json
import statistics
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

# USD per 1M tokens (input, output). Source: provider list prices, checked 2026-11.
# Verify against the provider's pricing page before relying on cost caps.
PRICES_PER_1M: dict[str, tuple[float, float]] = {
    "gpt-6.1-terra": (1.00, 5.00),
    "gpt-6-luna": (0.10, 0.50),
}


class BudgetExceeded(RuntimeError):
    """The cost cap was reached; no further model call is allowed."""


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class CallTracker:
    """Wraps generator callables: checks the budget before each call, records usage after it."""

    def __init__(self, model: str, *, max_usd: float | None = None, trace_path: Path | None = None):
        if max_usd is not None and model not in PRICES_PER_1M:
            raise ValueError(f"No price known for model {model!r}; cannot enforce max_usd. Known: {sorted(PRICES_PER_1M)}")
        self.model = model
        self.max_usd = max_usd
        self.trace_path = trace_path
        self.calls: list[dict[str, Any]] = []

    # --- accounting -------------------------------------------------------------------
    @property
    def spent_usd(self) -> float:
        return round(sum(c["cost_usd"] or 0.0 for c in self.calls), 6)

    def _cost(self, usage: dict[str, int] | None) -> float | None:
        if not usage or self.model not in PRICES_PER_1M:
            return None
        price_in, price_out = PRICES_PER_1M[self.model]
        return (usage.get("input_tokens", 0) * price_in + usage.get("output_tokens", 0) * price_out) / 1_000_000

    def _trace(self, row: dict[str, Any]) -> None:
        if self.trace_path is not None:
            self.trace_path.parent.mkdir(parents=True, exist_ok=True)
            with self.trace_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    # --- wrapping -----------------------------------------------------------------------
    def wrap(self, generate: Callable[[str], str], purpose: str) -> Callable[[str], str]:
        """Return a generator with the same signature that enforces the budget and records usage."""

        def tracked(prompt: str) -> str:
            if self.max_usd is not None and self.spent_usd >= self.max_usd:
                self._trace({"event": "budget_stop", "purpose": purpose, "spent_usd": self.spent_usd, "max_usd": self.max_usd})
                raise BudgetExceeded(f"Budget of ${self.max_usd:.2f} reached (spent ${self.spent_usd:.4f}); call for {purpose!r} not made")
            started = time.monotonic()
            row: dict[str, Any] = {"event": "model_call", "purpose": purpose, "call_index": len(self.calls) + 1,
                                   "model": self.model, "prompt_sha256": _sha256(prompt), "prompt_chars": len(prompt)}
            try:
                text = generate(prompt)
            except Exception as exc:
                row.update(latency_s=round(time.monotonic() - started, 3), error_type=type(exc).__name__,
                           error=str(exc)[:500], input_tokens=None, output_tokens=None, cost_usd=None)
                self.calls.append(row)
                self._trace(row)
                raise
            usage = getattr(generate, "last_usage", None)
            settings = getattr(generate, "last_settings", None)
            if settings:
                row["sampling"] = settings          # what the API reported for this call
            row.update(latency_s=round(time.monotonic() - started, 3), response_sha256=_sha256(text),
                       input_tokens=(usage or {}).get("input_tokens"), output_tokens=(usage or {}).get("output_tokens"),
                       cost_usd=self._cost(usage))
            self.calls.append(row)
            self._trace(row)
            return text

        return tracked

    def note_attempt(self, stage: str, attempt: int, error: str | None) -> None:
        """Record one structured-output validation attempt (from the bounded retry loop)."""
        self._trace({"event": "validation", "stage": stage, "attempt": attempt,
                     "accepted": error is None, "error": (error or "")[:1000] or None})

    def summary(self) -> dict[str, Any]:
        latencies = sorted(c["latency_s"] for c in self.calls if c.get("latency_s") is not None)
        tokens_in = [c["input_tokens"] for c in self.calls if c.get("input_tokens") is not None]
        tokens_out = [c["output_tokens"] for c in self.calls if c.get("output_tokens") is not None]
        return {
            "model": self.model, "calls": len(self.calls),
            "failed_calls": sum(1 for c in self.calls if c.get("error_type")),
            "input_tokens": sum(tokens_in) if tokens_in else None,
            "output_tokens": sum(tokens_out) if tokens_out else None,
            "cost_usd": self.spent_usd if any(c["cost_usd"] is not None for c in self.calls) else None,
            "max_usd": self.max_usd,
            "latency_s_p50": round(statistics.median(latencies), 3) if latencies else None,
            "latency_s_max": latencies[-1] if latencies else None,
        }
