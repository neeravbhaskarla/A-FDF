"""In-memory vector store with cosine similarity.

Qdrant drops in behind this ABC when we graduate from v1.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class VectorRecord:
    id: str
    vector: list[float]
    payload: dict[str, Any] = field(default_factory=dict)


class VectorStore(ABC):
    @abstractmethod
    def upsert(self, record: VectorRecord) -> None:
        ...

    @abstractmethod
    def search(self, vector: list[float], top_k: int = 5) -> list[tuple[VectorRecord, float]]:
        ...

    @abstractmethod
    def size(self) -> int:
        ...


class InMemoryVectorStore(VectorStore):
    def __init__(self) -> None:
        self._records: dict[str, VectorRecord] = {}

    def upsert(self, record: VectorRecord) -> None:
        self._records[record.id] = record

    def size(self) -> int:
        return len(self._records)

    def search(self, vector: list[float], top_k: int = 5) -> list[tuple[VectorRecord, float]]:
        scores: list[tuple[VectorRecord, float]] = []
        for rec in self._records.values():
            scores.append((rec, _cosine(vector, rec.vector)))
        scores.sort(key=lambda t: t[1], reverse=True)
        return scores[:top_k]


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)
