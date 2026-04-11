"""Embeddings — deterministic hash-bucket fallback by default.

Set EMBEDDING_PROVIDER=anthropic or openai to use real embeddings in v2.
The hash bucket is just enough to exercise the vector_store interface and
produce non-zero cosine similarities on overlapping vocabulary.
"""

from __future__ import annotations

import hashlib
import math
import os
from abc import ABC, abstractmethod


class Embedder(ABC):
    dim: int = 128

    @abstractmethod
    def embed(self, text: str) -> list[float]:
        ...


class HashBucketEmbedder(Embedder):
    """Bag-of-words projection into ``dim`` hash buckets, L2-normalized.

    Good enough for tests and small-scale demos. Not a real semantic embedding.
    """

    def __init__(self, dim: int = 128) -> None:
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for token in _tokenize(text):
            h = int(hashlib.sha1(token.encode("utf-8")).hexdigest(), 16)
            vec[h % self.dim] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


def _tokenize(text: str) -> list[str]:
    return [tok for tok in _split_non_alnum(text.lower()) if tok]


def _split_non_alnum(s: str) -> list[str]:
    out: list[str] = []
    buf: list[str] = []
    for ch in s:
        if ch.isalnum() or ch == "_":
            buf.append(ch)
        else:
            if buf:
                out.append("".join(buf))
                buf.clear()
    if buf:
        out.append("".join(buf))
    return out


def make_default_embedder() -> Embedder:
    provider = os.environ.get("EMBEDDING_PROVIDER", "hash")
    if provider == "hash":
        return HashBucketEmbedder()
    # Real providers are deferred to v2.
    raise NotImplementedError(
        f"EMBEDDING_PROVIDER={provider!r} is deferred to v2. Unset or use 'hash' for v1."
    )
