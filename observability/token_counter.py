"""Per-task token usage counter (CLAUDE.md §8)."""

from __future__ import annotations

import threading
from dataclasses import dataclass


@dataclass
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens

    def to_dict(self) -> dict[str, int]:
        return {"input": self.input_tokens, "output": self.output_tokens, "total": self.total}


class TokenCounter:
    """Thread-safe accumulator keyed on task_id."""

    def __init__(self) -> None:
        self._per_task: dict[str, TokenUsage] = {}
        self._lock = threading.Lock()

    def record(self, task_id: str, input_tokens: int, output_tokens: int) -> None:
        with self._lock:
            usage = self._per_task.setdefault(task_id, TokenUsage())
            usage.input_tokens += input_tokens
            usage.output_tokens += output_tokens

    def get(self, task_id: str) -> TokenUsage:
        with self._lock:
            return self._per_task.get(task_id, TokenUsage())

    def reset(self, task_id: str) -> None:
        with self._lock:
            self._per_task.pop(task_id, None)
