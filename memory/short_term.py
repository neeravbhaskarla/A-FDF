"""Short-term per-task memory (CLAUDE.md §5).

Thin wrapper over an in-memory checkpoint store keyed by task_id. Intended
to eventually delegate to LangGraph's built-in checkpointer; for v1 we keep
it minimal so nothing in gateway.task_runner depends on LangGraph internals.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ShortTermCheckpoint:
    task_id: str
    node: str
    snapshot: dict[str, Any] = field(default_factory=dict)


class ShortTermMemory:
    """Per-task key-value state."""

    def __init__(self) -> None:
        self._checkpoints: dict[str, ShortTermCheckpoint] = {}
        self._lock = threading.Lock()

    def save(self, task_id: str, node: str, snapshot: dict[str, Any]) -> None:
        with self._lock:
            self._checkpoints[task_id] = ShortTermCheckpoint(
                task_id=task_id, node=node, snapshot=dict(snapshot)
            )

    def load(self, task_id: str) -> ShortTermCheckpoint | None:
        with self._lock:
            return self._checkpoints.get(task_id)

    def clear(self, task_id: str) -> None:
        with self._lock:
            self._checkpoints.pop(task_id, None)
