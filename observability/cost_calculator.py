"""USD cost calculator — per-model rate table + per-task aggregation.

Vodale calculates cost from token counts and model-specific $/MTok rates,
aggregates session totals, and warns above a threshold. Same shape here,
wrapping ``observability.token_counter.TokenCounter`` which already tracks
per-task input/output token counts.

Rates are USD per **million** tokens (MTok) — the same unit Anthropic's
pricing page uses. The table is a plain dict so ops can tweak it without
touching code via ``set_rate()``; it's treated as the single source of
truth for cost math across the framework.
"""

from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
from typing import Optional

from observability.token_counter import TokenCounter, TokenUsage

# Input / output per MTok, in USD. Keep this list narrow — models we actually
# use. Anything else falls back to ``_DEFAULT_RATE``.
_RATES: dict[str, tuple[float, float]] = {
    "claude-opus-4-6": (15.0, 75.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-4-5-20251001": (0.80, 4.0),
    "text-embedding-3-large": (0.13, 0.0),
}
_DEFAULT_RATE: tuple[float, float] = (3.0, 15.0)  # sonnet-ish
WARN_THRESHOLD_USD: float = 5.0


def set_rate(model: str, input_rate: float, output_rate: float) -> None:
    _RATES[model] = (input_rate, output_rate)


def rate_for(model: str) -> tuple[float, float]:
    return _RATES.get(model, _DEFAULT_RATE)


def cost_of(*, model: str, input_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = rate_for(model)
    return (input_tokens * in_rate + output_tokens * out_rate) / 1_000_000.0


@dataclass
class CostReport:
    task_id: str
    usage: TokenUsage
    model: str
    usd: float
    warning: Optional[str] = None


@dataclass
class _PerTask:
    model: str = "claude-sonnet-4-6"
    warned: bool = False


class CostCalculator:
    """Per-task USD tracker backed by a ``TokenCounter``."""

    def __init__(self, token_counter: TokenCounter) -> None:
        self._tokens = token_counter
        self._meta: dict[str, _PerTask] = {}
        self._lock = Lock()

    def set_task_model(self, task_id: str, model: str) -> None:
        with self._lock:
            self._meta.setdefault(task_id, _PerTask()).model = model

    def report(self, task_id: str) -> CostReport:
        with self._lock:
            meta = self._meta.setdefault(task_id, _PerTask())
        usage = self._tokens.get(task_id)
        usd = cost_of(
            model=meta.model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
        )
        warning: Optional[str] = None
        if usd >= WARN_THRESHOLD_USD and not meta.warned:
            warning = (
                f"task {task_id} crossed the ${WARN_THRESHOLD_USD:.2f} "
                f"cost threshold (now ${usd:.2f})"
            )
            with self._lock:
                self._meta[task_id].warned = True
        return CostReport(task_id=task_id, usage=usage, model=meta.model, usd=usd, warning=warning)
