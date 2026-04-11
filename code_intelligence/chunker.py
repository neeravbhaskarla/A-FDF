"""Function-level chunks with metadata (CLAUDE.md §3.6)."""

from __future__ import annotations

from dataclasses import dataclass, field

from code_intelligence.parser import ParsedFunction


@dataclass
class CodeChunk:
    id: str
    file_path: str
    function_name: str
    start_line: int
    end_line: int
    content: str
    metadata: dict[str, object] = field(default_factory=dict)


def chunk_functions(parsed: list[ParsedFunction]) -> list[CodeChunk]:
    out: list[CodeChunk] = []
    for pf in parsed:
        cid = f"{pf.file_path}::{pf.function_name}@{pf.start_line}"
        out.append(
            CodeChunk(
                id=cid,
                file_path=pf.file_path,
                function_name=pf.function_name,
                start_line=pf.start_line,
                end_line=pf.end_line,
                content=pf.source,
                metadata={
                    "imports": pf.imports,
                    "calls": pf.calls,
                    "language": pf.language,
                },
            )
        )
    return out
