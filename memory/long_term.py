"""Long-term cross-task memory (CLAUDE.md §5).

v1 is a dict-backed in-process store. v2 will back this with Qdrant and
populate it on PR merge / review-comment extraction / escalation resolution.
"""

from __future__ import annotations

import threading
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class MemoryEntry:
    id: str
    content: str
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)


class LongTermMemory(ABC):
    @abstractmethod
    def write(self, content: str, tags: list[str] | None = None, metadata: dict[str, Any] | None = None) -> str:
        ...

    @abstractmethod
    def query(self, tags: list[str] | None = None, limit: int = 10) -> list[MemoryEntry]:
        ...


class InMemoryLongTermMemory(LongTermMemory):
    def __init__(self) -> None:
        self._entries: dict[str, MemoryEntry] = {}
        self._lock = threading.Lock()

    def write(
        self,
        content: str,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        entry_id = uuid.uuid4().hex
        entry = MemoryEntry(
            id=entry_id,
            content=content,
            tags=list(tags or []),
            metadata=dict(metadata or {}),
        )
        with self._lock:
            self._entries[entry_id] = entry
        return entry_id

    def query(self, tags: list[str] | None = None, limit: int = 10) -> list[MemoryEntry]:
        with self._lock:
            entries = list(self._entries.values())
        if tags:
            wanted = set(tags)
            entries = [e for e in entries if wanted.intersection(e.tags)]
        entries.sort(key=lambda e: e.created_at, reverse=True)
        return entries[:limit]
