"""CodeIndexer — ties parser + chunker + embedder + vector_store.

Usage:
    idx = CodeIndexer()
    idx.index_repo("/path/to/repo")
    results = idx.search("off-by-one in pagination")
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from code_intelligence.chunker import CodeChunk, chunk_functions
from code_intelligence.embedder import Embedder, make_default_embedder
from code_intelligence.parser import parse_python_file
from code_intelligence.vector_store import InMemoryVectorStore, VectorRecord, VectorStore


@dataclass
class SearchHit:
    chunk: CodeChunk
    score: float


class CodeIndexer:
    def __init__(
        self,
        embedder: Embedder | None = None,
        store: VectorStore | None = None,
    ) -> None:
        self.embedder = embedder or make_default_embedder()
        self.store = store or InMemoryVectorStore()

    def index_repo(self, root: str | Path) -> int:
        root_p = Path(root)
        n = 0
        for py_file in root_p.rglob("*.py"):
            if _should_skip(py_file):
                continue
            parsed = parse_python_file(py_file)
            for chunk in chunk_functions(parsed):
                vec = self.embedder.embed(chunk.content)
                payload: dict[str, Any] = {
                    "file_path": chunk.file_path,
                    "function_name": chunk.function_name,
                    "start_line": chunk.start_line,
                    "end_line": chunk.end_line,
                    "content": chunk.content,
                    **chunk.metadata,
                }
                self.store.upsert(VectorRecord(id=chunk.id, vector=vec, payload=payload))
                n += 1
        return n

    def search(self, query: str, top_k: int = 5) -> list[SearchHit]:
        vec = self.embedder.embed(query)
        hits = self.store.search(vec, top_k=top_k)
        out: list[SearchHit] = []
        for rec, score in hits:
            chunk = CodeChunk(
                id=rec.id,
                file_path=str(rec.payload.get("file_path", "")),
                function_name=str(rec.payload.get("function_name", "")),
                start_line=int(rec.payload.get("start_line", 0)),
                end_line=int(rec.payload.get("end_line", 0)),
                content=str(rec.payload.get("content", "")),
                metadata=dict(rec.payload),
            )
            out.append(SearchHit(chunk=chunk, score=score))
        return out


def _should_skip(path: Path) -> bool:
    skip_parts = {".venv", "venv", "__pycache__", ".git", "node_modules", "dist", "build"}
    return any(part in skip_parts for part in path.parts)
